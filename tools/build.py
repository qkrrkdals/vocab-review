#!/usr/bin/env python3
"""예문 원본(examples/dayNN.json) → data.js 생성 + 검증.

사용법:  python3 tools/build.py          # 검증 후 data.js 생성
         python3 tools/build.py --check  # 검증만

오류(빌드 중단)
- 파일명의 DAY 번호 = 안의 "day", range가 교재와 같음
- DAY당 40단어, 번호·단어·혼동어휘 표시가 source/words.json(교재 원본)과 일치
- 단어마다 예문 1개 이상, 예문마다 id(영소문자·숫자)·m(그 예문의 뜻, [품사] 포함)·en·ko 빈칸 없음, id는 단어 안에서 중복 금지
- retired(지운 예문 id 목록)에 있는 id를 다시 쓰면 오류
- 영어 예문에 *표제어*(또는 활용형) 강조, 해석에 *뜻* 강조, 별표 짝
경고(빌드는 됨, 고치는 게 좋음)
- 영어 예문이 75자 초과(별표 제외) — 폰(390px)에서 2줄을 넘기지 않기, 짧을수록 좋음
- 한 단어 예문 4개 이상 (원칙 3개 이하)
- 해석의 강조가 그 예문의 뜻(m)과 안 겹침 (해석은 뜻 그대로)
- 뜻(m)이 교재 뜻과 안 겹침
- 교재에 ((전치사))가 있는데 예문에 없음
- 불규칙 변화 단어인데 과거형·과거분사형을 쓴 예문이 없음

카드 키 = "번호-id" (예: 1165-a). id는 한 번 쓰면 바꾸거나 다른 예문에 다시 쓰지 말 것.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EX_DIR = ROOT / "examples"
WORDS = ROOT / "source" / "words.json"
OUT = ROOT / "data.js"
SW = ROOT / "sw.js"

STAR = re.compile(r"\*([^*]+)\*")
MAX_CHARS = 75   # 별표 뺀 글자 수. 폰(390px)에서 영어 예문 2줄 이내


def emphasis_ok(token, word, irregular):
    t = token.lower().strip()
    w = word.lower()
    if t.startswith(w[:3]):
        return True
    forms = [f.strip().lower() for f in re.split(r"[–/,\s]+", irregular or "") if f.strip()]
    return any(t.startswith(f[:3]) for f in forms if len(f) > 2 and f != "pl.")


def hangul_overlap(emph, mean):
    """강조한 한국어와 교재 뜻이 한글 두 글자 이상 겹치는지"""
    mean_h = re.sub(r"[^가-힣]", "", mean)
    heads = {t[0] for t in re.findall(r"[가-힣]+", mean)}   # 교재 뜻 낱말들의 첫 글자(활용해도 남는 어간)
    for e in emph:
        h = re.sub(r"[^가-힣]", "", e)
        if any(h[i:i + 2] in mean_h for i in range(len(h) - 1)) or (len(h) == 1 and h in mean_h):
            return True
        if any(t[0] in heads for t in re.findall(r"[가-힣]+", e)):
            return True
    return False


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    check_only = "--check" in sys.argv
    src = {d["day"]: d for d in json.loads(WORDS.read_text(encoding="utf-8"))["days"]}
    errors, warns, days = [], [], []
    files = sorted(EX_DIR.glob("day*.json"))
    if not files:
        errors.append("examples/ 에 dayNN.json 파일이 없습니다")
    for f in files:
        m = re.fullmatch(r"day(\d+)\.json", f.name)
        if not m:
            errors.append(f"{f.name}: 파일명은 dayNN.json 형식이어야 합니다")
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            errors.append(f"{f.name}: JSON 오류 — {e}")
            continue
        dn = int(m.group(1))
        tag = f"DAY {dn:02d}"
        if d.get("day") != dn:
            errors.append(f"{tag}: 파일 안의 day({d.get('day')})가 파일명과 다릅니다")
        ref = src.get(dn)
        if not ref:
            errors.append(f"{tag}: 교재 원본에 없는 DAY입니다")
            continue
        if d.get("range") != ref["range"]:
            errors.append(f"{tag}: range '{d.get('range')}' ≠ 교재 '{ref['range']}'")
        words = d.get("words", [])
        if len(words) != 40:
            errors.append(f"{tag}: 단어 수 {len(words)}개 (40개여야 함)")
        out_words = []
        for i, w in enumerate(words):
            rw = ref["words"][i] if i < len(ref["words"]) else None
            wtag = f"{tag} {w.get('n')} {w.get('w')}"
            if not rw:
                errors.append(f"{wtag}: 교재에 없는 위치")
                continue
            if w.get("n") != rw["n"] or w.get("w") != rw["w"]:
                errors.append(f"{wtag}: 교재 순서와 다름 (교재: {rw['n']} {rw['w']})")
            if bool(w.get("confusable")) != rw["confusable"]:
                errors.append(f"{wtag}: confusable 표시가 교재와 다름 (37–40번만 true)")
            exs = w.get("ex") or []
            if not exs:
                errors.append(f"{wtag}: 예문이 없습니다")
            if len(exs) > 3:
                warns.append(f"{wtag}: 예문 {len(exs)}개 — 비슷한 뜻을 더 합칠 수 있는지 확인")
            ids, out_ex = set(), []
            for j, e in enumerate(exs):
                eid = str(e.get("id", ""))
                etag = f"{wtag} [{eid or j}]"
                if not re.fullmatch(r"[a-z0-9]{1,8}", eid):
                    errors.append(f"{etag}: id가 없거나 형식이 틀림 (영소문자·숫자 1–8자)")
                elif eid in ids:
                    errors.append(f"{etag}: id 중복")
                elif eid in (w.get("retired") or []):
                    errors.append(f"{etag}: 지운 예문의 id(retired)를 다시 씀 — 새 id를 쓸 것")
                ids.add(eid)
                en, ko, mm = str(e.get("en", "")).strip(), str(e.get("ko", "")).strip(), str(e.get("m", "")).strip()
                if not en or not ko or not mm:
                    errors.append(f"{etag}: m/en/ko 빈칸")
                if mm and not re.match(r"\[(명|동|형|부|전|접)\]", mm):
                    errors.append(f"{etag}: 뜻(m)은 [품사]로 시작해야 함 — '{mm}'")
                if mm and not hangul_overlap([mm], rw["mean"]):
                    warns.append(f"{etag}: 뜻(m) '{mm}' 이 교재 뜻과 안 겹침")
                stars = STAR.findall(en)
                if not stars:
                    errors.append(f"{etag}: 영어 예문에 *표제어* 강조가 없습니다")
                for s in stars:
                    if not emphasis_ok(s, rw["w"], rw.get("irregular", "")):
                        errors.append(f"{etag}: 강조 '{s}' 가 표제어 '{rw['w']}' 와 맞지 않음")
                kstars = STAR.findall(ko)
                if not kstars:
                    errors.append(f"{etag}: 해석에 *뜻* 강조가 없습니다")
                elif not hangul_overlap(kstars, mm or rw["mean"]):
                    warns.append(f"{etag}: 해석 강조 {kstars} 가 뜻(m) '{mm}' 과 안 겹침 — 뜻 그대로 쓰기")
                if en.count("*") % 2 or ko.count("*") % 2:
                    errors.append(f"{etag}: 별표(*) 짝이 맞지 않음")
                nchars = len(en.replace("*", ""))
                if nchars > MAX_CHARS:
                    warns.append(f"{etag}: 영어 {nchars}자 — {MAX_CHARS}자 이하로 줄이기 (폰에서 3줄 금지)")
                out_ex.append({"k": f"{rw['n']}-{eid}", "m": mm, "en": en, "ko": ko})
            # ((전치사)) 사용
            for prep in re.findall(r"\(\(([a-z/ ]+)\)\)", rw["mean"]):
                opts = [p.strip() for p in prep.split("/") if p.strip()]
                if opts and not any(re.search(rf"\b{re.escape(p)}\b", e.get("en", ""), re.I) for p in opts for e in exs):
                    warns.append(f"{wtag}: 교재의 (({prep}))를 쓴 예문이 없음")
            irr = rw.get("irregular", "")
            if irr and not irr.startswith("pl."):
                forms = [x.strip().lower() for x in re.split(r"[–/]", irr) if x.strip()]
                used = " ".join(s.lower() for e in exs for s in STAR.findall(e.get("en", "")))
                if not any(fm in used.split() for fm in forms) and not any(fm == rw["w"] for fm in forms):
                    warns.append(f"{wtag}: 불규칙 변화({irr})를 쓴 예문이 없음")
            out_words.append({"n": rw["n"], "w": rw["w"], "c": 1 if rw["confusable"] else 0,
                              "mean": rw["mean"], "irr": irr, "ex": out_ex})
        # 상자: 본문 단어는 1개씩, 혼동어휘/반의어(37–40)는 2개씩 한 상자
        boxes, k = [], 0
        while k < len(out_words):
            w = out_words[k]
            if w["c"] and k + 1 < len(out_words) and out_words[k + 1]["c"]:
                boxes.append({"c": 1, "words": [w, out_words[k + 1]]}); k += 2
            else:
                boxes.append({"c": w["c"], "words": [w]}); k += 1
        days.append({"day": dn, "range": ref["range"], "nwords": len(out_words), "boxes": boxes})

    for w in warns:
        print("  경고 ·", w)
    if errors:
        print(f"검증 실패 — {len(errors)}건")
        for e in errors:
            print("  ·", e)
        sys.exit(1)

    days.sort(key=lambda x: x["day"])
    nex = lambda d: sum(len(w["ex"]) for b in d["boxes"] for w in b["words"])
    body = json.dumps(days, ensure_ascii=False, separators=(",", ":"))
    ver = hashlib.sha1(body.encode("utf-8")).hexdigest()[:10]
    print(f"검증 통과 — DAY {len(days)}개, 예문 {sum(nex(d) for d in days)}개, 경고 {len(warns)}건 (" +
          ", ".join(f"DAY{d['day']:02d}:{nex(d)}" for d in days) + ")")
    if check_only:
        return
    OUT.write_text(
        "// 자동 생성 파일 — 직접 고치지 말고 examples/*.json 수정 후 python3 tools/build.py\n"
        f"window.VOCAB_VERSION=\"{ver}\";\nwindow.VOCAB_TOTAL_DAYS={len(src)};\n"
        f"window.VOCAB={body};\n",
        encoding="utf-8", newline="\n")
    print(f"data.js 생성 (버전 {ver})")
    idx = ROOT / "index.html"
    if idx.exists():
        h = idx.read_text(encoding="utf-8")
        h2 = re.sub(r'src="data\.js(\?v=[^"]*)?"', f'src="data.js?v={ver}"', h)
        if h2 != h:
            idx.write_text(h2, encoding="utf-8", newline="\n")
            print("index.html 데이터 버전 고정")
    if SW.exists():
        s = SW.read_text(encoding="utf-8")
        s2 = re.sub(r"const VERSION = '[^']*';", f"const VERSION = '{ver}';", s)
        if s2 != s:
            SW.write_text(s2, encoding="utf-8", newline="\n")
            print("sw.js 캐시 버전 갱신")


if __name__ == "__main__":
    main()
