"""Tests for Agency Notification pagination (`skip`/`limit`/totals) and bulk read-all."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from app.core.agency_auth import create_free_agency_tokens
from app.models.agency import Agency, AgencyMember, AgencyNotification


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _create_agency_with_headers(db_session, *, prefix: str):
    agency = Agency(
        id=uuid.uuid4(),
        agency_code=f"AGN-{uuid.uuid4().hex[:6].upper()}",
        legal_name=f"{prefix} Legal",
        display_name=f"{prefix} Display",
        primary_contact_name=f"{prefix} Owner",
        verified_email=f"{prefix.lower()}.{uuid.uuid4().hex[:6]}@agency.test",
        verified_phone="+919876543210",
        operating_mode="free_external",
        status="Active",
    )
    db_session.add(agency)
    db_session.flush()

    member = AgencyMember(
        id=uuid.uuid4(),
        agency_id=agency.id,
        full_name=f"{prefix} Owner",
        email=agency.verified_email,
        role="agency_owner",
        status="Active",
    )
    db_session.add(member)
    db_session.flush()

    tokens = create_free_agency_tokens(db_session, agency, member)
    return agency, {"Authorization": f"Bearer {tokens['access_token']}"}


def test_agency_notifications_pagination_and_mark_all_read(db_session, api_client_factory):
    """Verify server-side skip/limit pagination, counts, ordering, and read-all isolation."""
    agency1, headers1 = _create_agency_with_headers(db_session, prefix="Alpha")
    agency2, headers2 = _create_agency_with_headers(db_session, prefix="Beta")

    base_time = _utc_now() - timedelta(hours=2)
    # Create 15 notifications for agency1 (first 4 created are read, newest 11 are unread)
    for i in range(15):
        db_session.add(
            AgencyNotification(
                id=uuid.uuid4(),
                agency_id=agency1.id,
                event_type="property_updated",
                title=f"Notification #{i + 1}",
                message=f"Message body {i + 1}",
                is_read=(i < 4),
                created_at=base_time + timedelta(minutes=i),
            )
        )

    # Create 2 unread notifications for agency2 to ensure cross-agency isolation
    for j in range(2):
        db_session.add(
            AgencyNotification(
                id=uuid.uuid4(),
                agency_id=agency2.id,
                event_type="property_updated",
                title=f"Beta Notification #{j + 1}",
                message=f"Beta body {j + 1}",
                is_read=False,
                created_at=base_time + timedelta(minutes=j),
            )
        )
    db_session.commit()

    client = api_client_factory()

    # Page 1: skip=0, limit=10 -> newest 10 (#15 down to #6)
    res_p1 = client.get(
        "/api/v1/agency/notifications",
        params={"unread_only": False, "skip": 0, "limit": 10},
        headers=headers1,
    )
    assert res_p1.status_code == 200, res_p1.text
    body_p1 = res_p1.json()
    assert body_p1["total"] == 15
    assert body_p1["all_count"] == 15
    assert body_p1["unread_count"] == 11
    assert body_p1["skip"] == 0
    assert body_p1["limit"] == 10
    assert len(body_p1["items"]) == 10
    assert body_p1["items"][0]["title"] == "Notification #15"
    assert body_p1["items"][-1]["title"] == "Notification #6"

    # Page 2: skip=10, limit=10 -> remaining 5 (#5 down to #1)
    res_p2 = client.get(
        "/api/v1/agency/notifications",
        params={"unread_only": False, "skip": 10, "limit": 10},
        headers=headers1,
    )
    assert res_p2.status_code == 200, res_p2.text
    body_p2 = res_p2.json()
    assert body_p2["total"] == 15
    assert body_p2["all_count"] == 15
    assert body_p2["unread_count"] == 11
    assert len(body_p2["items"]) == 5
    assert body_p2["items"][0]["title"] == "Notification #5"
    assert body_p2["items"][-1]["title"] == "Notification #1"

    # Disjoint IDs across pages
    ids_p1 = {item["id"] for item in body_p1["items"]}
    ids_p2 = {item["id"] for item in body_p2["items"]}
    assert len(ids_p1.intersection(ids_p2)) == 0

    # Unread filter pagination: skip=6, limit=5 -> 5 remaining unread items (out of 11)
    res_unread = client.get(
        "/api/v1/agency/notifications",
        params={"unread_only": True, "skip": 6, "limit": 5},
        headers=headers1,
    )
    assert res_unread.status_code == 200, res_unread.text
    body_unread = res_unread.json()
    assert body_unread["total"] == 11
    assert body_unread["all_count"] == 15
    assert body_unread["unread_count"] == 11
    assert len(body_unread["items"]) == 5
    assert all(item["is_read"] is False for item in body_unread["items"])

    # Mark all read for agency1 -> only marks agency1's 11 unread rows
    res_mark_all = client.post("/api/v1/agency/notifications/read-all", headers=headers1)
    assert res_mark_all.status_code == 200, res_mark_all.text
    assert res_mark_all.json()["marked_count"] == 11

    res_after = client.get(
        "/api/v1/agency/notifications",
        params={"unread_only": True, "skip": 0, "limit": 10},
        headers=headers1,
    )
    assert res_after.status_code == 200
    assert res_after.json()["total"] == 0
    assert res_after.json()["unread_count"] == 0
    assert res_after.json()["all_count"] == 15
    assert res_after.json()["items"] == []

    # Agency2 remains completely unaffected
    res_ag2 = client.get(
        "/api/v1/agency/notifications",
        params={"unread_only": True, "skip": 0, "limit": 10},
        headers=headers2,
    )
    assert res_ag2.status_code == 200
    assert res_ag2.json()["unread_count"] == 2
    assert len(res_ag2.json()["items"]) == 2
