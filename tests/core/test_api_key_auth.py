from sqlmodel import Session

from rag.core.auth.api_key import hash_api_key, resolve_tenant, verify_api_key
from rag.core.db import get_engine, init_db
from rag.core.models.entities import ApiKey, Tenant


def test_hash_api_key_verify_roundtrip(monkeypatch):
    monkeypatch.setenv("API_KEY_HASH_PEPPER", "test-pepper")
    # Reload pepper from env for Config consumers that read at call time.
    raw = "rag_live_abcdefghijklmnopqrstuvwxyz"
    digest = hash_api_key(raw)
    assert digest != raw
    assert len(digest) == 64  # sha256 hex
    assert verify_api_key(raw, digest) is True
    assert verify_api_key("wrong-key", digest) is False


def test_resolve_tenant_returns_tenant_for_valid_key(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/auth.db")
    monkeypatch.setenv("API_KEY_HASH_PEPPER", "test-pepper")
    engine = get_engine(force_new=True)
    init_db(engine)

    raw = "rag_live_validkey1234567890abcdef"
    with Session(engine) as session:
        tenant = Tenant(name="acme")
        session.add(tenant)
        session.commit()
        session.refresh(tenant)

        session.add(
            ApiKey(
                tenant_id=tenant.id,
                name="default",
                key_hash=hash_api_key(raw),
                prefix=raw[:8],
            )
        )
        session.commit()

        resolved = resolve_tenant(session, raw)
        assert resolved is not None
        assert resolved.id == tenant.id
        assert resolved.name == "acme"


def test_resolve_tenant_returns_none_for_invalid_key(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/auth.db")
    monkeypatch.setenv("API_KEY_HASH_PEPPER", "test-pepper")
    engine = get_engine(force_new=True)
    init_db(engine)

    with Session(engine) as session:
        tenant = Tenant(name="acme")
        session.add(tenant)
        session.commit()
        session.refresh(tenant)

        session.add(
            ApiKey(
                tenant_id=tenant.id,
                name="default",
                key_hash=hash_api_key("rag_live_realkey0000000000000000"),
                prefix="rag_live",
            )
        )
        session.commit()

        assert resolve_tenant(session, "rag_live_not_a_real_key") is None
        assert resolve_tenant(session, "") is None
