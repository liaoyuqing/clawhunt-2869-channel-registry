from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.models import ChannelQualificationReview


@pytest.mark.parametrize(
    "path,payload",
    [
        ("/review", {"decision": "approve", "reason": "资质材料齐全，同意接入"}),
        ("/suspend", {"reason": "合作协议到期，暂停报备"}),
        ("/resume", {"reason": "续签完成，恢复合作"}),
        ("/terminate", {"reason": "合作终止", "settle_after_termination": False}),
    ],
)
def test_non_manager_cannot_change_status(
    client, make_channel, staff_headers, path, payload
) -> None:
    channel_id = make_channel()
    response = client.post(
        f"/api/admin/ref/channels/{channel_id}{path}", json=payload, headers=staff_headers
    )
    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "role channel_manager is required"


def test_non_manager_cannot_put_agreement(client, make_channel, staff_headers) -> None:
    channel_id = make_channel(status="active")
    response = client.put(
        f"/api/admin/ref/channels/{channel_id}/agreement",
        json={
            "file_key": "agreements/demo-2026.pdf",
            "valid_from": "2026-01-01",
            "valid_to": "2026-12-31",
        },
        headers=staff_headers,
    )
    assert response.status_code == 403


def test_manager_approve_moves_to_active_and_records_qualification(
    client, make_channel, manager_headers, session
) -> None:
    channel_id = make_channel()
    response = client.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        json={"decision": "approve", "reason": "营业执照与信用代码核验通过"},
        headers=manager_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "active"
    rounds = session.scalar(
        select(func.count()).select_from(ChannelQualificationReview)
    )
    assert rounds == 1
    record = session.scalars(select(ChannelQualificationReview)).one()
    assert record.decision == "approve"
    assert record.reviewer_id == "staff-1001"


def test_reject_moves_to_rejected_and_blocks_second_review(
    client, make_channel, manager_headers
) -> None:
    channel_id = make_channel()
    first = client.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        json={"decision": "reject", "reason": "营业执照扫描件不清晰"},
        headers=manager_headers,
    )
    assert first.status_code == 200
    assert first.json()["status"] == "rejected"
    second = client.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        json={"decision": "approve", "reason": "补充材料后复核"},
        headers=manager_headers,
    )
    assert second.status_code == 409
    assert second.json()["code"] == "invalid_transition"


def test_review_requires_reason(client, make_channel, manager_headers) -> None:
    channel_id = make_channel()
    response = client.post(
        f"/api/admin/ref/channels/{channel_id}/review",
        json={"decision": "approve", "reason": "ok"},
        headers=manager_headers,
    )
    assert response.status_code == 422
