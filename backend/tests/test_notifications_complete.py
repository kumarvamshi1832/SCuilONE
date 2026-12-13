"""Regression tests for Staff & Customer Portal in-app notifications."""
from __future__ import annotations

import uuid
from datetime import timedelta

from app.core.timeutils import utcnow_naive
from app.models.booking import Booking
from app.models.buyer_requirement import BuyerRequirement
from app.models.customer_booking_journey import CustomerBookingRequest
from app.models.customer_portal import CustomerPortalUser
from app.models.customer_portal_lifecycle import CustomerPortalNotification
from app.models.document import Document
from app.models.notification import Notification
from app.models.property import Property
from app.models.property_match import PropertyMatch
from app.models.role import Role
from app.models.site_visit import SiteVisit
from app.models.user import User
from app.models.user_role import UserRole
from app.services.customer_portal_notifications import notify_customer
from app.services.notification_service import notify_assignment
from app.services.real_estate_lifecycle import expire_single_customer_booking_request
from app.services.software_notifications import notify_software_staff


def test_staff_and_customer_notification_endpoints_read_flow(
    db_session, seed_world, api_client_factory
):
    t1 = seed_world["t1"]
    tenant_id = t1["tenant"].id
    staff_id = t1["staff"].id
    portal_user = t1["portal_user"]

    staff_n1 = Notification(
        tenant_id=tenant_id,
        recipient_user_id=staff_id,
        title="Staff Notice 1",
        message="Lead assigned",
        notification_type="assignment",
        related_module="leads",
        related_record_id=uuid.uuid4(),
        is_read=False,
    )
    staff_n2 = Notification(
        tenant_id=tenant_id,
        recipient_user_id=staff_id,
        title="Staff Notice 2",
        message="Support ticket updated",
        notification_type="assignment",
        related_module="support_tickets",
        related_record_id=uuid.uuid4(),
        is_read=False,
    )
    portal_n1 = CustomerPortalNotification(
        tenant_id=tenant_id,
        portal_user_id=portal_user.id,
        title="Portal Notice 1",
        message="Estimate ready",
        notification_type="software_estimate",
        related_module="software_estimates",
        related_record_id=uuid.uuid4(),
        is_read=False,
    )
    portal_n2 = CustomerPortalNotification(
        tenant_id=tenant_id,
        portal_user_id=portal_user.id,
        title="Portal Notice 2",
        message="Document shared",
        notification_type="document_shared",
        related_module="documents",
        related_record_id=uuid.uuid4(),
        is_read=False,
    )
    db_session.add_all([staff_n1, staff_n2, portal_n1, portal_n2])
    db_session.commit()

    staff_client = api_client_factory(staff_ctx=t1["staff_ctx"])
    res = staff_client.get("/api/v1/notifications/")
    assert res.status_code == 200
    assert res.json()["unread_count"] == 2

    cnt = staff_client.get("/api/v1/notifications/unread-count")
    assert cnt.status_code == 200
    assert cnt.json()["unread_count"] == 2

    r1 = staff_client.patch(f"/api/v1/notifications/{staff_n1.id}/read")
    assert r1.status_code == 200
    assert r1.json()["is_read"] is True

    r_all = staff_client.patch("/api/v1/notifications/read-all")
    assert r_all.status_code == 200
    assert staff_client.get("/api/v1/notifications/unread-count").json()["unread_count"] == 0

    portal_client = api_client_factory(portal_ctx=t1["portal_ctx"])
    p_res = portal_client.get("/api/v1/customer-portal/notifications")
    assert p_res.status_code == 200
    assert p_res.json()["unread_count"] == 2

    p_cnt = portal_client.get("/api/v1/customer-portal/notifications/unread-count")
    assert p_cnt.status_code == 200
    assert p_cnt.json()["unread_count"] == 2

    pr1 = portal_client.patch(f"/api/v1/customer-portal/notifications/{portal_n1.id}/read")
    assert pr1.status_code == 200
    assert pr1.json()["is_read"] is True

    pr_all = portal_client.patch("/api/v1/customer-portal/notifications/read-all")
    assert pr_all.status_code == 200
    assert portal_client.get("/api/v1/customer-portal/notifications/unread-count").json()["unread_count"] == 0


