from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from rag.core.obs import langfuse as obs


def test_get_tracer_noop_when_keys_missing(monkeypatch):
    monkeypatch.setattr(obs.Config, "LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setattr(obs.Config, "LANGFUSE_SECRET_KEY", "")
    obs.reset_tracer()

    tracer = obs.get_tracer()
    assert tracer.enabled is False

    # Must never throw when disabled.
    with tracer.trace(
        "ask",
        input="q",
        metadata={"tenant_id": "t1", "kb_id": "kb1", "request_id": "r1"},
    ) as root:
        with root.span("retrieve", input="q") as retrieve:
            retrieve.update(output={"n_docs": 2})
        with root.generation("generate", input=[{"role": "user", "content": "q"}]) as gen:
            gen.update(
                output="answer",
                usage_details={"input": 10, "output": 5},
            )
        root.update(output={"answer": "answer"})
    tracer.flush()


def test_get_tracer_creates_spans_when_keys_present(monkeypatch):
    monkeypatch.setattr(obs.Config, "LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setattr(obs.Config, "LANGFUSE_SECRET_KEY", "sk-test")
    monkeypatch.setattr(obs.Config, "LANGFUSE_HOST", "https://cloud.langfuse.com")
    obs.reset_tracer()

    root_obs = MagicMock(name="root")
    retrieve_obs = MagicMock(name="retrieve")
    generate_obs = MagicMock(name="generate")
    root_obs.start_observation.side_effect = [retrieve_obs, generate_obs]

    client = MagicMock()
    client.start_observation.return_value = root_obs

    with patch.object(obs, "_create_langfuse_client", return_value=client):
        tracer = obs.get_tracer()
        assert tracer.enabled is True

        with tracer.trace(
            "ask",
            input="What?",
            metadata={
                "tenant_id": "t1",
                "kb_id": "kb1",
                "request_id": "req-1",
                "question": "What?",
            },
        ) as root:
            with root.span("retrieve", input="What?") as retrieve:
                retrieve.update(output={"n_docs": 1})
            with root.generation(
                "generate",
                input=[{"role": "user", "content": "What?"}],
                model="test-model",
            ) as gen:
                gen.update(
                    output="yes",
                    usage_details={"input": 3, "output": 1},
                )
            root.update(output={"answer": "yes"})
        tracer.flush()

    client.start_observation.assert_called_once()
    call_kwargs = client.start_observation.call_args.kwargs
    assert call_kwargs["name"] == "ask"
    assert call_kwargs["metadata"]["request_id"] == "req-1"
    assert call_kwargs["metadata"]["tenant_id"] == "t1"

    names = [c.kwargs["name"] for c in root_obs.start_observation.call_args_list]
    assert names == ["retrieve", "generate"]
    assert root_obs.start_observation.call_args_list[1].kwargs.get("as_type") == "generation"

    retrieve_obs.update.assert_called()
    retrieve_obs.end.assert_called()
    generate_obs.update.assert_called()
    generate_obs.end.assert_called()
    root_obs.update.assert_called()
    root_obs.end.assert_called()
    client.flush.assert_called()


def test_langfuse_client_errors_do_not_raise(monkeypatch):
    monkeypatch.setattr(obs.Config, "LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setattr(obs.Config, "LANGFUSE_SECRET_KEY", "sk-test")
    obs.reset_tracer()

    with patch.object(
        obs, "_create_langfuse_client", side_effect=RuntimeError("boom")
    ):
        tracer = obs.get_tracer()
        assert tracer.enabled is False
        with tracer.trace("ask", input="q") as root:
            with root.span("retrieve") as s:
                s.update(output={})
            root.update(output={})
        tracer.flush()


def test_span_update_end_errors_are_swallowed(monkeypatch):
    monkeypatch.setattr(obs.Config, "LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setattr(obs.Config, "LANGFUSE_SECRET_KEY", "sk-test")
    obs.reset_tracer()

    bad = MagicMock()
    bad.start_observation.side_effect = RuntimeError("down")
    bad.update.side_effect = RuntimeError("down")
    bad.end.side_effect = RuntimeError("down")

    client = MagicMock()
    client.start_observation.return_value = bad
    client.flush.side_effect = RuntimeError("flush fail")

    with patch.object(obs, "_create_langfuse_client", return_value=client):
        tracer = obs.get_tracer()
        with tracer.trace("ask", input="q") as root:
            # Child creation fails → returns noop child, still no throw.
            with root.span("retrieve") as s:
                s.update(output={"ok": True})
            root.update(output={"ok": True})
        tracer.flush()
