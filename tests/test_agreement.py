from __future__ import annotations

from datetime import date

from sqlalchemy import func, select

from app.models import ChannelAgreement


def test_agreement_upsert_keeps_one_row(client, make_channel, manager_headers, session) -> None:
    channel_id = make_channel(status="active")
    first = client.put(
        f"/api/admin/ref/channels/{channel_id}/agreement",
        json={
            "file_key": "agreements/demo-v1.pdf",
            "valid_from": "2026-01-01",
            "valid_to": "2026-12-31",
            "signed_on": "2026-01-01",
        },
        headers=manager_headers,
    )
    assert first.status_code == 200, first.text
    second = client.put(
        f"/api/admin/ref/channels/{channel_id}/agreement",
        json={
            "file_key": "agreements/demo-v2.pdf",
            "valid_from": "2026-02-01",
            "valid_to": "2027-01-31",
        },
        headers=manager_headers,
    )
    assert second.status_code == 200
    assert second.json()["file_key"] == "agreements/demo-v2.pdf"
    assert session.scalar(select(func.count()).select_from(ChannelAgreement)) == 1


def test_agreement_range_is_validated(client, make_channel, manager_headers) -> None:
    channel_id = make_channel(status="active")
    response = client.put(
        f"/api/admin/ref/channels/{channel_id}/agreement",
        json={
            "file_key": "agreements/demo.pdf",
            "valid_from": "2026-06-01",
            "valid_to": "2026-05-01",
        },
        headers=manager_headers,
    )
    assert response.status_code == 422


def test_terminated_channel_cannot_sign_agreement(client, make_channel, manager_headers) -> None:
    channel_id = make_channel(status="terminated")
    response = client.put(
        f"/api/admin/ref/channels/{channel_id}/agreement",
        json={
            "file_key": "agreements/demo.pdf",
            "valid_from": "2026-01-01",
            "valid_to": "2026-12-31",
        },
        headers=manager_headers,
    )
    assert response.status_code == 409


def test_admin_list_filters(client, make_channel, manager_headers) -> None:
    active_id = make_channel(status="active", valid_to=date(2026, 12, 31))
    pending_id = make_channel()
    by_status = client.get(
        "/api/admin/ref/channels", params={"status": "pending_review"}, headers=manager_headers
    )
    assert [item["id"] for item in by_status.json()["items"]] == [pending_id]
    by_window = client.get(
        "/api/admin/ref/channels",
        params={"agreement_valid_to_from": "2026-12-01", "agreement_valid_to_to": "2026-12-31"},
        headers=manager_headers,
    )
    assert [item["id"] for item in by_window.json()["items"]] == [active_id]
    by_owner = client.get(
        "/api/admin/ref/channels",
        params={"owner_staff_id": "staff-1001", "partner_type": "agency"},
        headers=manager_headers,
    )
    assert by_owner.json()["total"] == 2
