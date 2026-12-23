"""Shared pytest fixtures for SCuilONE real estate lifecycle E2E and edge-case tests.

Supports PostgreSQL when TEST_DATABASE_URL is set, and falls back to an isolated
SQLite database with PostgreSQL UUID/JSONB type compilation adapters for fast local runs.
"""
from __future__ import annotations

from collections.abc import Iterator

import os
os.environ.setdefault("SCUILONE_DISABLE_LIVE_SMTP", "1")

import os
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(element, compiler, **kw):
    return "JSON"


@compiles(PG_UUID, "sqlite")
def _compile_uuid_sqlite(element, compiler, **kw):
    return "CHAR(36)"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture(scope="function")
def db_engine():
    from app.database.connection import Base
    from app.worker import load_all_models

    load_all_models()
    test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if test_url:
        engine = create_engine(test_url, future=True)
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            dbapi_connection.create_function(
                "btrim",
                1,
                lambda s: s.strip() if s is not None else None,
                deterministic=True,
            )
            cursor.execute("PRAGMA foreign_keys=OFF")
            cursor.close()

    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture(scope="function")
def db_session(db_engine) -> Iterator[Session]:
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=db_engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="function")
def seed_world(db_session: Session):
    """Create two isolated Real Estate Company tenants with active IndustryPack, RBAC permissions, staff, accounts, contacts, leads, and portal users."""
    from app.models.account import Account
    from app.models.contact import Contact
    from app.models.customer_portal import CustomerPortalUser
    from app.models.industry_pack import IndustryPack
    from app.models.lead import Lead
    from app.models.permission import Permission
    from app.models.role import Role
    from app.models.role_permission import RolePermission
    from app.models.tenant import Tenant
    from app.models.user import User
    from app.models.user_role import UserRole

    # Seed active Real Estate IndustryPack so check_module passes naturally
    pack = db_session.query(IndustryPack).filter(IndustryPack.pack_key == "real_estate").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(),
            pack_key="real_estate",
            name="Real Estate",
            description="SCuilONE Real Estate Pack",
            version="1.0.0",
            is_active=True,
            default_config={
                "enabled_modules": [
                    "leads",
                    "contacts",
                    "accounts",
                    "deals",
                    "activities",
                    "properties",
                    "buildings",
                    "real_estate_projects",
                    "buyer_requirements",
                    "property_matches",
                    "site_visits",
                    "bookings",
                    "payments",
                    "rentals",
                ]
            },
        )
        db_session.add(pack)
        db_session.flush()

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    if not owner_role:
        owner_role = Role(id=uuid.uuid4(), name="Tenant Owner")
        db_session.add(owner_role)
    agent_role = db_session.query(Role).filter(Role.name == "Sales Agent").first()
    if not agent_role:
        agent_role = Role(id=uuid.uuid4(), name="Sales Agent")
        db_session.add(agent_role)
    db_session.flush()

    # Seed standard Real Estate permissions and attach to Tenant Owner so permission_checker passes naturally
    perm_names = [
        "booking.create", "booking.view", "booking.update", "booking.delete", "booking.cancel",
        "booking.sale.complete", "booking.payment.create", "booking.payment.view", "booking.payment.verify",
        "payment.create", "payment.view", "payment.update", "payment.verify", "payment.refund",
        "property.create", "property.view", "property.update", "property.delete",
        "buyer_requirement.create", "buyer_requirement.view", "buyer_requirement.update", "buyer_requirement.delete",
        "property_match.create", "property_match.view", "property_match.update",
        "site_visit.create", "site_visit.view", "site_visit.update",
        "offer.create", "offer.view", "offer.update",
        "rental.create", "rental.view", "rental.update", "rental.delete",
        "rental.payment.verify", "rental.settlement.approve",
        "lead.create", "lead.view", "lead.update", "lead.delete",
        "deal.create", "deal.view", "deal.update", "deal.delete",
        "project.create", "project.view", "project.update", "project.delete",
        "building.create", "building.view",
        "software_requirement.view", "software_requirement.create", "software_requirement.update", "software_requirement.delete", "software_estimate.view", "software_estimate.create", "software_estimate.update", "software_estimate.delete", "software_contract.view", "software_contract.create", "software_contract.update", "software_contract.delete", "software_project.view", "software_project.create", "software_project.update", "software_project.delete", "software_invoice.view", "software_invoice.create", "software_invoice.cancel", "software_invoice.payment.create", "software_invoice.payment.reverse", "software_invoice.credit_note.create", "support_ticket.view", "support_ticket.create", "support_ticket.update", "support_ticket.delete", "document.create", "document.view", "document.update", "document.delete", "building.update", "building.delete",
        "ins_profile.view", "ins_profile.manage",
        "ins_plan.view", "ins_plan.create", "ins_plan.update", "ins_plan.delete",
        "ins_rider.view", "ins_rider.create", "ins_rider.update", "ins_rider.delete",
        "ins_rate.view", "ins_rate.create", "ins_rate.update", "ins_rate.delete",
        "ins_hospital.view", "ins_hospital.create", "ins_hospital.update", "ins_hospital.delete",
        "ins_commission.view", "ins_commission.create", "ins_commission.update", "ins_commission.delete",
        "ins_customer.view", "ins_customer.create", "ins_customer.update", "ins_customer.delete",
        "ins_member.view", "ins_member.create", "ins_member.update", "ins_member.delete",
        "ins_condition.view", "ins_condition.create", "ins_condition.update", "ins_condition.delete",
        "ins_lead.view", "ins_lead.create", "ins_lead.update", "ins_lead.delete",
        "ins_proposal.view", "ins_proposal.create", "ins_proposal.update",
        "ins_underwriting.view", "ins_underwriting.decide",
        "ins_policy.view", "ins_policy.create", "ins_policy.update", "ins_policy.verify_payment",
        "ins_claim.view", "ins_claim.create", "ins_claim.update", "ins_claim.adjudicate",
        "ins_requirement.view", "ins_requirement.create", "ins_requirement.update",
        "ins_suggestion.view", "ins_suggestion.create", "ins_suggestion.update",
    ]
    for pname in perm_names:
        perm = db_session.query(Permission).filter(Permission.name == pname).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=pname, description=pname)
            db_session.add(perm)
            db_session.flush()
        rp = (
            db_session.query(RolePermission)
            .filter(RolePermission.role_id == owner_role.id, RolePermission.permission_id == perm.id)
            .first()
        )
        if not rp:
            db_session.add(RolePermission(role_id=owner_role.id, permission_id=perm.id))
    db_session.flush()

    def _build_tenant(name: str, email_prefix: str):
        tenant = Tenant(
            id=uuid.uuid4(),
            name=name,
            industry="Real Estate",
            business_type="real_estate_company",
            status="Active",
        )
        db_session.add(tenant)
        db_session.flush()

        staff = User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            full_name=f"{name} Admin",
            email=f"admin.{email_prefix}@example.com",
            password="hashed_password_placeholder",
            status="Active",
        )
        agent = User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            full_name=f"{name} Agent",
            email=f"agent.{email_prefix}@example.com",
            password="hashed_password_placeholder",
            status="Active",
        )
        db_session.add_all([staff, agent])
        db_session.flush()
        db_session.add_all([
            UserRole(user_id=staff.id, role_id=owner_role.id),
            UserRole(user_id=agent.id, role_id=agent_role.id),
        ])

        account = Account(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            name=f"{name} Customer Account",
            email=f"acct.{email_prefix}@example.com",
            created_by=staff.id,
        )
        db_session.add(account)
        db_session.flush()

        contact = Contact(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            account_id=account.id,
            full_name=f"{name} Portal Buyer",
            email=f"buyer.{email_prefix}@example.com",
            phone="+919876543210",
            created_by=staff.id,
        )
        walkin_contact = Contact(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            account_id=account.id,
            full_name=f"{name} Walkin Customer",
            email=f"walkin.{email_prefix}@example.com",
            phone="+919876500000",
            created_by=staff.id,
        )
        db_session.add_all([contact, walkin_contact])
        db_session.flush()

        portal_user = CustomerPortalUser(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            account_id=account.id,
            contact_id=contact.id,
            email=contact.email,
            password_hash="hashed_portal_password",
            status="Active",
        )
        db_session.add(portal_user)

        lead_portal = Lead(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            full_name=contact.full_name,
            email=contact.email,
            phone=contact.phone,
            status="Qualified",
            account_id=account.id,
            assigned_to=staff.id,
            created_by=staff.id,
        )
        lead_walkin = Lead(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            full_name=walkin_contact.full_name,
            email=walkin_contact.email,
            phone=walkin_contact.phone,
            status="Qualified",
            account_id=account.id,
            assigned_to=staff.id,
            created_by=staff.id,
        )
        db_session.add_all([lead_portal, lead_walkin])
        db_session.commit()

        return {
            "tenant": tenant,
            "staff": staff,
            "agent": agent,
            "account": account,
            "contact": contact,
            "walkin_contact": walkin_contact,
            "portal_user": portal_user,
            "lead_portal": lead_portal,
            "lead_walkin": lead_walkin,
            "staff_ctx": {
                "tenant_id": str(tenant.id),
                "user_id": str(staff.id),
                "email": staff.email,
                "roles": ["Tenant Owner"],
            },
            "agent_ctx": {
                "tenant_id": str(tenant.id),
                "user_id": str(agent.id),
                "email": agent.email,
                "roles": ["Sales Agent"],
            },
            "portal_ctx": {
                "tenant_id": tenant.id,
                "portal_user_id": portal_user.id,
                "contact_id": contact.id,
                "account_id": account.id,
                "email": portal_user.email,
            },
        }

    t1 = _build_tenant("Alpha Realty", "alpha")
    t2 = _build_tenant("Beta Realty", "beta")
    return {"t1": t1, "t2": t2}


