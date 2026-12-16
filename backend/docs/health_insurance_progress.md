# Health Insurance — Progress & Handoff

## Day 2 — Checkpoint 2.1 (Bridge Columns & Requirement/Suggestion Models) — DONE
- Migration: `a1f001000004` (`alembic/versions/a1f001000004_day2_insurance_bridge_requirements.py`, revises `a1f001000003`).
- Changed: `app/models/insurance.py`, `alembic/env.py` (`ins_customers.phone` nullable for email-only contacts; added `contact_id`, `account_id`, `deal_id`, `core_lead_id` to `ins_customers` & `ins_leads`; added `InsPlanRequirement` & `InsPlanSuggestion`).
- Verified: `alembic upgrade head` -> `downgrade -1` -> `upgrade head` + `alembic check` (0 `ins_*` drift).

## Day 2 — Checkpoint 2.2 (Premium Calculator Service) — DONE
- Added: `app/services/insurance_quote_service.py`, `tests/test_insurance_quote_service.py` (no routes, no commits).
- Pure `calculate_plan_quote(...)` with `Decimal` + `ROUND_HALF_UP`, deterministic `as_of`, proposer (`self` or eldest) rider age checks (optional out-of-range skipped in `breakdown_json`, mandatory out-of-range `422`), and `422` naming member on missing rate or entry-age mismatch.
- Thin DB wrappers: `price_plan_from_db` and `match_active_plans_from_db` (active plans + active rates only).
- Verified: `pytest tests/test_insurance_quote_service.py -v` (6 passed).

## Day 3 — Phase 1 (Models, Migration `a1f001000005`, Quote Expiry, Permissions) — DONE
- Migration `a1f001000005` (`alembic/versions/a1f001000005_day3_insurance_proposals_policies_claims.py`, revises `a1f001000004`): added `InsPlanSuggestion.valid_until` (30d expiry in `suggest_plan`, `400` on expired in portal `respond_to_suggestion`) + `InsProposal`, `InsPolicy`, `InsPolicyMember`, `InsPolicyPayment`, `InsClaim`, `InsClaimStatusHistory`.
- Seeded RBAC permissions in `seed_permissions.py`, `seed_role_permissions.py`, `tests/conftest.py`: `ins_proposal.{view,create,update}`, `ins_underwriting.{view,decide}`, `ins_policy.{view,create,update,verify_payment}`, `ins_claim.{view,create,update,adjudicate}`.
- Verified `alembic upgrade head` -> `downgrade -1` -> `upgrade head` + `alembic check` (0 `ins_*` drift) and `tests/test_insurance_day3_phase1.py` (3 passed).

## Day 3 — Phase 2 (Proposals & Underwriting Queue) — DONE
- Added `app/schemas/insurance_day3.py`, `app/services/insurance_proposal_service.py`, `app/routes/insurance_proposals.py`, `tests/test_insurance_day3_proposals.py`; registered in `app/main.py` and `tests/conftest.py`.
- Rules: proposal from `interested` unexpired suggestion only (`INSP-...`), document upload, `draft -> submitted -> under_review -> more_info_requested -> approved / rejected`, deterministic `Decimal` loading recalculation, exclusions, audit logs.
- Verified: `tests/test_insurance_day3_proposals.py` (2 passed).
