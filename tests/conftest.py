import pytest
from fastapi.testclient import TestClient
from kiro_aftermath.app import create_app

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AFTERMATH_DEMO_SIGNING_SECRET", "test-signing-secret")
    app=create_app(str(tmp_path / "ledger.db"),str(tmp_path / "provider.db"),"test-secret")
    with TestClient(app) as http:
        http.headers.update({"Authorization":"Bearer test-secret","X-Tenant":"tenant-A","X-Principal":"alice"})
        yield http


def interrupted_dispatch(client, operation_id, monkeypatch):
    """Simulate a worker disappearing after receiver commit, before finalization."""
    from kiro_aftermath.providers import MockProvider
    original = MockProvider.dispatch
    def interrupted(self, **kwargs):
        original(self, **kwargs)
        raise RuntimeError('injected worker interruption')
    with monkeypatch.context() as m:
        m.setattr(MockProvider, 'dispatch', interrupted)
        with pytest.raises(RuntimeError, match='injected worker interruption'):
            client.post('/v1/actions/dispatch', json={'operation_id': operation_id})
