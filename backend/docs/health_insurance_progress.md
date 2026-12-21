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

## Day 3 — Phase 3 (Policy Issuance, Payment Verification, Documents & Free-Look Cancel) — DONE (pending Windows pytest)
- Added Phase 3 schemas in `app/schemas/insurance_day3.py`, `app/services/insurance_policy_service.py`, `app/routes/insurance_policies.py`, and registered router in `app/main.py` and `tests/conftest.py`.
- Features: policy issuance from approved proposal (`INSPOL-...`), `InsPolicyMember` + conditions snapshot, `start_date`/`end_date`/`free_look_end_date` (+15 days), nominee details, policy document upload, manual payment entry + finance verification (`verified -> active` / `rejected`), and 15-day free-look cancellation.
- Added `tests/test_insurance_day3_policies.py`.
- **Day 3 Phase 4 (Claims, Rule Engine & Timeline)**:
  - Implemented deterministic Claim Rule Engine (`evaluate_claim_rules`, `Decimal` `ROUND_HALF_UP`, no AI) in `app/services/insurance_claim_service.py`: policy period/active check, initial/PED/specific-disease waiting periods, exclusions match, room rent cap + proportionate deduction, procedure sub-limits, age-based co-pay, and remaining sum insured cap.
  - Added Cashless (`preauth` -> `preauth-decision` -> `final-bill` -> `adjudicate` -> `settle`) and Reimbursement (`reimbursement` -> `query` / `resubmit` -> `adjudicate` -> `settle`) flows plus `rule-preview` and `GET /{claim_id}/timeline` (`InsClaimStatusHistory`) in `app/routes/insurance_claims.py`.
  - Registered `insurance_claims_router` in `app/main.py` and `tests/conftest.py`; added `tests/test_insurance_day3_claims.py`.
- **Day 3 Phase 5 (Customer Portal Day 3, Tests & Swagger Docs)**:
  - Extended `app/services/insurance_portal_service.py` and `app/routes/customer_portal_insurance.py` with customer-scoped proposals, policies + documents, 15-day free-look cancel, reimbursement claim submission/resubmission, and claim status timeline.
  - Added `tests/test_insurance_day3_portal.py` and `docs/health_insurance_day3_swagger.md`.

## Day 3 Enhancements (Top-Up Deductible, Loading Reason, Customer Terms & Free-Look Refund) — DONE (pending Windows alembic & pytest)
- Migration `a1f001000006` (`alembic/versions/a1f001000006_insurance_day3_enhancements.py`, revises `a1f001000005`):
  - Added `deductible_amount` (`Numeric(14, 2)`) on `ins_plans` & `ins_policies`.
  - Added `loading_reason`, `customer_acceptance_status` (`pending|accepted|declined`), `customer_accepted_at` on `ins_proposals`.
  - Added `refund_status` (`not_applicable|pending|processed`), `refund_amount`, `refund_mode`, `refund_reference`, `refunded_at` on `ins_policies`.
- Implemented in `insurance_proposal_service.py`, `insurance_portal_service.py`, `insurance_policy_service.py`, `insurance_claim_service.py`, `insurance_proposals.py`, `insurance_policies.py`, `customer_portal_insurance.py`.
- Added `tests/test_insurance_day3_enhancements.py`.

## Day 4 — Phase 1 (Models, Migration `a1f001000007`, RBAC Permissions) — DONE (pending Windows alembic & pytest)
- Migration `a1f001000007` (`alembic/versions/a1f001000007_insurance_day4_foundation.py`, revises `a1f001000006`):
  - Added `selected_riders` (`JSONB`) on `ins_proposals` and `ins_policies`.
  - Added `renewal_of_policy_id`, `cumulative_bonus_percent`, `grace_period_end_date`, and `'lapsed'` status on `ins_policies`.
  - Created `ins_commission_ledger` (`InsCommissionLedger`) and `ins_policy_endorsements` (`InsPolicyEndorsement`).
- Seeded Day 4 RBAC permissions: `ins_commission.payout`, `ins_endorsement.{view,create,decide}`, `ins_analytics.view`.
- Added `tests/test_insurance_day4_phase1.py`.

