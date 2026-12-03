#!/usr/bin/env python3
"""자동 테스트 (Playwright).  pip install playwright && python -m playwright install chromium
   python3 tools/test_app.py          → 폰(390×844)·태블릿(1024×1366) 흐름 + 동기화(가짜 GitHub API)
스크린샷은 tools/screens/ 에 저장."""
import json
import re
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(__file__).resolve().parent / "screens"
SHOTS.mkdir(exist_ok=True)
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{httpd.server_address[1]}/"

DEVICES = {
    "phone": dict(viewport={"width": 390, "height": 844}, device_scale_factor=3, is_mobile=True, has_touch=True),
    "tablet": dict(viewport={"width": 1024, "height": 1366}, device_scale_factor=2, is_mobile=True, has_touch=True),
}
fails = []


def check(cond, msg):
    print(("  ✓ " if cond else "  ✗ ") + msg)
    if not cond:
        fails.append(msg)


def watch(page, errs):
    page.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
    page.on("console", lambda m: errs.append(f"console.error: {m.text}") if m.type == "error" else None)


def pos_is(page, prefix):
    page.wait_for_function(f"document.getElementById('pos').textContent.startsWith('{prefix}')")


def flow(p, name, opts, engine="chromium"):
    print(f"[{name}] 기본 흐름 ({engine})")
    b = getattr(p, engine).launch()
    ctx = b.new_context(**opts)
    page = ctx.new_page()
    errs = []
    watch(page, errs)
    page.goto(BASE)
    page.wait_for_selector("#home:not(.hidden) .day")
    page.screenshot(path=str(SHOTS / f"{name}-1-home.png"))
    page.locator('.day[data-deck="d30"]').click()   # 검사 기준 DAY (survey가 5번째 상자)
    page.wait_for_selector("#study:not(.hidden)")
    nbox = page.locator("#list .card").count()
    check(nbox == 38, f"단어별 상자 38개 (본문 36 + 혼동어 쌍 2) — {nbox}")
    check(page.inner_text("#pos").startswith(f"1 / {nbox}"), f"DAY 진입 → 1 / {nbox}")
    pairs = page.locator("#list .card.pair")
    check(pairs.count() == 2 and pairs.first.locator(".word").count() == 2, "혼동어휘·반의어는 두 단어가 한 상자")
    nex = page.locator("#list .ex").count()
    check(page.locator("#list .ex .ko .hk").count() >= nex, f"해석마다 뜻 부분 강조 (예문 {nex}개)")
    if engine == "webkit":   # 모바일 WebKit은 휠이 없어 스크롤 위치를 직접 바꿈
        page.evaluate("document.getElementById('list').scrollBy(0, 900)")
    else:
        page.mouse.move(195, 400)
        page.mouse.wheel(0, 900)
    page.wait_for_function("!document.getElementById('pos').textContent.startsWith('1 /')")
    check(True, "아래로 스크롤 → 위치 표시가 따라감")
    page.evaluate("l=document.getElementById('list'); c=l.querySelectorAll('.card')[4]; l.scrollTop=c.offsetTop-l.offsetTop-14")
    pos_is(page, "5 /")
    page.keyboard.press("ArrowRight"); pos_is(page, "6 /")
    page.keyboard.press("ArrowLeft"); pos_is(page, "5 /")
    page.wait_for_timeout(600)
    check(True, "스크롤·키보드 → / ← 이동")
    box = page.locator('#list .card[data-i="4"]')   # survey: 예문 2개
    check(box.locator(".ex").count() == 2 and box.locator(".ex .field.m").count() == 2 and box.locator(".ex").first.locator(".ml").count() == 2,
          "survey 상자: 예문 2개, 예문마다 그 예문의 뜻(품사별)")
    page.click("#tglM"); page.click("#tglKo")
    check(box.locator(".field.m.veil").count() == 2 and box.locator(".field.ko-f.veil").count() == 2, "뜻·해석 가리기")
    page.wait_for_timeout(200)
    page.screenshot(path=str(SHOTS / f"{name}-2-veiled.png"))
    box.locator(".field.m").first.click()
    check(box.locator(".field.m.veil").count() == 1 and page.locator('#list .card[data-i="5"] .field.m.veil').count() >= 1,
          "가린 뜻 탭 → 그 예문 뜻만 보임")
    box.locator(".field.m").first.click()
    check(box.locator(".field.m.veil").count() == 2, "다시 탭 → 다시 가려짐")
    box.locator(".ex").first.locator(".field.ko-f").click()
    check(box.locator(".field.ko-f.veil").count() == 1, "해석 탭 → 그 예문 해석만 보임")
    page.click("#tglM"); page.click("#tglKo")
    ex0, ex1 = box.locator(".ex").nth(0), box.locator(".ex").nth(1)
    key = ex1.get_attribute("data-k")
    ex1.locator(".mark").click()
    check("unk" in ex1.get_attribute("class") and "unk" not in ex0.get_attribute("class"), f"예문 하나만 몰랐음 ({key})")
    ex0.locator(".mark").click()
    check("✓2" in page.inner_text("#pos"), "같은 상자 두 예문 체크 → ✓2")
    ex0.locator(".mark").click()
    check("✓1" in page.inner_text("#pos"), "다시 누르면 해제")
    page.wait_for_timeout(200)
    page.screenshot(path=str(SHOTS / f"{name}-3-marked.png"))
    page.click("#homeBtn")
    page.wait_for_selector("#home:not(.hidden)")
    check(page.inner_text("#unknownCount") == "1", "홈: 몰랐던 것 1개")
    page.click("#unknownTile")
    page.wait_for_selector("#study:not(.hidden)")
    check(page.inner_text("#pos").startswith("1 / 1"), "몰랐던 것 → 상자 1개")
    exs = page.locator("#list .ex")
    check(exs.count() == 1 and exs.first.get_attribute("data-k") == key, "몰랐던 것엔 표시한 예문만 (뜻은 전체)")
    check("이제 앎" in exs.first.locator(".mark").inner_text(), "버튼 '이제 앎'")
    page.screenshot(path=str(SHOTS / f"{name}-4-unknown.png"))
    exs.first.locator(".mark").click()
    check("되돌리기" in exs.first.locator(".mark").inner_text(), "뺌 → 되돌리기")
    page.select_option("#deckSel", "d30")
    pos_is(page, "5 /")
    page.reload()
    page.wait_for_selector("#study:not(.hidden)")
    page.wait_for_timeout(300)
    check(page.inner_text("#pos").startswith("5 /"), "새로고침 후 보던 위치 복원")
    page.evaluate("l=document.getElementById('list'); c=l.querySelector('.card.pair'); l.scrollTop=c.offsetTop-l.offsetTop-14")
    page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / f"{name}-5-pair.png"))
    page.click("#homeBtn")
    check(page.inner_text("#unknownCount") == "0", "빼고 나면 몰랐던 것 0개")
    check(not page.evaluate("document.documentElement.scrollWidth > innerWidth + 1"), "가로 넘침 없음")
    page.wait_for_timeout(500)
    check(page.evaluate("navigator.serviceWorker.getRegistration().then(r => !!r)"), "service worker 등록")
    check(not errs, "JS 오류 0" + ("" if not errs else f" — {errs}"))
    b.close()


