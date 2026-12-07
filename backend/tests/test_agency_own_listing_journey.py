"""Buyer journey on a paid agency's own listings (match -> shortlist -> site visit -> status), next to partner listings."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app
from app.models.agency import Agency, AgencyMember, AgencyNotification, CompanyAgencyConnection
from app.models.agency_workflow import AgencyShortlist
from app.models.notification import Notification
from app.models.property import Property
from app.models.role import Role
from app.models.site_visit import SiteVisit
from app.models.user_role import UserRole
from test_agency_account_isolation import _register_and_verify_agency


def _client(db_session) -> TestClient:
    from app.core import agency_auth, dependencies, industry_modules
    from app.routes import agency_collaboration, agency_workflow, auth, site_visits

    def _override_db():
        yield db_session

    for module in (dependencies, agency_auth, industry_modules, auth, agency_collaboration, agency_workflow, site_visits):
        if hasattr(module, "get_db"):
            app.dependency_overrides[module.get_db] = _override_db
    return TestClient(app)


def _property(db_session, tenant_id, name: str, **overrides) -> Property:
    values = dict(
        id=uuid.uuid4(), tenant_id=tenant_id, name=name, property_type="Apartment", listing_type="Sale",
        status="Available", price=7500000, currency="INR", address="Road 1", city="Hyderabad",
        state="Telangana", country="India", area=1500, bedrooms=3,
    )
    values.update(overrides)
    prop = Property(**values)
    db_session.add(prop)
    db_session.commit()
    return prop


def _lead_with_requirement(client, headers, name: str, phone: str) -> tuple[str, str]:
    lead = client.post("/api/v1/agency/leads", json={"full_name": name, "phone": phone, "customer_consent_given": True}, headers=headers)
    assert lead.status_code == 201, lead.text
    req = client.post(
        "/api/v1/agency/requirements",
        json={"agency_lead_id": lead.json()["id"], "transaction_type": "Sale", "property_type": "Apartment",
              "city": "Hyderabad", "min_budget": 5000000, "max_budget": 9000000},
        headers=headers,
    )
    assert req.status_code == 201, req.text
    return lead.json()["id"], req.json()["id"]


def _window(days: int, hours: int = 0) -> dict:
    start = (datetime.now(timezone.utc) + timedelta(days=days, hours=hours)).replace(microsecond=0)
    return {"scheduled_start": start.isoformat(), "scheduled_end": (start + timedelta(hours=1)).isoformat()}


def test_own_listing_shortlist_and_site_visit_journey(db_session, seed_world):
    limiter = app.state.limiter.enabled
    app.state.limiter.enabled = False
    try:
        client = _client(db_session)
        paid = _register_and_verify_agency(client, company_name=f"EquityEdge {uuid.uuid4().hex[:4]}",
                                           email=f"owner.{uuid.uuid4().hex[:6]}@equityedge.example.com", full_name="Edge Owner")
        other = _register_and_verify_agency(client, company_name=f"Other Agency {uuid.uuid4().hex[:4]}",
                                            email=f"owner.{uuid.uuid4().hex[:6]}@otheragency.example.com", full_name="Other Owner")
        headers = paid["headers"]
        tenant_id = uuid.UUID(paid["tenant_id"])
        agency_id = uuid.UUID(paid["agency_id"])

        own = _property(db_session, tenant_id, "Skyline")
        rented = _property(db_session, tenant_id, "Rental Flat", listing_type="Rent")
        company = seed_world["t1"]["tenant"]
        company.business_type = "real_estate_company"
        partner = _property(db_session, company.id, "Partner Heights")
        conn = CompanyAgencyConnection(
            id=uuid.uuid4(), company_tenant_id=company.id, agency_id=agency_id, initiated_by="company",
            status="Active", can_sale=True, can_rent=True, can_lease=False, sharing_scope="all_eligible",
        )
        db_session.add(conn)
        db_session.commit()

        lead_id, req_id = _lead_with_requirement(client, headers, "Own Buyer", "+919000000011")
        second_lead_id, _ = _lead_with_requirement(client, headers, "Second Buyer", "+919000000012")

        # 1. Own and partner properties both match
        matches = client.get(f"/api/v1/agency/requirements/{req_id}/matches", headers=headers).json()["items"]
        by_id = {m["property_id"]: m for m in matches}
        assert by_id[str(own.id)]["source_type"] == "own_agency" and by_id[str(own.id)]["connection_id"] is None
        assert by_id[str(partner.id)]["connection_id"] == str(conn.id)

        # 2. Own shortlist, without duplicates
        body = {"agency_requirement_id": req_id, "property_id": str(own.id)}
        first = client.post("/api/v1/agency/shortlists", json=body, headers=headers)
        again = client.post("/api/v1/agency/shortlists", json=body, headers=headers)
        assert first.status_code == 201, first.text
        assert again.json()["id"] == first.json()["id"]
        rows = db_session.query(AgencyShortlist).filter(AgencyShortlist.property_id == own.id).all()
        assert len(rows) == 1 and rows[0].connection_id is None and rows[0].company_tenant_id == tenant_id
        assert rows[0].agency_lead_id == uuid.UUID(lead_id)
        wrong_type = client.post("/api/v1/agency/shortlists", json={**body, "property_id": str(rented.id)}, headers=headers)
        assert wrong_type.status_code == 400, wrong_type.text

        # 3 + 4. Own visit request: internal owner assigned and notified, no partner rules
        visit_body = {"property_id": str(own.id), "agency_lead_id": lead_id, **_window(3)}
        requested = client.post("/api/v1/agency/site-visits/request", json=visit_body, headers=headers)
        assert requested.status_code == 201, requested.text
        assert requested.json() == {**requested.json(), "status": "Requested", "company_approval_status": "Pending"}
        visit = db_session.query(SiteVisit).filter(SiteVisit.id == uuid.UUID(requested.json()["id"])).one()
        assert visit.tenant_id == tenant_id and visit.agency_connection_id is None and visit.property_id == own.id
        assert visit.source_agency_id == agency_id and visit.agency_lead_id == uuid.UUID(lead_id)
        assert visit.assigned_to is not None
        notes = db_session.query(Notification).filter(Notification.related_record_id == visit.id).all()
        assert notes and {n.tenant_id for n in notes} == {tenant_id}
        assert visit.assigned_to in {n.recipient_user_id for n in notes}

        # Validation: duplicate, past time, reversed time, unconfirmed completion
        assert client.post("/api/v1/agency/site-visits/request", json=visit_body, headers=headers).status_code == 409
        past = {**visit_body, "agency_lead_id": second_lead_id, **_window(-1)}
        assert client.post("/api/v1/agency/site-visits/request", json=past, headers=headers).status_code == 400
        reversed_times = {**visit_body, "scheduled_end": visit_body["scheduled_start"]}
        assert client.post("/api/v1/agency/site-visits/request", json=reversed_times, headers=headers).status_code == 422
        early = client.post(f"/api/v1/agency/site-visits/{visit.id}/feedback",
                            json={"feedback": "done", "mark_completed": True}, headers=headers)
        assert early.status_code == 409, early.text

        # 5 + 6. Statuses are readable again after a reload, and the CRM sees an internal visit
        shortlists = client.get("/api/v1/agency/shortlists", headers=headers).json()["items"]
        assert [(s["property_id"], s["source_type"]) for s in shortlists] == [(str(own.id), "own_agency")]
        listed = client.get("/api/v1/agency/own-site-visits", headers=headers).json()["items"]
        assert [(v["id"], v["status"], v["property_name"], v["lead_name"]) for v in listed] == [
            (str(visit.id), "Requested", "Skyline", "Own Buyer")
        ]
        assert listed[0]["scheduled_start"].endswith("Z") and listed[0]["assigned_to_name"]
        crm = client.get("/api/v1/site-visits/", headers=headers)
        assert crm.status_code == 200, crm.text
        row = next(v for v in crm.json() if v["id"] == str(visit.id))
        assert row["is_own_listing_visit"] is True and row["property_id"] == str(own.id) and row["customer_name"] == "Own Buyer"

        # 9. Another agency cannot see or touch any of it
        intruder = other["headers"]
        other_lead, other_req = _lead_with_requirement(client, intruder, "Intruder Buyer", "+919000000013")
        stolen = client.post("/api/v1/agency/shortlists", json={"agency_requirement_id": other_req, "property_id": str(own.id)}, headers=intruder)
        assert stolen.status_code == 404, stolen.text
        stolen = client.post("/api/v1/agency/site-visits/request", json={**visit_body, "agency_lead_id": other_lead}, headers=intruder)
        assert stolen.status_code == 404, stolen.text
        assert client.post("/api/v1/agency/shortlists", json=body, headers=intruder).status_code == 404
        assert client.post("/api/v1/agency/site-visits/request", json=visit_body, headers=intruder).status_code == 404
        assert client.get("/api/v1/agency/shortlists", headers=intruder).json()["items"] == []
        assert client.get(f"/api/v1/agency/shortlists?requirement_id={req_id}", headers=intruder).json()["items"] == []
        assert client.get("/api/v1/agency/own-site-visits", headers=intruder).json()["items"] == []
        assert client.patch(f"/api/v1/site-visits/{visit.id}", json={"status": "Scheduled"}, headers=intruder).status_code == 404
        # Leaving the connection out never reaches another tenant's property
        no_conn = client.post("/api/v1/agency/shortlists", json={**body, "property_id": str(partner.id)}, headers=headers)
        assert no_conn.status_code == 404, no_conn.text
        assert client.get("/api/v1/agency/own-site-visits").status_code == 401

        # The internal team confirms; the client's status follows
        confirmed = client.patch(f"/api/v1/site-visits/{visit.id}", json={"status": "Scheduled"}, headers=headers)
        assert confirmed.status_code == 200, confirmed.text
        listed = client.get("/api/v1/agency/own-site-visits", headers=headers).json()["items"]
        assert (listed[0]["status"], listed[0]["company_approval_status"]) == ("Scheduled", "Approved")
        assert db_session.query(AgencyNotification).filter(AgencyNotification.event_type == "own_site_visit_updated").count() == 1
        clash = client.post("/api/v1/agency/site-visits/request", json={**visit_body, "agency_lead_id": second_lead_id}, headers=headers)
        assert clash.status_code == 409, clash.text
        # The CRM update form sends zoned ISO times; they are stored as UTC
        moved = _window(4)
        rescheduled = client.patch(f"/api/v1/site-visits/{visit.id}",
                                   json={k: v.replace("+00:00", ".000Z") for k, v in moved.items()}, headers=headers)
        assert rescheduled.status_code == 200, rescheduled.text
        listed = client.get("/api/v1/agency/own-site-visits", headers=headers).json()["items"]
        assert (listed[0]["status"], listed[0]["company_approval_status"]) == ("Rescheduled", "Rescheduled")
        assert listed[0]["scheduled_start"] == moved["scheduled_start"].replace("+00:00", "Z")
        done = client.post(f"/api/v1/agency/site-visits/{visit.id}/feedback",
                           json={"feedback": "Liked it", "mark_completed": True}, headers=headers)
        assert done.status_code == 200 and done.json()["status"] == "Completed", done.text

        # 7 + 8. Partner listing keeps its connection-based flow
        p_short = client.post("/api/v1/agency/shortlists", json={**body, "property_id": str(partner.id), "connection_id": str(conn.id)}, headers=headers)
        assert p_short.status_code == 201, p_short.text
        saved = db_session.query(AgencyShortlist).filter(AgencyShortlist.property_id == partner.id).one()
        assert saved.connection_id == conn.id and saved.company_tenant_id == company.id
        p_visit = client.post("/api/v1/agency/site-visits/request",
                              json={**visit_body, "property_id": str(partner.id), "connection_id": str(conn.id), **_window(5)}, headers=headers)
        assert p_visit.status_code == 201, p_visit.text
        assert (p_visit.json()["status"], p_visit.json()["company_approval_status"]) == ("Scheduled", "Pending")
        partner_row = db_session.query(SiteVisit).filter(SiteVisit.id == uuid.UUID(p_visit.json()["id"])).one()
        assert partner_row.tenant_id == company.id and partner_row.agency_connection_id == conn.id
        assert not partner_row.is_own_listing_visit
        assert db_session.query(Notification).filter(Notification.related_record_id == partner_row.id, Notification.tenant_id == company.id).count() >= 1
        assert str(partner_row.id) not in {v["id"] for v in client.get("/api/v1/agency/own-site-visits", headers=headers).json()["items"]}

        # An agency without a workspace of its own cannot drop the connection
        agency = db_session.query(Agency).filter(Agency.id == uuid.UUID(other["agency_id"])).one()
        agency.operating_mode, agency.tenant_id = "free_external", None
        db_session.commit()
        from app.services.agency_own_listings import assert_agency_own_property
        from fastapi import HTTPException
        try:
            assert_agency_own_property(db_session, {"agency_id": agency.id}, own.id)
            raise AssertionError("free agency reached an own-listing path")
        except HTTPException as exc:
            assert exc.status_code == 403

        # CRM staff without site_visit.create cannot file an own-listing visit
        owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").one()
        viewer = Role(id=uuid.uuid4(), name=f"Viewer {uuid.uuid4().hex[:4]}")
        db_session.add(viewer)
        db_session.flush()
        member = db_session.query(AgencyMember).filter(AgencyMember.agency_id == agency_id).first()
        db_session.query(UserRole).filter(UserRole.user_id == member.user_id, UserRole.role_id == owner_role.id).delete()
        db_session.add(UserRole(user_id=member.user_id, role_id=viewer.id))
        db_session.commit()
        denied = client.post("/api/v1/agency/site-visits/request",
                             json={**visit_body, "agency_lead_id": second_lead_id, **_window(9)}, headers=headers)
        assert denied.status_code == 403, denied.text
    finally:
        app.state.limiter.enabled = limiter
        app.dependency_overrides.clear()
