"""Thin Langfuse 5.x wrapper for ask/ingest tracing.

When LANGFUSE_* keys are missing or the SDK/client fails, returns a no-op
tracer so the request path never blocks on observability.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from rag.utils.config import Config

logger = logging.getLogger(__name__)

_tracer: Optional["Tracer"] = None


class SpanHandle:
    """Uniform handle for root/child observations (real or no-op)."""

    def __init__(
        self,
        observation: Any = None,
        *,
        enabled: bool = False,
    ) -> None:
        self._obs = observation
        self.enabled = enabled and observation is not None

    def update(
        self,
        *,
        output: Any = None,
        metadata: Any = None,
        usage_details: Optional[dict[str, int]] = None,
        **kwargs: Any,
    ) -> None:
        if not self.enabled:
            return
        try:
            payload: dict[str, Any] = dict(kwargs)
            if output is not None:
                payload["output"] = output
            if metadata is not None:
                payload["metadata"] = metadata
            if usage_details is not None:
                payload["usage_details"] = usage_details
            if payload:
                self._obs.update(**payload)
        except Exception:
            logger.exception("Langfuse span update failed; continuing")

    def end(self) -> None:
        if not self.enabled:
            return
        try:
            self._obs.end()
        except Exception:
            logger.exception("Langfuse span end failed; continuing")

    def span(
        self,
        name: str,
        *,
        input: Any = None,
        metadata: Any = None,
        as_type: str = "span",
    ) -> "SpanHandle":
        if not self.enabled:
            return SpanHandle(enabled=False)
        try:
            kwargs: dict[str, Any] = {"name": name, "as_type": as_type}
            if input is not None:
                kwargs["input"] = input
            if metadata is not None:
                kwargs["metadata"] = metadata
            child = self._obs.start_observation(**kwargs)
            return SpanHandle(child, enabled=True)
        except Exception:
            logger.exception("Langfuse child span start failed; continuing")
            return SpanHandle(enabled=False)

    def generation(
        self,
        name: str,
        *,
        input: Any = None,
        metadata: Any = None,
        model: Optional[str] = None,
    ) -> "SpanHandle":
        if not self.enabled:
            return SpanHandle(enabled=False)
        try:
            kwargs: dict[str, Any] = {"name": name, "as_type": "generation"}
            if input is not None:
                kwargs["input"] = input
            if metadata is not None:
                kwargs["metadata"] = metadata
            if model is not None:
                kwargs["model"] = model
            child = self._obs.start_observation(**kwargs)
            return SpanHandle(child, enabled=True)
        except Exception:
            logger.exception("Langfuse generation start failed; continuing")
            return SpanHandle(enabled=False)

    def __enter__(self) -> "SpanHandle":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is not None and self.enabled:
            try:
                self._obs.update(
                    level="ERROR",
                    status_message=str(exc) if exc else (exc_type.__name__ if exc_type else "error"),
                )
            except Exception:
                logger.exception("Langfuse error status update failed; continuing")
        self.end()
        return False


class Tracer:
    """Root factory for Langfuse traces (or a disabled no-op)."""

    def __init__(self, client: Any = None, *, enabled: bool = False) -> None:
        self._client = client
        self.enabled = bool(enabled and client is not None)

    def trace(
        self,
        name: str,
        *,
        input: Any = None,
        metadata: Any = None,
    ) -> SpanHandle:
        if not self.enabled:
            return SpanHandle(enabled=False)
        try:
            kwargs: dict[str, Any] = {"name": name, "as_type": "chain"}
            if input is not None:
                kwargs["input"] = input
            if metadata is not None:
                kwargs["metadata"] = metadata
            root = self._client.start_observation(**kwargs)
            return SpanHandle(root, enabled=True)
        except Exception:
            logger.exception("Langfuse trace start failed; continuing")
            return SpanHandle(enabled=False)

    def flush(self) -> None:
        if not self.enabled:
            return
        try:
            self._client.flush()
        except Exception:
            logger.exception("Langfuse flush failed; continuing")


def _keys_configured() -> bool:
    public = (Config.LANGFUSE_PUBLIC_KEY or "").strip()
    secret = (Config.LANGFUSE_SECRET_KEY or "").strip()
    return bool(public and secret)


def _create_langfuse_client() -> Any:
    """Instantiate the Langfuse 5.x client. Isolated for easy mocking."""
    from langfuse import Langfuse

    return Langfuse(
        public_key=Config.LANGFUSE_PUBLIC_KEY,
        secret_key=Config.LANGFUSE_SECRET_KEY,
        host=Config.LANGFUSE_HOST or None,
    )


def get_tracer() -> Tracer:
    """Return a process-wide tracer; no-op when keys missing or client fails."""
    global _tracer
    if _tracer is not None:
        return _tracer

    if not _keys_configured():
        _tracer = Tracer(enabled=False)
        return _tracer

    try:
        client = _create_langfuse_client()
        _tracer = Tracer(client, enabled=True)
    except Exception:
        logger.exception("Langfuse client init failed; using no-op tracer")
        _tracer = Tracer(enabled=False)
    return _tracer


def reset_tracer() -> None:
    """Clear cached tracer (tests / config reload)."""
    global _tracer
    _tracer = None
