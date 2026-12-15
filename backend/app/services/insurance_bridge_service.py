"""Core CRM <-> Health Insurance bridge service (Day 2 Checkpoint 2.3a)."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.contact import Contact
from app.models.insurance import InsCustomer, InsLead
from app.services.audit_service import log_audit


def bridge_converted_lead_to_insurance_customer(
    db: Session,
    *,
    tenant_id: UUID,
    user_id: UUID | None,
    contact: Contact,
    account_id: UUID | None,
    deal_id: UUID | None,
    core_lead_id: UUID | None,
) -> tuple[InsCustomer, bool]:
    """Idempotently link or create an InsCustomer from a converted core Lead/Contact.

    Runs inside the caller's transaction (no commit). Never logs PAN, Aadhaar, phone, or medical details.
    """
    cust = (
        db.query(InsCustomer)
        .filter(InsCustomer.tenant_id == tenant_id, InsCustomer.contact_id == contact.id)
        .first()
    )
    if cust is None and contact.phone:
        cust = (
            db.query(InsCustomer)
            .filter(InsCustomer.tenant_id == tenant_id, InsCustomer.phone == contact.phone.strip())
            .first()
        )
    if cust is None and contact.email:
        cust = (
            db.query(InsCustomer)
            .filter(
                InsCustomer.tenant_id == tenant_id,
                func.lower(InsCustomer.email) == contact.email.strip().lower(),
            )
            .first()
        )

    created = False
    if cust is None:
        cust = InsCustomer(
            tenant_id=tenant_id,
            contact_id=contact.id,
            account_id=account_id,
            deal_id=deal_id,
            core_lead_id=core_lead_id,
            full_name=contact.full_name,
            phone=contact.phone.strip() if contact.phone else None,
            email=contact.email.strip() if contact.email else None,
            source_user_id=user_id,
            kyc_status="pending",
        )
        db.add(cust)
        db.flush()
        created = True
        log_audit(
            db,
            tenant_id,
            user_id,
            "CREATE",
            "ins_customers",
            cust.id,
            "Created insurance customer from converted core lead.",
        )
    else:
        changed = False
        if cust.contact_id is None:
            cust.contact_id = contact.id
            changed = True
        if account_id is not None and cust.account_id is None:
            cust.account_id = account_id
            changed = True
        if deal_id is not None and cust.deal_id is None:
            cust.deal_id = deal_id
            changed = True
        if core_lead_id is not None and cust.core_lead_id is None:
            cust.core_lead_id = core_lead_id
            changed = True
        if changed:
            cust.updated_at = utcnow_naive()
            db.flush()
            log_audit(
                db,
                tenant_id,
                user_id,
                "UPDATE",
                "ins_customers",
                cust.id,
                "Linked insurance customer to converted core lead.",
            )

    if core_lead_id is not None:
        ins_leads = (
            db.query(InsLead)
            .filter(InsLead.tenant_id == tenant_id, InsLead.core_lead_id == core_lead_id)
            .all()
        )
        for il in ins_leads:
            if il.contact_id is None:
                il.contact_id = contact.id
            if account_id is not None and il.account_id is None:
                il.account_id = account_id
            if deal_id is not None and il.deal_id is None:
                il.deal_id = deal_id
            if il.customer_id is None:
                il.customer_id = cust.id
            il.updated_at = utcnow_naive()
        if ins_leads:
            db.flush()

    return cust, created
