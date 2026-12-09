from sqlmodel import Session, select

from rag.core.db import get_engine, init_db
from rag.core.models.entities import KnowledgeBase, Tenant


def test_create_tenant_and_kb(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/test.db")
    engine = get_engine(force_new=True)
    init_db(engine)
    with Session(engine) as session:
        t = Tenant(name="acme")
        session.add(t)
        session.commit()
        session.refresh(t)
        kb = KnowledgeBase(tenant_id=t.id, name="default")
        session.add(kb)
        session.commit()
        assert session.exec(select(KnowledgeBase)).first().name == "default"