SPY = """window.__said = [];
if (window.speechSynthesis) { speechSynthesis.speak = u => window.__said.push(u.text); }"""
NO_TTS = """try { Object.defineProperty(window, 'speechSynthesis', {value: undefined, configurable: true}); } catch (e) {}"""


def order(page):
    return page.eval_on_selector_all("#list .card", "cs => cs.map(c => c.querySelector('.word .meta span').textContent)")


def features(p, name, opts):
    print(f"[{name}] 검색·섞기·발음")
    b = p.chromium.launch()
    ctx = b.new_context(**opts)
    ctx.add_init_script(SPY)
    page = ctx.new_page()
    errs = []
    watch(page, errs)
    page.goto(BASE)
    page.wait_for_selector("#home:not(.hidden) .day")
    # 검색: 영어 표제어
    page.fill("#searchInput", "survey")
    page.wait_for_selector("#results .res")
    first = page.locator("#results .res").first
    check("survey" in first.inner_text() and "DAY 30" in first.inner_text(), "검색 'survey' → survey (DAY 30) 맨 위")
    page.screenshot(path=str(SHOTS / f"{name}-6-search.png"))
    first.click()
    page.wait_for_selector("#study:not(.hidden)")
    pos_is(page, "5 /")
    page.wait_for_timeout(400)
    top = page.evaluate("(() => { const c = document.querySelector('#list .card[data-i=\"4\"]'), l = document.getElementById('list'); return c.getBoundingClientRect().top - l.getBoundingClientRect().top; })()")
    check(page.input_value("#deckSel") == "d30" and abs(top) < 40, f"결과 탭 → DAY 30의 survey 상자로 이동 (상자 위치 {top:.0f}px)")
    page.click("#homeBtn")
    check(page.input_value("#searchInput") == "" and page.locator("#results .res").count() == 0, "이동 후 검색칸 비움")
    # 검색: 뜻(m)
    page.fill("#searchInput", "측량")
    page.wait_for_selector("#results .res")
    check(any("survey" in t for t in page.locator("#results .res b").all_inner_texts()), "검색 '측량'(뜻) → survey")
    page.fill("#searchInput", "zzqx")
    page.wait_for_timeout(100)
    check(page.locator("#results .res").count() == 0 and "없습니다" in page.inner_text("#results"), "없는 단어 → 안내")
    page.fill("#searchInput", "")
    # 섞기
    page.locator('.day[data-deck="d30"]').click()
    page.wait_for_selector("#study:not(.hidden)")
    orig = order(page)
    page.evaluate("l=document.getElementById('list'); c=l.querySelectorAll('.card')[7]; l.scrollTop=c.offsetTop-l.offsetTop-14")
    pos_is(page, "8 /")
    page.wait_for_timeout(400)
    check(page.inner_text("#shufBtn") == "섞기", "섞기 버튼")
    page.click("#shufBtn")
    pos_is(page, "1 /")
    mixed = order(page)
    check(mixed != orig and sorted(mixed) == sorted(orig), "섞기 → 같은 상자들, 순서만 바뀜")
    check(page.inner_text("#shufBtn") == "원래 순서", "버튼이 '원래 순서'로 바뀜")
    page.wait_for_timeout(400)   # 덱을 연 직후 0.3초는 위치를 다시 맞추는 중
    page.evaluate("l=document.getElementById('list'); c=l.querySelectorAll('.card')[2]; l.scrollTop=c.offsetTop-l.offsetTop-14")
    pos_is(page, "3 /")
    page.wait_for_timeout(400)
    page.reload()
    page.wait_for_selector("#study:not(.hidden)")
    page.wait_for_timeout(400)
    check(order(page) == mixed and page.inner_text("#pos").startswith("3 /"), "새로고침 후 섞인 순서·위치 유지")
    page.click("#homeBtn")
    check("3 /" in page.inner_text("#resumeWrap"), "홈 '이어서 보기'도 섞인 순서 기준")
    page.click("#resumeWrap .tile")
    pos_is(page, "3 /")
    page.click("#shufBtn")
    pos_is(page, "8 /")
    check(order(page) == orig and page.inner_text("#shufBtn") == "섞기", "원래 순서로 복귀 + 원래 보던 위치(8)")
    page.click("#shufBtn")
    pos_is(page, "1 /")
    check(order(page) != orig, "다시 섞으면 새로 섞인 순서로 처음부터")
    page.click("#shufBtn")
    pos_is(page, "8 /")
    # 발음
    page.evaluate("window.__said.length = 0")
    box = page.locator('#list .card[data-i="4"]')
    box.locator(".say").click()
    box.locator(".ex").nth(1).locator(".spk-btn").click()
    said = page.evaluate("window.__said")
    en1 = box.locator(".ex").nth(1).locator(".en").inner_text()
    check(said[:1] == ["survey"], f"표제어 탭 → 단어 읽기 {said[:1]}")
    check(len(said) == 2 and said[1] == en1 and "*" not in said[1], f"🔊 → 예문 읽기 (별표 없이) '{said[1:]}'")
    check(page.locator(".spk-btn").first.is_visible(), "🔊 버튼 보임")
    check(page.locator("#list .ex.unk").count() == 0 and page.locator("#list .field.veil").count() == 0, "발음 버튼은 몰랐음·가리기를 건드리지 않음")
    page.click("#homeBtn")
    page.click("#openSettings")
    check(page.locator("#voiceSect").is_visible(), "설정에 발음 음성 칸")
    page.evaluate("window.__said.length = 0")
    page.click("#voiceTest")
    check(len(page.evaluate("window.__said")) == 1, "들어 보기 → 읽음")
    page.click("#closeSettings")
    check(not errs, "JS 오류 0" + ("" if not errs else f" — {errs}"))
    ctx.close()
    # speechSynthesis가 없는 브라우저
    ctx = b.new_context(**opts)
    ctx.add_init_script(NO_TTS)
    page = ctx.new_page()
    errs = []
    watch(page, errs)
    page.goto(BASE)
    page.wait_for_selector("#home:not(.hidden) .day")
    page.locator('.day[data-deck="d30"]').click()
    page.wait_for_selector("#study:not(.hidden)")
    check(page.evaluate("document.documentElement.classList.contains('no-tts')"), "음성 없음 → no-tts")
    check(not page.locator(".spk-btn").first.is_visible() and not page.locator(".say .spk").first.is_visible(), "no-tts: 🔊 숨김")
    page.locator('#list .card[data-i="4"] .say').click()
    page.click("#homeBtn")
    page.click("#openSettings")
    check(not page.locator("#voiceSect").is_visible(), "no-tts: 설정의 음성 칸 숨김")
    check(not errs, "no-tts JS 오류 0" + ("" if not errs else f" — {errs}"))
    b.close()


