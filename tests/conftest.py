import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_tmp = tempfile.mkdtemp(prefix="suite-test-")
os.environ.setdefault("SUITE_DATA", _tmp)
os.environ.setdefault("SUITE_ENV", "/nonexistent")
for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_ADMIN_CHAT_ID", "SMTP_HOST", "WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import pytest  # noqa: E402


@pytest.fixture()
def session(tmp_path):
    from core.db import init_db, make_session
    url = f"sqlite:///{tmp_path / 'test.db'}"
    init_db(url)
    s = make_session(url)
    yield s
    s.close()


@pytest.fixture()
def synth(session):
    from tests.synthetic import build
    truth = build(session)
    session.commit()
    return truth
