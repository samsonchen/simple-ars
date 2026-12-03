import pytest
from fastapi.testclient import TestClient

from simple_ars.app import create_app, title_join_url

KEY = "k" * 24


@pytest.fixture
def app(engine):
    return create_app(engine)


def phone(app):
    return TestClient(app)  # each client has its own cookie jar = one phone


def presenter(app):
    return TestClient(app, headers={"X-ARS-Key": KEY})


def act(app, action, **kw):
    p = presenter(app)
    sid = p.get("/api/presenter/state").json()["session"]["id"]
    return p.post("/api/presenter/action", json={"action": action, "session_id": sid, **kw})


def tok(engine, qid):
    return engine.token_for(qid)


def test_healthz(app):
    assert phone(app).get("/healthz").text == "ok"


def test_presenter_needs_key(app):
    c = phone(app)
    r = c.get("/present")
    assert r.status_code == 403 and "Presenter" in r.text  # explains the key, not a bare "Forbidden"
    assert c.get("/present?key=wrong").status_code == 403
    assert c.get("/api/presenter/state").status_code == 403
    assert c.post("/api/presenter/action", json={"action": "start", "session_id": 1}).status_code == 403
    r = c.get(f"/present?key={KEY}")
    assert r.status_code == 200
    # Reload without ?key= works through the presenter cookie.
    assert c.get("/present").status_code == 200


def test_full_audience_flow(app, engine):
    t = tok(engine, "q1")
    a = phone(app)
    s = a.get(f"/api/q/{t}/state?ui=1").json()
    assert s["status"] == "idle" and s["has_voted"] is False and "ui" in s and "device" in s
    assert "current" not in s
    assert a.post(f"/api/q/{t}/vote", json={"session_id": s["session_id"], "option": 0}).json() == {"error": "not_open"}

    assert act(app, "start").json() == {"ok": True}
    s = a.get(f"/api/q/{t}/state").json()
    assert s["status"] == "voting"
    r = a.post(f"/api/q/{t}/vote", json={"session_id": s["session_id"], "option": 1})
    assert r.json() == {"ok": True}
    r = a.post(f"/api/q/{t}/vote", json={"session_id": s["session_id"], "option": 1})
    assert r.status_code == 409 and r.json()["error"] == "already_voted"
    assert a.get(f"/api/q/{t}/state").json()["has_voted"] is True

    b = phone(app)
    sid = b.get(f"/api/q/{t}/state").json()["session_id"]
    assert b.post(f"/api/q/{t}/vote", json={"session_id": sid, "option": 2}).json() == {"ok": True}

    st = presenter(app).get("/api/presenter/state").json()
    assert st["session"]["count"] == 2
    assert st["session"]["results"]["counts"] == [0, 1, 1]


def test_header_fallback_when_cookies_dropped(app, engine):
    t = tok(engine, "q1")
    act(app, "start")
    first = phone(app).get(f"/api/q/{t}/state").json()
    did = first["device"]
    # A browser that drops cookies: fresh client each time, device id only via header.
    c = TestClient(app, cookies=None)
    r = c.post(f"/api/q/{t}/vote", json={"session_id": first["session_id"], "option": 0}, headers={"X-ARS-Device": did})
    assert r.json() == {"ok": True}
    assert "ars_did" in r.cookies  # cookie set again from the header
    c2 = TestClient(app)
    r = c2.post(f"/api/q/{t}/vote", json={"session_id": first["session_id"], "option": 1}, headers={"X-ARS-Device": did})
    assert r.json()["error"] == "already_voted"


def test_no_device(app, engine):
    t = tok(engine, "q1")
    act(app, "start")
    r = TestClient(app).post(f"/api/q/{t}/vote", json={"session_id": engine.session.id, "option": 0})
    assert r.status_code == 400 and r.json()["error"] == "no_device"


def test_stale_session_vote(app, engine):
    t = tok(engine, "q1")
    a = phone(app)
    act(app, "start")
    old = a.get(f"/api/q/{t}/state").json()["session_id"]
    act(app, "stop")
    act(app, "clear")
    act(app, "start")
    r = a.post(f"/api/q/{t}/vote", json={"session_id": old, "option": 0})
    assert r.status_code == 409 and r.json()["error"] == "stale_session"


def test_go_to_current(app, engine):
    t1, t2 = tok(engine, "q1"), tok(engine, "q2")
    a = phone(app)
    act(app, "next")
    s = a.get(f"/api/q/{t1}/state").json()
    assert s["status"] == "not_current" and s["session_id"] is None
    assert s["current"] == {"token": t2, "title": "Second?", "state": "idle"}
    assert phone(app).get("/api/current").json()["token"] == t2
    act(app, "start")
    assert a.get(f"/api/q/{t1}/state").json()["current"]["state"] == "voting"  # phones jump on this


def test_title_page_api(app, engine):
    act(app, "prev")  # back to the title page
    c = phone(app)
    assert c.get("/api/current").json() == {"token": None, "title": None, "state": "title"}
    s = c.get(f"/api/q/{tok(engine, 'q1')}/state").json()
    assert s["status"] == "not_current" and s["current"]["state"] == "title"
    p = c.get("/api/presenter/state", headers={"X-ARS-Key": engine.presenter_key}).json()
    assert p["question"] is None and p["session"] is None and p["title_page"]["title"] == "Test talk"
    assert p["title_page"]["url"] == "http://test.local/" and c.get(p["qr"]).status_code == 200


