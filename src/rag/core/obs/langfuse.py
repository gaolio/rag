"""Langfuse 5.x 轻量封装：缺密钥或失败时退化为空操作 Tracer。"""

from __future__ import annotations

import logging
from typing import Any, Self

from rag.utils.config import Config

logger = logging.getLogger(__name__)

_tracer: Tracer | None = None


class SpanHandle:
    """统一的 Span 句柄（真实 Langfuse 观测或空操作）。"""

    def __init__(
        self,
        observation: Any = None,
        *,
        enabled: bool = False,
    ) -> None:
        """绑定底层观测对象并标记是否启用。"""
        self._obs = observation
        self.enabled = enabled and observation is not None

    def update(
        self,
        *,
        output: Any = None,
        metadata: Any = None,
        usage_details: dict[str, int] | None = None,
        **kwargs: Any,
    ) -> None:
        """更新 span 的输出、元数据或用量信息。"""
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
        """结束当前 span。"""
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
    ) -> SpanHandle:
        """创建子 span；失败时返回空操作句柄。"""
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
        model: str | None = None,
    ) -> SpanHandle:
        """创建 generation 类型的子观测。"""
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

    def __enter__(self) -> Self:
        """进入上下文管理器，返回自身。"""
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        """退出时记录错误状态并结束 span。"""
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
    """Langfuse Trace 工厂（或禁用时的空实现）。"""

    def __init__(self, client: Any = None, *, enabled: bool = False) -> None:
        """初始化 Tracer，绑定客户端与启用状态。"""
        self._client = client
        self.enabled = bool(enabled and client is not None)

    def trace(
        self,
        name: str,
        *,
        input: Any = None,
        metadata: Any = None,
    ) -> SpanHandle:
        """开启根级 trace/chain 观测。"""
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
        """刷新客户端缓冲，确保事件上报。"""
        if not self.enabled:
            return
        try:
            self._client.flush()
        except Exception:
            logger.exception("Langfuse flush failed; continuing")


def _keys_configured() -> bool:
    """判断 Langfuse 公钥/私钥是否已配置。"""
    public = (Config.LANGFUSE_PUBLIC_KEY or "").strip()
    secret = (Config.LANGFUSE_SECRET_KEY or "").strip()
    return bool(public and secret)


def _create_langfuse_client() -> Any:
    """实例化 Langfuse 5.x 客户端（便于 mock）。"""
    from langfuse import Langfuse

    return Langfuse(
        public_key=Config.LANGFUSE_PUBLIC_KEY,
        secret_key=Config.LANGFUSE_SECRET_KEY,
        host=Config.LANGFUSE_HOST or None,
    )


def get_tracer() -> Tracer:
    """返回进程级 Tracer；缺密钥或初始化失败时为空操作。"""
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
    """清除缓存的 Tracer（测试或配置热加载）。"""
    global _tracer
    _tracer = None
