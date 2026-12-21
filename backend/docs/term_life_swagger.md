# Term Life / Death Insurance — Swagger (`/docs`) Testing Guide

Run the backend server (`uvicorn app.main:app --reload`) and open `http://127.0.0.1:8000/docs`.

---

## 1. Catalog Setup & Quote (Staff JWT)
1. **Create Plan**: `POST /api/v1/term-life/plans`
```json
{
  "name": "SecureTerm Shield",
  "plan_code": "TL-SHIELD-01",
  "term_min_years": 10,
  "term_max_years": 40,
  "min_entry_age": 18,
  "max_entry_age": 65,
  "sum_assured_options": [5000000, 10000000],
  "gst_percent": "18.00",
  "suicide_clause_months": 12,
  "contestability_years": 3
}
```
2. **Add Rate**: `POST /api/v1/term-life/rates`
```json
{
  "plan_id": "<PLAN_ID>",
  "age_min": 25,
  "age_max": 35,
  "gender": "male",
  "is_smoker": false,
  "term_years": 20,
  "sum_assured": "10000000.00",
  "annual_premium": "12000.00"
}
```
3. **Add Accidental Death Rider**: `POST /api/v1/term-life/riders`
```json
{
  "plan_id": "<PLAN_ID>",
  "name": "Accidental Death Benefit",
  "rider_code": "accidental_death",
  "payout_type": "fixed",
  "payout_value": "2000000.00",
  "premium_type": "fixed",
  "premium_value": "1000.00",
  "is_mandatory": false
}
```
4. **Activate Plan**: `POST /api/v1/term-life/plans/{plan_id}/activate`
5. **Calculate Quote**: `POST /api/v1/term-life/quote`
```json
{
  "plan_id": "<PLAN_ID>",
  "age": 30,
  "gender": "male",
  "is_smoker": false,
  "term_years": 20,
  "sum_assured": "10000000.00",
  "selected_rider_ids": ["<RIDER_ID>"]
}
```

---

## 2. Proposal, Underwriting & Multi-Nominee Policy Issuance (Staff JWT)
1. **Create Proposal**: `POST /api/v1/term-life/proposals`
```json
{
  "customer_id": "<CUSTOMER_ID>",
  "plan_id": "<PLAN_ID>",
  "term_years": 20,
  "sum_assured": "10000000.00",
  "is_smoker": false,
  "selected_rider_ids": ["<RIDER_ID>"],
  "medical_declaration": {"diabetes": false, "hypertension": false}
}
```
2. **Submit**: `POST /api/v1/term-life/proposals/{proposal_id}/submit`
3. **Underwriting Approval**: `POST /api/v1/term-life/proposals/{proposal_id}/underwriting-decision`
```json
{
  "decision": "approved",
  "loading_percent": "0.00",
  "note": "Standard risk"
}
```
4. **Customer Accepts Terms**: `POST /api/v1/term-life/proposals/{proposal_id}/customer-decision`
```json
{ "decision": "accepted" }
```
5. **Issue Policy with 100% Nominee Split**: `POST /api/v1/term-life/policies/issue`
```json
{
  "proposal_id": "<PROPOSAL_ID>",
  "start_date": "2022-01-01",
  "nominees": [
    {
      "full_name": "Ananya Rao",
      "relation": "spouse",
      "share_percent": "60.00",
      "email": "ananya@example.com",
      "bank_account_number": "123456789012",
      "bank_ifsc": "HDFC0000123"
    },
    {
      "full_name": "Aarav Rao",
      "relation": "son",
      "dob": "2016-05-10",
      "share_percent": "40.00",
      "appointee_name": "Ananya Rao",
      "appointee_relation": "mother"
    }
  ]
}
```
6. **Verify Payment & Activate**: `POST /api/v1/term-life/policies/{policy_id}/verify-payment`
```json
{ "decision": "verified" }
```
7. **Download Schedule PDF**: `GET /api/v1/term-life/policies/{policy_id}/schedule-pdf`

---

## 3. Death Claims: Walk-in, Portal, Section 45 & Suicide Clause
1. **Walk-in Intimation (Staff JWT)** — `POST /api/v1/term-life/claims`:
   - **Accidental (>= 3 years, Section 45 protected + rider payout)**:
```json
{
  "policy_id": "<POLICY_ID>",
  "reporter_name": "Ananya Rao",
  "reporter_relation": "spouse",
  "reporter_email": "ananya@example.com",
  "cause_of_death": "accidental",
  "date_of_death": "2025-06-01",
  "place_of_death": "Hyderabad"
}
```
   - **Suicide (< 12 months, triggers 80% premium refund)**:
```json
{
  "policy_id": "<POLICY_ID>",
  "reporter_name": "Ananya Rao",
  "reporter_relation": "spouse",
  "cause_of_death": "suicide",
  "date_of_death": "2022-06-01"
}
```
2. **Portal Intimation (Customer Portal JWT)** — `POST /api/v1/customer-portal/term-life/claims` (same body).
3. **Upload Death Certificate** — `POST /api/v1/term-life/claims/{claim_id}/documents/upload` (multipart `file` + `doc_type=death_certificate`).
4. **Adjudicate & Settle**:
   - `POST /api/v1/term-life/claims/{claim_id}/adjudicate` -> `{"decision": "approved"}`
   - `POST /api/v1/term-life/claims/{claim_id}/settle` -> `{"settlement_reference": "NEFT-TL-2026-01"}`
   - `GET /api/v1/term-life/claims/{claim_id}/settlement-pdf`

---

## 4. Portal Read/PDF, KPI Summary & Manual Portal Status
- **KPI Summary (Staff JWT)**: `GET /api/v1/term-life/analytics/summary`
- **Portal Policies & Claims (Portal JWT)**:
  - `GET /api/v1/customer-portal/term-life/policies`
  - `GET /api/v1/customer-portal/term-life/policies/{policy_id}/schedule-pdf`
  - `GET /api/v1/customer-portal/term-life/claims`
  - `GET /api/v1/customer-portal/term-life/claims/{claim_id}/timeline`
  - `GET /api/v1/customer-portal/term-life/claims/{claim_id}/settlement-pdf`
- **Manual Portal Account Control (Staff JWT with `portal_user.manage_status`)**:
  - `POST /api/v1/insurance/portal-users/{portal_user_id}/status`
```json
{
  "is_active": false,
  "reason": "Manual review hold"
}
```
