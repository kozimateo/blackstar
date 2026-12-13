from fastapi.testclient import TestClient

from web.app import app


def test_street_pages_allow_camera_only_there():
    c = TestClient(app)
    for path, needle in (("/tools/street-hud", 'data-mode="hud"'), ("/tools/road-radar", 'data-mode="radar"')):
        r = c.get(path)
        assert r.status_code == 200 and needle in r.text and "{{nav}}" not in r.text
        assert "camera=(self)" in r.headers["permissions-policy"]
        assert "'wasm-unsafe-eval'" in r.headers["content-security-policy"]
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "camera=()" in c.get("/tools").headers["permissions-policy"]


def test_street_assets_present():
    c = TestClient(app)
    for p in ("/static/bs-street.js", "/static/vendor/ort/ort.wasm.min.js", "/static/vendor/ort/ort-wasm-simd-threaded.wasm", "/static/models/vehicles-yolo11n-416.onnx"):
        assert c.get(p).status_code == 200, p
