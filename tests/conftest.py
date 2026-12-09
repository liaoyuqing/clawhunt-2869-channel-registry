from __future__ import annotations

import os
import random
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import create_app
from tests.uscc_factory import make_valid

ORG_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
SITE_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")


@pytest.fixture(scope="session")
def engine():
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        eng = create_engine(url, pool_pre_ping=True, future=True)
        if "ref_channel" not in inspect(eng).get_table_names():
            raise RuntimeError(
                "TEST_DATABASE_URL points at a schema without ref_channel; "
                "run 'alembic upgrade head' against it first"
            )
    else:
        eng = create_engine(
            "sqlite+pysqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
        Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine):
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    sess = factory()
    yield sess
    sess.rollback()
    for table in reversed(Base.metadata.sorted_tables):
        sess.execute(delete(table))
    sess.commit()
    sess.close()


@pytest.fixture()
def client(session):
    app = create_app()

    def _override():
        yield session

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as test_client:
        yield test_client


def actor_headers(role: str = "channel_manager", user_id: str = "staff-1001") -> dict[str, str]:
    return {
        "X-Actor-Id": user_id,
        "X-Actor-Role": role,
        "X-Actor-Org": str(ORG_ID),
        "X-Actor-Site": str(SITE_ID),
    }


@pytest.fixture()
def manager_headers() -> dict[str, str]:
    return actor_headers("channel_manager")


@pytest.fixture()
def staff_headers() -> dict[str, str]:
    return actor_headers("staff", "staff-2002")


@pytest.fixture()
def application_payload():
    def _payload(**overrides: object) -> dict[str, object]:
        seed = uuid.uuid4().int
        body = dict(
            name="虚构渠道服务社",
            partner_type="agency",
            uscc=make_valid(random.Random(seed)),
            contact_name="联系人甲",
            contact_phone="13800000000",
            intent_note="希望承接园区会员企业的转介绍与到访转化业务。",
            license_file_key="licenses/demo-license.pdf",
            owner_staff_id="staff-1001",
        )
        body.update(overrides)
        return body

    return _payload


@pytest.fixture()
def make_channel(client, manager_headers, application_payload):
    def _make(
        status: str = "pending_review",
        valid_to=None,
        owner_staff_id: str | None = "staff-1001",
        **overrides: object,
    ) -> str:
        r = client.post(
            "/api/ref/channels/apply",
            json=application_payload(owner_staff_id=owner_staff_id, **overrides),
            headers=manager_headers,
        )
        assert r.status_code == 201, r.text
        channel_id = r.json()["id"]
        if status != "pending_review":
            rv = client.post(
                f"/api/admin/ref/channels/{channel_id}/review",
                json={"decision": "approve", "reason": "资质材料齐全，同意接入"},
                headers=manager_headers,
            )
            assert rv.status_code == 200, rv.text
        if status == "suspended":
            rs = client.post(
                f"/api/admin/ref/channels/{channel_id}/suspend",
                json={"reason": "合作协议到期，暂停报备"},
                headers=manager_headers,
            )
            assert rs.status_code == 200, rs.text
        if status == "terminated":
            rt = client.post(
                f"/api/admin/ref/channels/{channel_id}/terminate",
                json={"reason": "合作终止，渠道方退出", "settle_after_termination": True},
                headers=manager_headers,
            )
            assert rt.status_code == 200, rt.text
        if valid_to is not None:
            ra = client.put(
                f"/api/admin/ref/channels/{channel_id}/agreement",
                json={
                    "file_key": "agreements/demo-2026.pdf",
                    "valid_from": "2026-01-01",
                    "valid_to": valid_to.isoformat(),
                    "signed_on": "2026-01-01",
                },
                headers=manager_headers,
            )
            assert ra.status_code == 200, ra.text
        return channel_id

    return _make