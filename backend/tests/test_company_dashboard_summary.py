"""Agency Collaboration overview cards: every number comes from this company's own records.

Drives the real agency and company endpoints, then reads the same summary endpoints the dashboard
polls, so each card is checked after the event that is supposed to change it.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from tests.test_agency_buyer_contact_portal_flow import _approve, _new_lead, _sale_request
from tests.test_all_phases_1_to_14_endpoints import _bootstrap_active_connection_http, _make_property


def _summary(company) -> dict:
    res = company.get("/api/v1/company-dashboard/summary")
    assert res.status_code == 200, res.text
    return res.json()


def _queue(company) -> dict:
    return _summary(company)["operations_queue"]


def _commission(db, tenant_id, agency_id, *, status: str, payer: str, net: str):
    from app.models.finance_portals import AgencyCommissionEntry

    row = AgencyCommissionEntry(
        id=uuid.uuid4(), company_tenant_id=tenant_id, agency_id=agency_id, transaction_type="Sale",
        transaction_value=Decimal("8000000.00"), commission_structure="percentage",
        commission_rate_or_value=Decimal("2.00"), gross_commission=Decimal(net), net_payable=Decimal(net),
        payer=payer, status=status,
    )
    db.add(row)
    return row


def test_agency_and_inventory_cards(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    ctx = _bootstrap_active_connection_http(db_session, api_client_factory, seed_world, email_prefix="cards")
    company = ctx["company_client"]

    s = _summary(company)
    assert s["agencies"] == {"active": 1, "pending": 0, "suspended": 0, "terminated": 0}
    assert s["inventory"]["total"] == 3 and s["inventory"]["available"] == 3

    # Property statuses move between the inventory buckets; nothing is counted in two of them.
    sale, rent, lease = ctx["sale_prop"], ctx["rent_prop"], ctx["lease_prop"]
    sale.status, rent.status, lease.status = "Booked", "Reserved", "Sold"
    extra = _make_property(db_session, t1["tenant"].id, "Cards Extra Rent", "Rent")
    extra.status = "Rented"
    db_session.commit()
    inv = _summary(company)["inventory"]
    assert inv["total"] == 4 and inv["available"] == 0
    assert (inv["reserved"], inv["booked"], inv["sold"], inv["rented_or_leased"]) == (1, 1, 1, 1)
    assert inv["booked_or_sold"] == 2
    assert inv["available"] + inv["reserved"] + inv["booked"] + inv["sold"] + inv["rented_or_leased"] == inv["total"]


def test_other_tenants_do_not_leak_into_the_cards(db_session, seed_world, api_client_factory):
    t2 = seed_world["t2"]
    t2["tenant"].business_type = "real_estate_company"
    db_session.commit()
    ctx = _bootstrap_active_connection_http(db_session, api_client_factory, seed_world, email_prefix="iso")
    other = api_client_factory(staff_ctx=t2["staff_ctx"])

    lead_id = _new_lead(ctx["anon_client"], ctx["agency_headers"], "Iso Lead", f"iso.{uuid.uuid4().hex[:6]}@buyer.in")
    res = _sale_request(ctx["anon_client"], ctx["agency_headers"], ctx["conn_id"], ctx["sale_prop"].id, lead_id,
                        customer_name="Iso Buyer", customer_phone="+91 97000 55566")
    assert res.status_code == 201, res.text

    assert _queue(ctx["company_client"])["pending_agency_booking_requests"] == 1
    other_summary = _summary(other)
    assert other_summary["agencies"]["active"] == 0 and other_summary["inventory"]["total"] == 0
    assert set(other_summary["operations_queue"].values()) == {0}


def test_pending_approvals_follow_the_agency_workflow(db_session, seed_world, api_client_factory):
    ctx = _bootstrap_active_connection_http(db_session, api_client_factory, seed_world, email_prefix="queue")
    company, anon, ah, conn_id = ctx["company_client"], ctx["anon_client"], ctx["agency_headers"], ctx["conn_id"]
    prop = ctx["sale_prop"]
    lead_id = _new_lead(anon, ah, "Queue Lead", f"queue.{uuid.uuid4().hex[:6]}@buyer.in", "+919700011999")

    assert set(_queue(company).values()) == {0}

    # --- Site visit: waiting until the company decides; a rejected (cancelled) one is not waiting.
    start = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=2)
    visit = anon.post("/api/v1/agency/site-visits/request", headers=ah, json={
        "connection_id": conn_id, "property_id": str(prop.id), "agency_lead_id": lead_id,
        "scheduled_start": start.isoformat(), "scheduled_end": (start + timedelta(hours=1)).isoformat(),
    })
    assert visit.status_code == 201, visit.text
    assert _queue(company)["pending_site_visit_approvals"] == 1
    res = company.post(f"/api/v1/company/site-visits/{visit.json()['id']}/decision", json={"decision": "Approve"})
    assert res.status_code == 200, res.text
    assert _queue(company)["pending_site_visit_approvals"] == 0

    # --- Offer: waiting on the company only while it is the agency's offer. A company counteroffer
    #     waits on the agency, so it does not add to the company's pending number.
    offer = anon.post("/api/v1/agency/offers", headers=ah, json={
        "connection_id": conn_id, "property_id": str(prop.id), "agency_lead_id": lead_id,
        "offered_price": "8300000.00", "price_frequency": "One-Time",
    })
    assert offer.status_code == 201, offer.text
    assert _queue(company)["pending_offers"] == 1
    res = company.post(f"/api/v1/company/offers/{offer.json()['id']}/decision", json={
        "decision": "Counteroffer", "counter_price": "8400000.00", "response_notes": "Meet at 84L.",
    })
    assert res.status_code == 200, res.text
    assert _queue(company)["pending_offers"] == 0, "the company's own counteroffer is not awaiting the company"

    second = anon.post("/api/v1/agency/offers", headers=ah, json={
        "connection_id": conn_id, "property_id": str(prop.id), "agency_lead_id": lead_id,
        "offered_price": "8100000.00", "price_frequency": "One-Time",
    })
    assert second.status_code == 201, second.text
    assert _queue(company)["pending_offers"] == 1
    assert company.post(f"/api/v1/company/offers/{second.json()['id']}/decision",
                        json={"decision": "Reject"}).status_code == 200
    assert _queue(company)["pending_offers"] == 0

    # --- Booking request, then the agency's token payment on it.
    req = _sale_request(anon, ah, conn_id, prop.id, lead_id, customer_name="Queue Buyer", customer_phone="+91 97000 77788")
    assert req.status_code == 201, req.text
    request_id = req.json()["id"]
    assert _queue(company)["pending_agency_booking_requests"] == 1
    assert _approve(company, request_id).status_code == 200
    assert _queue(company)["pending_agency_booking_requests"] == 0

    assert anon.post(f"/api/v1/agency/sale-booking-requests/{request_id}/sign-agreement", headers=ah,
                     json={"customer_signed_name": "Queue Buyer"}).status_code == 200
    pay = anon.post(f"/api/v1/agency/sale-booking-requests/{request_id}/payment-evidence", headers=ah, json={
        "amount": "500000.00", "payment_method": "NEFT", "transaction_reference": "UTR-QUEUE-1",
    })
    assert pay.status_code == 201, pay.text
    assert _queue(company)["pending_payment_verifications"] == 1

    # A payment on a booking the company took itself is not an agency approval.
    from app.models.booking import Booking
    from app.models.payment import Payment

    t1 = seed_world["t1"]
    direct = Booking(id=uuid.uuid4(), tenant_id=t1["tenant"].id, property_id=ctx["rent_prop"].id, buyer_name="Walk-in",
                     booking_amount=Decimal("100000.00"), agreed_price=Decimal("1000000.00"), status="Pending")
    db_session.add(direct)
    db_session.add(Payment(id=uuid.uuid4(), tenant_id=t1["tenant"].id, booking_id=direct.id, amount=Decimal("100000.00"),
                           payment_method="UPI", transaction_reference="UTR-DIRECT-1", status="Under Verification"))
    db_session.commit()
    assert _queue(company)["pending_payment_verifications"] == 1

    res = company.post(f"/api/v1/company/payments/{pay.json()['payment_id']}/verify", json={"decision": "Verify"})
    assert res.status_code == 200, res.text
    assert _queue(company)["pending_payment_verifications"] == 0


def test_commission_card_counts_what_the_company_owes(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    ctx = _bootstrap_active_connection_http(db_session, api_client_factory, seed_world, email_prefix="comm")
    company, agency_id = ctx["company_client"], uuid.UUID(ctx["agency_id"])

    empty = company.get("/api/v1/company/commissions/summary").json()
    assert empty["total_entries"] == 0 and empty["payable_total"] == "0.00"

    for status, payer, net in [
        ("Eligible", "company", "100000.00"),
        ("Eligible", "company", "50000.00"),
        ("Approved", "company", "200000.00"),
        ("Paid", "company", "400000.00"),
        ("Reversed", "company", "999999.00"),
        ("Eligible", "split", "10000.00"),
        # The agency's own brokerage from its customer: never owed by the company.
        ("Eligible", "customer", "70000.00"),
        ("Paid", "customer", "30000.00"),
    ]:
        _commission(db_session, t1["tenant"].id, agency_id, status=status, payer=payer, net=net)
    db_session.commit()

    s = company.get("/api/v1/company/commissions/summary").json()
    assert Decimal(s["eligible_total"]) == Decimal("160000.00")
    assert Decimal(s["approved_total"]) == Decimal("200000.00")
    assert Decimal(s["paid_total"]) == Decimal("400000.00")
    assert Decimal(s["payable_total"]) == Decimal("360000.00"), "outstanding = eligible + approved"
    assert s["total_entries"] == 6 and s["customer_side_entries"] == 2
    assert (s["eligible_count"], s["approved_count"], s["paid_count"]) == (3, 1, 1)

    # Approving, then paying, an eligible entry moves it through the totals exactly once.
    from app.models.finance_portals import AgencyCommissionEntry

    eligible = (db_session.query(AgencyCommissionEntry)
                .filter(AgencyCommissionEntry.company_tenant_id == t1["tenant"].id,
                        AgencyCommissionEntry.status == "Eligible", AgencyCommissionEntry.payer == "company",
                        AgencyCommissionEntry.net_payable == Decimal("100000.00")).first())
    res = company.post(f"/api/v1/company/commissions/{eligible.id}/action", json={"action": "Approve"})
    assert res.status_code == 200, res.text
    s = company.get("/api/v1/company/commissions/summary").json()
    assert Decimal(s["payable_total"]) == Decimal("360000.00"), "approving does not change what is outstanding"
    assert Decimal(s["approved_total"]) == Decimal("300000.00")

    res = company.post(f"/api/v1/company/commissions/{eligible.id}/action",
                       json={"action": "MarkPaid", "payout_reference": "PAYOUT-1"})
    assert res.status_code == 200, res.text
    s = company.get("/api/v1/company/commissions/summary").json()
    assert Decimal(s["payable_total"]) == Decimal("260000.00")
    assert Decimal(s["paid_total"]) == Decimal("500000.00")


def test_company_property_offers_list_includes_agency_offers(db_session, seed_world, api_client_factory):
    """The Property Offers tab reads this list; an agency offer must not break it."""
    ctx = _bootstrap_active_connection_http(db_session, api_client_factory, seed_world, email_prefix="offerlist")
    company, anon, ah = ctx["company_client"], ctx["anon_client"], ctx["agency_headers"]
    lead_id = _new_lead(anon, ah, "Offer Lead", f"offer.{uuid.uuid4().hex[:6]}@buyer.in")
    offer = anon.post("/api/v1/agency/offers", headers=ah, json={
        "connection_id": ctx["conn_id"], "property_id": str(ctx["sale_prop"].id), "agency_lead_id": lead_id,
        "offered_price": "8300000.00", "price_frequency": "One-Time",
    })
    assert offer.status_code == 201, offer.text

    res = company.get("/api/v1/property-offers/")
    assert res.status_code == 200, res.text
    row = next(r for r in res.json() if r["id"] == offer.json()["id"])
    assert row["status"] == "Pending" and row["submitted_by_side"] == "agency"
    assert row["property_id"] == str(ctx["sale_prop"].id) and row["customer_name"] == "Offer Lead"
    assert row["source_agency_id"] == ctx["agency_id"]
