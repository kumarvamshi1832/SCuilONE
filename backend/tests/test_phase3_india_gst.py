"""Phase 3 tests: India GST compliance (GSTIN checksum validation, same-state CGST+SGST,
inter-state IGST, zero-rated export/SEZ, rounding/totals consistency, credit note GST split,
and backward-compatible old invoices without GST fields).
"""

import importlib
import pkgutil
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.core import permissions as core_perms
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.account import Account
from app.models.contact import Contact
from app.models.industry_pack import IndustryPack
from app.models.permission import Permission
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.software_contract import SoftwareContract
from app.models.software_estimate import SoftwareEstimate
from app.models.software_invoice import SoftwareInvoice, SoftwareInvoiceItem
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.services.gst_service import compute_gst_split, compute_gstin_checksum, validate_gstin


def _make_valid_gstin(state_code: str, pan: str = "ABCDE1234F", entity: str = "1") -> str:
    prefix = f"{state_code}{pan}{entity}Z"
    return prefix + compute_gstin_checksum(prefix)


@pytest.fixture()
def gst_client(db_session):
    import app.routes as routes_pkg

    def _override_db():
        yield db_session

    overrides = {
        core_deps.get_db: _override_db,
        core_modules.get_db: _override_db,
        core_perms.get_db: _override_db,
    }
    for _imp, modname, _ispkg in pkgutil.iter_modules(routes_pkg.__path__):
        mod = importlib.import_module(f"app.routes.{modname}")
        if hasattr(mod, "get_db"):
            overrides[mod.get_db] = _override_db

    app.dependency_overrides.clear()
    app.dependency_overrides.update(overrides)
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _seed_gst_tenant(db):
    tenant = Tenant(id=uuid.uuid4(), name="GST Tech Pvt Ltd", industry="Software Services", status="Active")
    db.add(tenant)
    db.flush()

    pack = db.query(IndustryPack).filter(IndustryPack.pack_key == "software").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(), pack_key="software", name="Software Services", description="Pack",
            version="1.0.0", is_active=True,
            default_config={"enabled_modules": ["accounts", "software_contracts", "software_projects", "software_invoices"]},
        )
        db.add(pack)
        db.flush()

    db.add(
        TenantIndustryConfig(
            id=uuid.uuid4(), tenant_id=tenant.id, industry_pack_id=pack.id,
            overrides={"enabled_modules": pack.default_config["enabled_modules"]},
        )
    )

    user = User(
        id=uuid.uuid4(), tenant_id=tenant.id, full_name="Tax Admin",
        email=f"tax-{uuid.uuid4().hex[:6]}@example.com", password=hash_password("Pass@12345"), status="Active",
    )
    db.add(user)
    db.flush()

    role = db.query(Role).filter(Role.name == "Tenant Owner").first()
    if not role:
        role = Role(id=uuid.uuid4(), name="Tenant Owner")
        db.add(role)
        db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))

    for pname in (
        "industry_config.update",
        "account.create", "account.view", "account.update",
        "software_invoice.create", "software_invoice.view", "software_invoice.send",
        "software_invoice.credit_note.create",
    ):
        perm = db.query(Permission).filter(Permission.name == pname).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=pname, description=pname)
            db.add(perm)
            db.flush()
        if not db.query(RolePermission).filter(RolePermission.role_id == role.id, RolePermission.permission_id == perm.id).first():
            db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    sid = uuid.uuid4()
    db.add(
        RefreshSession(
            family_id=sid, user_id=user.id, tenant_id=tenant.id,
            token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2), revoked=False,
        )
    )
    db.commit()
    token = create_access_token({
        "user_id": str(user.id), "tenant_id": str(tenant.id), "email": user.email,
        "mfa_verified": True, "token_type": "access", "sid": str(sid),
    })
    return tenant, user, {"Authorization": f"Bearer {token}"}


