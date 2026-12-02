"""Normalized duplicate detection helpers for Leads and Contacts."""

import re
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.contact import Contact
from app.models.lead import Lead


def normalize_email(email: str | None) -> str | None:
    if not email:
        return None
    cleaned = email.strip().lower()
    return cleaned or None


def normalize_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D+", "", phone)
    if not digits:
        return None
    # Compare last 10 digits when country code is present so +91-9876543210 matches 9876543210
    if len(digits) > 10:
        return digits[-10:]
    return digits


def find_duplicate_lead(
    db: Session,
    tenant_id: UUID,
    email: str | None,
    phone: str | None,
    exclude_id: UUID | None = None,
) -> Lead | None:
    norm_email = normalize_email(email)
    norm_phone = normalize_phone(phone)
    if not norm_email and not norm_phone:
        return None

    base = db.query(Lead).filter(Lead.tenant_id == tenant_id)
    if exclude_id is not None:
        base = base.filter(Lead.id != exclude_id)

    if norm_email:
        match = base.filter(func.lower(func.trim(Lead.email)) == norm_email).first()
        if match:
            return match

    if norm_phone:
        candidates = base.filter(Lead.phone.is_not(None)).all()
        for cand in candidates:
            if normalize_phone(cand.phone) == norm_phone:
                return cand
    return None


def find_duplicate_contact(
    db: Session,
    tenant_id: UUID,
    email: str | None,
    phone: str | None,
    exclude_id: UUID | None = None,
) -> Contact | None:
    norm_email = normalize_email(email)
    norm_phone = normalize_phone(phone)
    if not norm_email and not norm_phone:
        return None

    base = db.query(Contact).filter(Contact.tenant_id == tenant_id)
    if exclude_id is not None:
        base = base.filter(Contact.id != exclude_id)

    if norm_email:
        match = base.filter(func.lower(func.trim(Contact.email)) == norm_email).first()
        if match:
            return match

    if norm_phone:
        candidates = base.filter(Contact.phone.is_not(None)).all()
        for cand in candidates:
            if normalize_phone(cand.phone) == norm_phone:
                return cand
    return None


def build_duplicate_detail(entity_type: str, match) -> dict:
    is_lead = entity_type.lower() == "lead"
    return {
        "code": "DUPLICATE_LEAD" if is_lead else "DUPLICATE_CONTACT",
        "message": (
            f"A {entity_type.lower()} with matching email or phone already exists "
            f"({match.full_name})."
        ),
        "matching_record": {
            "id": str(match.id),
            "full_name": match.full_name,
            "email": match.email,
            "phone": match.phone,
            "status": getattr(match, "status", None),
        },
        "suggested_action": "merge_or_link",
        "override_allowed": True,
    }