## Day 4 — Phase 2 (Rider-to-Policy Snapshot, Claim Waiver & Missing Room-Rent Warning) — DONE (pending Windows pytest)
- Copied `breakdown_json["riders"]` into `InsProposal.selected_riders` (`insurance_proposal_service.py`) and `InsPolicy.selected_riders` (`insurance_policy_service.py`).
- Exposed `selected_riders` on `InsProposalResponse` and `InsPolicyResponse` (`insurance_day3.py`).
- Updated `evaluate_claim_rules` (`insurance_claim_service.py`) with `_has_room_rent_waiver_rider` to bypass room-rent cap & proportionate deduction when active, and flag `room_rent_missing_warning` + `warnings` when `room_rent_per_day` is omitted on a capped policy.
- Added `tests/test_insurance_day4_phase2.py`.

## Day 4 — Operational Features (PDFs & Worker Lifecycle Job) — DONE
- Added `app/services/insurance_pdf_service.py` (`generate_policy_schedule_pdf`, `generate_health_ecard_pdf` via `reportlab`, masking PAN/ID/phone) and `get_policy_pdf_bytes` in `app/services/insurance_policy_service.py`.
- Added downloadable PDF endpoints on `app/routes/insurance_policies.py` (`GET /{policy_id}/schedule-pdf`, `GET /{policy_id}/ecard-pdf`) and `app/routes/customer_portal_insurance.py` (`GET /policies/{policy_id}/schedule-pdf`, `GET /policies/{policy_id}/ecard-pdf`, strictly owned policies only -> 404 otherwise).
- Added idempotent `insurance_lifecycle_job` in `app/worker/jobs.py` (registered in `JOBS` as `"insurance_lifecycle"`): `active -> grace_period` (+30d), `grace_period -> lapsed`, idempotent renewal-due notifications (30d/7d/1d/grace), and expired pending quote alerts without violating `ck_ins_plan_sugg_decision`, with counts-only audit logs.
- Added `app/services/insurance_upload_service.py` (reusing `documents.py` file type/size/magic-byte validation & Cloudinary upload) + `add_claim_document` in `app/services/insurance_claim_service.py`, and multipart `/documents/upload` endpoints on `insurance_proposals.py`, `insurance_policies.py`, `insurance_claims.py`, and `customer_portal_insurance.py` (owned claims only -> 404 otherwise).
- Added `tests/test_insurance_day4_ops.py` (PDFs, worker lifecycle job, and mocked Cloudinary file uploads) and wired `portal_ins_route`/`insurance_day4_route` in `tests/conftest.py`.

## Day 4+ Real-World Additions (No DB/Migration Changes)
- **Portal Self-Service Renewal & Payment Proof Upload**: `POST /api/v1/customer-portal/insurance/policies/{policy_id}/renew` and `POST /api/v1/customer-portal/insurance/policies/{policy_id}/payments/upload` (owned policies only, 404 otherwise) in `app/routes/customer_portal_insurance.py`.
- **Section 80D Tax Certificate & Claim Pre-Auth / Settlement Letter PDFs**: `generate_80d_tax_certificate_pdf` & `generate_claim_letter_pdf` in `app/services/insurance_pdf_service.py`; `get_policy_tax_certificate_pdf_bytes` in `app/services/insurance_policy_service.py`; `get_claim_letter_pdf_bytes` in `app/services/insurance_claim_service.py`; staff & portal PDF endpoints in `app/routes/insurance_policies.py`, `app/routes/insurance_claims.py`, and `app/routes/customer_portal_insurance.py`.
- **Side-by-Side Plan Comparison**: `PlanCompareRequest`/`PlanCompareItem`/`PlanCompareResponse` in `app/schemas/insurance_catalog.py`, `compare_plans` in `app/services/insurance_catalog_service.py`, and `POST /api/v1/insurance/plans/compare` in `app/routes/insurance_catalog.py`.
- **Best-Effort Email Alerts**: Created `app/services/insurance_email_service.py` wrapping `send_notification_email` in `try/except`; triggered on policy activation (`insurance_policy_service.py`), underwriting `more_info_requested` (`insurance_proposal_service.py`), claim `preauth_approved` / `query_raised` / `settled` (`insurance_claim_service.py`), and `insurance_lifecycle_job` renewal reminders (`app/worker/jobs.py`).
- **Tests**: Added `tests/test_insurance_day4_plus.py` (4 tests covering portal renew/upload, 80D & claim letter PDFs, plan compare, and email triggers/SMTP resilience).
