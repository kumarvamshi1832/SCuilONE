"""Tests for site visit instructions, customer notification on schedule,
portal feedback enrichment, and site visit photos endpoints (/api/v1/site-visits/{id}/images).
"""
from __future__ import annotations

import io
from datetime import timedelta

from PIL import Image

from app.core.timeutils import utcnow_naive
from app.models.booking import Booking
from app.models.buyer_requirement import BuyerRequirement
from app.models.customer_booking_journey import CustomerSiteVisitFeedback
from app.models.customer_portal_lifecycle import CustomerPortalNotification
from app.models.deal import Deal
from app.models.property import Property
from app.models.property_match import PropertyMatch


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (24, 24), (16, 185, 129))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_site_visit_instructions_notify_portal_feedback_and_photos(
    monkeypatch, db_session, seed_world, api_client_factory
):
    t1 = seed_world["t1"]
    tenant_id = t1["tenant"].id
    staff_id = t1["staff"].id
    contact_id = t1["contact"].id

    monkeypatch.setattr(
        "cloudinary.uploader.upload",
        lambda *_args, **kwargs: {
            "secure_url": f"https://res.cloudinary.com/demo/image/upload/v1/{kwargs.get('public_id', 'visit')}.png",
            "public_id": f"scuilone/site_visits/{kwargs.get('public_id', 'visit')}",
        },
    )
    monkeypatch.setattr(
        "cloudinary.uploader.destroy",
        lambda *_args, **_kwargs: {"result": "ok"},
    )

    prop = Property(
        tenant_id=tenant_id,
        created_by=staff_id,
        name="Miyapur Residency - Flat 204",
        property_type="Apartment",
        listing_type="Sale",
        address="Miyapur Main Road",
        city="Hyderabad",
        state="Telangana",
        country="India",
        price=7500000,
        currency="INR",
        status="Available",
    )
    db_session.add(prop)
    db_session.flush()

    req = BuyerRequirement(
        tenant_id=tenant_id,
        created_by=staff_id,
        contact_id=contact_id,
        property_type="Apartment",
        requirement_type="Buy",
        preferred_city="Hyderabad",
        max_budget=9000000,
        status="Active",
    )
    db_session.add(req)
    db_session.flush()

    match = PropertyMatch(
        tenant_id=tenant_id,
        buyer_requirement_id=req.id,
        property_id=prop.id,
        assigned_to=staff_id,
        created_by=staff_id,
        status="Matched",
    )
    db_session.add(match)
    db_session.add(
        Booking(
            tenant_id=tenant_id,
            property_id=prop.id,
            buyer_requirement_id=req.id,
            created_by=staff_id,
            buyer_name="Portal Buyer",
            booking_amount=100000,
            agreed_price=7500000,
            status="Confirmed",
        )
    )
    db_session.add(
        Deal(
            tenant_id=tenant_id,
            created_by=staff_id,
            name="Miyapur Flat 204 Deal",
            contact_id=contact_id,
            amount=7500000,
            stage="Negotiation",
        )
    )
    db_session.commit()

    staff_client = api_client_factory(staff_ctx=t1["staff_ctx"])
    portal_client = api_client_factory(portal_ctx=t1["portal_ctx"])

    start = utcnow_naive() + timedelta(days=2)
    end = start + timedelta(hours=1)

    create_res = staff_client.post(
        "/api/v1/site-visits/",
        json={
            "property_match_id": str(match.id),
            "scheduled_start": start.isoformat(),
            "scheduled_end": end.isoformat(),
            "visit_instructions": "Call security at Gate 2 on arrival.",
            "notify_customer": True,
        },
    )
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()
    visit_id = created["id"]
    assert created["visit_instructions"] == "Call security at Gate 2 on arrival."
    assert created["photo_count"] == 0

    notif = (
        db_session.query(CustomerPortalNotification)
        .filter(
            CustomerPortalNotification.tenant_id == tenant_id,
            CustomerPortalNotification.portal_user_id == t1["portal_user"].id,
            CustomerPortalNotification.related_module == "site_visits",
        )
        .first()
    )
    assert notif is not None

    portal_list = portal_client.get("/api/v1/customer-portal/site-visits")
    assert portal_list.status_code == 200, portal_list.text
    assert portal_list.json()[0]["visit_instructions"] == "Call security at Gate 2 on arrival."

    # Upload 2 visit photos
    up_res = staff_client.post(
        f"/api/v1/site-visits/{visit_id}/images",
        files=[
            ("files", ("living.png", _make_png_bytes(), "image/png")),
            ("files", ("balcony.png", _make_png_bytes(), "image/png")),
        ],
    )
    assert up_res.status_code == 201, up_res.text
    imgs = up_res.json()
    assert len(imgs) == 2

    # Record portal customer feedback and verify CRM visit detail surfaces it
    import uuid as _uuid

    db_session.add(
        CustomerSiteVisitFeedback(
            tenant_id=tenant_id,
            portal_user_id=t1["portal_user"].id,
            site_visit_id=_uuid.UUID(visit_id),
            rating=5,
            feedback="Great ventilation and east-facing balcony!",
            decision="Interested",
        )
    )
    db_session.commit()

    detail_res = staff_client.get(f"/api/v1/site-visits/{visit_id}")
    assert detail_res.status_code == 200, detail_res.text
    detail = detail_res.json()
    assert detail["photo_count"] == 2
    assert detail["customer_rating"] == 5
    assert detail["customer_portal_feedback"] == "Great ventilation and east-facing balcony!"
    assert detail["customer_decision"] == "Interested"
    assert detail["property_name"] == "Miyapur Residency - Flat 204"
    assert detail["property_address"] == "Miyapur Main Road"
    assert detail["property_city"] == "Hyderabad"
    assert detail["contact_id"] == str(contact_id)
    assert detail["related_deal"]["name"] == "Miyapur Flat 204 Deal"
    assert detail["related_transaction"]["kind"] == "Booking"
    assert detail["related_transaction"]["status"] == "Confirmed"

    matches_res = staff_client.get(f"/api/v1/property-matches/requirements/{req.id}")
    assert matches_res.status_code == 200, matches_res.text
    assert matches_res.json()[0]["property_name"] == "Miyapur Residency - Flat 204"
    assert matches_res.json()[0]["property_city"] == "Hyderabad"

    del_res = staff_client.delete(f"/api/v1/site-visits/{visit_id}/images/{imgs[0]['id']}")
    assert del_res.status_code == 200, del_res.text

    list_imgs = staff_client.get(f"/api/v1/site-visits/{visit_id}/images")
    assert list_imgs.status_code == 200
    assert len(list_imgs.json()) == 1
