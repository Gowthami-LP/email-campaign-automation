import pytest
from fastapi.testclient import TestClient

import app.main as main_module


@pytest.fixture
def api_client(monkeypatch):
    monkeypatch.setattr(main_module, "ensure_indexes", lambda: None)
    with TestClient(main_module.app) as client:
        yield client
