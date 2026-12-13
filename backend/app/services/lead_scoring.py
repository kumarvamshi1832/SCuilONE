
import re
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import event, func
from sqlalchemy.orm import Session

from app.models.activity import Activity
from app.models.buyer_requirement import BuyerRequirement
from app.models.deal import Deal
from app.models.email_log import EmailLog
from app.models.lead import Lead
from app.models.software_estimate import SoftwareEstimate
from app.models.software_growth_and_integrations import SoftwareMeeting
from app.models.software_requirement import SoftwareRequirement
from app.core.timeutils import utcnow_naive

HOT_THRESHOLD = 70
WARM_THRESHOLD = 40
STALE_AFTER_DAYS = 14
STALE_PENALTY = 10

DEAD_STATUSES = {"lost", "disqualified", "junk", "unqualified", "dead", "closed lost", "not interested"}
CONVERTED_STATUSES = {"converted", "won", "closed won", "customer"}

# (keyword found in lead.source, points) - first match wins
SOURCE_POINTS = [
    ("referral", 15), ("refer", 15), ("website", 10), ("walk", 10), ("event", 8),
    ("linkedin", 8), ("google", 8), ("facebook", 6), ("instagram", 6), ("cold", 3),
]
# (keyword found in lead.status, points) - first match wins; deeper stage = more points
STATUS_POINTS = [("negotiat", 22), ("proposal", 20), ("qualified", 18), ("contacted", 8), ("new", 0)]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_WON_LOST = {"won", "closed won", "closed_won", "closed-won", "lost", "closed lost", "closed_lost", "closed-lost"}


def _norm(value: str | None) -> str:
    return (value or "").strip().lower()


def _as_naive_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def label_for(score: int, status: str | None) -> str:
    s = _norm(status)
    if s in DEAD_STATUSES:
        return "Dead"
    if s in CONVERTED_STATUSES:
        return "Converted"
    if score >= HOT_THRESHOLD:
        return "Hot"
    if score >= WARM_THRESHOLD:
        return "Warm"
    return "Cold"


def compute_profile_score(lead) -> tuple[int, dict]:
    points: dict[str, int] = {}
    if lead.email and _EMAIL_RE.match(lead.email.strip()):
        points["email"] = 10
    if lead.phone and len(re.sub(r"\D", "", lead.phone)) >= 7:
        points["phone"] = 10
    source = _norm(lead.source)
    if source:
        points["source"] = next((p for kw, p in SOURCE_POINTS if kw in source), 4)
    if lead.notes and len(lead.notes.strip()) >= 20:
        points["notes"] = 5
    if lead.assigned_to:
        points["assigned"] = 5
    if lead.account_id:
        points["account"] = 5
    status_points = next((p for kw, p in STATUS_POINTS if kw in _norm(lead.status)), 0)
    if status_points:
        points["status"] = status_points
    return sum(points.values()), points