@pytest.fixture(scope="function")
def api_client_factory(db_session: Session):
    """Build a FastAPI TestClient wired to the SQLite test DB session with isolated staff/portal auth."""
    from fastapi.testclient import TestClient
    from app.core import dependencies as core_deps
    from app.core import industry_modules as core_modules
    from app.main import app
    from app.routes import (
        agency_collaboration as agency_collab_route,
        agency_workflow as agency_wf_route,
        bookings as bookings_route,
        buildings as buildings_route,
        buyer_requirements as buyer_reqs_route,
        customer_booking_journey as journey_route,
        customer_portal as portal_route,
        customer_portal_insurance as portal_ins_route,
        customer_portal_lifecycle as lifecycle_route,
        deals as deals_route,
        documents as documents_route,
        finance_portals as finance_portals_route,
        insurance_catalog as insurance_catalog_route,
        insurance_crm as insurance_crm_route,
        insurance_agency as insurance_agency_route,
        insurance_requirements as insurance_requirements_route,
        insurance_proposals as insurance_proposals_route,
        insurance_policies as insurance_policies_route,
        insurance_claims as insurance_claims_route,
        insurance_day4 as insurance_day4_route,
        term_life_catalog as term_life_catalog_route,
        term_life_policies as term_life_policies_route,
        term_life_claims as term_life_claims_route,
        pa_catalog as pa_catalog_route,
        pa_policies as pa_policies_route,
        pa_claims as pa_claims_route,
        motor_catalog as motor_catalog_route,
        motor_policies as motor_policies_route,
        motor_claims as motor_claims_route,
        travel_catalog as travel_catalog_route,
        travel_policies as travel_policies_route,
        travel_claims as travel_claims_route,
        insurance_customer360 as insurance_customer360_route,
        insurance_grievance as insurance_grievance_route,
        insurance_reports as insurance_reports_route,
        travel_requirements as travel_requirements_route,
        motor_requirements as motor_requirements_route,
        lead_scoring as lead_scoring_route,
        notifications as notifications_route,
        software_delivery_lifecycle as sw_lifecycle_route,
        software_support_sla as sw_support_route,
        software_portal as sw_portal_route,
        software_dashboards as sw_dashboards_route,
        support_tickets as support_tickets_route,
        leads as leads_route,
        payment_plans as payment_plans_route,
        payment_refunds as payment_refunds_route,
        payments as payments_route,
        projects as projects_route,
        properties as properties_route,
        property_matches as matches_route,
        property_offers as offers_route,
        rentals as rentals_route,
        site_visits as site_visits_route,
    )

    def _override_db():
        yield db_session

    base_overrides: dict = {
        core_deps.get_db: _override_db,
        core_modules.get_db: _override_db,
    }
    for mod in (
        bookings_route,
        buildings_route,
        journey_route,
        portal_route,
        lifecycle_route,
        payments_route,
        payment_plans_route,
        payment_refunds_route,
        offers_route,
        rentals_route,
        projects_route,
        properties_route,
        site_visits_route,
        buyer_reqs_route,
        matches_route,
        agency_collab_route,
        agency_wf_route,
        deals_route,
        documents_route,
        finance_portals_route,
        lead_scoring_route,
        notifications_route,
        sw_lifecycle_route,
        sw_support_route,
        sw_portal_route,
        sw_dashboards_route,
        support_tickets_route,
        leads_route,
        insurance_catalog_route,
        insurance_crm_route,
        insurance_agency_route,
        insurance_requirements_route,
        insurance_proposals_route,
        insurance_policies_route,
        insurance_claims_route,
        insurance_day4_route,
        portal_ins_route,
        term_life_catalog_route,
        term_life_policies_route,
        term_life_claims_route,
        pa_catalog_route,
        pa_policies_route,
        pa_claims_route,
        motor_catalog_route,
        motor_policies_route,
        motor_claims_route,
        travel_catalog_route,
        travel_policies_route,
        travel_claims_route,
        insurance_customer360_route,
        insurance_grievance_route,
        insurance_reports_route,
        travel_requirements_route,
        motor_requirements_route,
    ):
        if hasattr(mod, "get_db"):
            base_overrides[mod.get_db] = _override_db

    class _ScopedClient:
        """Applies this client's exact auth/DB overrides right before each request."""

        def __init__(self, overrides: dict):
            self._overrides = overrides
            self._client = TestClient(app)

        def _apply(self):
            app.dependency_overrides.clear()
            app.dependency_overrides.update(self._overrides)

        def request(self, method: str, url: str, **kwargs):
            self._apply()
            return self._client.request(method, url, **kwargs)

        def get(self, url: str, **kwargs):
            return self.request("GET", url, **kwargs)

        def post(self, url: str, **kwargs):
            return self.request("POST", url, **kwargs)

        def put(self, url: str, **kwargs):
            return self.request("PUT", url, **kwargs)

        def patch(self, url: str, **kwargs):
            return self.request("PATCH", url, **kwargs)

        def delete(self, url: str, **kwargs):
            return self.request("DELETE", url, **kwargs)

    def _make_client(*, staff_ctx: dict | None = None, portal_ctx: dict | None = None):
        overrides = dict(base_overrides)
        if staff_ctx is not None:
            overrides[core_deps.require_active_user] = lambda: staff_ctx
        if portal_ctx is not None:
            overrides[portal_route.require_portal_user] = lambda: portal_ctx
        return _ScopedClient(overrides)

    yield _make_client
    app.dependency_overrides.clear()
