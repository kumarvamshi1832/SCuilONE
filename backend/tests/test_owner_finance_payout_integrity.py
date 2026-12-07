"""Owner payout integrity: the payout amount must come from an authoritative, tenant-owned, Verified Rent payment.

Covers: tenant ownership of every referenced record, Verified/Rent-only payments, agreement <-> payment <-> mandate
<-> property linkage, duplicate-payout prevention (sequential, simulated concurrent writer, row locking), mandate
validity window, trusted Decimal calculation, deduction validation, Option A / Option B, paid-agency tenants and
cross-tenant isolation.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Query

from app.models.finance_portals import OwnerAgencyMandate, OwnerPayoutLedger, PropertyOwner
from app.models.property import Property
from app.models.rental import RentalAgreement, RentalPayment
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole
from app.schemas.finance_portals import OwnerPayoutRecordIn
from app.services.finance_portals import record_owner_payout_from_collection

PAYOUTS = "/api/v1/owner-payouts"


def _make_world(
    db,
    tenant,
    *,
    fee_type: str = "percentage",
    fee_value: str = "8.00",
    authority: str = "authorized_collection",
    amount: str = "19000.00",
    payment_status: str = "Verified",
    payment_type: str = "Rent",
    payment_date: date | None = None,
    starts_at: date | None = None,
    expires_at: date | None = None,
    mandate_status: str = "Active",
    agreement_status: str = "Active",
    with_payment: bool = True,
) -> SimpleNamespace:
    prop = Property(
        id=uuid.uuid4(), tenant_id=tenant.id, name=f"Payout Flat {uuid.uuid4().hex[:5]}", property_type="Apartment",
        listing_type="Rent", address="1 Payout Road", city="Hyderabad", state="Telangana", country="India",
        bedrooms=2, area=900.0, price=Decimal("19000.00"), status="Available",
    )
    owner = PropertyOwner(
        id=uuid.uuid4(), tenant_id=tenant.id, full_name="Payout Owner",
        email=f"owner.{uuid.uuid4().hex[:8]}@landlord-payout.com", status="Active",
    )
    db.add_all([prop, owner])
    db.flush()
    mandate = OwnerAgencyMandate(
        id=uuid.uuid4(), tenant_id=tenant.id, owner_id=owner.id, property_id=prop.id,
        management_fee_type=fee_type, management_fee_value=Decimal(fee_value), collection_authority=authority,
        starts_at=starts_at, expires_at=expires_at, status=mandate_status,
    )
    agreement = RentalAgreement(
        id=uuid.uuid4(), tenant_id=tenant.id, property_id=prop.id, agreement_type="Rent", status=agreement_status,
        customer_name="Payout Tenant", rent_amount=Decimal(amount), deposit_amount=Decimal("38000.00"),
        agreement_start=date.today() - timedelta(days=60), agreement_end=date.today() + timedelta(days=300),
        lock_in_months=3, notice_period_days=30, due_day=5,
    )
    db.add_all([mandate, agreement])
    db.flush()
    payment = None
    if with_payment:
        payment = _add_payment(db, tenant, agreement, amount=amount, status=payment_status, ptype=payment_type, paid_on=payment_date)
    return SimpleNamespace(prop=prop, owner=owner, mandate=mandate, agreement=agreement, payment=payment)


def _add_payment(db, tenant, agreement, *, amount="19000.00", status="Verified", ptype="Rent", paid_on=None) -> RentalPayment:
    payment = RentalPayment(
        id=uuid.uuid4(), tenant_id=tenant.id, agreement_id=agreement.id, payment_type=ptype, amount=Decimal(amount),
        payment_method="UPI", status=status, payment_date=paid_on or date.today(),
    )
    db.add(payment)
    db.flush()
    return payment


def _payload(world, **overrides) -> dict:
    body = {"mandate_id": str(world.mandate.id), "rental_agreement_id": str(world.agreement.id)}
    body.update(overrides)
    return body


def _ledgers(db, tenant_id) -> list[OwnerPayoutLedger]:
    db.expire_all()
    return db.query(OwnerPayoutLedger).filter(OwnerPayoutLedger.tenant_id == tenant_id).all()


@pytest.fixture
def t1(seed_world):
    return seed_world["t1"]


@pytest.fixture
def client(api_client_factory, t1):
    return api_client_factory(staff_ctx=t1["staff_ctx"])


# --------------------------------------------------------------------------------------------------------------------
# Happy path and trusted amounts
# --------------------------------------------------------------------------------------------------------------------

def test_amount_comes_from_the_verified_payment_not_from_the_client(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], amount="19000.00")
    db_session.commit()

    res = client.post(PAYOUTS, json=_payload(w))  # no rent_collected, no rental_payment_id -> auto-resolved
    assert res.status_code == 201, res.text
    body = res.json()
    assert Decimal(body["rent_collected"]) == Decimal("19000.00")
    assert Decimal(body["management_fee"]) == Decimal("1520.00")
    assert Decimal(body["net_owner_payout"]) == Decimal("17480.00")
    [ledger] = _ledgers(db_session, t1["tenant"].id)
    assert ledger.rental_payment_id == w.payment.id


def test_matching_client_amount_is_accepted_and_mismatch_is_rejected(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], amount="19000.00")
    db_session.commit()

    bad = client.post(PAYOUTS, json=_payload(w, rent_collected="25000.00"))
    assert bad.status_code == 422, bad.text
    assert "does not match" in bad.json()["detail"]
    assert _ledgers(db_session, t1["tenant"].id) == []

    ok = client.post(PAYOUTS, json=_payload(w, rent_collected="19000.00", rental_payment_id=str(w.payment.id)))
    assert ok.status_code == 201, ok.text


def test_decimal_math_is_exact_and_uses_half_up_rounding(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], amount="33333.33", fee_value="7.50")
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w, commission_deduction="100.10", approved_expenses="50.05"))
    assert res.status_code == 201, res.text
    body = res.json()
    assert Decimal(body["rent_collected"]) == Decimal("33333.33")
    assert Decimal(body["management_fee"]) == Decimal("2500.00")  # 33333.33 * 7.5% = 2499.99975 -> 2500.00
    assert Decimal(body["net_owner_payout"]) == Decimal("30683.18")  # 33333.33 - 2500.00 - 100.10 - 50.05


def test_fixed_fee_and_option_b_direct_to_owner(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], fee_type="fixed", fee_value="1500.00", authority="direct_to_owner")
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w))
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "Reconciled" and body["collection_mode"] == "direct_to_owner"
    assert Decimal(body["net_owner_payout"]) == Decimal("0.00")
    assert Decimal(body["management_fee_receivable"]) == Decimal("1500.00")


# --------------------------------------------------------------------------------------------------------------------
# Payment eligibility
# --------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("bad_status", ["Pending", "Under Verification", "Rejected", "Failed"])
def test_only_verified_payments_can_be_paid_out(bad_status, db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], payment_status=bad_status)
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w, rental_payment_id=str(w.payment.id)))
    assert res.status_code == 409, res.text
    assert _ledgers(db_session, t1["tenant"].id) == []


@pytest.mark.parametrize("bad_type", ["Deposit", "Maintenance", "Other"])
def test_deposits_and_non_rent_payments_are_never_owner_revenue(bad_type, db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], payment_type=bad_type)
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w, rental_payment_id=str(w.payment.id)))
    assert res.status_code == 409, res.text
    assert _ledgers(db_session, t1["tenant"].id) == []


def test_payment_from_a_different_agreement_is_rejected(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"])
    other = _make_world(db_session, t1["tenant"], amount="50000.00")
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w, rental_payment_id=str(other.payment.id)))
    assert res.status_code == 409, res.text
    assert "does not belong" in res.json()["detail"]


@pytest.mark.parametrize("bad_status", ["Draft", "Pending Signature", "Cancelled"])
def test_agreements_that_never_took_effect_are_rejected(bad_status, db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], agreement_status=bad_status)
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w))
    assert res.status_code == 409, res.text


@pytest.mark.parametrize("ok_status", ["Active", "Expired", "Terminated", "Completed"])
def test_collected_rent_can_still_be_reconciled_after_an_agreement_ends(ok_status, db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], agreement_status=ok_status)
    db_session.commit()
    assert client.post(PAYOUTS, json=_payload(w)).status_code == 201


# --------------------------------------------------------------------------------------------------------------------
# Mandate <-> agreement <-> property consistency and mandate state
# --------------------------------------------------------------------------------------------------------------------

def test_mandate_property_must_match_agreement_property(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"])
    other = _make_world(db_session, t1["tenant"])  # a different property with its own mandate
    db_session.commit()
    res = client.post(PAYOUTS, json={"mandate_id": str(other.mandate.id), "rental_agreement_id": str(w.agreement.id)})
    assert res.status_code == 409, res.text
    assert "property" in res.json()["detail"].lower()
    assert _ledgers(db_session, t1["tenant"].id) == []


def test_agreement_linked_to_another_mandate_is_rejected(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"])
    other = _make_world(db_session, t1["tenant"])
    w.agreement.owner_mandate_id = other.mandate.id
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w))
    assert res.status_code == 409, res.text
    assert "different owner mandate" in res.json()["detail"]


def test_agreement_linked_to_the_same_mandate_is_accepted(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"])
    w.agreement.owner_mandate_id = w.mandate.id
    db_session.commit()
    assert client.post(PAYOUTS, json=_payload(w)).status_code == 201


@pytest.mark.parametrize("state", ["Pending Owner Approval", "Draft", "Suspended", "Terminated"])
def test_mandate_must_be_active(state, db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], mandate_status=state)
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w))
    assert res.status_code == 409, res.text


def test_mandate_validity_window_is_enforced_on_the_collection_date(db_session, t1, client):
    today = date.today()
    before = _make_world(db_session, t1["tenant"], starts_at=today + timedelta(days=10))
    after = _make_world(db_session, t1["tenant"], expires_at=today - timedelta(days=10))
    inside = _make_world(db_session, t1["tenant"], starts_at=today - timedelta(days=30), expires_at=today + timedelta(days=30))
    db_session.commit()

    res = client.post(PAYOUTS, json=_payload(before))
    assert res.status_code == 409 and "before the mandate start" in res.json()["detail"], res.text
    res = client.post(PAYOUTS, json=_payload(after))
    assert res.status_code == 409 and "after the mandate expiry" in res.json()["detail"], res.text
    assert client.post(PAYOUTS, json=_payload(inside)).status_code == 201


def test_late_reconciliation_uses_the_payment_date_not_today(db_session, t1, client):
    """Rent collected while the mandate was valid can still be reconciled after the mandate has since expired."""
    today = date.today()
    w = _make_world(
        db_session, t1["tenant"], starts_at=today - timedelta(days=90), expires_at=today - timedelta(days=5),
        payment_date=today - timedelta(days=20),
    )
    db_session.commit()
    assert client.post(PAYOUTS, json=_payload(w)).status_code == 201


# --------------------------------------------------------------------------------------------------------------------
# Duplicate prevention and concurrency
# --------------------------------------------------------------------------------------------------------------------

def test_same_payment_cannot_be_paid_out_twice(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"])
    db_session.commit()
    pid = str(w.payment.id)

    assert client.post(PAYOUTS, json=_payload(w, rental_payment_id=pid)).status_code == 201
    again = client.post(PAYOUTS, json=_payload(w, rental_payment_id=pid))
    assert again.status_code == 409, again.text
    assert "already been recorded" in again.json()["detail"]
    # Omitting the id cannot be used to sneak around the duplicate check either.
    sneaky = client.post(PAYOUTS, json=_payload(w))
    assert sneaky.status_code == 409, sneaky.text
    assert len(_ledgers(db_session, t1["tenant"].id)) == 1


def test_a_cancelled_payout_frees_the_payment_for_reconciliation(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"])
    db_session.commit()
    first = client.post(PAYOUTS, json=_payload(w))
    assert first.status_code == 201
    ledger = db_session.get(OwnerPayoutLedger, uuid.UUID(first.json()["id"]))
    ledger.status = "Cancelled"
    db_session.commit()
    assert client.post(PAYOUTS, json=_payload(w)).status_code == 201


def test_different_payments_of_one_agreement_each_get_one_payout(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"])
    second = _add_payment(db_session, t1["tenant"], w.agreement, amount="19000.00", paid_on=date.today() - timedelta(days=30))
    db_session.commit()
    assert client.post(PAYOUTS, json=_payload(w, rental_payment_id=str(w.payment.id))).status_code == 201
    assert client.post(PAYOUTS, json=_payload(w, rental_payment_id=str(second.id))).status_code == 201
    assert len(_ledgers(db_session, t1["tenant"].id)) == 2


def test_auto_resolve_requires_exactly_one_eligible_payment(db_session, t1, client):
    tenant = t1["tenant"]
    none_eligible = _make_world(db_session, tenant, with_payment=False)
    pending_only = _make_world(db_session, tenant, payment_status="Pending")
    many = _make_world(db_session, tenant)
    extra = _add_payment(db_session, tenant, many.agreement, amount="19000.00", paid_on=date.today() - timedelta(days=30))
    one_left = _make_world(db_session, tenant)
    _add_payment(db_session, tenant, one_left.agreement, amount="21000.00", paid_on=date.today() - timedelta(days=30))
    db_session.commit()

    res = client.post(PAYOUTS, json=_payload(none_eligible))
    assert res.status_code == 409, res.text
    res = client.post(PAYOUTS, json=_payload(pending_only))
    assert res.status_code == 409, res.text

    res = client.post(PAYOUTS, json=_payload(many))
    assert res.status_code == 422, res.text
    assert str(many.payment.id) in res.json()["detail"] and str(extra.id) in res.json()["detail"]

    # Reconcile one payment explicitly -> the other becomes the single remaining candidate and is auto-resolved.
    assert client.post(PAYOUTS, json=_payload(one_left, rental_payment_id=str(one_left.payment.id))).status_code == 201
    res = client.post(PAYOUTS, json=_payload(one_left))
    assert res.status_code == 201, res.text
    assert Decimal(res.json()["rent_collected"]) == Decimal("21000.00")


def test_a_concurrent_writer_committing_while_we_wait_for_the_lock_is_detected(db_session, t1, client, monkeypatch):
    """Simulates the race: another request records the payout for the same payment between our first read and the
    moment we obtain the row lock. The duplicate check runs after the lock, so it must see that ledger and refuse."""
    w = _make_world(db_session, t1["tenant"])
    db_session.commit()
    original = Query.with_for_update
    state = {"fired": False}

    def racing_with_for_update(self, *args, **kwargs):
        entity = self.column_descriptions[0].get("entity")
        if entity is RentalPayment and not state["fired"]:
            state["fired"] = True
            db_session.add(
                OwnerPayoutLedger(
                    tenant_id=t1["tenant"].id, owner_id=w.owner.id, mandate_id=w.mandate.id,
                    rental_agreement_id=w.agreement.id, rental_payment_id=w.payment.id,
                    collection_mode="authorized_collection", rent_collected=Decimal("19000.00"),
                    net_owner_payout=Decimal("17480.00"), status="Pending",
                )
            )
            db_session.flush()
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Query, "with_for_update", racing_with_for_update)

    explicit = client.post(PAYOUTS, json=_payload(w, rental_payment_id=str(w.payment.id)))
    assert state["fired"], "the RentalPayment row lock was never requested"
    assert explicit.status_code == 409, explicit.text
    assert len(_ledgers(db_session, t1["tenant"].id)) == 1

    # Same race on the auto-resolve path: the payment is no longer a candidate, so nothing is created.
    w2 = _make_world(db_session, t1["tenant"])
    db_session.commit()
    state["fired"] = False

    def racing_for_w2(self, *args, **kwargs):
        entity = self.column_descriptions[0].get("entity")
        if entity is RentalPayment and not state["fired"]:
            state["fired"] = True
            db_session.add(
                OwnerPayoutLedger(
                    tenant_id=t1["tenant"].id, owner_id=w2.owner.id, mandate_id=w2.mandate.id,
                    rental_agreement_id=w2.agreement.id, rental_payment_id=w2.payment.id,
                    collection_mode="authorized_collection", rent_collected=Decimal("19000.00"),
                    net_owner_payout=Decimal("17480.00"), status="Pending",
                )
            )
            db_session.flush()
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Query, "with_for_update", racing_for_w2)
    auto = client.post(PAYOUTS, json=_payload(w2))
    assert state["fired"] and auto.status_code == 409, auto.text
    assert len(_ledgers(db_session, t1["tenant"].id)) == 2  # only the two simulated "other writer" rows


def test_payout_recording_row_locks_the_agreement_and_the_payment(db_session, t1, client, monkeypatch):
    w = _make_world(db_session, t1["tenant"])
    db_session.commit()
    locked: list[type] = []
    original = Query.with_for_update

    def spy(self, *args, **kwargs):
        locked.append(self.column_descriptions[0].get("entity"))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Query, "with_for_update", spy)
    assert client.post(PAYOUTS, json=_payload(w, rental_payment_id=str(w.payment.id))).status_code == 201
    assert RentalAgreement in locked and RentalPayment in locked, f"locked entities: {locked}"
    assert locked.index(RentalAgreement) < locked.index(RentalPayment), "agreement must be locked before the payment"


# --------------------------------------------------------------------------------------------------------------------
# Deductions
# --------------------------------------------------------------------------------------------------------------------

def test_deductions_exceeding_the_collected_rent_are_rejected_not_clamped(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], amount="19000.00")  # fee 1520.00
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w, approved_expenses="17481.00"))  # 1520 + 17481 = 19001 > 19000
    assert res.status_code == 422, res.text
    assert "exceed" in res.json()["detail"]
    assert _ledgers(db_session, t1["tenant"].id) == []


def test_deductions_equal_to_the_rent_leave_a_zero_payout(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], amount="19000.00")
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w, approved_expenses="17480.00"))  # 1520 + 17480 = 19000
    assert res.status_code == 201, res.text
    assert Decimal(res.json()["net_owner_payout"]) == Decimal("0.00")


def test_fixed_management_fee_larger_than_the_rent_is_rejected(db_session, t1, client):
    w = _make_world(db_session, t1["tenant"], fee_type="fixed", fee_value="25000.00", amount="19000.00")
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w))
    assert res.status_code == 422, res.text


@pytest.mark.parametrize("field", ["commission_deduction", "approved_expenses"])
def test_negative_deductions_are_rejected_over_http(field, db_session, t1, client):
    w = _make_world(db_session, t1["tenant"])
    db_session.commit()
    res = client.post(PAYOUTS, json=_payload(w, **{field: "-1.00"}))
    assert res.status_code == 422, res.text
    assert _ledgers(db_session, t1["tenant"].id) == []


@pytest.mark.parametrize("bad", [Decimal("-0.01"), Decimal("NaN"), Decimal("Infinity")])
@pytest.mark.parametrize("field", ["commission_deduction", "approved_expenses"])
def test_service_itself_rejects_negative_or_non_finite_deductions(field, bad, db_session, t1):
    """Defence in depth: even if schema validation were bypassed, the service validates the amounts."""
    w = _make_world(db_session, t1["tenant"])
    db_session.commit()
    payload = OwnerPayoutRecordIn.model_construct(
        mandate_id=w.mandate.id, rental_agreement_id=w.agreement.id, rental_payment_id=None, rent_collected=None,
        commission_deduction=Decimal("0.00"), approved_expenses=Decimal("0.00"), notes=None,
    )
    setattr(payload, field, bad)
    with pytest.raises(HTTPException) as exc:
        record_owner_payout_from_collection(db_session, t1["tenant"].id, payload)
    assert exc.value.status_code == 422
    assert _ledgers(db_session, t1["tenant"].id) == []


# --------------------------------------------------------------------------------------------------------------------
# Tenant isolation
# --------------------------------------------------------------------------------------------------------------------

def test_other_tenants_records_are_never_visible_or_usable(db_session, seed_world, api_client_factory):
    t1, t2 = seed_world["t1"], seed_world["t2"]
    mine = _make_world(db_session, t1["tenant"])
    theirs = _make_world(db_session, t2["tenant"])
    db_session.commit()
    t1_client = api_client_factory(staff_ctx=t1["staff_ctx"])

    # Foreign mandate / agreement / payment ids all look like "not found" (404), never 409/403.
    res = t1_client.post(PAYOUTS, json={"mandate_id": str(theirs.mandate.id), "rental_agreement_id": str(mine.agreement.id)})
    assert res.status_code == 404, res.text
    res = t1_client.post(PAYOUTS, json={"mandate_id": str(mine.mandate.id), "rental_agreement_id": str(theirs.agreement.id)})
    assert res.status_code == 404, res.text
    res = t1_client.post(PAYOUTS, json=_payload(mine, rental_payment_id=str(theirs.payment.id)))
    assert res.status_code == 404, res.text
    assert _ledgers(db_session, t1["tenant"].id) == [] and _ledgers(db_session, t2["tenant"].id) == []

    # Each tenant can still pay out its own record, and mark-paid cannot cross tenants.
    ok = t1_client.post(PAYOUTS, json=_payload(mine))
    assert ok.status_code == 201, ok.text
    t2_client = api_client_factory(staff_ctx=t2["staff_ctx"])
    cross = t2_client.post(f"{PAYOUTS}/{ok.json()['id']}/mark-paid", json={"bank_transfer_reference": "IMPS-CROSS-0001"})
    assert cross.status_code == 404, cross.text
    own = t1_client.post(f"{PAYOUTS}/{ok.json()['id']}/mark-paid", json={"bank_transfer_reference": "IMPS-OWN-0001"})
    assert own.status_code == 200 and own.json()["status"] == "Paid"


def test_mark_paid_cannot_be_repeated_or_used_for_direct_to_owner(db_session, t1, client):
    a = _make_world(db_session, t1["tenant"])
    b = _make_world(db_session, t1["tenant"], authority="direct_to_owner")
    db_session.commit()
    ledger_a = client.post(PAYOUTS, json=_payload(a)).json()["id"]
    ledger_b = client.post(PAYOUTS, json=_payload(b)).json()["id"]

    assert client.post(f"{PAYOUTS}/{ledger_a}/mark-paid", json={"bank_transfer_reference": "IMPS-A-0001"}).status_code == 200
    assert client.post(f"{PAYOUTS}/{ledger_a}/mark-paid", json={"bank_transfer_reference": "IMPS-A-0002"}).status_code == 409
    assert client.post(f"{PAYOUTS}/{ledger_b}/mark-paid", json={"bank_transfer_reference": "IMPS-B-0001"}).status_code == 409


# --------------------------------------------------------------------------------------------------------------------
# Paid agencies keep the workflow
# --------------------------------------------------------------------------------------------------------------------

def test_paid_agency_tenant_runs_the_full_owner_finance_workflow(db_session, seed_world, api_client_factory):
    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    agency = Tenant(id=uuid.uuid4(), name="Paid Payout Agency", industry="Real Estate", business_type="real_estate_agency", status="Active")
    db_session.add(agency)
    db_session.flush()
    staff = User(
        id=uuid.uuid4(), tenant_id=agency.id, full_name="Agency Owner", email=f"agency.{uuid.uuid4().hex[:8]}@paid-agency.com",
        password="hashed_password_placeholder", status="Active",
    )
    db_session.add(staff)
    db_session.flush()
    db_session.add(UserRole(user_id=staff.id, role_id=owner_role.id))
    prop = Property(
        id=uuid.uuid4(), tenant_id=agency.id, name="Agency Managed Flat", property_type="Apartment", listing_type="Rent",
        address="9 Agency Lane", city="Hyderabad", state="Telangana", country="India", bedrooms=2, area=800.0,
        price=Decimal("20000.00"), status="Available",
    )
    db_session.add(prop)
    db_session.commit()
    api = api_client_factory(staff_ctx={"tenant_id": str(agency.id), "user_id": str(staff.id), "email": staff.email, "roles": ["Tenant Owner"]})

    res = api.post("/api/v1/property-owners", json={"full_name": "Agency Landlord", "email": f"ll.{uuid.uuid4().hex[:8]}@landlord.com"})
    assert res.status_code == 201, res.text
    owner_id = res.json()["id"]
    res = api.post("/api/v1/owner-mandates", json={"owner_id": owner_id, "property_id": str(prop.id), "management_fee_value": "10.00"})
    assert res.status_code == 201, res.text
    mandate = db_session.get(OwnerAgencyMandate, uuid.UUID(res.json()["id"]))
    mandate.status = "Active"  # the owner approves through the owner portal; covered by the bundle-3 endpoint test
    agreement = RentalAgreement(
        id=uuid.uuid4(), tenant_id=agency.id, property_id=prop.id, agreement_type="Rent", status="Active",
        customer_name="Agency Tenant", rent_amount=Decimal("20000.00"), deposit_amount=Decimal("40000.00"),
        agreement_start=date.today() - timedelta(days=30), lock_in_months=3, notice_period_days=30, due_day=5,
    )
    db_session.add(agreement)
    db_session.flush()
    _add_payment(db_session, agency, agreement, amount="20000.00")
    db_session.commit()

    res = api.post(PAYOUTS, json={"mandate_id": str(mandate.id), "rental_agreement_id": str(agreement.id)})
    assert res.status_code == 201, res.text
    assert Decimal(res.json()["management_fee"]) == Decimal("2000.00")
    assert Decimal(res.json()["net_owner_payout"]) == Decimal("18000.00")
    paid = api.post(f"{PAYOUTS}/{res.json()['id']}/mark-paid", json={"bank_transfer_reference": "IMPS-AGENCY-0001"})
    assert paid.status_code == 200 and paid.json()["status"] == "Paid"