def compute_engagement(lead, facts: dict | None, now: datetime) -> tuple[int, dict]:
    """facts: {activity_count, first_activity_at, last_activity_at, has_open_deal, has_budget, has_inbound_email, ...}."""
    facts = facts or {}
    now_naive = _as_naive_utc(now) or utcnow_naive()
    points: dict[str, int] = {}
    count = int(facts.get("activity_count") or 0)
    if count:
        points["activities"] = min(count, 5) * 3

    created = _as_naive_utc(lead.created_at) or now_naive
    first_candidates = [
        _as_naive_utc(facts.get("first_activity_at")),
        _as_naive_utc(getattr(lead, "first_contacted_at", None)),
    ]
    first_valid = [dt for dt in first_candidates if dt is not None]
    first_at = min(first_valid) if first_valid else None
    if first_at is not None:
        delay = max(timedelta(0), first_at - created)
        if delay <= timedelta(hours=1):
            points["fast_response"] = 15
        elif delay <= timedelta(hours=24):
            points["fast_response"] = 10
        elif delay <= timedelta(hours=72):
            points["fast_response"] = 5

    last_at = _as_naive_utc(facts.get("last_activity_at"))
    if last_at and now_naive - last_at <= timedelta(days=7):
        points["recent_activity"] = 10
    if facts.get("has_inbound_email"):
        points["inbound_email"] = 10
    if facts.get("has_open_deal"):
        points["open_deal"] = 10
    if facts.get("has_budget"):
        points["budget_known"] = 10
    if facts.get("has_software_requirement"):
        points["software_requirement"] = 10
    if facts.get("completed_software_demo"):
        points["software_demo_completed"] = 15
    if facts.get("has_software_estimate"):
        points["software_estimate_active"] = 20
    if facts.get("completed_site_visit"):
        points["site_visit_completed"] = 15
    if facts.get("has_property_offer"):
        points["property_offer_submitted"] = 20

    status = _norm(lead.status)
    is_open = status not in DEAD_STATUSES and status not in CONVERTED_STATUSES
    last_touch = last_at or created
    if is_open and now_naive - last_touch > timedelta(days=STALE_AFTER_DAYS):
        points["stale"] = -STALE_PENALTY
    return sum(points.values()), points


def apply_score(lead, engagement_points: int, engagement_breakdown: dict | None) -> None:
    profile_points, profile_breakdown = compute_profile_score(lead)
    status = _norm(lead.status)
    total = max(0, min(100, profile_points + engagement_points))
    if status in DEAD_STATUSES:
        total = 0
    lead.engagement_score = engagement_points
    lead.score = total
    lead.score_label = label_for(total, lead.status)
    lead.score_breakdown = {
        "profile": profile_breakdown,
        "engagement": engagement_breakdown or {},
        "total": total,
    }


# Keep the profile part (and the total) fresh on every save, without extra queries.
@event.listens_for(Lead, "before_insert")
@event.listens_for(Lead, "before_update")
def _auto_score_on_save(mapper, connection, lead) -> None:
    existing = lead.score_breakdown or {}
    apply_score(lead, int(lead.engagement_score or 0), existing.get("engagement"))


# ------------------------------------------------------------------ engagement facts
def _merge_touch_facts(facts: dict, lead_id, count: int, first_at: datetime | None, last_at: datetime | None) -> None:
    if lead_id not in facts:
        return
    entry = facts[lead_id]
    entry["activity_count"] = int(entry.get("activity_count") or 0) + int(count or 0)
    f_naive = _as_naive_utc(first_at)
    l_naive = _as_naive_utc(last_at)
    if f_naive is not None:
        prev_first = _as_naive_utc(entry.get("first_activity_at"))
        entry["first_activity_at"] = min(prev_first, f_naive) if prev_first is not None else f_naive
    if l_naive is not None:
        prev_last = _as_naive_utc(entry.get("last_activity_at"))
        entry["last_activity_at"] = max(prev_last, l_naive) if prev_last is not None else l_naive


