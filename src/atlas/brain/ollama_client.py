"""Local Ollama HTTP client with tool calling, vision support, and 4 GB VRAM swap control."""

from __future__ import annotations

import base64
import threading
from io import BytesIO
from typing import Any

import httpx
from PIL import Image

from atlas.config import OllamaConfig


class OllamaError(RuntimeError):
    """Raised when Ollama cannot be reached or returns an error."""


class OllamaClient:
    """Thin client over Ollama's local REST API (/api/chat) tuned for low-VRAM GPUs."""

    def __init__(self, cfg: OllamaConfig) -> None:
        self.cfg = cfg
        self._active_model: str | None = None
        self._lock = threading.RLock()

    def is_busy(self) -> bool:
        """Return True if another thread is currently running an Ollama inference call."""
        acquired = self._lock.acquire(blocking=False)
        if acquired:
            self._lock.release()
            return False
        return True

    def _unload_model(self, model: str) -> None:
        """Release a model from VRAM before loading a different one on 4 GB GPUs."""
        try:
            with httpx.Client(timeout=15.0) as client:
                client.post(
                    f"{self.cfg.base_url}/api/chat",
                    json={"model": model, "messages": [], "keep_alive": 0},
                )
        except httpx.HTTPError:
            pass

    def _prepare_vram_for(self, target_model: str) -> None:
        if self.cfg.low_vram_swap and self._active_model and self._active_model != target_model:
            self._unload_model(self._active_model)
        self._active_model = target_model

    def is_available(self) -> bool:
        """Check whether the local Ollama daemon is responding."""
        try:
            with httpx.Client(timeout=3.0) as client:
                resp = client.get(f"{self.cfg.base_url}/api/tags")
                return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def list_models(self) -> list[str]:
        """Return pulled model names from local Ollama."""
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.cfg.base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
                return [m["name"] for m in data.get("models", [])]
        except httpx.HTTPError as exc:
            raise OllamaError(f"Cannot reach Ollama at {self.cfg.base_url}: {exc}") from exc

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Run a chat completion turn (optionally with tool schemas)."""
        target = model or self.cfg.brain_model
        payload: dict[str, Any] = {
            "model": target,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": self.cfg.temperature,
                "num_ctx": self.cfg.num_ctx,
            },
        }
        if tools:
            payload["tools"] = tools

        timeout = httpx.Timeout(self.cfg.timeout_seconds, connect=10.0)
        with self._lock:
            self._prepare_vram_for(target)
            try:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.post(f"{self.cfg.base_url}/api/chat", json=payload)
                    resp.raise_for_status()
                    return resp.json()
            except httpx.HTTPError as exc:
                raise OllamaError(f"Ollama chat failed for model '{target}': {exc}") from exc

    def analyze_image(self, image: Image.Image, prompt: str) -> str:
        """Analyze a screenshot using the configured local vision model."""
        target = self.cfg.vision_model

        # Downscale large screens so VLM tokenization is fast and fits 4 GB VRAM
        resized = image.copy()
        resized.thumbnail((1280, 720))
        buf = BytesIO()
        resized.save(buf, format="JPEG", quality=80)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        payload = {
            "model": target,
            "messages": [{"role": "user", "content": prompt, "images": [b64]}],
            "stream": False,
            "options": {
                "temperature": 0.1,
                "num_ctx": min(self.cfg.num_ctx, 2048),
            },
        }
        timeout = httpx.Timeout(self.cfg.timeout_seconds, connect=10.0)
        with self._lock:
            self._prepare_vram_for(target)
            try:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.post(f"{self.cfg.base_url}/api/chat", json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    return (data.get("message", {}) or {}).get("content", "").strip()
            except httpx.HTTPError as exc:
                raise OllamaError(f"Ollama vision failed for model '{target}': {exc}") from exc
