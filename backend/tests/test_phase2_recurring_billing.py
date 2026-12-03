"""Phase 2 tests: Recurring billing worker job for Monthly Retainers and AMCs.

Tests fake dates: monthly, quarterly, annual, double-run idempotency, month-end clamping
(Jan 31 -> Feb 28 / Feb 29), end_date stop, terminated contract skip, dry_run,
and auto_send_recurring_invoices ON vs OFF.
"""

import uuid
from datetime import date
from decimal import Decimal

from app.core.security import hash_password
from app.models.account import Account
from app.models.contact import Contact
from app.models.industry_pack import IndustryPack
from app.models.software_contract import SoftwareContract
from app.models.software_crm_lifecycle import SoftwareAMC
from app.models.software_estimate import SoftwareEstimate
from app.models.software_invoice import SoftwareInvoice
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.services.recurring_billing_service import (
    advance_billing_date,
    software_recurring_billing_job,
)


def _seed_recurring_tenant(db, *, auto_send_setting: bool = False):
    tenant = Tenant(
        id=uuid.uuid4(),
        name=f"Rec Co {uuid.uuid4().hex[:5]}",
        industry="Software Services",
        status="Active",
    )
    db.add(tenant)
    db.flush()

    pack = db.query(IndustryPack).filter(IndustryPack.pack_key == "software").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(),
            pack_key="software",
            name="Software Services",
            description="Software Pack",
            version="1.0.0",
            is_active=True,
            default_config={"enabled_modules": ["software_contracts", "software_projects", "software_invoices"]},
        )
        db.add(pack)
        db.flush()

    db.add(
        TenantIndustryConfig(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            industry_pack_id=pack.id,
            overrides={"settings": {"auto_send_recurring_invoices": auto_send_setting}},
        )
    )

    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Finance Owner",
        email=f"rec-{uuid.uuid4().hex[:6]}@example.com",
        password=hash_password("Pass@12345"),
        status="Active",
    )
    db.add(user)
    db.flush()

    acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, name="Retainer Client", status="Active")
    db.add(acct)
    db.flush()

    contact = Contact(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        full_name="Client Contact",
        email=f"rc-{uuid.uuid4().hex[:6]}@example.com",
    )
    db.add(contact)
    db.flush()

    req = SoftwareRequirement(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id,
        account_id=acct.id, contact_id=contact.id,
        title="Recurring Req", description="Support", software_type="Web Application",
        currency="INR", priority="Medium", status="Approved",
    )
    db.add(req)
    db.flush()
    return tenant, user, acct, contact, req


def _make_retainer_contract_and_project(
    db, tenant, user, acct, contact, req,
    *, cycle="Monthly", amount="25000.00", next_date=date(2026, 1, 31),
    end_date=date(2026, 12, 31), status="Signed", auto_send_recurring=False,
):
    est = SoftwareEstimate(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, assigned_to=user.id,
        software_requirement_id=req.id, account_id=acct.id, contact_id=contact.id,
        estimate_number=f"EST-{uuid.uuid4().hex[:5]}", title="Retainer Est",
        billing_type="Monthly Retainer", retainer_amount=Decimal(amount),
        billing_cycle=cycle, unused_hours_policy="Expire",
        subtotal=Decimal(amount), tax_amount=Decimal("0"), total_amount=Decimal(amount),
        status="Accepted",
    )
    db.add(est)
    db.flush()
    con = SoftwareContract(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, assigned_to=user.id,
        software_estimate_id=est.id, account_id=acct.id, contact_id=contact.id,
        contract_number=f"CON-{uuid.uuid4().hex[:5]}", title=f"{cycle} Retainer",
        billing_type="Monthly Retainer", retainer_amount=Decimal(amount),
        billing_cycle=cycle, unused_hours_policy="Expire",
        next_invoice_date=next_date, end_date=end_date,
        auto_send_recurring=auto_send_recurring,
        contract_value=Decimal(amount), currency="INR", status=status,
        scope_of_work="Scope", deliverables="Deliverables",
    )
    db.add(con)
    db.flush()
    proj = SoftwareProject(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id,
        software_contract_id=con.id, project_manager_id=user.id,
        project_number=f"PRJ-{uuid.uuid4().hex[:5]}", name=f"Proj {con.contract_number}",
        scope_of_work="Scope", deliverables="Deliverables", status="Active",
        priority="Medium", budget=Decimal(amount), currency="INR", start_date=date(2026, 1, 1),
    )
    db.add(proj)
    db.commit()
    return con, proj


def test_month_end_date_advancement():
    assert advance_billing_date(date(2026, 1, 31), "Monthly") == date(2026, 2, 28)
    assert advance_billing_date(date(2024, 1, 31), "Monthly") == date(2024, 2, 29)
    assert advance_billing_date(date(2026, 1, 31), "Quarterly") == date(2026, 4, 30)
    assert advance_billing_date(date(2024, 2, 29), "Annual") == date(2025, 2, 28)