def test_inactive_staff_and_portal_users_are_skipped(db_session, seed_world):
    t1 = seed_world["t1"]
    tenant_id = t1["tenant"].id
    staff_id = t1["staff"].id

    inactive_user = User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        full_name="Inactive Staff",
        email="inactive.staff@example.com",
        password="hashed",
        status="Inactive",
    )
    inactive_portal = CustomerPortalUser(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        account_id=t1["account"].id,
        contact_id=t1["walkin_contact"].id,
        email="inactive.portal@example.com",
        password_hash="hashed",
        status="Inactive",
    )
    db_session.add_all([inactive_user, inactive_portal])
    db_session.commit()

    notify_assignment(
        db_session,
        tenant_id,
        inactive_user.id,
        staff_id,
        "Should not deliver",
        "Inactive user check",
        "leads",
        uuid.uuid4(),
    )
    notify_software_staff(
        db_session,
        tenant_id=tenant_id,
        user_id=inactive_user.id,
        title="Should not deliver sw",
        message="Inactive software user",
        event_type="software_estimate",
        related_module="software_estimates",
        related_record_id=uuid.uuid4(),
    )
    created_portal = notify_customer(
        db_session,
        tenant_id,
        inactive_portal.id,
        "Should not deliver portal",
        "Inactive portal check",
        "general",
        "bookings",
        uuid.uuid4(),
    )
    db_session.commit()

    assert created_portal is False
    assert (
        db_session.query(Notification)
        .filter(Notification.recipient_user_id == inactive_user.id)
        .count()
        == 0
    )
    assert (
        db_session.query(CustomerPortalNotification)
        .filter(CustomerPortalNotification.portal_user_id == inactive_portal.id)
        .count()
        == 0
    )


