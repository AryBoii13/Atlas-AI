from atlas.brain.ollama_client import OllamaClient
from atlas.config import OllamaConfig


def test_ollama_client_sends_num_ctx_and_tracks_busy(monkeypatch) -> None:
    captured: dict = {}

    class FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            captured["busy_during_call"] = client.is_busy()
            return {"message": {"role": "assistant", "content": "ok"}}

    class FakeHttpClient:
        def __init__(self, *args, **kwargs) -> None:
            captured["timeout"] = kwargs.get("timeout")

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url, json):
            captured["json"] = json
            return FakeResp()

    import httpx

    monkeypatch.setattr(httpx, "Client", FakeHttpClient)

    client = OllamaClient(OllamaConfig(num_ctx=4096, timeout_seconds=240.0))
    assert client.is_busy() is False
    resp = client.chat([{"role": "user", "content": "hi"}])
    assert resp["message"]["content"] == "ok"
    assert captured["json"]["options"]["num_ctx"] == 4096
    assert client.is_busy() is False