def test_etag_304(app, engine):
    t = tok(engine, "q1")
    a = phone(app)
    r = a.get(f"/api/q/{t}/state")
    etag = r.headers["etag"]
    r = a.get(f"/api/q/{t}/state", headers={"If-None-Match": etag})
    assert r.status_code == 304
    act(app, "start")
    assert a.get(f"/api/q/{t}/state", headers={"If-None-Match": etag}).status_code == 200

    p = presenter(app)
    et = p.get("/api/presenter/state").headers["etag"]
    assert p.get("/api/presenter/state", headers={"If-None-Match": et}).status_code == 304


def test_presenter_action_errors(app, engine):
    p = presenter(app)
    assert p.post("/api/presenter/action", json={"action": "next", "session_id": 999}).json() == {"error": "stale"}
    sid = engine.session.id
    r = p.post("/api/presenter/action", json={"action": "stop", "session_id": sid})
    assert r.status_code == 409 and r.json() == {"error": "not_allowed"}


def test_hide_results_until_stop(app, engine):
    act(app, "next")
    act(app, "next")
    act(app, "start")
    a = phone(app)
    t = tok(engine, "q3")
    sid = a.get(f"/api/q/{t}/state").json()["session_id"]
    a.post(f"/api/q/{t}/vote", json={"session_id": sid, "option": 0})
    st = presenter(app).get("/api/presenter/state").json()
    assert st["session"]["count"] == 1 and "results" not in st["session"]
    act(app, "stop")
    st = presenter(app).get("/api/presenter/state").json()
    assert st["session"]["results"]["counts"] == [1, 0]


def test_audience_never_sees_results(app, engine):
    t = tok(engine, "q1")
    act(app, "start")
    s = phone(app).get(f"/api/q/{t}/state").json()
    assert "results" not in s and "counts" not in str(s)


def test_join_by_code(app, engine):
    # One session code for the whole talk; the landing page then moves to the presenter's question.
    c = TestClient(app, follow_redirects=False)
    r = c.get(f"/join?code={engine.join_code}")
    assert r.status_code == 302 and r.headers["location"] == "/?joined=1"
    wrong = f"{(int(engine.join_code) + 1) % 10000:04d}"
    assert c.get(f"/join?code={wrong}").headers["location"] == "/?err=unknown_code"


def test_every_screen_shows_the_session_code_and_one_qr(app, engine):
    c = TestClient(app)
    title = c.get("/api/presenter/state", headers={"X-ARS-Key": engine.presenter_key}).json()
    act(app, "next")
    question = c.get("/api/presenter/state", headers={"X-ARS-Key": engine.presenter_key}).json()
    assert title["code"] == question["code"] == engine.join_code
    assert title["qr"] == question["qr"] and title["qr"].startswith("/qr/home.svg")
    assert "code" not in question["question"] and all("code" not in q for q in question["questions"])


def test_unknown_token(app):
    assert phone(app).get("/api/q/zzzzzzzz/state").status_code == 404


def test_vote_body_limit(app, engine):
    t = tok(engine, "q1")
    a = phone(app)
    a.get(f"/api/q/{t}/state")
    act(app, "start")
    r = a.post(f"/api/q/{t}/vote", content=b'{"text": "' + b"x" * 3000 + b'"}',
               headers={"Content-Type": "application/json"})
    assert r.status_code == 400


def test_qr_svg(app, engine):
    r = phone(app).get("/qr/home.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml") and "<svg" in r.text


def test_pages_served(app, engine):
    c = phone(app)
    assert "audience.js" in c.get(f"/q/{tok(engine, 'q1')}").text
    assert "landing.js" in c.get("/").text


def test_title_qr_joins_with_session_code(engine):
    # No `code` in the test file: the engine made one up, and the QR uses it.
    assert len(engine.join_code) == 4 and engine.join_code.isdigit()
    assert title_join_url(engine) == f"http://test.local/join?code={engine.join_code}"
    engine.qfile = type(engine.qfile)(**{**vars(engine.qfile), "code": "1000"})
    assert title_join_url(engine) == "http://test.local/join?code=1000"
    c = phone(create_app(engine))
    r = c.get("/join?code=1000", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/?joined=1"


def test_presenter_answers_sorted_with_brief(engine_sorting):
    e = engine_sorting
    e.action("next", e.session.id)
    e.action("start", e.session.id)
    for i, t in enumerate(["x", "y", "z"]):
        e.vote(e.current, device_id=f"d{i}", session_id=e.session.id, text=t)
    e.action("stop", e.session.id)
    p = presenter(create_app(e))
    r = p.get(f"/api/presenter/answers?session_id={e.session.id}").json()
    assert [a["text"] for a in r["answers"]] == ["x", "y", "z"]
    assert r["sort"] == {"status": "pending", "brief": "", "picked": 0}
    assert p.get("/api/presenter/state").json()["session"]["sort"] == "pending"
    e.set_sorting(e.session, {"order": ["a3", "a1", "a2"], "picked": 1, "brief": "Best first"}, seconds=1.0)
    r = p.get(f"/api/presenter/answers?session_id={e.session.id}").json()
    assert [a["text"] for a in r["answers"]] == ["z", "x", "y"]
    assert r["sort"] == {"status": "done", "brief": "Best first", "picked": 1}
    assert p.get("/api/presenter/state").json()["session"]["sort"] == "done"
