# Health Insurance Day 3 — Swagger (`/docs`) End-to-End Guide

## 1. Staff Login (Swagger Authorize)
Use `POST /api/v1/auth/login` with:
- **Email**: `kumarvamshi1805@gmail.com`
- **Password**: `9063073034@VaMs`

Click **Authorize** in Swagger (`/docs`) and paste the returned `access_token`.

---

## 2. Proposals & Underwriting Queue
1. **Create Proposal from Accepted Suggestion** (`POST /api/v1/insurance/proposals`)
   ```json
   {
     "suggestion_id": "<ACCEPTED_SUGGESTION_UUID>",
     "form_data": {"occupation": "Software Engineer", "annual_income": 1800000},
     "medical_declaration": {"diabetes_type_2": true, "since_year": 2021},
     "documents": [
       {"doc_type": "kyc_pan", "file_name": "ravi_pan.pdf", "url": "https://cdn.example.com/ravi_pan.pdf"}
     ]
   }
   ```
2. **Submit Proposal to Underwriting** (`POST /api/v1/insurance/proposals/{proposal_id}/submit`)
3. **Underwriter Queue** (`GET /api/v1/insurance/underwriting/queue`)
4. **Underwriting Decision with Loading & Exclusions** (`POST /api/v1/insurance/underwriting/{proposal_id}/decision`)
   ```json
   {
     "decision": "approved",
     "loading_percent": 15.00,
     "exclusions": ["Pre-existing knee surgery for 24 months"],
     "underwriter_notes": "Approved with 15% diabetes loading."
   }
   ```

---

## 3. Policy Issuance, Payments & Free-Look Cancel
1. **Issue Policy from Approved Proposal** (`POST /api/v1/insurance/policies/issue`)
   ```json
   {
     "proposal_id": "<APPROVED_PROPOSAL_UUID>",
     "start_date": "2026-01-01",
     "nominee_name": "Priya Sharma",
     "nominee_relation": "spouse",
     "nominee_phone": "9876543211",
     "policy_documents": [
       {"doc_type": "policy_schedule", "file_name": "INSPOL_schedule.pdf", "url": "https://cdn.example.com/schedule.pdf"}
     ]
   }
   ```
2. **Record Manual Payment** (`POST /api/v1/insurance/policies/{policy_id}/payments`)
   ```json
   {
     "amount": 25875.00,
     "payment_mode": "upi",
     "reference_number": "UPI-2026-889900",
     "receipt_url": "https://cdn.example.com/upi_receipt.png"
   }
   ```
3. **Finance Verify Payment (Activates Policy)** (`POST /api/v1/insurance/policies/{policy_id}/payments/{payment_id}/verify`)
   ```json
   {
     "decision": "verified",
     "verification_notes": "UTR matched in bank statement."
   }
   ```
4. **15-Day Free-Look Cancel** (`POST /api/v1/insurance/policies/{policy_id}/free-look-cancel`)
   ```json
   {
     "reason": "Customer requested cancellation within 15-day free-look window",
     "cancel_date": "2026-01-10"
   }
   ```

---

## 4. Claims, Deterministic Rule Engine & Timeline
1. **Preview Deterministic Rule Engine** (`POST /api/v1/insurance/claims/rule-preview`)
   ```json
   {
     "policy_id": "<POLICY_UUID>",
     "policy_member_id": "<POLICY_MEMBER_UUID>",
     "claim_type": "reimbursement",
     "diagnosis": "Right Eye Cataract",
     "procedure_category": "cataract",
     "is_ped_related": false,
     "is_specific_disease": false,
     "admission_date": "2026-06-01",
     "discharge_date": "2026-06-03",
     "room_rent_per_day": 10000,
     "claimed_amount": 100000
   }
   ```
2. **Cashless Flow**:
   - `POST /api/v1/insurance/claims/cashless/preauth`
   - `POST /api/v1/insurance/claims/{claim_id}/preauth-decision` (`approve` / `deny`)
   - `POST /api/v1/insurance/claims/{claim_id}/final-bill`
   - `POST /api/v1/insurance/claims/{claim_id}/adjudicate` (`approve` / `partial_approve` / `reject`)
   - `POST /api/v1/insurance/claims/{claim_id}/settle` (decrements `remaining_sum_insured`)
3. **Reimbursement Flow**:
   - `POST /api/v1/insurance/claims/reimbursement`
   - `POST /api/v1/insurance/claims/{claim_id}/query` → `POST /api/v1/insurance/claims/{claim_id}/resubmit`
   - `POST /api/v1/insurance/claims/{claim_id}/adjudicate` → `POST /api/v1/insurance/claims/{claim_id}/settle`
4. **Claim Status Timeline**:
   - `GET /api/v1/insurance/claims/{claim_id}/timeline`

---

## 5. Customer Portal (Day 3)
Authenticated as a customer portal user (`/api/v1/customer-portal/insurance/*`):
- `GET /proposals` and `GET /proposals/{proposal_id}`
- `GET /policies` and `GET /policies/{policy_id}`
- `POST /policies/{policy_id}/free-look-cancel`
- `POST /claims/reimbursement`
- `POST /claims/{claim_id}/resubmit`
- `GET /claims`, `GET /claims/{claim_id}`, and `GET /claims/{claim_id}/timeline`

---

## 6. Day 3 Enhancements (Top-Up Deductible, Loading Reason, Customer Terms & Free-Look Refund)

1. **Top-Up Plan Deductible** (`POST /api/v1/insurance/plans`):
   ```json
   {
     "name": "Super Top-Up Shield",
     "plan_code": "TOPUP-3L",
     "plan_type": "top_up",
     "sum_insured_options": [1000000],
     "tenure_options": [1],
     "deductible_amount": 300000.00
   }
   ```
   - Copied to `InsPolicy.deductible_amount` on issuance and automatically subtracted in `evaluate_claim_rules` (`after_sub_limit` -> `deductible_deduction` -> `after_deductible` -> co-pay -> remaining SI cap).

2. **Mandatory Loading Reason** (`POST /api/v1/insurance/underwriting/{proposal_id}/decide`):
   - Whenever `decision == "approved"` and `loading_percent > 0`, `loading_reason` (or `underwriter_notes`) is required (`400` if omitted).

3. **Customer Accept / Decline Terms** (after underwriting approval):
   - **Customer Portal**: `POST /api/v1/customer-portal/insurance/proposals/{proposal_id}/respond-terms`
   - **Staff**: `POST /api/v1/insurance/proposals/{proposal_id}/customer-terms`
   ```json
   {
     "decision": "accepted",
     "note": "Customer accepted 15% loading and exclusions"
   }
   ```
   - Policy issuance (`POST /api/v1/insurance/policies/issue`) is blocked (`400`) if `customer_acceptance_status == "declined"`.

4. **Free-Look Refund Payout** (`POST /api/v1/insurance/policies/{policy_id}/refund`):
   - Free-look cancellation automatically sets `refund_status = "pending"` and `refund_amount` = total verified payments (when > 0).
   - Finance/Admin records the payout (`ins_policy.verify_payment`):
   ```json
   {
     "refund_mode": "neft",
     "refund_reference": "UTR-REFUND-2026-001",
     "notes": "Full premium refunded within 7 working days"
   }
   ```