def line_check(p):
    print("[phone] 영어 예문 줄 수 (390px, 모든 DAY)")
    b = p.chromium.launch()
    page = b.new_context(**DEVICES["phone"]).new_page()
    page.goto(BASE)
    page.wait_for_selector("#home:not(.hidden) .day")
    decks = page.eval_on_selector_all(".day", "ds => ds.map(d => d.dataset.deck)")
    worst, bad = 0, []
    for dk in decks:
        page.select_option("#deckSel", dk) if page.locator("#study:not(.hidden)").count() else page.locator(f'.day[data-deck="{dk}"]').click()
        page.wait_for_selector("#study:not(.hidden)")
        page.wait_for_function(f"document.getElementById('deckSel').value === '{dk}'")
        res = page.evaluate("""() => Array.from(document.querySelectorAll('#list .en')).map(e => {
            const lh = parseFloat(getComputedStyle(e).lineHeight);
            return [Math.round(e.getBoundingClientRect().height / lh), e.textContent, e.closest('.ex').dataset.k];
        })""")
        for n, t, k in res:
            worst = max(worst, n)
            if n >= 3:
                bad.append(f"{dk} {k} {n}줄: {t}")
    check(not bad, f"{len(decks)}개 DAY 영어 예문 모두 2줄 이내 (최대 {worst}줄)" + ("" if not bad else f" — {bad[:10]}"))
    b.close()


