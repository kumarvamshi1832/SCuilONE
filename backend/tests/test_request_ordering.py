"""Incoming request lists on the tenant dashboard put the most recently received request first.

Each list is filled out of order (and with a tie) on purpose, so a list that merely returns
rows in insertion order, or oldest first, fails.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from tests.test_e2e_real_estate_journeys import _create_property

BASE = datetime(2026, 11, 1, 9, 0, 0)

# Received order, oldest to newest; inserted in a shuffled order below.
AGES_HOURS = {"oldest": 72, "older": 30, "newer": 3, "newest": 0}
INSERT_ORDER = ["newer", "oldest", "newest", "older"]
EXPECTED = ["newest", "newer", "older", "oldest"]


def _at(label: str) -> datetime:
    return BASE - timedelta(hours=AGES_HOURS[label])


def _expected_with_tie(ids: dict[str, uuid.UUID], tie: uuid.UUID) -> list[str]:
    """`tie` shares the newest timestamp; equal timestamps order by id, descending."""
    pair = sorted([str(ids["newest"]), str(tie)], reverse=True)
    return pair + [str(ids[label]) for label in EXPECTED[1:]]


def _property(db: Session, t1, name: str, listing_type: str = "Sale"):
    return _create_property(
        db, t1["tenant"].id, t1["staff"].id, name=name, listing_type=listing_type,
        price=Decimal("5000000.00"), price_frequency="One-time" if listing_type == "Sale" else "Monthly",
    )


def test_customer_booking_requests_newest_first(db_session: Session, seed_world, api_client_factory):
    from app.models.customer_booking_journey import CustomerBookingRequest

    t1 = seed_world["t1"]
    staff = api_client_factory(staff_ctx=t1["staff_ctx"])

    # Only one open request is allowed per property, so each request gets its own property.
    def make(created: datetime) -> uuid.UUID:
        prop = _property(db_session, t1, f"Order Sale {created:%d%H%M}-{uuid.uuid4().hex[:4]}")
        row = CustomerBookingRequest(
            id=uuid.uuid4(), tenant_id=t1["tenant"].id, portal_user_id=uuid.uuid4(),
            buyer_requirement_id=uuid.uuid4(), property_match_id=uuid.uuid4(),
            property_id=prop.id, site_visit_id=uuid.uuid4(), status="Requested",
            created_at=created, updated_at=created,
        )
        db_session.add(row)
        return row.id

    ids = {label: make(_at(label)) for label in INSERT_ORDER}
    tie = make(_at("newest"))
    db_session.commit()

    r = staff.get("/api/v1/customer-booking-workflow/requests")
    assert r.status_code == 200, r.text
    got = [row["id"] for row in r.json()]
    assert got == _expected_with_tie(ids, tie)


def test_rental_booking_requests_newest_first_with_filters(db_session: Session, seed_world, api_client_factory):
    from app.models.rental import RentalBookingRequest

    t1 = seed_world["t1"]
    staff = api_client_factory(staff_ctx=t1["staff_ctx"])

    # Only one open request is allowed per property, so each request gets its own property.
    def make(created: datetime, channel: str = "Portal") -> uuid.UUID:
        prop = _property(db_session, t1, f"Order Rent {created:%d%H%M}-{uuid.uuid4().hex[:4]}", listing_type="Rent")
        row = RentalBookingRequest(
            id=uuid.uuid4(), tenant_id=t1["tenant"].id, property_id=prop.id, booking_type="Rent",
            channel=channel, customer_name="Order Tenant", proposed_rent_amount=Decimal("25000.00"),
            desired_start_date=date(2026, 12, 1), status="Requested",
            # Keep the requests' holds open so listing them does not expire them.
            hold_created_at=datetime.utcnow(), hold_expires_at=datetime.utcnow() + timedelta(days=2),
            created_at=created, updated_at=created,
        )
        db_session.add(row)
        return row.id

    ids = {label: make(_at(label)) for label in INSERT_ORDER}
    tie = make(_at("newest"))
    walk_in = make(_at("older") + timedelta(minutes=5), channel="Walk-in")
    db_session.commit()

    r = staff.get("/api/v1/rentals/booking-requests")
    assert r.status_code == 200, r.text
    got = [row["id"] for row in r.json()]
    expected = _expected_with_tie(ids, tie)
    expected.insert(expected.index(str(ids["older"])), str(walk_in))
    assert got == expected

    # A filter narrows the list but keeps the newest-first order.
    r = staff.get("/api/v1/rentals/booking-requests", params={"channel": "Portal"})
    assert r.status_code == 200, r.text
    assert [row["id"] for row in r.json()] == _expected_with_tie(ids, tie)


def test_site_visit_requests_newest_first_before_pagination(db_session: Session, seed_world, api_client_factory):
    from app.models.site_visit import SiteVisit

    t1 = seed_world["t1"]
    staff = api_client_factory(staff_ctx=t1["staff_ctx"])
    prop = _property(db_session, t1, "Order Visit")

    def make(created: datetime, visit_in_days: int) -> uuid.UUID:
        start = BASE + timedelta(days=visit_in_days)
        row = SiteVisit(
            id=uuid.uuid4(), tenant_id=t1["tenant"].id, property_id=prop.id,
            scheduled_start=start, scheduled_end=start + timedelta(hours=1), status="Requested",
            created_at=created, updated_at=created,
        )
        db_session.add(row)
        return row.id

    # The newest request has the latest visit date, so ordering by visit time would put it last.
    visit_days = {"oldest": 1, "older": 2, "newer": 3, "newest": 9}
    ids = {label: make(_at(label), visit_days[label]) for label in INSERT_ORDER}
    db_session.commit()

    r = staff.get("/api/v1/site-visits/", params={"sort": "newest"})
    assert r.status_code == 200, r.text
    assert [row["id"] for row in r.json()] == [str(ids[label]) for label in EXPECTED]

    # Sorting happens before skip/limit: the first page holds the newest request.
    first_page = staff.get("/api/v1/site-visits/", params={"sort": "newest", "limit": 2})
    assert [row["id"] for row in first_page.json()] == [str(ids["newest"]), str(ids["newer"])]
    second_page = staff.get("/api/v1/site-visits/", params={"sort": "newest", "limit": 2, "skip": 2})
    assert [row["id"] for row in second_page.json()] == [str(ids["older"]), str(ids["oldest"])]

    # Calendars keep the default visit-time order.
    default = staff.get("/api/v1/site-visits/")
    assert [row["id"] for row in default.json()] == [str(ids[label]) for label in ["oldest", "older", "newer", "newest"]]


def test_agency_booking_requests_newest_first(db_session: Session, seed_world):
    from app.models.agency_workflow import AgencySaleBookingRequest
    from app.services.agency_buyer_contacts import list_company_booking_requests

    t1 = seed_world["t1"]
    prop = _property(db_session, t1, "Order Agency")
    agency_id, connection_id = uuid.uuid4(), uuid.uuid4()

    def make(created: datetime, status: str = "Requested") -> uuid.UUID:
        row = AgencySaleBookingRequest(
            id=uuid.uuid4(), company_tenant_id=t1["tenant"].id, property_id=prop.id,
            source_agency_id=agency_id, agency_connection_id=connection_id, agency_lead_id=uuid.uuid4(),
            customer_name="Order Buyer", customer_email="order.buyer@example.com", customer_phone="9876543210",
            proposed_price=Decimal("5000000.00"), booking_amount=Decimal("500000.00"),
            status=status, created_at=created, updated_at=created,
        )
        db_session.add(row)
        return row.id

    ids = {label: make(_at(label)) for label in INSERT_ORDER}
    tie = make(_at("newest"))
    rejected = make(_at("newer") - timedelta(minutes=5), status="Rejected")
    db_session.commit()

    rows = list_company_booking_requests(db_session, t1["tenant"].id)
    got = [row["id"] for row in rows]
    expected = _expected_with_tie(ids, tie)
    expected.insert(expected.index(str(ids["older"])), str(rejected))
    assert got == expected, "every request stays listed, newest first"

    # The status filter keeps the order and leaves the other requests out.
    requested = [row["id"] for row in list_company_booking_requests(db_session, t1["tenant"].id, "Requested")]
    assert requested == _expected_with_tie(ids, tie)
