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


def flow(p, name, opts):
    print(f"[{name}] 기본 흐름")
    b = p.chromium.launch()
    ctx = b.new_context(**opts)
    page = ctx.new_page()
    errs = []
    watch(page, errs)
    page.goto(BASE)
    page.wait_for_selector("#home:not(.hidden) .day")
    page.screenshot(path=str(SHOTS / f"{name}-1-home.png"))
    first = page.locator(".day").first
    total = int(re.search(r"예문 (\d+)", first.inner_text()).group(1))
    first.click()
    page.wait_for_selector("#study:not(.hidden)")
    check(page.inner_text("#pos").startswith(f"1 / {total}"), f"DAY 진입 → 1 / {total}")
    check(page.locator("#list .card").count() == total, f"카드 {total}장이 세로 목록으로 모두 표시")
    check(page.locator("#list .card").count() == page.locator("#list .card .ko .hk").count() or
          page.locator("#list .card .ko .hk").count() >= total, "해석마다 단어 뜻 부분 강조")
    # 마우스 휠(손가락 스크롤)로 자유롭게 내리기
    page.mouse.move(195, 400)
    page.mouse.wheel(0, 900)
    page.wait_for_function("!document.getElementById('pos').textContent.startsWith('1 /')")
    check(True, "아래로 스크롤 → 위치 표시가 따라감")
    page.evaluate("l=document.getElementById('list'); c=l.querySelectorAll('.card')[2]; l.scrollTop=c.offsetTop-l.offsetTop-14")
    page.wait_for_function("document.getElementById('pos').textContent.startsWith('3 /')")
    check(True, "3번 카드까지 스크롤 → 3 / N")
    page.keyboard.press("ArrowRight")
    page.wait_for_function("document.getElementById('pos').textContent.startsWith('4 /')")
    page.keyboard.press("ArrowLeft")
    page.wait_for_function("document.getElementById('pos').textContent.startsWith('3 /')")
    page.wait_for_timeout(600)
    check(True, "키보드 → / ← 동작")
    # 가리기
    page.click("#tglM")
    page.click("#tglKo")
    vis = page.locator('.card[data-i="2"]')
    check(vis.locator(".field.m.veil").count() == 1 and vis.locator(".field.ko-f.veil").count() == 1, "뜻·해석 가리기")
    page.wait_for_timeout(200)
    page.screenshot(path=str(SHOTS / f"{name}-2-veiled.png"))
    vis.locator(".field.m").click()
    check(vis.locator(".field.m.veil").count() == 0 and page.locator('.card[data-i="3"] .field.m.veil').count() == 1,
          "가린 칸 탭 → 그 카드만 열림")
    vis.locator(".field.m").click()
    check(vis.locator(".field.m.veil").count() == 1, "다시 탭 → 다시 가려짐")
    page.click("#tglKo")
    vis.locator(".field.ko-f").click()
    check(vis.locator(".field.ko-f.veil").count() == 1, "보이는 해석 탭 → 그 카드만 가려짐")
    vis.locator(".field.ko-f").click()
    page.click("#tglKo")
    page.click("#tglM")
    page.click("#tglKo")
    # 몰랐음 — 카드마다 있는 버튼
    key = vis.get_attribute("data-k")
    vis.locator(".mark").click()
    check("on" in (vis.locator(".mark").get_attribute("class") or "") and "unk" in vis.get_attribute("class"), f"카드의 몰랐음 버튼 ({key})")
    other = page.locator('.card[data-i="4"]')
    other.locator(".mark").click()
    check("✓2" in page.inner_text("#pos"), "두 장 연달아 체크 → 상단에 ✓2")
    other.locator(".mark").click()
    check("✓1" in page.inner_text("#pos") and "unk" not in other.get_attribute("class"), "다시 누르면 해제")
    page.wait_for_timeout(200)
    page.screenshot(path=str(SHOTS / f"{name}-3-marked.png"))
    page.click("#homeBtn")
    page.wait_for_selector("#home:not(.hidden)")
    check(page.inner_text("#unknownCount") == "1", "홈: 몰랐던 것 1개")
    check(page.locator(".tile.resume").count() == 1, "홈: 이어서 보기 표시")
    page.click("#unknownTile")
    page.wait_for_selector("#study:not(.hidden)")
    check(page.inner_text("#pos").startswith("1 / 1"), "몰랐던 것 → 1 / 1")
    card = page.locator("#list .card").first
    check(card.get_attribute("data-k") == key, "몰랐던 것의 카드가 표시한 그 예문")
    check("이제 앎" in card.locator(".mark").inner_text(), "버튼 문구 '이제 앎 · 빼기'")
    page.screenshot(path=str(SHOTS / f"{name}-4-unknown.png"))
    card.locator(".mark").click()
    check("되돌리기" in card.locator(".mark").inner_text() and "out" in card.get_attribute("class"), "목록에서 뺌 → 되돌리기 가능")
    # 새로고침 후 위치 기억
    page.select_option("#deckSel", page.locator("#deckSel option").first.get_attribute("value"))
    page.wait_for_function("document.getElementById('pos').textContent.startsWith('3 /')")
    page.reload()
    page.wait_for_selector("#study:not(.hidden)")
    page.wait_for_timeout(300)
    check(page.inner_text("#pos").startswith("3 /"), "새로고침 후 보던 위치 복원")
    page.click("#homeBtn")
    check(page.inner_text("#unknownCount") == "0", "빼고 나면 몰랐던 것 0개")
    # 가로 넘침 없음
    over = page.evaluate("document.documentElement.scrollWidth > innerWidth + 1")
    check(not over, "가로 넘침 없음")
    # service worker
    page.wait_for_timeout(500)
    sw = page.evaluate("navigator.serviceWorker.getRegistration().then(r => !!r)")
    check(sw, "service worker 등록")
    check(not errs, "JS 오류 0" + ("" if not errs else f" — {errs}"))
    b.close()


