"""Tests for GET /api/v1/properties/{id}/insights staff workspace summary endpoint."""
from __future__ import annotations

from datetime import timedelta

from app.core.timeutils import utcnow_naive
from app.models.booking import Booking
from app.models.buyer_requirement import BuyerRequirement
from app.models.property import Property
from app.models.property_match import PropertyMatch
from app.models.property_offer import PropertyOffer
from app.models.site_visit import SiteVisit


def test_property_insights_returns_real_matches_visits_bookings_and_offers(
    db_session, seed_world, api_client_factory
):
    t1 = seed_world["t1"]
    tenant_id = t1["tenant"].id
    staff_id = t1["staff"].id
    contact_id = t1["contact"].id

    prop = Property(
        tenant_id=tenant_id,
        created_by=staff_id,
        assigned_to=staff_id,
        name="Miyapur Residency",
        property_type="Apartment",
        listing_type="Sale",
        address="Miyapur Main Road",
        city="Hyderabad",
        state="Telangana",
        country="India",
        price=7500000,
        bedrooms=2,
        area=1250,
        area_unit="sqft",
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
        bedrooms=2,
        min_budget=6000000,
        max_budget=9000000,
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
        status="Matched",
    )
    db_session.add(match)
    db_session.flush()

    start = utcnow_naive() + timedelta(days=1)
    db_session.add(
        SiteVisit(
            tenant_id=tenant_id,
            property_match_id=match.id,
            property_id=prop.id,
            assigned_to=staff_id,
            created_by=staff_id,
            scheduled_start=start,
            scheduled_end=start + timedelta(hours=1),
            status="Scheduled",
        )
    )
    db_session.add(
        PropertyOffer(
            tenant_id=tenant_id,
            property_match_id=match.id,
            property_id=prop.id,
            offered_price=7200000,
            status="Submitted",
            customer_name="Alpha Buyer",
        )
    )
    db_session.add(
        Booking(
            tenant_id=tenant_id,
            property_id=prop.id,
            buyer_requirement_id=req.id,
            created_by=staff_id,
            buyer_name="Alpha Buyer",
            booking_amount=100000,
            agreed_price=7500000,
            status="Pending",
        )
    )
    db_session.commit()

    client = api_client_factory(staff_ctx=t1["staff_ctx"])
    res = client.get(f"/api/v1/properties/{prop.id}/insights")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["property_id"] == str(prop.id)
    assert body["counts"]["matched_buyers"] == 1
    assert body["counts"]["offers_count"] == 1
    assert body["counts"]["site_visits_count"] == 1
    assert body["counts"]["bookings_count"] == 1
    assert len(body["matching_requirements"]) == 1
    assert body["matching_requirements"][0]["fit_score"] == 100
    assert len(body["site_visits"]) == 1
    assert len(body["bookings"]) == 1
    assert len(body["offers"]) == 1
