import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from core import config, db
    url = f"sqlite:///{tmp_path / 'api.db'}"
    monkeypatch.setattr(config, "DATABASE_URL", url)
    db.init_db(url)
    from web import app as appmod
    from web.deps import get_session

    def _s():
        s = db.make_session(url)
        try:
            yield s
            s.commit()
        finally:
            s.close()
    appmod.app.dependency_overrides[get_session] = _s
    c = TestClient(appmod.app)
    c.db_url = url
    yield c
    appmod.app.dependency_overrides.clear()


def _reviewer(url, name):
    from core.db import make_session
    from core.models import Reviewer
    from web.auth import hash_token, new_token
    s = make_session(url)
    tok = new_token()
    s.add(Reviewer(name=name, token_hash=hash_token(tok), role="reviewer", active=True))
    s.commit()
    s.close()
    return tok


def test_health_and_headers(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["ok"] is True
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_review_requires_login_and_flow(client):
    from core.db import make_session
    from core.models import Case
    assert client.get("/api/review/queue").status_code == 401
    assert client.post("/api/login", json={"token": "wrong"}).status_code == 401
    t1, t2 = _reviewer(client.db_url, "alice"), _reviewer(client.db_url, "bob")
    s = make_session(client.db_url)
    s.add(Case(entity_ids=[1], flag_ids=[], score=82, tier="critical", families=["T", "C"], status="new",
               names_person=True, summary="test"))
    s.commit()
    cid = s.query(Case).one().id
    s.close()
    h1, h2 = {"Authorization": f"Bearer {t1}"}, {"Authorization": f"Bearer {t2}"}
    q = client.get("/api/review/queue", headers=h1).json()
    assert q[0]["id"] == cid
    r = client.post(f"/api/review/case/{cid}/action", json={"action": "dismiss"}, headers=h1)
    assert r.status_code == 400  # reason required
    assert client.post(f"/api/review/case/{cid}/action", json={"action": "confirm"}, headers=h1).status_code == 200
    assert client.post(f"/api/review/case/{cid}/action", json={"action": "publish"}, headers=h1).status_code == 400
    assert client.post(f"/api/review/case/{cid}/action", json={"action": "confirm"}, headers=h2).status_code == 200
    detail = client.get(f"/api/review/case/{cid}", headers=h2).json()
    assert detail["case"]["status"] == "confirmed" and len(detail["actions"]) == 2
    # cookie login
    r = client.post("/api/login", json={"token": t1})
    assert r.status_code == 200 and "httponly" in r.headers["set-cookie"].lower()


def test_pages_served(client):
    assert "Review queue" in client.get("/review").text
    assert client.get("/static/suite.css").status_code == 200