def load_engagement_facts(db: Session, tenant_id: uuid.UUID, lead_ids: list) -> dict:
    """Grouped queries for any number of leads (no per-lead queries)."""
    if not lead_ids:
        return {}
    facts: dict = {lid: {} for lid in lead_ids}

    for lead_id, count, first_at, last_at in (
        db.query(
            Activity.lead_id,
            func.count(Activity.id),
            func.min(Activity.created_at),
            func.max(Activity.created_at),
        )
        .filter(Activity.tenant_id == tenant_id, Activity.lead_id.in_(lead_ids))
        .group_by(Activity.lead_id)
        .all()
    ):
        _merge_touch_facts(facts, lead_id, count, first_at, last_at)

    # Quick call logs & meetings (SoftwareMeeting)
    for lead_id, count, first_at, last_at in (
        db.query(
            SoftwareMeeting.lead_id,
            func.count(SoftwareMeeting.id),
            func.min(SoftwareMeeting.created_at),
            func.max(SoftwareMeeting.created_at),
        )
        .filter(
            SoftwareMeeting.tenant_id == tenant_id,
            SoftwareMeeting.lead_id.in_(lead_ids),
            SoftwareMeeting.status != "Cancelled",
        )
        .group_by(SoftwareMeeting.lead_id)
        .all()
    ):
        _merge_touch_facts(facts, lead_id, count, first_at, last_at)

    # Email logs (excluding failed SMTP attempts)
    for lead_id, count, first_at, last_at in (
        db.query(
            EmailLog.lead_id,
            func.count(EmailLog.id),
            func.min(EmailLog.occurred_at),
            func.max(EmailLog.occurred_at),
        )
        .filter(
            EmailLog.tenant_id == tenant_id,
            EmailLog.lead_id.in_(lead_ids),
            EmailLog.status != "Failed",
        )
        .group_by(EmailLog.lead_id)
        .all()
    ):
        _merge_touch_facts(facts, lead_id, count, first_at, last_at)

    for (lead_id,) in (
        db.query(EmailLog.lead_id)
        .filter(
            EmailLog.tenant_id == tenant_id,
            EmailLog.lead_id.in_(lead_ids),
            EmailLog.direction == "Inbound",
        )
        .distinct()
        .all()
    ):
        if lead_id in facts:
            facts[lead_id]["has_inbound_email"] = True

    # Software high-intent signals: documented requirement, completed Demo/Workshop, Sent/Accepted Estimate
    for (lead_id,) in (
        db.query(SoftwareRequirement.lead_id)
        .filter(
            SoftwareRequirement.tenant_id == tenant_id,
            SoftwareRequirement.lead_id.in_(lead_ids),
            SoftwareRequirement.status != "Rejected",
        )
        .distinct()
        .all()
    ):
        if lead_id in facts:
            facts[lead_id]["has_software_requirement"] = True

    for (lead_id,) in (
        db.query(SoftwareMeeting.lead_id)
        .filter(
            SoftwareMeeting.tenant_id == tenant_id,
            SoftwareMeeting.lead_id.in_(lead_ids),
            SoftwareMeeting.meeting_type.in_(("Demo", "Workshop")),
            SoftwareMeeting.status == "Completed",
        )
        .distinct()
        .all()
    ):
        if lead_id in facts:
            facts[lead_id]["completed_software_demo"] = True

    for (est_lead_id, req_lead_id) in (
        db.query(SoftwareEstimate.lead_id, SoftwareRequirement.lead_id)
        .outerjoin(SoftwareRequirement, SoftwareRequirement.id == SoftwareEstimate.software_requirement_id)
        .filter(
            SoftwareEstimate.tenant_id == tenant_id,
            SoftwareEstimate.status.in_(("Sent", "Accepted")),
            (SoftwareEstimate.lead_id.in_(lead_ids)) | (SoftwareRequirement.lead_id.in_(lead_ids)),
        )
        .all()
    ):
        lid = est_lead_id or req_lead_id
        if lid in facts:
            facts[lid]["has_software_estimate"] = True

    for (lead_id, stage) in (
        db.query(Deal.lead_id, Deal.stage)
        .filter(Deal.tenant_id == tenant_id, Deal.lead_id.in_(lead_ids))
        .all()
    ):
        if _norm(stage) not in _WON_LOST:
            facts[lead_id]["has_open_deal"] = True

    for model in (BuyerRequirement, SoftwareRequirement):
        for (lead_id,) in (
            db.query(model.lead_id)
            .filter(
                model.tenant_id == tenant_id,
                model.lead_id.in_(lead_ids),
                (model.min_budget.isnot(None)) | (model.max_budget.isnot(None)),
            )
            .all()
        ):
            facts[lead_id]["has_budget"] = True
    # Real Estate high-intent buying signals: completed SiteVisit & submitted PropertyOffer
    from app.models.property_match import PropertyMatch
    from app.models.property_offer import PropertyOffer
    from app.models.site_visit import SiteVisit

    match_rows = (
        db.query(PropertyMatch.id, BuyerRequirement.lead_id)
        .join(BuyerRequirement, BuyerRequirement.id == PropertyMatch.buyer_requirement_id)
        .filter(
            PropertyMatch.tenant_id == tenant_id,
            BuyerRequirement.lead_id.in_(lead_ids),
        )
        .all()
    )
    if match_rows:
        match_to_lead = {mid: lid for mid, lid in match_rows if lid is not None}
        match_ids = list(match_to_lead.keys())
        if match_ids:
            for (mid,) in (
                db.query(SiteVisit.property_match_id)
                .filter(
                    SiteVisit.tenant_id == tenant_id,
                    SiteVisit.property_match_id.in_(match_ids),
                    SiteVisit.status == "Completed",
                )
                .distinct()
                .all()
            ):
                lid = match_to_lead.get(mid)
                if lid is not None:
                    facts[lid]["completed_site_visit"] = True

            for (mid,) in (
                db.query(PropertyOffer.property_match_id)
                .filter(
                    PropertyOffer.tenant_id == tenant_id,
                    PropertyOffer.property_match_id.in_(match_ids),
                    PropertyOffer.status.notin_(("Rejected", "Withdrawn", "Expired")),
                )
                .distinct()
                .all()
            ):
                lid = match_to_lead.get(mid)
                if lid is not None:
                    facts[lid]["has_property_offer"] = True

    return facts