def wait_remote(page, store, cond, timeout=6):
    end = time.time() + timeout
    while time.time() < end:
        if store["gists"]:
            r = json.loads(list(store["gists"].values())[0].get("vocab-review-sync.json", "{}"))
            if cond(r):
                return r
        page.wait_for_timeout(100)
    return r if store["gists"] else {}


def sync_test(p):
    print("[sync] 폰 ↔ 태블릿 동기화 (가짜 GitHub API)")
    store = {"gists": {}}
    calls = []

    def handler(route, request):
        url, m = request.url, request.method
        calls.append(f"{m} {url.split('api.github.com')[1]}")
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
                data = json.loads(request.post_data)
                for fn, f in data["files"].items():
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
    phone.locator(".day").first.click()
    key = phone.locator('.card[data-i="1"]').get_attribute("data-k")
    phone.click('.card[data-i="1"] .mark')
    remote = wait_remote(phone, store, lambda r: r.get(key, {}).get("s") == 1)  # 1초 디바운스 후 업로드
    check(remote.get(key, {}).get("s") == 1, f"폰 표시 → gist 업로드 ({key})")
    tablet.goto(BASE)
    tablet.wait_for_function("document.getElementById('unknownCount').textContent === '1'", timeout=5000)
    check(True, "태블릿 시작 시 내려받아 몰랐던 것 1개")
    check(len(store["gists"]) == 1, "태블릿은 기존 gist를 찾아 씀(새로 안 만듦)")
    # 태블릿에서 해제 → 폰이 화면 복귀 시 반영
    tablet.click("#unknownTile")
    tablet.click("#list .card .mark")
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
    sync_test(p)
httpd.shutdown()
print("\n결과:", "모두 통과" if not fails else f"실패 {len(fails)}건 — {fails}")
sys.exit(1 if fails else 0)
