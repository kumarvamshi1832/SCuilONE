"""Customer-facing view of buyer requirement revisions.

The staff revision log (`buyer_requirement_revisions`) stores the complete requirement after every create/update,
including internal fields (assignee, lead/contact ids, staff notes) and free-text staff change reasons.  Customers
must only ever see the fields they can already see on their requirement, and never staff identities, so this module
projects the raw rows onto that safe subset and computes the per-revision changes.
"""
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

# (key, label) of the requirement fields a customer may see - the same fields returned by the customer
# GET /buyer-requirements/{id} endpoint.  Everything else in a snapshot is internal.
CUSTOMER_VISIBLE_FIELDS: tuple[tuple[str, str], ...] = (
    ("requirement_type", "Requirement type"),
    ("property_type", "Property type"),
    ("preferred_city", "Preferred city"),
    ("preferred_location", "Preferred location"),
    ("min_budget", "Minimum budget"),
    ("max_budget", "Maximum budget"),
    ("bedrooms", "Bedrooms"),
    ("min_area", "Minimum area"),
    ("max_area", "Maximum area"),
    ("area_unit", "Area unit"),
    ("status", "Status"),
)

_NUMERIC_FIELDS = {"min_budget", "max_budget", "bedrooms", "min_area", "max_area"}

# change_reason values written by the routes that create the first revision of a requirement.
CREATED_REASONS = ("Initial requirement", "Requirement submitted by customer")
BASELINE_PREFIX = "Baseline snapshot"

CUSTOMER_UPDATER = "You"
STAFF_UPDATER = "Our team"


def _normalise(key: str, value: Any) -> Any:
    """Comparable form of a stored value (50 == 50.0 == "50.00"; blank == None)."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if key in _NUMERIC_FIELDS:
        try:
            return Decimal(str(value)).normalize()
        except (InvalidOperation, ValueError):
            return value
    return value


def _visible(snapshot: dict | None) -> dict:
    snapshot = snapshot or {}
    return {key: snapshot.get(key) for key, _label in CUSTOMER_VISIBLE_FIELDS}


def revision_event(revision_number: int, change_reason: str | None) -> str:
    """created | baseline | first_recorded | updated - never claims more than was actually recorded."""
    if revision_number != 1:
        return "updated"
    reason = (change_reason or "").strip()
    if reason in CREATED_REASONS:
        return "created"
    if reason.startswith(BASELINE_PREFIX):
        return "baseline"
    return "first_recorded"


def customer_revision_view(revisions: Iterable[Any]) -> list[dict]:
    """Newest-first list of customer-safe revisions.

    `revisions` are BuyerRequirementRevision rows of ONE requirement (any order).  Each item carries the visible
    snapshot at that revision and `changes` against the previous revision, so the previous values come from what was
    really recorded - nothing is inferred or invented.  `updated_by` is "You" for revisions written without a staff
    user (the customer portal) and "Our team" otherwise; staff names and reasons are intentionally not exposed.
    """
    ordered = sorted(revisions, key=lambda r: r.revision_number)
    labels = dict(CUSTOMER_VISIBLE_FIELDS)
    result: list[dict] = []
    previous: dict | None = None
    for row in ordered:
        current = _visible(row.snapshot)
        changes = []
        if previous is not None:
            for key, _label in CUSTOMER_VISIBLE_FIELDS:
                if _normalise(key, previous[key]) != _normalise(key, current[key]):
                    changes.append({"field": key, "label": labels[key], "previous": previous[key], "updated": current[key]})
        result.append({
            "id": str(row.id),
            "revision_number": row.revision_number,
            "event": revision_event(row.revision_number, row.change_reason),
            "updated_by": STAFF_UPDATER if row.changed_by else CUSTOMER_UPDATER,
            "created_at": row.created_at,
            "snapshot": current,
            "changes": changes,
        })
        previous = current
    result.reverse()
    return result
