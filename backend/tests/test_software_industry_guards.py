"""The software delivery routes accept every industry spelling that maps to the software industry pack."""

import uuid

import pytest
from fastapi import HTTPException

from app.core.industry_registry import is_software_industry
from app.models.tenant import Tenant
from app.routes import (
    software_contracts,
    software_estimates,
    software_projects,
    software_requirements,
    software_sprints,
)

GUARDED_MODULES = (software_requirements, software_estimates, software_projects, software_contracts, software_sprints)

SOFTWARE_SPELLINGS = (
    # Stored on existing tenants and offered by the Register and Platform Tenants pages.
    "Software Company",
    "Software Development",
    "Software Development & IT Services",
    # Accepted by the guards before they shared one check.
    "Software",
    "Software Services",
    "Software Services / IT Consulting",
    "software_services",
    "IT Consulting",
    "IT & Software",
    "IT and Software",
    "Software Companies",
)

OTHER_INDUSTRIES = ("Real Estate", "Education Consulting", "B2B Sales", "Finance & Insurance", "", None)


@pytest.mark.parametrize("industry", SOFTWARE_SPELLINGS)
def test_software_spellings_are_recognised(industry):
    assert is_software_industry(industry)


@pytest.mark.parametrize("industry", OTHER_INDUSTRIES)
def test_other_industries_are_not_software(industry):
    assert not is_software_industry(industry)


def _tenant(db, industry: str) -> uuid.UUID:
    tenant = Tenant(id=uuid.uuid4(), name=f"Guard {industry}", industry=industry, status="Active")
    db.add(tenant)
    db.commit()
    return tenant.id


@pytest.mark.parametrize("module", GUARDED_MODULES, ids=lambda module: module.__name__.rsplit(".", 1)[-1])
def test_each_software_route_guard_allows_software_tenants_only(db_session, module):
    for industry in ("Software Company", "Software Development", "Software Services"):
        module.require_software_industry(db_session, _tenant(db_session, industry))

    with pytest.raises(HTTPException) as refused:
        module.require_software_industry(db_session, _tenant(db_session, "Real Estate"))
    assert refused.value.status_code == 403
