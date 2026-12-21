# Term Life / Death Insurance Implementation Progress

## Phase 1: Foundation (Models, Migration, RBAC, Phase 1 Tests)
- **Models** (`app/models/term_life.py`, exported in `app/models/__init__.py`, registered in `alembic/env.py`):
  - `TlPlan` (`tl_plans`)
  - `TlPlanRate` (`tl_plan_rates`)
  - `TlPlanRider` (`tl_plan_riders`)
  - `TlProposal` (`tl_proposals`)
  - `TlPolicy` (`tl_policies`)
  - `TlPolicyNominee` (`tl_policy_nominees`)
  - `TlDeathClaim` (`tl_death_claims`)
  - `TlDeathClaimHistory` (`tl_death_claim_history`)
- **Migration**: `alembic/versions/a1f001000008_term_life_foundation.py` (revises `a1f001000007`).
- **RBAC** (`app/database/seed_permissions.py`, `app/database/seed_role_permissions.py`):
  - Added `tl_plan.{view,create,update}`, `tl_proposal.{view,create,update}`, `tl_underwriting.{view,decide}`, `tl_policy.{view,create,update,verify_payment}`, `tl_claim.{view,create,update,adjudicate,settle}`, `portal_user.manage_status`.
- **Tests**: `tests/test_term_life_phase1.py` (models, CHECK constraints, RBAC seeding).

## Phase 2: Catalog, Quote Engine, Proposals, Underwriting & Policies
- **Schemas**: `app/schemas/term_life.py` (`TlPlan*`, `TlPlanRate*`, `TlPlanRider*`, `TlQuote*`, `TlProposal*`, `TlPolicy*`, `TlNominee*`).
- **Services**:
  - `app/services/term_life_catalog_service.py`: Plans CRUD + `draft -> active -> retired` + active rating lock; non-overlapping `TlPlanRate` (409); `TlPlanRider` CRUD.
  - `app/services/term_life_quote_service.py`: Pure deterministic `calculate_term_life_quote` + `price_term_life_plan_from_db` (`Decimal` `ROUND_HALF_UP`, 422 on missing rate/entry-age mismatch).
  - `app/services/term_life_policy_service.py`: Proposal lifecycle + underwriting loading % + customer terms; policy issuance (`TLPOL-...`) with 100% nominee split & minor appointee validation; payment verification; ReportLab Schedule PDF.
- **Routes**: `app/routes/term_life_catalog.py`, `app/routes/term_life_policies.py` registered in `app/main.py` & `tests/conftest.py`.
- **Tests**: `tests/test_term_life_phase2.py`.

## Phase 3: Death Claims (Walk-in & Portal, Section 45, Suicide Clause, Riders, Nominee Split & Settlement PDF)
- **Schemas**: Extended `app/schemas/term_life.py` with `TlDeathClaim*` schemas.
- **Service**: `app/services/term_life_claim_service.py`:
  - Pure `evaluate_death_claim_rules` (active/grace check, Section 45 3-year contestability, 12-month suicide 80% premium refund, accidental death rider addition, exact `Decimal` nominee payout split, dynamic `required_documents` checklist).
  - Staff walk-in & portal intimation, document upload (`documents_submitted`), query, adjudication, settlement (closes policy to `claimed`), `TlDeathClaimHistory` timeline, and ReportLab Settlement Letter PDF.
- **Routes**: `app/routes/term_life_claims.py` (`router` + `portal_router`) registered in `app/main.py` & `tests/conftest.py`.
- **Tests**: `tests/test_term_life_phase3.py`.

## Phase 4: Nominee Email Alerts, Auto-Deactivation & Portal Account Control
- **Email Alerts**: `app/services/term_life_email_service.py` (`send_term_life_claim_alert` wrapping `send_notification_email` in `try/except`); triggered on `intimated`, `query_raised`, `approved`, `rejected`, and `settled` in `app/services/term_life_claim_service.py`.
- **Deceased Account Auto-Deactivation**: On death claim settlement, `settle_claim` sets the linked `CustomerPortalUser.status = "Inactive"`, revokes active sessions, writes `log_audit` (`reason=policyholder_deceased`), and creates staff `Notification`s if other active Health/Term Life policies exist on the customer.
- **Manual Portal Account Control**: `POST /api/v1/insurance/portal-users/{portal_user_id}/status` (`portal_user.manage_status`) in `app/routes/insurance_crm.py`.
- **Tests**: `tests/test_term_life_phase4.py`.

## Phase 5: KPI Analytics Summary, Customer Portal Read/PDF & Swagger Guide — COMPLETE
- **KPI Analytics**: `GET /api/v1/term-life/analytics/summary` (`tl_policy.view`) in `app/routes/term_life_policies.py` & `get_analytics_summary` in `app/services/term_life_policy_service.py`.
- **Customer Portal Read/PDF**: `GET /policies`, `GET /policies/{id}`, `GET /policies/{id}/schedule-pdf`, `GET /claims`, `GET /claims/{id}`, `GET /claims/{id}/timeline`, `GET /claims/{id}/settlement-pdf` under `/api/v1/customer-portal/term-life` in `app/routes/term_life_claims.py`.
- **Docs & Tests**: `docs/term_life_swagger.md` and `tests/test_term_life_phase5.py`.
- **Status**: Term Life / Death Insurance (Phases 1–5) COMPLETE.