def test_support_tickets_document_share_and_public_lead_triggers(
    monkeypatch, db_session, seed_world, api_client_factory
):
    t1 = seed_world["t1"]
    tenant_id = t1["tenant"].id
    staff_id = t1["staff"].id
    agent_id = t1["agent"].id
    contact = t1["contact"]
    account = t1["account"]
    portal_user = t1["portal_user"]

    monkeypatch.setattr(
        "app.services.email_service.send_notification_email",
        lambda *_a, **_kw: None,
    )

    staff_client = api_client_factory(staff_ctx=t1["staff_ctx"])
    portal_client = api_client_factory(portal_ctx=t1["portal_ctx"])

    # 1. Portal ticket creation, staff reassignment & status update, public comment, and portal close
    t_res = portal_client.post(
        "/api/v1/customer-portal/tickets",
        json={
            "subject": "Cannot download floor plan",
            "description": "Download link returns error",
            "category": "General",
            "priority": "High",
        },
    )
    assert t_res.status_code == 201
    ticket_id = t_res.json()["id"]

    upd = staff_client.patch(
        f"/api/v1/support-tickets/{ticket_id}",
        json={"status": "In Progress", "assigned_to": str(agent_id)},
    )
    assert upd.status_code == 200

    assert (
        db_session.query(Notification)
        .filter(
            Notification.tenant_id == tenant_id,
            Notification.recipient_user_id == agent_id,
            Notification.related_module == "support_tickets",
        )
        .count()
        >= 1
    )

    cmt = staff_client.post(
        f"/api/v1/support-tickets/{ticket_id}/comments",
        json={"body": "We uploaded a fresh link.", "is_internal": False},
    )
    assert cmt.status_code == 201

    portal_ticket_notifs = (
        db_session.query(CustomerPortalNotification)
        .filter(
            CustomerPortalNotification.tenant_id == tenant_id,
            CustomerPortalNotification.portal_user_id == portal_user.id,
            CustomerPortalNotification.related_module == "support_tickets",
        )
        .all()
    )
    assert len(portal_ticket_notifs) >= 2

    close_res = portal_client.post(
        f"/api/v1/customer-portal/tickets/{ticket_id}/close",
        json={"comment": "Fixed now, thanks"},
    )
    assert close_res.status_code == 200
    assert (
        db_session.query(Notification)
        .filter(
            Notification.tenant_id == tenant_id,
            Notification.recipient_user_id == agent_id,
            Notification.related_module == "support_tickets",
            Notification.title.ilike("%closed%"),
        )
        .count()
        >= 1
    )

    # 2. Document sharing toggle notifies portal user
    doc = Document(
        tenant_id=tenant_id,
        uploaded_by=staff_id,
        contact_id=contact.id,
        title="Brochure PDF",
        filename="brochure.pdf",
        document_type="Brochure",
        storage_public_id="scuilone/docs/test_brochure",
        file_url="https://example.com/brochure.pdf",
        content_type="application/pdf",
        file_size=1234,
        is_confidential=False,
        shared_with_customer=False,
        is_deleted=False,
    )
    db_session.add(doc)
    db_session.commit()

    share_res = staff_client.patch(
        f"/api/v1/documents/{doc.id}/sharing",
        params={"shared_with_customer": True},
    )
    assert share_res.status_code == 200
    assert (
        db_session.query(CustomerPortalNotification)
        .filter(
            CustomerPortalNotification.tenant_id == tenant_id,
            CustomerPortalNotification.portal_user_id == portal_user.id,
            CustomerPortalNotification.related_module == "documents",
            CustomerPortalNotification.related_record_id == doc.id,
        )
        .count()
        == 1
    )

    # 3. Public lead capture notifies assigned staff (ensure Sales User role exists for auto-assignment)
    sales_role = db_session.query(Role).filter(Role.name == "Sales User").first()
    if not sales_role:
        sales_role = Role(id=uuid.uuid4(), name="Sales User")
        db_session.add(sales_role)
        db_session.flush()
    db_session.add(UserRole(user_id=agent_id, role_id=sales_role.id))
    db_session.commit()

    pub_res = staff_client.post(
        f"/api/v1/public/leads/{tenant_id}",
        json={
            "full_name": "Public Prospect",
            "email": "public.prospect@example.com",
            "phone": "+919888877777",
            "source": "Website Form",
            "notes": "Looking for 3BHK",
        },
    )
    assert pub_res.status_code == 201
    lead_id = uuid.UUID(pub_res.json()["lead_id"])
    assert (
        db_session.query(Notification)
        .filter(
            Notification.tenant_id == tenant_id,
            Notification.related_module == "leads",
            Notification.related_record_id == lead_id,
        )
        .count()
        >= 1
    )


