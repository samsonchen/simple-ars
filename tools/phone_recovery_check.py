"""Browser check that the phone page recovers by itself (design-plan §10.4).

Fakes a Cloudflare 429, a request that stalls past the 10s timeout, a lost response and failing
polls, and checks that answers still arrive without anyone tapping again.

    uv run --with playwright python tools/phone_recovery_check.py

Runs the app on 127.0.0.1:8797 (no tunnel, no AI). Takes about a minute.
"""
import asyncio
import secrets
import sys
import tempfile
from pathlib import Path

import uvicorn
import httpx
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from simple_ars.app import create_app  # noqa: E402
from simple_ars.questions import load_questions  # noqa: E402
from simple_ars.state import Engine  # noqa: E402
from simple_ars.storage import RunStorage  # noqa: E402

PORT = 8797
BASE = f"http://127.0.0.1:{PORT}"
CF_429 = "<html><body>Error 429 Too Many Requests (Cloudflare)</body></html>"
results = []


def check(name, ok, extra=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


async def main():
    qpath = str(ROOT / "tools/site/demo.en.yaml")
    qfile, _ = load_questions(qpath)
    engine = Engine(qfile, run_secret=secrets.token_bytes(32), presenter_key="k" * 20,
                    sink=RunStorage(Path(tempfile.mkdtemp()) / "run"), question_file=qpath)
    engine.public_url = BASE
    engine.tunnel_status = "ready"
    engine.start()
    app = create_app(engine)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
    serve = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)
    client = httpx.AsyncClient(base_url=BASE)

    async def act(a):
        sid = engine.session.id if engine.session else None
        r = await client.post("/api/presenter/action", json={"action": a, "session_id": sid}, headers={"X-ARS-Key": engine.presenter_key})
        r.raise_for_status()

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(viewport={"width": 390, "height": 680}, is_mobile=True)
        phone = await ctx.new_page()
        note = phone.locator("#note")

        # ---- 1. choice vote: Cloudflare 429 twice, then through ----
        await act("next"); await act("start")
        await phone.goto(f"{BASE}/q/{engine.token_for(engine.current.id)}")
        await phone.wait_for_timeout(1500)
        n = {"v": 0}

        async def vote_429(route):
            n["v"] += 1
            if n["v"] <= 2:
                await route.fulfill(status=429, body=CF_429, content_type="text/html")
            else:
                await route.continue_()
        await phone.route("**/vote", vote_429)
        await phone.locator("button.opt").first.click()
        await phone.locator("button.btn").click()
        await phone.wait_for_timeout(800)
        check("429: retry note shown", await note.is_visible() and "automatically" in (await note.text_content() or ""),
              await note.text_content())
        await phone.wait_for_timeout(8000)
        check("429: vote arrived by itself", len(engine.session.votes) == 1, f"attempts={n['v']}")
        check("429: phone shows 'Vote received'", "received" in (await phone.locator("#content").text_content() or ""))
        check("429: note cleared", not await note.is_visible())
        await phone.unroute("**/vote")

        # ---- 2. text answer: request stalls past the 10s timeout, then a network error, then through ----
        await act("stop"); await act("next"); await act("start")
        await phone.wait_for_timeout(3000)  # phone follows the presenter
        n["v"] = 0

        async def vote_stall(route):
            n["v"] += 1
            if n["v"] == 1:
                await asyncio.sleep(12)  # longer than the page's 10s timeout
                try:
                    await route.abort()
                except Exception:
                    pass
            elif n["v"] == 2:
                await route.abort("internetdisconnected")
            else:
                await route.continue_()
        await phone.route("**/vote", vote_stall)
        await phone.locator("textarea").fill("Drafting emails")
        await phone.locator("button.btn").click()
        await phone.wait_for_timeout(11000)
        check("stall: answer still on screen while retrying", await phone.locator("textarea").input_value() == "Drafting emails")
        await phone.wait_for_timeout(9000)
        texts = [v.text for v in engine.session.votes.values()]
        check("stall: text answer arrived by itself", texts == ["Drafting emails"], f"attempts={n['v']} votes={texts}")
        check("stall: phone shows 'Vote received'", "received" in (await phone.locator("#content").text_content() or ""))
        await phone.unroute("**/vote")

        # ---- 3. vote reaches the server but the response is lost: no double count ----
        await act("stop"); await act("clear"); await act("start")
        await phone.wait_for_timeout(3000)
        n["v"] = 0

        async def vote_lost(route):
            n["v"] += 1
            if n["v"] == 1:
                await route.fetch()   # the server records it...
                await route.abort()   # ...but the phone never hears back
            else:
                await route.continue_()
        await phone.route("**/vote", vote_lost)
        await phone.locator("textarea").fill("Translation")
        await phone.locator("button.btn").click()
        await phone.wait_for_timeout(5000)
        check("lost response: counted once", len(engine.session.votes) == 1, f"attempts={n['v']}")
        check("lost response: phone shows 'Vote received'", "received" in (await phone.locator("#content").text_content() or ""))
        await phone.unroute("**/vote")

        # ---- 4. polls fail (Cloudflare 503) for a while: 'Reconnecting…' then it clears ----
        async def state_503(route):
            await route.fulfill(status=503, body="<html>503</html>", content_type="text/html")
        await phone.route("**/state*", state_503)
        await phone.wait_for_timeout(6000)
        check("polls down: 'Reconnecting…' shown", await note.is_visible() and "Reconnecting" in (await note.text_content() or ""),
              await note.text_content())
        await phone.unroute("**/state*")
        await phone.wait_for_timeout(3000)
        check("polls back: note cleared", not await note.is_visible())

        await browser.close()
    server.should_exit = True
    await serve
    print(f"\n{sum(results)}/{len(results)} passed")
    if not all(results):
        raise SystemExit(1)


asyncio.run(main())
