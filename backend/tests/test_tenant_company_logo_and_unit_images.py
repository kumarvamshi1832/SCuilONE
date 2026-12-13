"""Tests for Tenant Company Profile + Logo upload (/api/v1/tenant/company*)
and building unit thumbnail enrichment (primary_image_url / image_count).
"""
from __future__ import annotations

import io
from PIL import Image

from app.models.building import Building
from app.models.project import Project
from app.models.property import Property
from app.models.property_image import PropertyImage


def _make_png_bytes() -> bytes:
    img = Image.new("RGBA", (32, 32), (37, 99, 235, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_tenant_company_profile_and_logo_upload(monkeypatch, db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    client = api_client_factory(staff_ctx=t1["staff_ctx"])

    # Mock Cloudinary upload/destroy so tests never hit external network
    monkeypatch.setattr(
        "cloudinary.uploader.upload",
        lambda *_args, **_kwargs: {"secure_url": "https://res.cloudinary.com/demo/image/upload/v1/tenant_logo.png"},
    )
    monkeypatch.setattr(
        "cloudinary.uploader.destroy",
        lambda *_args, **_kwargs: {"result": "ok"},
    )

    get_res = client.get("/api/v1/tenant/company")
    assert get_res.status_code == 200, get_res.text
    assert get_res.json()["id"] == str(t1["tenant"].id)
    assert get_res.json()["logo_url"] is None

    put_res = client.put(
        "/api/v1/tenant/company",
        json={
            "name": "Skyline Infra Developers",
            "city": "Hyderabad",
            "state": "Telangana",
            "country": "India",
            "address": "Financial District, Nanakramguda",
        },
    )
    assert put_res.status_code == 200, put_res.text
    put_body = put_res.json()
    assert put_body["name"] == "Skyline Infra Developers"
    assert put_body["city"] == "Hyderabad"
    assert put_body["state"] == "Telangana"

    upload_res = client.post(
        "/api/v1/tenant/company/logo",
        files={"file": ("company-logo.png", _make_png_bytes(), "image/png")},
    )
    assert upload_res.status_code == 200, upload_res.text
    assert upload_res.json()["logo_url"] == "https://res.cloudinary.com/demo/image/upload/v1/tenant_logo.png"

    del_res = client.delete("/api/v1/tenant/company/logo")
    assert del_res.status_code == 200, del_res.text
    assert del_res.json()["logo_url"] is None

    # Non-Owner/non-Admin staff role cannot edit company details or upload logo
    restricted_client = api_client_factory(staff_ctx=t1["agent_ctx"])
    deny_res = restricted_client.post(
        "/api/v1/tenant/company/logo",
        files={"file": ("company-logo.png", _make_png_bytes(), "image/png")},
    )
    assert deny_res.status_code == 403


def test_building_units_include_primary_image_and_count(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    tenant_id = t1["tenant"].id
    user_id = t1["staff"].id

    project = Project(
        tenant_id=tenant_id,
        created_by=user_id,
        name="Emerald Residences",
        project_type="Residential",
        address="Kokapet",
        city="Hyderabad",
        state="Telangana",
        country="India",
        construction_status="Under Construction",
        status="Active",
    )
    db_session.add(project)
    db_session.flush()

    building = Building(
        tenant_id=tenant_id,
        created_by=user_id,
        project_id=project.id,
        name="Block B",
        building_code="B",
        building_type="Residential Tower",
        total_floors=2,
        total_units=1,
        construction_status="Under Construction",
        status="Active",
    )
    db_session.add(building)
    db_session.flush()

    unit = Property(
        tenant_id=tenant_id,
        created_by=user_id,
        building_id=building.id,
        unit_number="B-101",
        name="Block B - B-101",
        property_type="Apartment",
        listing_type="Sale",
        address="Kokapet",
        city="Hyderabad",
        state="Telangana",
        country="India",
        price=7500000,
        currency="INR",
        status="Available",
    )
    db_session.add(unit)
    db_session.flush()

    db_session.add(
        PropertyImage(
            tenant_id=tenant_id,
            property_id=unit.id,
            uploaded_by=user_id,
            image_url="https://res.cloudinary.com/demo/image/upload/v1/flat_b101.jpg",
            public_id=f"flat_{unit.id}_1",
            image_type="Interior",
            is_primary=True,
            sort_order=0,
        )
    )
    db_session.commit()

    client = api_client_factory(staff_ctx=t1["staff_ctx"])
    res = client.get(f"/api/v1/buildings/{building.id}/units")
    assert res.status_code == 200, res.text
    units = res.json()["units"]
    assert len(units) == 1
    assert units[0]["primary_image_url"] == "https://res.cloudinary.com/demo/image/upload/v1/flat_b101.jpg"
    assert units[0]["image_count"] == 1