def wait_remote(page, store, cond, timeout=6):
    end, r = time.time() + timeout, {}
    while time.time() < end:
        if store["gists"]:
            r = json.loads(list(store["gists"].values())[0].get("vocab-review-sync.json", "{}"))
            if cond(r):
                return r
        page.wait_for_timeout(100)
    return r


def sync_test(p):
    print("[sync] 폰 ↔ 태블릿 동기화 (가짜 GitHub API)")
    store = {"gists": {}}

    def handler(route, request):
        url, m = request.url, request.method
        if not request.headers.get("authorization", "").startswith("token ghp_test"):
            return route.fulfill(status=401, body="{}")
        if m == "GET" and re.search(r"/gists\?", url):
            body = [{"id": k, "files": {fn: {} for fn in v}} for k, v in store["gists"].items()]
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(body))
        if m == "POST" and url.endswith("/gists"):
            data = json.loads(request.post_data)
            gid = f"g{len(store['gists']) + 1}"
            store["gists"][gid] = {fn: f["content"] for fn, f in data["files"].items()}
            check(data.get("public") is False, "gist는 비공개로 생성")
            return route.fulfill(status=201, content_type="application/json", body=json.dumps({"id": gid}))
        mm = re.search(r"/gists/(\w+)$", url)
        if mm and mm.group(1) in store["gists"]:
            gid = mm.group(1)
            if m == "PATCH":
                for fn, f in json.loads(request.post_data)["files"].items():
                    store["gists"][gid][fn] = f["content"]
            files = {fn: {"content": c, "truncated": False} for fn, c in store["gists"][gid].items()}
            return route.fulfill(status=200, content_type="application/json", body=json.dumps({"id": gid, "files": files}))
        return route.fulfill(status=404, body="{}")

    b = p.chromium.launch()
    init = "try{localStorage.setItem('vr.token', JSON.stringify('ghp_testtoken'))}catch(e){}"
    pages, errs = {}, []
    for name, opts in DEVICES.items():
        ctx = b.new_context(service_workers="block", **opts)
        ctx.add_init_script(init)
        ctx.route("https://api.github.com/**", handler)
        pg = ctx.new_page()
        watch(pg, errs)
        pages[name] = pg
    phone, tablet = pages["phone"], pages["tablet"]
    phone.goto(BASE)
    phone.wait_for_function(r"/^동기화 \d/.test(document.getElementById('syncLabel').textContent)")
    check(len(store["gists"]) == 1, "첫 동기화: gist 생성")
    phone.locator('.day[data-deck="d30"]').click()
    ex = phone.locator("#list .ex").nth(1)
    key = ex.get_attribute("data-k")
    ex.locator(".mark").click()
    remote = wait_remote(phone, store, lambda r: r.get(key, {}).get("s") == 1)
    check(remote.get(key, {}).get("s") == 1, f"폰 표시 → gist 업로드 ({key})")
    tablet.goto(BASE)
    tablet.wait_for_function("document.getElementById('unknownCount').textContent === '1'", timeout=5000)
    check(True, "태블릿 시작 시 내려받아 몰랐던 것 1개")
    check(len(store["gists"]) == 1, "태블릿은 기존 gist를 찾아 씀(새로 안 만듦)")
    tablet.click("#unknownTile")
    tablet.click("#list .ex .mark")
    remote = wait_remote(tablet, store, lambda r: r.get(key, {}).get("s") == 0)
    check(remote.get(key, {}).get("s") == 0, "태블릿 해제 → gist에 s=0 기록")
    phone.click("#homeBtn")
    phone.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    phone.wait_for_function("document.getElementById('unknownCount').textContent === '0'", timeout=5000)
    check(True, "폰 화면 복귀 시 해제 반영(최신 t 우선)")
    check(not errs, "동기화 중 JS 오류 0" + ("" if not errs else f" — {errs}"))
    b.close()


with sync_playwright() as p:
    for n, o in DEVICES.items():
        flow(p, n, o)
    line_check(p)
    features(p, "phone", DEVICES["phone"])
    features(p, "tablet", DEVICES["tablet"])
    try:
        flow(p, "iphone", p.devices["iPhone 13"], "webkit")   # iPhone Safari와 같은 엔진
    except Exception as e:
        if "Executable doesn't exist" in str(e):
            print("  ⚠ WebKit 브라우저가 설치돼 있지 않아 iPhone 검사 건너뜀 (python -m playwright install webkit)")
        else:
          import traceback
          line = [f for f in traceback.extract_tb(e.__traceback__) if f.filename.endswith("test_app.py")][-1].lineno
          check(False, f"iPhone(WebKit) 실행 실패 (test_app.py:{line}): {str(e).splitlines()[0]}")
    sync_test(p)
httpd.shutdown()
print("\n결과:", "모두 통과" if not fails else f"실패 {len(fails)}건 — {fails}")
sys.exit(1 if fails else 0)