def test_cancellation_flush_record_id_and_hold_expiry_customer_notification(
    db_session, seed_world, api_client_factory
):
    t1 = seed_world["t1"]
    tenant_id = t1["tenant"].id
    staff_id = t1["staff"].id
    portal_user = t1["portal_user"]

    prop = Property(
        tenant_id=tenant_id,
        created_by=staff_id,
        assigned_to=staff_id,
        name="Hold Expiry Villa",
        property_type="Villa",
        listing_type="Sale",
        address="Banjara Hills",
        city="Hyderabad",
        state="Telangana",
        country="India",
        price=9500000,
        currency="INR",
        status="Reserved",
    )
    db_session.add(prop)
    db_session.flush()

    req = BuyerRequirement(
        tenant_id=tenant_id,
        created_by=staff_id,
        contact_id=t1["contact"].id,
        property_type="Villa",
        requirement_type="Buy",
        preferred_city="Hyderabad",
        status="Matched",
    )
    db_session.add(req)
    db_session.flush()

    match = PropertyMatch(
        tenant_id=tenant_id,
        buyer_requirement_id=req.id,
        property_id=prop.id,
        assigned_to=staff_id,
        created_by=staff_id,
        status="Booking Requested",
    )
    db_session.add(match)
    db_session.flush()

    visit = SiteVisit(
        tenant_id=tenant_id,
        property_match_id=match.id,
        property_id=prop.id,
        assigned_to=staff_id,
        created_by=staff_id,
        scheduled_start=utcnow_naive() - timedelta(days=2),
        scheduled_end=utcnow_naive() - timedelta(days=2, hours=-1),
        status="Completed",
    )
    db_session.add(visit)
    db_session.flush()

    booking = Booking(
        tenant_id=tenant_id,
        property_id=prop.id,
        buyer_requirement_id=req.id,
        buyer_name=t1["contact"].full_name,
        buyer_email=t1["contact"].email,
        booking_amount=100000,
        agreed_price=9500000,
        status="Confirmed",
        created_by=staff_id,
    )
    db_session.add(booking)
    db_session.flush()

    cbr = CustomerBookingRequest(
        tenant_id=tenant_id,
        portal_user_id=portal_user.id,
        buyer_requirement_id=req.id,
        property_match_id=match.id,
        property_id=prop.id,
        site_visit_id=visit.id,
        booking_id=booking.id,
        status="Confirmed",
    )
    db_session.add(cbr)
    db_session.commit()

    portal_client = api_client_factory(portal_ctx=t1["portal_ctx"])
    c_res = portal_client.post(
        f"/api/v1/customer-portal/bookings/{booking.id}/cancellation-requests",
        json={"reason": "Changed plans"},
    )
    assert c_res.status_code == 201
    cancel_id = uuid.UUID(c_res.json()["id"])

    cancel_notif = (
        db_session.query(Notification)
        .filter(
            Notification.tenant_id == tenant_id,
            Notification.related_module == "customer_booking_cancellations",
        )
        .first()
    )
    assert cancel_notif is not None
    assert cancel_notif.related_record_id == cancel_id

    # Hold expiry notification goes to both staff and customer (separate property due to unique request per property)
    prop2 = Property(
        tenant_id=tenant_id,
        created_by=staff_id,
        assigned_to=staff_id,
        name="Hold Expiry Plot",
        property_type="Villa",
        listing_type="Sale",
        address="Jubilee Hills",
        city="Hyderabad",
        state="Telangana",
        country="India",
        price=9500000,
        currency="INR",
        status="Reserved",
    )
    db_session.add(prop2)
    db_session.flush()

    match2 = PropertyMatch(
        tenant_id=tenant_id,
        buyer_requirement_id=req.id,
        property_id=prop2.id,
        assigned_to=staff_id,
        created_by=staff_id,
        status="Booking Requested",
    )
    db_session.add(match2)
    db_session.flush()

    visit2 = SiteVisit(
        tenant_id=tenant_id,
        property_match_id=match2.id,
        property_id=prop2.id,
        assigned_to=staff_id,
        created_by=staff_id,
        scheduled_start=utcnow_naive() - timedelta(days=2),
        scheduled_end=utcnow_naive() - timedelta(days=2, hours=-1),
        status="Completed",
    )
    db_session.add(visit2)
    db_session.flush()

    cbr_exp = CustomerBookingRequest(
        tenant_id=tenant_id,
        portal_user_id=portal_user.id,
        buyer_requirement_id=req.id,
        property_match_id=match2.id,
        property_id=prop2.id,
        site_visit_id=visit2.id,
        status="Approved",
        hold_expires_at=utcnow_naive() - timedelta(hours=2),
    )
    db_session.add(cbr_exp)
    db_session.commit()

    assert expire_single_customer_booking_request(db_session, cbr_exp) is True
    db_session.commit()

    assert (
        db_session.query(CustomerPortalNotification)
        .filter(
            CustomerPortalNotification.tenant_id == tenant_id,
            CustomerPortalNotification.portal_user_id == portal_user.id,
            CustomerPortalNotification.notification_type == "customer_booking_hold_expired",
            CustomerPortalNotification.related_record_id == cbr_exp.id,
        )
        .count()
        == 1
    )