def _seed_contract_project_for_account(db, tenant, user, acct):
    contact = Contact(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, account_id=acct.id,
        full_name="Buyer", email=f"b-{uuid.uuid4().hex[:5]}@example.com",
    )
    db.add(contact)
    db.flush()
    req = SoftwareRequirement(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, account_id=acct.id, contact_id=contact.id,
        title="Req", description="Desc", software_type="Web Application", currency="INR", priority="High", status="Approved",
    )
    db.add(req)
    db.flush()
    est = SoftwareEstimate(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, assigned_to=user.id,
        software_requirement_id=req.id, account_id=acct.id, contact_id=contact.id,
        estimate_number=f"EST-{uuid.uuid4().hex[:5]}", title="Est", billing_type="Fixed Price",
        subtotal=Decimal("10000"), tax_amount=Decimal("0"), total_amount=Decimal("10000"), status="Accepted",
    )
    db.add(est)
    db.flush()
    con = SoftwareContract(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, assigned_to=user.id,
        software_estimate_id=est.id, account_id=acct.id, contact_id=contact.id,
        contract_number=f"CON-{uuid.uuid4().hex[:5]}", title="Con", billing_type="Fixed Price",
        contract_value=Decimal("10000"), currency="INR", status="Signed",
        scope_of_work="Scope", deliverables="Deliverables",
    )
    db.add(con)
    db.flush()
    proj = SoftwareProject(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, software_contract_id=con.id,
        project_manager_id=user.id, project_number=f"PRJ-{uuid.uuid4().hex[:5]}", name="Proj",
        scope_of_work="Scope", deliverables="Deliverables", status="Active",
        priority="High", budget=Decimal("10000"), currency="INR", start_date=date.today(),
    )
    db.add(proj)
    db.commit()
    return con, proj


def test_gstin_checksum_and_rounding_consistency():
    valid = _make_valid_gstin("36")
    assert validate_gstin(valid) == valid

    # Corrupt checksum -> ValueError
    bad_chk = valid[:-1] + ("0" if valid[-1] != "0" else "1")
    with pytest.raises(ValueError):
        validate_gstin(bad_chk)

    # Invalid state code -> ValueError
    with pytest.raises(ValueError):
        validate_gstin(_make_valid_gstin("99"))

    # Odd paise rounding: 333.33 * 18% = 59.9994 -> 60.00 -> 30.00 + 30.00; 100.05 * 5% = 5.0025 -> 5.00; 100.11 * 18% = 18.0198 -> 18.02
    # Test odd cent tax_total: 10.05 * 1% = 0.1005 -> 0.10; 1.00 * 5% = 0.05 -> cgst=0.03, sgst=0.02, sum=0.05
    sp = compute_gst_split(Decimal("1.00"), Decimal("5.00"), supplier_state_code="36", place_of_supply="36")
    assert sp["tax_regime"] == "CGST_SGST"
    assert sp["cgst_amount"] + sp["sgst_amount"] == sp["tax_total"] == Decimal("0.05")
    assert sp["line_total"] == Decimal("1.05")


