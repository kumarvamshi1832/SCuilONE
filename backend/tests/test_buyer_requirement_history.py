from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

from app.services.buyer_requirement_history import customer_revision_view, revision_event


def rev(number, snapshot, reason=None, changed_by=None):
    return SimpleNamespace(
        id=uuid4(), revision_number=number, snapshot=snapshot, change_reason=reason,
        changed_by=changed_by, created_at=datetime(2026, 11, 1 + number, 10, 0),
    )


BASE = {
    "id": "x", "tenant_id": "t", "created_by": None, "lead_id": "l", "contact_id": "c", "assigned_to": "u",
    "requirement_type": "Buy", "property_type": "Apartment", "preferred_city": "Hyderabad",
    "preferred_location": None, "min_budget": 4000000.0, "max_budget": 7500000.0, "bedrooms": None,
    "min_area": None, "max_area": None, "area_unit": "sqft", "status": "New", "notes": "internal note",
}


def test_newest_first_and_changes_against_previous_revision():
    r1 = rev(1, BASE, "Initial requirement")
    r2 = rev(2, {**BASE, "min_budget": 5000000.0, "max_budget": 8000000.0}, "Budget revised", changed_by=uuid4())
    view = customer_revision_view([r2, r1])
    assert [v["revision_number"] for v in view] == [2, 1]
    assert view[1]["changes"] == []
    fields = {c["field"]: (c["previous"], c["updated"]) for c in view[0]["changes"]}
    assert fields == {"min_budget": (4000000.0, 5000000.0), "max_budget": (7500000.0, 8000000.0)}


def test_internal_fields_and_staff_identity_never_returned():
    view = customer_revision_view([rev(1, BASE, "Initial requirement", changed_by=uuid4())])
    snapshot = view[0]["snapshot"]
    for hidden in ("assigned_to", "lead_id", "contact_id", "created_by", "tenant_id", "notes", "id"):
        assert hidden not in snapshot
    assert "change_reason" not in view[0] and "changed_by" not in view[0]
    assert view[0]["updated_by"] == "Our team"


def test_internal_only_change_produces_no_customer_visible_changes():
    r1 = rev(1, BASE, "Initial requirement")
    r2 = rev(2, {**BASE, "assigned_to": "someone-else", "notes": "changed"}, changed_by=uuid4())
    assert customer_revision_view([r1, r2])[0]["changes"] == []


def test_numeric_formatting_differences_are_not_changes():
    r1 = rev(1, {**BASE, "min_budget": "4000000.00"})
    r2 = rev(2, {**BASE, "min_budget": 4000000.0, "preferred_location": "  "})
    assert customer_revision_view([r1, r2])[0]["changes"] == []


def test_customer_vs_staff_updater():
    assert customer_revision_view([rev(1, BASE, "Requirement submitted by customer")])[0]["updated_by"] == "You"
    assert customer_revision_view([rev(1, BASE, "x", changed_by=uuid4())])[0]["updated_by"] == "Our team"


def test_event_labels_do_not_overclaim():
    assert revision_event(1, "Initial requirement") == "created"
    assert revision_event(1, "Requirement submitted by customer") == "created"
    assert revision_event(1, "Baseline snapshot at history rollout") == "baseline"
    assert revision_event(1, "Buyer requirement updated") == "first_recorded"
    assert revision_event(3, "anything") == "updated"


def test_empty_history():
    assert customer_revision_view([]) == []