def recalculate_lead(db: Session, lead: Lead, facts: dict | None = None, now: datetime | None = None) -> Lead:
    now = now or utcnow_naive()
    if facts is None:
        facts = load_engagement_facts(db, lead.tenant_id, [lead.id]).get(lead.id, {})
    engagement, breakdown = compute_engagement(lead, facts, now)
    apply_score(lead, engagement, breakdown)
    lead.scored_at = now
    return lead


def recalculate_lead_by_id(db: Session, tenant_id: uuid.UUID, lead_id: uuid.UUID | None) -> Lead | None:
    if not lead_id:
        return None
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if not lead:
        return None
    return recalculate_lead(db, lead)


def recalculate_lead_for_property_match(
    db: Session,
    tenant_id: uuid.UUID,
    property_match_id: uuid.UUID | None,
) -> Lead | None:
    if not property_match_id:
        return None
    from app.models.property_match import PropertyMatch

    row = (
        db.query(BuyerRequirement.lead_id)
        .join(PropertyMatch, PropertyMatch.buyer_requirement_id == BuyerRequirement.id)
        .filter(
            PropertyMatch.id == property_match_id,
            PropertyMatch.tenant_id == tenant_id,
            BuyerRequirement.tenant_id == tenant_id,
        )
        .first()
    )
    if not row or not row[0]:
        return None
    return recalculate_lead_by_id(db, tenant_id, row[0])


def recalculate_tenant(db: Session, tenant_id: uuid.UUID, limit: int | None = None, batch: int = 500) -> int:
    """Rescore a tenant's leads in batches. Returns how many were scored."""
    now = utcnow_naive()
    done = 0
    last_id = None
    while limit is None or done < limit:
        chunk_size = batch if limit is None else min(batch, limit - done)
        q = db.query(Lead).filter(Lead.tenant_id == tenant_id).order_by(Lead.id)
        if last_id is not None:
            q = q.filter(Lead.id > last_id)
        leads = q.limit(chunk_size).all()
        if not leads:
            break
        facts = load_engagement_facts(db, tenant_id, [l.id for l in leads])
        for lead in leads:
            recalculate_lead(db, lead, facts.get(lead.id, {}), now)
        db.commit()
        done += len(leads)
        last_id = leads[-1].id
    return done