def test_gst_same_state_inter_state_zero_rated_credit_note_and_legacy_invoice(db_session, gst_client):
    tenant, user, headers = _seed_gst_tenant(db_session)
    ts_gstin = _make_valid_gstin("36", "AABCS1234A")

    # Invalid GSTIN rejected with 422
    r_bad = gst_client.put(
        "/api/v1/software-tax/profile",
        json={"legal_name": "GST Tech", "gstin": "36AABCS1234A1Z0", "state_code": "36"},
        headers=headers,
    )
    assert r_bad.status_code == 422

    # Valid Telangana (36) supplier profile
    r_ok = gst_client.put(
        "/api/v1/software-tax/profile",
        json={
            "legal_name": "GST Tech Pvt Ltd",
            "gstin": ts_gstin,
            "state_code": "36",
            "registered_address": "Hyderabad, Telangana",
            "default_sac_code": "998314",
            "default_gst_rate": "18.00",
        },
        headers=headers,
    )
    assert r_ok.status_code == 200, r_ok.text

    # 1. Same-state (36 -> 36) -> CGST + SGST (9% + 9%)
    acct_same = Account(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, name="Hyd Client",
        status="Active", gstin=_make_valid_gstin("36", "BBBCD5678E"), billing_state_code="36",
    )
    db_session.add(acct_same)
    db_session.commit()
    con_s, proj_s = _seed_contract_project_for_account(db_session, tenant, user, acct_same)

    r_same = gst_client.post(
        "/api/v1/software-invoices/",
        json={
            "project_id": str(proj_s.id),
            "software_contract_id": str(con_s.id),
            "items": [{"description": "Dev Services", "quantity": "1", "unit_price": "10000.00", "tax_percent": "18.00"}],
        },
        headers=headers,
    )
    assert r_same.status_code == 201, r_same.text
    same = r_same.json()
    assert same["tax_regime"] == "CGST_SGST"
    assert Decimal(str(same["cgst_amount"])) == Decimal("900.00")
    assert Decimal(str(same["sgst_amount"])) == Decimal("900.00")
    assert Decimal(str(same["igst_amount"])) == Decimal("0.00")
    assert Decimal(str(same["total_amount"])) == Decimal("11800.00")
    assert same["items"][0]["sac_code"] == "998314"

    # Send & issue credit note -> follows CGST_SGST split
    assert gst_client.patch(f"/api/v1/software-invoices/{same['id']}/status", json={"status": "Sent"}, headers=headers).status_code == 200
    r_cn = gst_client.post(
        f"/api/v1/software-invoices/{same['id']}/credit-notes",
        json={"amount": "1180.00", "reason": "Partial credit"},
        headers=headers,
    )
    assert r_cn.status_code == 201, r_cn.text
    cn = r_cn.json()["credit_notes"][0]
    assert cn["tax_regime"] == "CGST_SGST"
    assert Decimal(str(cn["cgst_amount"])) == Decimal("90.00")
    assert Decimal(str(cn["sgst_amount"])) == Decimal("90.00")

    # PDF with GST renders cleanly
    r_pdf = gst_client.get(f"/api/v1/software-invoices/{same['id']}/pdf", headers=headers)
    assert r_pdf.status_code == 200 and r_pdf.content.startswith(b"%PDF")

    # 2. Inter-state (36 -> 27 Maharashtra) -> IGST (18%)
    acct_igst = Account(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, name="Mumbai Client",
        status="Active", gstin=_make_valid_gstin("27", "CCCDE9999K"), billing_state_code="27",
    )
    db_session.add(acct_igst)
    db_session.commit()
    con_i, proj_i = _seed_contract_project_for_account(db_session, tenant, user, acct_igst)

    r_igst = gst_client.post(
        "/api/v1/software-invoices/",
        json={
            "project_id": str(proj_i.id),
            "software_contract_id": str(con_i.id),
            "items": [{"description": "Cloud Setup", "quantity": "1", "unit_price": "10000.00", "tax_percent": "18.00"}],
        },
        headers=headers,
    )
    assert r_igst.status_code == 201, r_igst.text
    ig = r_igst.json()
    assert ig["tax_regime"] == "IGST"
    assert Decimal(str(ig["cgst_amount"])) == Decimal("0.00")
    assert Decimal(str(ig["sgst_amount"])) == Decimal("0.00")
    assert Decimal(str(ig["igst_amount"])) == Decimal("1800.00")

    # 3. Export / SEZ Zero-Rated -> 0 tax
    acct_exp = Account(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, name="US Export Client",
        status="Active", is_export_sez_zero_rated=True,
    )
    db_session.add(acct_exp)
    db_session.commit()
    con_e, proj_e = _seed_contract_project_for_account(db_session, tenant, user, acct_exp)

    r_exp = gst_client.post(
        "/api/v1/software-invoices/",
        json={
            "project_id": str(proj_e.id),
            "software_contract_id": str(con_e.id),
            "items": [{"description": "Export SaaS", "quantity": "1", "unit_price": "10000.00", "tax_percent": "18.00"}],
        },
        headers=headers,
    )
    assert r_exp.status_code == 201, r_exp.text
    ex = r_exp.json()
    assert ex["tax_regime"] == "ZERO_RATED"
    assert Decimal(str(ex["tax_total"])) == Decimal("0.00")
    assert Decimal(str(ex["total_amount"])) == Decimal("10000.00")

    # 4. Old invoice without GST fields still reads and prints PDF cleanly
    legacy = SoftwareInvoice(
        id=uuid.uuid4(), tenant_id=tenant.id, project_id=proj_s.id, software_contract_id=con_s.id,
        created_by=user.id, invoice_number="INV-LEGACY-001", currency="INR",
        issue_date=date(2025, 1, 1), status="Sent",
        subtotal=Decimal("5000.00"), tax_total=Decimal("900.00"), total_amount=Decimal("5900.00"),
    )
    legacy.items.append(
        SoftwareInvoiceItem(
            tenant_id=tenant.id, description="Legacy Line", quantity=Decimal("1.0000"),
            unit_price=Decimal("5000.00"), tax_percent=Decimal("18.00"),
            line_subtotal=Decimal("5000.00"), line_tax=Decimal("900.00"), line_total=Decimal("5900.00"),
        )
    )
    db_session.add(legacy)
    db_session.commit()

    assert gst_client.get(f"/api/v1/software-invoices/{legacy.id}", headers=headers).status_code == 200
    r_leg_pdf = gst_client.get(f"/api/v1/software-invoices/{legacy.id}/pdf", headers=headers)
    assert r_leg_pdf.status_code == 200 and r_leg_pdf.content.startswith(b"%PDF")
