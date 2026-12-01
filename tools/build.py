#!/usr/bin/env python3
"""예문 원본(examples/dayNN.json) → data.js 생성 + 검증.

사용법:  python3 tools/build.py          # 검증 후 data.js 생성
         python3 tools/build.py --check  # 검증만

검증 항목
- 파일명의 DAY 번호 = 안의 "day", range가 교재와 같음
- DAY당 40단어, 번호·단어·혼동어휘 표시가 source/words.json(교재 원본)과 일치
- 단어마다 예문 1개 이상, m/en/ko 빈칸 없음
- 영어 예문에 *강조*가 있고, 강조한 말이 표제어(또는 그 활용형)
- 한국어 해석에도 단어 뜻에 해당하는 부분이 *강조*되어 있음
카드 키 = "번호-예문순서" (예: 1165-0). 새 예문은 반드시 끝에 추가할 것.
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


def load_source():
    data = json.loads(WORDS.read_text(encoding="utf-8"))
    return {d["day"]: d for d in data["days"]}


def emphasis_ok(token, word, irregular):
    t = token.lower().strip()
    w = word.lower()
    if t.startswith(w[: max(3, min(len(w), 4))]) or t.startswith(w[:3]):
        return True
    forms = [f.strip().lower() for f in re.split(r"[–/,\s]+", irregular or "") if f.strip()]
    return any(t.startswith(f) for f in forms if len(f) > 2 and f not in ("pl.",))


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    check_only = "--check" in sys.argv
    src = load_source()
    errors, days = [], []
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
        cards = []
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
            for j, e in enumerate(exs):
                etag = f"{wtag} 예문{j}"
                for k in ("m", "en", "ko"):
                    if not str(e.get(k, "")).strip():
                        errors.append(f"{etag}: '{k}' 빈칸")
                stars = STAR.findall(e.get("en", ""))
                if not stars:
                    errors.append(f"{etag}: 영어 예문에 *표제어* 강조가 없습니다")
                for s in stars:
                    if not emphasis_ok(s, rw["w"], rw.get("irregular", "")):
                        errors.append(f"{etag}: 강조 '{s}' 가 표제어 '{rw['w']}' 와 맞지 않음")
                if e.get("en", "").count("*") % 2:
                    errors.append(f"{etag}: 영어 예문 별표(*) 짝이 맞지 않음")
                if not STAR.search(e.get("ko", "")):
                    errors.append(f"{etag}: 해석에 단어 뜻 부분 *강조*가 없습니다")
                if e.get("ko", "").count("*") % 2:
                    errors.append(f"{etag}: 해석 별표(*) 짝이 맞지 않음")
                cards.append({
                    "k": f"{rw['n']}-{j}", "n": rw["n"], "w": rw["w"],
                    "c": 1 if rw["confusable"] else 0,
                    "m": e.get("m", "").strip(), "en": e.get("en", "").strip(), "ko": e.get("ko", "").strip(),
                })
        days.append({"day": dn, "range": ref["range"], "words": len(words), "cards": cards})

    if errors:
        print(f"검증 실패 — {len(errors)}건")
        for e in errors:
            print("  ·", e)
        sys.exit(1)

    days.sort(key=lambda x: x["day"])
    total = sum(len(d["cards"]) for d in days)
    body = json.dumps(days, ensure_ascii=False, separators=(",", ":"))
    ver = hashlib.sha1(body.encode("utf-8")).hexdigest()[:10]
    print(f"검증 통과 — DAY {len(days)}개, 예문 {total}개 (" +
          ", ".join(f"DAY{d['day']:02d}:{len(d['cards'])}" for d in days) + ")")
    if check_only:
        return
    OUT.write_text(
        "// 자동 생성 파일 — 직접 고치지 말고 examples/*.json 수정 후 python3 tools/build.py\n"
        f"window.VOCAB_VERSION=\"{ver}\";\nwindow.VOCAB_TOTAL_DAYS={len(src)};\n"
        f"window.VOCAB={body};\n",
        encoding="utf-8", newline="\n")
    print(f"data.js 생성 (버전 {ver})")
    if SW.exists():
        s = SW.read_text(encoding="utf-8")
        s2 = re.sub(r"const VERSION = '[^']*';", f"const VERSION = '{ver}';", s)
        if s2 != s:
            SW.write_text(s2, encoding="utf-8", newline="\n")
            print("sw.js 캐시 버전 갱신")


if __name__ == "__main__":
    main()