def test_recurring_monthly_quarterly_annual_double_run_and_dry_run(db_session):
    tenant, user, acct, contact, req = _seed_recurring_tenant(db_session, auto_send_setting=False)

    con_m, _ = _make_retainer_contract_and_project(
        db_session, tenant, user, acct, contact, req,
        cycle="Monthly", next_date=date(2026, 1, 31), end_date=date(2026, 3, 15),
    )
    con_q, _ = _make_retainer_contract_and_project(
        db_session, tenant, user, acct, contact, req,
        cycle="Quarterly", next_date=date(2026, 1, 1), end_date=date(2026, 12, 31),
    )
    con_a, _ = _make_retainer_contract_and_project(
        db_session, tenant, user, acct, contact, req,
        cycle="Annual", next_date=date(2026, 1, 1), end_date=date(2027, 12, 31),
    )

    # Dry run creates 0 rows
    dry = software_recurring_billing_job(db_session, today=date(2026, 1, 31), dry_run=True)
    assert dry["retainer_invoices_created"] == 3
    assert dry["draft_count"] == 3
    assert db_session.query(SoftwareInvoice).filter(SoftwareInvoice.tenant_id == tenant.id).count() == 0

    # Real run creates 3 Draft invoices
    res1 = software_recurring_billing_job(db_session, today=date(2026, 1, 31), dry_run=False)
    assert res1["retainer_invoices_created"] == 3
    assert res1["draft_count"] == 3
    assert db_session.query(SoftwareInvoice).filter(SoftwareInvoice.tenant_id == tenant.id).count() == 3

    db_session.refresh(con_m)
    db_session.refresh(con_q)
    db_session.refresh(con_a)
    assert con_m.next_invoice_date == date(2026, 2, 28)
    assert con_q.next_invoice_date == date(2026, 4, 1)
    assert con_a.next_invoice_date == date(2027, 1, 1)

    # Double run on same date is completely idempotent (0 new invoices)
    res2 = software_recurring_billing_job(db_session, today=date(2026, 1, 31), dry_run=False)
    assert res2["retainer_invoices_created"] == 0
    assert db_session.query(SoftwareInvoice).filter(SoftwareInvoice.tenant_id == tenant.id).count() == 3

    # Advance to Feb 28: con_m bills Feb 28..Mar 15 and stops (next_invoice_date becomes None because Mar 28 > Mar 15)
    res_feb = software_recurring_billing_job(db_session, today=date(2026, 2, 28), dry_run=False)
    assert res_feb["retainer_invoices_created"] == 1
    db_session.refresh(con_m)
    assert con_m.next_invoice_date is None


def test_recurring_skips_terminated_and_supports_amc_and_auto_send(db_session):
    tenant, user, acct, contact, req = _seed_recurring_tenant(db_session, auto_send_setting=True)

    # Terminated contract must be skipped
    _make_retainer_contract_and_project(
        db_session, tenant, user, acct, contact, req,
        cycle="Monthly", next_date=date(2026, 5, 1), status="Cancelled",
    )

    # Active contract + Active AMC with auto_send ON -> created as Sent
    con_active, proj_active = _make_retainer_contract_and_project(
        db_session, tenant, user, acct, contact, req,
        cycle="Monthly", next_date=date(2026, 6, 1), status="Active",
    )
    amc = SoftwareAMC(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        project_id=proj_active.id,
        contract_id=con_active.id,
        account_id=acct.id,
        contact_id=contact.id,
        amc_number=f"AMC-{uuid.uuid4().hex[:5]}",
        start_date=date(2026, 5, 1),
        end_date=date(2027, 4, 30),
        maintenance_frequency="Quarterly",
        billing_cycle="Quarterly",
        next_invoice_date=date(2026, 5, 1),
        recurring_amount=Decimal("15000.00"),
        contract_amount=Decimal("60000.00"),
        currency="INR",
        status="Active",
        created_by=user.id,
    )
    db_session.add(amc)
    db_session.commit()

    res = software_recurring_billing_job(db_session, today=date(2026, 5, 1), dry_run=False)
    assert res["retainer_invoices_created"] == 0
    assert res["amc_invoices_created"] == 1
    assert res["sent_count"] == 1
    assert res["skipped_ended_or_inactive"] == 1

    inv = db_session.query(SoftwareInvoice).filter(SoftwareInvoice.amc_id == amc.id).first()
    assert inv is not None
    assert inv.status == "Sent"
    assert inv.sent_at is not None
    db_session.refresh(amc)
    assert amc.next_invoice_date == date(2026, 8, 1)
