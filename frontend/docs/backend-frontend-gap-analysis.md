# SCuilONE: backend-to-frontend gap analysis

Generated 2026-12-09 on branch `frontend-bavya` at commit `3dfea73`. Frontend-only work: no file under `backend/` was changed.

**How the numbers were produced.** The backend inventory is not hand-written: it was exported from the FastAPI application's own OpenAPI document (so it lists only routes that are actually mounted) and combined with an AST scan of `backend/app/routes/*.py` for permission and module guards. The frontend side is a scan of every `/api/v1/...` path string in `frontend/src` (services, pages and components, with per-file base-URL constants resolved). A path that appears in the frontend only counts as 'connected': it shows a call exists, not that every user can reach it. Anything the scan could not see (URLs built by concatenation) was checked by hand and is marked as such.

## 1. Backend module inventory

662 operations are mounted. Routers that are commented out in `backend/app/main.py` (their paths return 404): `platform_admin`, `platform_operations`, `tasks`, `trash`, `forecast`, `email_logs`, `email_webhook`, `custom_fields`.

| Tag (router) | Operations | Already connected | Implemented in this change |
|---|---:|---:|---:|
| Customer Portal | 72 | 71 | 1 |
| Rentals and Leases | 39 | 37 | 2 |
| Software CRM Lifecycle | 33 | 33 | 0 |
| Real Estate Agency Collaboration | 30 | 29 | 0 |
| Customer Portal - Lifecycle, Handover and After-sales | 28 | 28 | 0 |
| Tenant Subscription & Billing | 25 | 22 | 0 |
| Tenant Subscription & Billing (Alias) | 25 | 0 | 0 |
| Real Estate Collaborative Workflows | 22 | 22 | 0 |
| Authentication | 18 | 14 | 2 |
| Customer Portal - Real Estate Booking Journey | 18 | 16 | 2 |
| Customer Portal - Software CRM | 18 | 17 | 1 |
| Real Estate Finance, Commissions & Owner Portal | 17 | 17 | 0 |
| Tenant Billing (Alias) | 14 | 0 | 0 |
| Software Invoices and Billing | 13 | 11 | 2 |
| Software Support, Warranty, AMC & SLA | 13 | 13 | 0 |
| Customer Chat - Staff | 12 | 11 | 1 |
| Software Estimates | 11 | 7 | 4 |
| Users | 10 | 10 | 0 |
| Webhooks & Integrations | 10 | 8 | 0 |
| Pipelines | 9 | 9 | 0 |
| Software Meetings & Calls | 9 | 9 | 0 |
| Buildings | 8 | 5 | 3 |
| Leads | 8 | 8 | 0 |
| Software Contracts | 8 | 8 | 0 |
| Software Time Tracking | 8 | 6 | 2 |
| Workflows | 8 | 8 | 0 |
| Accounts | 7 | 7 | 0 |
| Activities & Tasks | 7 | 7 | 0 |
| Bookings | 7 | 7 | 0 |
| Property Offers | 7 | 5 | 2 |
| Buyer Requirements | 6 | 6 | 0 |
| Contacts | 6 | 6 | 0 |
| Customer Support | 6 | 6 | 0 |
| Deals | 6 | 6 | 0 |
| Documents | 6 | 6 | 0 |
| Dynamic Form Builder | 6 | 6 | 0 |
| Import & Export | 6 | 0 | 0 |
| Projects | 6 | 5 | 1 |
| Property Matches | 6 | 5 | 1 |
| Reports | 6 | 1 | 5 |
| Software Projects | 6 | 6 | 0 |
| Building Images | 5 | 5 | 0 |
| Payment Plans and Collections | 5 | 5 | 0 |
| Properties | 5 | 5 | 0 |
| Property Images | 5 | 5 | 0 |
| Site Visits | 5 | 5 | 0 |
| Software CRM Dashboards | 5 | 0 | 5 |
| Software Delivery Reports | 5 | 5 | 0 |
| Software Requirements | 5 | 5 | 0 |
| Software Sprints | 5 | 5 | 0 |
| Booking Payments | 4 | 3 | 0 |
| Customer Chat - Customer | 4 | 3 | 1 |
| Lead Scoring | 4 | 4 | 0 |
| Notifications | 4 | 4 | 0 |
| Payment Refunds | 4 | 4 | 0 |
| Sales Targets & Forecast | 4 | 4 | 0 |
| Industry Configuration | 3 | 3 | 0 |
| Software India GST | 3 | 3 | 0 |
| (untagged) | 1 | 0 | 0 |
| Audit Logs | 1 | 1 | 0 |
| Dashboard | 1 | 0 | 0 |
| Global Collections | 1 | 1 | 0 |
| Global Search | 1 | 1 | 0 |
| Public Lead Capture | 1 | 0 | 1 |
| Tenants | 1 | 0 | 0 |

## 2. Frontend module inventory

92 service modules, 181 component files, 144 page files.

| Page group (`src/pages/`) | Page files |
|---|---:|
| accounts | 1 |
| activities | 1 |
| agencies | 1 |
| agency | 14 |
| audit-logs | 1 |
| auth | 11 |
| billing | 2 |
| booking-workflow | 2 |
| bookings | 1 |
| buildings | 1 |
| buyer-requirements | 1 |
| calendar | 0 |
| company | 1 |
| contacts | 1 |
| custom-fields | 1 |
| customer-chat | 1 |
| customer-portal | 1 |
| dashboard | 14 |
| deals | 1 |
| digital-marketing | 1 |
| documents | 1 |
| emails | 1 |
| forecast | 1 |
| form-builder | 1 |
| industry | 0 |
| insights | 0 |
| insurance | 1 |
| lead-scoring | 1 |
| leads | 2 |
| notifications | 0 |
| owner | 3 |
| payments | 1 |
| permissions | 1 |
| pipelines | 1 |
| platform | 13 |
| portal | 28 |
| profile | 1 |
| projects | 1 |
| properties | 1 |
| public | 1 |
| rentals | 2 |
| reports | 0 |
| roles | 1 |
| sales-targets | 2 |
| settings | 1 |
| site-visits | 1 |
| software | 13 |
| support | 1 |
| tasks | 1 |
| tenants | 0 |
| training-institute | 1 |
| trash | 1 |
| users | 1 |
| webhooks | 1 |
| workflows | 2 |

## 3. Endpoint mapping

Status totals: **Connected** 569, **Alias, not built** 40, **Implemented now** 36, **Not used (decision)** 6, **Unused, no UI gap** 2, **Not implemented** 2, **Backend stub** 2, **Not a UI action** 2, **Health check** 1, **Service exists, unused** 1, **Not implemented (P3)** 1.

'Request' and 'Response' are the backend schema names (field lists are in the OpenAPI export). 'Permission' is the backend guard; frontend gates only hide UI, the backend stays authoritative. For 'Implemented now' rows the last column names the new UI file.


### (untagged)

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/` | n/a | - | - | Health check |  |

### Accounts

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/accounts/` | account.view [module: accounts] | - | list[AccountResponse] | Connected | services/accountService.ts |
| POST | `/api/v1/accounts/` | account.create [module: accounts] | AccountCreate | AccountResponse | Connected | services/accountService.ts |
| GET | `/api/v1/accounts/my-accounts` | account.view [module: accounts] | - | list[AccountResponse] | Connected | services/accountService.ts |
| DELETE | `/api/v1/accounts/{account_id}` | account.delete [module: accounts] | - | - | Connected | services/accountService.ts |
| GET | `/api/v1/accounts/{account_id}` | account.view [module: accounts] | - | AccountDetailsResponse | Connected | services/accountService.ts |
| PUT | `/api/v1/accounts/{account_id}` | account.update [module: accounts] | AccountUpdate | AccountResponse | Connected | services/accountService.ts |
| POST | `/api/v1/accounts/{account_id}/leads/{lead_id}` | lead.update [module: accounts] | - | - | Connected | services/accountService.ts |

### Activities & Tasks

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/activities/` | activity.view [module: activities] | - | list[ActivityResponse] | Connected | services/activityService.ts |
| POST | `/api/v1/activities/` | activity.create [module: activities] | ActivityCreate | ActivityResponse | Connected | services/activityService.ts |
| GET | `/api/v1/activities/my-tasks` | activity.view [module: activities] | - | list[ActivityResponse] | Connected | services/activityService.ts |
| GET | `/api/v1/activities/related-modules` | auth only [module: activities] | - | - | Connected | services/activityService.ts |
| DELETE | `/api/v1/activities/{activity_id}` | activity.delete [module: activities] | - | - | Connected | services/activityService.ts |
| GET | `/api/v1/activities/{activity_id}` | activity.view [module: activities] | - | ActivityResponse | Connected | services/activityService.ts |
| PUT | `/api/v1/activities/{activity_id}` | activity.update [module: activities] | ActivityUpdate | ActivityResponse | Connected | services/activityService.ts |

### Audit Logs

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/audit-logs/` | audit.view | - | - | Connected | services/agencyWorkflowService.ts |

### Authentication

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| POST | `/api/v1/auth/accept-invitation` | auth only | InvitationSetupRequest | - | Implemented now | pages/auth/AcceptInvitation.tsx |
| POST | `/api/v1/auth/change-temporary-password` | auth only | ChangeTemporaryPasswordRequest | - | Implemented now | pages/auth/ChangeTemporaryPassword.tsx |
| POST | `/api/v1/auth/complete-profile` | auth only | ProfileCompletionRequest | - | Connected | services/authService.ts |
| POST | `/api/v1/auth/forgot-password` | auth only | ForgotPasswordRequest | - | Connected | services/authService.ts |
| GET | `/api/v1/auth/industries` | auth only | - | - | Unused, no UI gap | Login uses /auth/login; no screen needs this. |
| POST | `/api/v1/auth/login` | auth only | LoginRequest | - | Connected | pages/agency/AgencyLogin.tsx |
| POST | `/api/v1/auth/logout` | auth only | Body_logout_api_v1_auth_logout_post | - | Connected | authService.logoutUserSession (URL built from the base URL). |
| GET | `/api/v1/auth/me` | auth only | - | - | Connected | services/authService.ts |
| POST | `/api/v1/auth/mfa/enroll/start` | auth only | MFAEnrollmentStartRequest | - | Connected | services/authService.ts |
| POST | `/api/v1/auth/mfa/enroll/verify` | auth only | MFAEnrollmentVerifyRequest | - | Connected | services/authService.ts |
| POST | `/api/v1/auth/mfa/verify` | auth only | MFAVerifyRequest | - | Connected | services/authService.ts |
| POST | `/api/v1/auth/refresh` | auth only | Body_refresh_access_token_api_v1_auth_refresh_post | - | Connected | services/authService.ts |
| POST | `/api/v1/auth/register` | auth only | RegisterRequest | - | Connected | services/authService.ts |
| POST | `/api/v1/auth/resend-otp` | auth only | ResendOTPRequest | - | Connected | services/authService.ts |
| POST | `/api/v1/auth/reset-password` | auth only | ResetPasswordRequest | - | Connected | services/authService.ts |
| POST | `/api/v1/auth/unified-login` | auth only | UnifiedLoginRequest | - | Unused, no UI gap | Login uses /auth/login; no screen needs this. |
| POST | `/api/v1/auth/verify-otp` | auth only | VerifyOTPRequest | - | Connected | services/authService.ts |
| POST | `/api/v1/auth/verify-reset-otp` | auth only | VerifyResetOTPRequest | - | Connected | services/authService.ts |

### Booking Payments

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/bookings/{booking_id}/payments/` | booking.payment.view | - | list[PaymentResponse] | Connected | services/paymentService.ts |
| POST | `/api/v1/bookings/{booking_id}/payments/` | booking.payment.create | PaymentCreate | PaymentResponse | Connected | services/paymentService.ts |
| GET | `/api/v1/bookings/{booking_id}/payments/{payment_id}` | booking.payment.view | - | PaymentResponse | Service exists, unused | paymentService.getPayment is defined but the payment list already carries every field. |
| POST | `/api/v1/bookings/{booking_id}/payments/{payment_id}/decision` | booking.payment.verify | PaymentDecision | PaymentResponse | Connected | paymentService.decidePayment / paymentRefundService (URL built from a template). |

### Bookings

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/bookings/` | booking.view [module: bookings] | - | list[BookingResponse] | Connected | services/bookingService.ts |
| POST | `/api/v1/bookings/` | booking.create [module: bookings] | BookingCreate | BookingResponse | Connected | services/bookingService.ts |
| GET | `/api/v1/bookings/{booking_id}` | booking.view [module: bookings] | - | BookingResponse | Connected | services/bookingService.ts |
| PATCH | `/api/v1/bookings/{booking_id}` | booking.update [module: bookings] | BookingUpdate | BookingResponse | Connected | services/bookingService.ts |
| POST | `/api/v1/bookings/{booking_id}/cancel` | booking.cancel [module: bookings] | BookingCancel | BookingResponse | Connected | services/bookingService.ts |
| POST | `/api/v1/bookings/{booking_id}/complete` | booking.sale.complete [module: bookings] | - | BookingResponse | Connected | services/bookingService.ts |
| PUT | `/api/v1/bookings/{booking_id}/nominees` | booking.update [module: bookings] | list[BookingNomineeInput] | list[object] | Connected | services/bookingService.ts |

### Building Images

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/buildings/{building_id}/images` | building.view [module: buildings] | - | list[BuildingImageResponse] | Connected | services/buildingService.ts |
| POST | `/api/v1/buildings/{building_id}/images` | building.update [module: buildings] | multipart:Body_upload_building_images_api_v1_buildings__building_id__images_post | list[BuildingImageResponse] | Connected | services/buildingService.ts |
| PUT | `/api/v1/buildings/{building_id}/images/reorder` | building.update [module: buildings] | BuildingImageReorder | list[BuildingImageResponse] | Connected | services/buildingService.ts |
| DELETE | `/api/v1/buildings/{building_id}/images/{image_id}` | building.delete [module: buildings] | - | - | Connected | services/buildingService.ts |
| PATCH | `/api/v1/buildings/{building_id}/images/{image_id}` | building.update [module: buildings] | BuildingImageUpdate | BuildingImageResponse | Connected | services/buildingService.ts |

### Buildings

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/buildings/` | building.view [module: buildings] | - | list[BuildingResponse] | Connected | services/buildingService.ts |
| POST | `/api/v1/buildings/` | building.create [module: buildings] | BuildingCreate | BuildingResponse | Connected | services/buildingService.ts |
| DELETE | `/api/v1/buildings/{building_id}` | building.delete [module: buildings] | - | - | Connected | services/buildingService.ts |
| GET | `/api/v1/buildings/{building_id}` | building.view [module: buildings] | - | BuildingResponse | Connected | services/buildingService.ts |
| PATCH | `/api/v1/buildings/{building_id}` | building.update [module: buildings] | BuildingUpdate | BuildingResponse | Connected | services/buildingService.ts |
| POST | `/api/v1/buildings/{building_id}/generate-units` | building.update [module: buildings] | BuildingGenerateUnitsIn | - | Implemented now | components/buildings/BuildingInventoryPanel.tsx |
| POST | `/api/v1/buildings/{building_id}/release-for-sale` | building.update [module: buildings] | BuildingReleaseForSaleIn | - | Implemented now | components/buildings/BuildingInventoryPanel.tsx |
| GET | `/api/v1/buildings/{building_id}/summary` | building.view [module: buildings] | - | - | Implemented now | components/buildings/BuildingInventoryPanel.tsx |

### Buyer Requirements

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/buyer-requirements/` | buyer_requirement.view [module: buyer_requirements] | - | list[BuyerRequirementResponse] | Connected | services/buyerRequirementService.ts |
| POST | `/api/v1/buyer-requirements/` | buyer_requirement.create [module: buyer_requirements] | BuyerRequirementCreate | BuyerRequirementResponse | Connected | services/buyerRequirementService.ts |
| DELETE | `/api/v1/buyer-requirements/{requirement_id}` | buyer_requirement.delete [module: buyer_requirements] | - | - | Connected | services/buyerRequirementService.ts |
| GET | `/api/v1/buyer-requirements/{requirement_id}` | buyer_requirement.view [module: buyer_requirements] | - | BuyerRequirementResponse | Connected | services/buyerRequirementService.ts |
| PUT | `/api/v1/buyer-requirements/{requirement_id}` | buyer_requirement.update [module: buyer_requirements] | BuyerRequirementUpdate | BuyerRequirementResponse | Connected | services/buyerRequirementService.ts |
| GET | `/api/v1/buyer-requirements/{requirement_id}/revisions` | buyer_requirement.view [module: buyer_requirements] | - | - | Connected | services/buyerRequirementService.ts |

### Contacts

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/contacts/` | contact.view [module: contacts] | - | list[ContactResponse] | Connected | services/contactService.ts |
| POST | `/api/v1/contacts/` | contact.create [module: contacts] | ContactCreate | ContactResponse | Connected | services/contactService.ts |
| GET | `/api/v1/contacts/my-contacts` | contact.view [module: contacts] | - | list[ContactResponse] | Connected | services/contactService.ts |
| DELETE | `/api/v1/contacts/{contact_id}` | contact.delete [module: contacts] | - | - | Connected | services/contactService.ts |
| GET | `/api/v1/contacts/{contact_id}` | contact.view [module: contacts] | - | ContactResponse | Connected | services/contactService.ts |
| PUT | `/api/v1/contacts/{contact_id}` | contact.update [module: contacts] | ContactUpdate | ContactResponse | Connected | services/contactService.ts |

### Customer Chat - Customer

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| POST | `/api/v1/customer-portal/chat/attachments` | auth only | multipart:Body_send_customer_attachment_api_v1_customer_portal_chat_attachments_post | - | Implemented now | components/chat/ChatThread.tsx (+ CustomerChat.tsx, CustomerPortalChat.tsx) |
| GET | `/api/v1/customer-portal/chat/conversation` | auth only | - | - | Connected | services/customerPortalChatService.ts |
| POST | `/api/v1/customer-portal/chat/messages` | auth only | MessageCreate | - | Connected | services/customerPortalChatService.ts |
| POST | `/api/v1/customer-portal/chat/read` | auth only | - | - | Connected | services/customerPortalChatService.ts |

### Customer Chat - Staff

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/customer-chat/conversations` | n/a | - | - | Connected | services/customerChatService.ts |
| GET | `/api/v1/customer-chat/conversations/{conversation_id}` | n/a | - | - | Connected | services/customerChatService.ts |
| PATCH | `/api/v1/customer-chat/conversations/{conversation_id}/assignment` | n/a | AssignmentUpdate | - | Connected | services/customerChatService.ts |
| GET | `/api/v1/customer-chat/conversations/{conversation_id}/assignment-history` | n/a | - | - | Connected | services/customerChatService.ts |
| POST | `/api/v1/customer-chat/conversations/{conversation_id}/attachments` | n/a | multipart:Body_send_staff_attachment_api_v1_customer_chat_conversations__conversation_id__attachments_post | - | Implemented now | components/chat/ChatThread.tsx (+ CustomerChat.tsx, CustomerPortalChat.tsx) |
| POST | `/api/v1/customer-chat/conversations/{conversation_id}/messages` | n/a | MessageCreate | - | Connected | services/customerChatService.ts |
| GET | `/api/v1/customer-chat/conversations/{conversation_id}/participants` | n/a | - | - | Connected | services/customerChatService.ts |
| POST | `/api/v1/customer-chat/conversations/{conversation_id}/participants` | n/a | ParticipantCreate | - | Connected | services/customerChatService.ts |
| DELETE | `/api/v1/customer-chat/conversations/{conversation_id}/participants/{user_id}` | n/a | - | - | Connected | services/customerChatService.ts |
| POST | `/api/v1/customer-chat/conversations/{conversation_id}/read` | n/a | - | - | Connected | services/customerChatService.ts |
| PATCH | `/api/v1/customer-chat/conversations/{conversation_id}/status` | n/a | ConversationStatusUpdate | - | Connected | services/customerChatService.ts |
| GET | `/api/v1/customer-chat/staff` | n/a | - | - | Connected | services/customerChatService.ts |

### Customer Portal

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/customer-portal/ai/conversations` | auth only | - | list[AIConversationSummaryResponse] | Connected | services/customerPortalAiService.ts |
| POST | `/api/v1/customer-portal/ai/conversations` | auth only | AIConversationStartRequest/null | AIConversationResponse | Connected | services/customerPortalAiService.ts |
| GET | `/api/v1/customer-portal/ai/conversations/{conversation_id}` | auth only | - | AIConversationResponse | Connected | services/customerPortalAiService.ts |
| POST | `/api/v1/customer-portal/ai/conversations/{conversation_id}/confirm` | auth only | AIRequirementConfirmRequest | AIConversationResponse | Connected | services/customerPortalAiService.ts |
| POST | `/api/v1/customer-portal/ai/conversations/{conversation_id}/messages` | auth only | AIMessageSendRequest | AIConversationResponse | Connected | services/customerPortalAiService.ts |
| POST | `/api/v1/customer-portal/ai/conversations/{conversation_id}/revise` | auth only | AIRequirementReviseRequest | AIConversationResponse | Connected | services/customerPortalAiService.ts |
| GET | `/api/v1/customer-portal/ai/diagnostics` | audit.view | - | StaffAIDiagnosticsResponse | Connected | services/customerPortalAiService.ts |
| GET | `/api/v1/customer-portal/ai/status` | auth only | - | PortalAIStatusResponse | Connected | services/customerPortalAiService.ts |
| POST | `/api/v1/customer-portal/auth/activate` | auth only | PortalActivateRequest | - | Connected | services/customerPortalAuthService.ts |
| POST | `/api/v1/customer-portal/auth/change-password` | auth only | PortalChangePasswordRequest | - | Connected | services/customerPortalAuthService.ts |
| POST | `/api/v1/customer-portal/auth/forgot-password` | auth only | PortalForgotPasswordRequest | - | Connected | services/customerPortalAuthService.ts |
| POST | `/api/v1/customer-portal/auth/login` | auth only | PortalLoginRequest | - | Connected | services/customerPortalAuthService.ts |
| POST | `/api/v1/customer-portal/auth/logout` | auth only | PortalLogoutRequest | - | Connected | services/customerPortalAuthService.ts |
| POST | `/api/v1/customer-portal/auth/refresh` | auth only | PortalRefreshRequest | - | Connected | services/customerPortalAuthService.ts |
| POST | `/api/v1/customer-portal/auth/reset-password` | auth only | PortalResetPasswordRequest | - | Connected | services/customerPortalAuthService.ts |
| POST | `/api/v1/customer-portal/auth/switch-workspace` | auth only | PortalSwitchWorkspaceRequest | - | Connected | services/customerPortalAuthService.ts |
| GET | `/api/v1/customer-portal/auth/workspaces` | auth only | - | - | Connected | services/customerPortalAuthService.ts |
| GET | `/api/v1/customer-portal/bookings` | auth only | - | - | Connected | services/customerPortalCommercialService.ts |
| GET | `/api/v1/customer-portal/bookings/{booking_id}` | auth only | - | - | Connected | services/customerPortalCommercialService.ts |
| GET | `/api/v1/customer-portal/buyer-requirements` | auth only | - | - | Connected | services/customerPortalBuyerRequirementService.ts |
| POST | `/api/v1/customer-portal/buyer-requirements` | auth only | PortalBuyerRequirementCreate | - | Connected | services/customerPortalBuyerRequirementService.ts |
| GET | `/api/v1/customer-portal/buyer-requirements/{requirement_id}` | auth only | - | - | Connected | services/customerPortalBuyerRequirementService.ts |
| GET | `/api/v1/customer-portal/buyer-requirements/{requirement_id}/matches` | auth only | - | - | Connected | services/customerPortalBuyerRequirementService.ts |
| GET | `/api/v1/customer-portal/buyer-requirements/{requirement_id}/shortlist` | auth only | - | - | Connected | services/customerPortalBuyerRequirementService.ts |
| POST | `/api/v1/customer-portal/buyer-requirements/{requirement_id}/shortlist` | auth only | PortalShortlistAddRequest | - | Connected | services/customerPortalBuyerRequirementService.ts |
| DELETE | `/api/v1/customer-portal/buyer-requirements/{requirement_id}/shortlist/{property_match_id}` | auth only | - | - | Connected | services/customerPortalBuyerRequirementService.ts |
| GET | `/api/v1/customer-portal/contracts` | auth only | - | list[PortalContractResponse] | Connected | services/customerPortalCommercialService.ts |
| GET | `/api/v1/customer-portal/contracts/{contract_id}` | auth only | - | PortalContractResponse | Connected | services/customerPortalCommercialService.ts |
| POST | `/api/v1/customer-portal/contracts/{contract_id}/sign` | auth only | PortalContractSignRequest | PortalContractResponse | Connected | services/customerPortalCommercialService.ts |
| GET | `/api/v1/customer-portal/dashboard` | auth only | - | - | Connected | services/customerPortalAuthService.ts |
| GET | `/api/v1/customer-portal/documents` | auth only | - | list[PortalDocumentResponse] | Connected | services/customerPortalCommercialService.ts |
| GET | `/api/v1/customer-portal/estimates` | auth only | - | list[PortalEstimateResponse] | Connected | customerPortalCommercialService.getPortalEstimates. |
| GET | `/api/v1/customer-portal/estimates/{estimate_id}` | auth only | - | PortalEstimateResponse | Connected | services/customerPortalCommercialService.ts |
| POST | `/api/v1/customer-portal/estimates/{estimate_id}/accept` | auth only | PortalEstimateDecisionRequest/null | PortalEstimateResponse | Connected | services/customerPortalCommercialService.ts |
| POST | `/api/v1/customer-portal/estimates/{estimate_id}/reject` | auth only | PortalEstimateDecisionRequest | PortalEstimateResponse | Connected | services/customerPortalCommercialService.ts |
| GET | `/api/v1/customer-portal/invitations` | customer_portal.invite | - | - | Connected | services/customerPortalAdminService.ts |
| POST | `/api/v1/customer-portal/invitations` | customer_portal.invite | PortalInviteCreate | PortalInviteResponse | Connected | services/customerPortalAdminService.ts |
| DELETE | `/api/v1/customer-portal/invitations/{portal_user_id}` | customer_portal.manage | - | - | Connected | services/customerPortalAdminService.ts |
| POST | `/api/v1/customer-portal/invitations/{portal_user_id}/resend` | customer_portal.invite | - | PortalInviteResponse | Connected | services/customerPortalAdminService.ts |
| GET | `/api/v1/customer-portal/invoices` | auth only | - | list[PortalInvoiceResponse] | Connected | services/customerPortalCommercialService.ts |
| GET | `/api/v1/customer-portal/invoices/{invoice_id}` | auth only | - | PortalInvoiceResponse | Connected | services/customerPortalCommercialService.ts |
| POST | `/api/v1/customer-portal/invoices/{invoice_id}/payments` | auth only | SoftwareInvoicePaymentCreate | PortalInvoiceResponse | Implemented now | components/portal/PortalInvoicePaymentForm.tsx |
| GET | `/api/v1/customer-portal/me` | auth only | - | - | Connected | services/customerPortalAuthService.ts |
| PATCH | `/api/v1/customer-portal/me` | auth only | PortalProfileUpdateRequest | - | Connected | services/customerPortalAuthService.ts |
| GET | `/api/v1/customer-portal/projects` | auth only | - | list[PortalProjectResponse] | Connected | services/customerPortalCommercialService.ts |
| GET | `/api/v1/customer-portal/projects/{project_id}` | auth only | - | PortalProjectDetailResponse | Connected | services/customerPortalCommercialService.ts |
| GET | `/api/v1/customer-portal/property-matches/{match_id}/offers` | auth only | - | list[PropertyOfferResponse] | Connected | services/customerPortalOfferService.ts |
| POST | `/api/v1/customer-portal/property-offers` | auth only | PropertyOfferCreate | PropertyOfferResponse | Connected | services/customerPortalOfferService.ts |
| POST | `/api/v1/customer-portal/property-offers/{offer_id}/decision` | auth only | PropertyOfferDecision | PropertyOfferResponse | Connected | services/customerPortalOfferService.ts |
| GET | `/api/v1/customer-portal/rental-agreements` | auth only | - | - | Connected | services/customerPortalRentalService.ts |
| GET | `/api/v1/customer-portal/rental-agreements/{agreement_id}` | auth only | - | - | Connected | services/customerPortalRentalService.ts |
| POST | `/api/v1/customer-portal/rental-agreements/{agreement_id}/exit-requests` | auth only | RentalExitRequestCreate | - | Connected | services/customerPortalRentalService.ts |
| POST | `/api/v1/customer-portal/rental-agreements/{agreement_id}/inspections/{inspection_id}/acknowledge` | auth only | RentalInspectionAcknowledge | - | Connected | services/customerPortalRentalService.ts |
| POST | `/api/v1/customer-portal/rental-agreements/{agreement_id}/payments` | auth only | RentalPaymentCreate | - | Connected | services/customerPortalRentalService.ts |
| GET | `/api/v1/customer-portal/rental-agreements/{agreement_id}/payments/{payment_id}/receipt` | auth only | - | - | Connected | services/customerPortalRentalService.ts |
| POST | `/api/v1/customer-portal/rental-agreements/{agreement_id}/renewals` | auth only | RentalRenewalCreate | - | Connected | services/customerPortalRentalService.ts |
| POST | `/api/v1/customer-portal/rental-agreements/{agreement_id}/sign` | auth only | RentalAgreementSignRequest | - | Connected | services/customerPortalRentalService.ts |
| GET | `/api/v1/customer-portal/rental-booking-requests` | auth only | - | - | Connected | services/customerPortalRentalService.ts |
| POST | `/api/v1/customer-portal/rental-booking-requests` | auth only | RentalBookingRequestPortalCreate | - | Connected | services/customerPortalRentalService.ts |
| GET | `/api/v1/customer-portal/rental-booking-requests/{request_id}` | auth only | - | - | Connected | services/customerPortalRentalService.ts |
| POST | `/api/v1/customer-portal/rental-booking-requests/{request_id}/cancel` | auth only | RentalBookingRequestCancel | - | Connected | services/customerPortalRentalService.ts |
| GET | `/api/v1/customer-portal/rental-properties` | auth only | - | - | Connected | services/customerPortalRentalService.ts |
| GET | `/api/v1/customer-portal/site-visits` | auth only | - | - | Connected | services/customerPortalBookingNegotiation.ts |
| POST | `/api/v1/customer-portal/site-visits/requests` | auth only | PortalSiteVisitRequest | - | Connected | services/customerPortalBuyerRequirementService.ts |
| GET | `/api/v1/customer-portal/tickets` | auth only | - | PortalTicketListResponse | Connected | services/customerPortalTicketService.ts |
| POST | `/api/v1/customer-portal/tickets` | auth only | PortalTicketCreate | PortalTicketResponse | Connected | services/customerPortalTicketService.ts |
| GET | `/api/v1/customer-portal/tickets/{ticket_id}` | auth only | - | PortalTicketDetailResponse | Connected | services/customerPortalTicketService.ts |
| POST | `/api/v1/customer-portal/tickets/{ticket_id}/close` | auth only | PortalTicketDecisionRequest/null | PortalTicketResponse | Connected | services/customerPortalTicketService.ts |
| GET | `/api/v1/customer-portal/tickets/{ticket_id}/comments` | auth only | - | list[PortalCommentResponse] | Connected | services/customerPortalTicketService.ts |
| POST | `/api/v1/customer-portal/tickets/{ticket_id}/comments` | auth only | PortalCommentCreate | PortalCommentResponse | Connected | services/customerPortalTicketService.ts |
| POST | `/api/v1/customer-portal/tickets/{ticket_id}/reopen` | auth only | PortalTicketDecisionRequest | PortalTicketResponse | Connected | services/customerPortalTicketService.ts |
| PATCH | `/api/v1/customer-portal/users/{portal_user_id}/status` | customer_portal.manage | - | - | Connected | services/customerPortalAdminService.ts |

### Customer Portal - Lifecycle, Handover and After-sales

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| POST | `/api/v1/customer-booking-workflow/bookings/{booking_id}/handover` | booking.update | HandoverCreate | - | Connected | services/customerBookingWorkflowService.ts |
| GET | `/api/v1/customer-booking-workflow/cancellation-requests` | booking.view | - | - | Connected | services/customerBookingWorkflowService.ts |
| POST | `/api/v1/customer-booking-workflow/cancellation-requests/{request_id}/decision` | booking.update | CancellationDecision | - | Connected | services/customerBookingWorkflowService.ts |
| GET | `/api/v1/customer-booking-workflow/handovers` | booking.view | - | - | Connected | services/customerBookingWorkflowService.ts |
| GET | `/api/v1/customer-booking-workflow/handovers/{handover_id}` | booking.view | - | - | Connected | services/customerBookingWorkflowService.ts |
| PATCH | `/api/v1/customer-booking-workflow/handovers/{handover_id}` | booking.update | HandoverUpdate | - | Connected | services/customerBookingWorkflowService.ts |
| POST | `/api/v1/customer-booking-workflow/handovers/{handover_id}/walk-in-acknowledge` | booking.update | WalkInHandoverAcknowledge | - | Connected | services/customerBookingWorkflowService.ts |
| GET | `/api/v1/customer-booking-workflow/service-requests` | support_ticket.view | - | - | Connected | services/customerBookingWorkflowService.ts |
| PATCH | `/api/v1/customer-booking-workflow/service-requests/{request_id}` | support_ticket.update | ServiceRequestUpdate | - | Connected | services/customerBookingWorkflowService.ts |
| GET | `/api/v1/customer-portal/activity-timeline` | auth only | - | - | Connected | services/customerPortalLifecycleService.ts |
| GET | `/api/v1/customer-portal/booking-requests/{request_id}/files` | auth only | - | - | Connected | services/customerPortalJourneyService.ts |
| GET | `/api/v1/customer-portal/booking-requests/{request_id}/files/{file_id}/download` | auth only | - | - | Connected | services/customerPortalJourneyService.ts |
| POST | `/api/v1/customer-portal/bookings/{booking_id}/cancellation-requests` | auth only | CancellationCreate | - | Connected | services/customerPortalLifecycleService.ts |
| GET | `/api/v1/customer-portal/bookings/{booking_id}/handover` | auth only | - | - | Connected | services/customerPortalJourneyService.ts |
| GET | `/api/v1/customer-portal/bookings/{booking_id}/payments/{payment_id}/receipt` | auth only | - | - | Connected | services/customerPortalReceiptService.ts |
| GET | `/api/v1/customer-portal/bookings/{booking_id}/payments/{payment_id}/receipt.pdf` | auth only | - | - | Connected | customerPortalReceiptService.downloadPaymentReceiptPdf. |
| GET | `/api/v1/customer-portal/bookings/{booking_id}/refund-requests` | auth only | - | - | Connected | services/customerPortalLifecycleService.ts |
| POST | `/api/v1/customer-portal/bookings/{booking_id}/refund-requests` | auth only | RefundRequestCreate | - | Connected | services/customerPortalLifecycleService.ts |
| POST | `/api/v1/customer-portal/bookings/{booking_id}/service-requests` | auth only | ServiceRequestCreate | - | Connected | services/customerPortalLifecycleService.ts |
| GET | `/api/v1/customer-portal/cancellation-requests` | auth only | - | - | Connected | services/customerPortalLifecycleService.ts |
| POST | `/api/v1/customer-portal/handovers/{handover_id}/acknowledge` | auth only | HandoverAcknowledge | - | Connected | services/customerPortalJourneyService.ts |
| GET | `/api/v1/customer-portal/lifecycle-overview` | auth only | - | - | Connected | services/customerPortalLifecycleService.ts |
| GET | `/api/v1/customer-portal/notifications` | auth only | - | - | Connected | services/customerPortalChangeRequestService.ts |
| PATCH | `/api/v1/customer-portal/notifications/read-all` | auth only | - | - | Connected | services/customerPortalNotificationService.ts |
| GET | `/api/v1/customer-portal/notifications/unread-count` | auth only | - | - | Connected | services/customerPortalNotificationService.ts |
| PATCH | `/api/v1/customer-portal/notifications/{notification_id}/read` | auth only | - | - | Connected | services/customerPortalChangeRequestService.ts |
| GET | `/api/v1/customer-portal/service-requests` | auth only | - | - | Connected | services/customerPortalLifecycleService.ts |
| GET | `/api/v1/customer-portal/service-requests/{request_id}` | auth only | - | - | Connected | services/customerPortalLifecycleService.ts |

### Customer Portal - Real Estate Booking Journey

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/customer-booking-workflow/requests` | booking.view | - | - | Connected | services/customerBookingWorkflowService.ts |
| GET | `/api/v1/customer-booking-workflow/requests/{request_id}` | booking.view | - | - | Connected | services/customerBookingWorkflowService.ts |
| POST | `/api/v1/customer-booking-workflow/requests/{request_id}/agreement` | booking.update | AgreementPrepareIn | - | Connected | services/customerBookingWorkflowService.ts |
| POST | `/api/v1/customer-booking-workflow/requests/{request_id}/agreement/verify` | booking.update | AgreementVerifyIn | - | Connected | services/customerBookingWorkflowService.ts |
| POST | `/api/v1/customer-booking-workflow/requests/{request_id}/decision` | booking.create | BookingDecisionIn | - | Connected | services/customerBookingWorkflowService.ts |
| POST | `/api/v1/customer-booking-workflow/requests/{request_id}/extend-hold` | booking.update | HoldExtensionIn | - | Connected | services/customerBookingWorkflowService.ts |
| POST | `/api/v1/customer-booking-workflow/requests/{request_id}/final-confirm` | booking.update | - | - | Connected | services/customerBookingWorkflowService.ts |
| PUT | `/api/v1/customer-booking-workflow/requests/{request_id}/payment-instructions` | booking.update | PaymentInstructionsIn | - | Connected | services/customerBookingWorkflowService.ts |
| GET | `/api/v1/customer-portal/booking-requests` | auth only | - | - | Connected | services/customerPortalJourneyService.ts |
| GET | `/api/v1/customer-portal/booking-requests/{request_id}` | auth only | - | - | Connected | services/customerPortalJourneyService.ts |
| POST | `/api/v1/customer-portal/booking-requests/{request_id}/agreement/acknowledge` | auth only | AgreementAcknowledgeIn | - | Connected | services/customerPortalJourneyService.ts |
| PUT | `/api/v1/customer-portal/booking-requests/{request_id}/buyer-details` | auth only | CustomerBookingDetailsUpdate | - | Connected | services/customerPortalJourneyService.ts |
| POST | `/api/v1/customer-portal/booking-requests/{request_id}/confirm` | auth only | - | - | Implemented now | components/portal/PortalBookingConfirmation.tsx |
| GET | `/api/v1/customer-portal/booking-requests/{request_id}/confirmation-status` | auth only | - | - | Implemented now | components/portal/PortalBookingConfirmation.tsx |
| POST | `/api/v1/customer-portal/booking-requests/{request_id}/files` | auth only | multipart:Body_customer_upload_booking_file_api_v1_customer_portal_booking_requests__request_id__files_post | - | Connected | services/customerPortalJourneyService.ts |
| POST | `/api/v1/customer-portal/booking-requests/{request_id}/payments` | auth only | PaymentSubmitIn | - | Connected | services/customerPortalJourneyService.ts |
| POST | `/api/v1/customer-portal/site-visits/{site_visit_id}/booking-requests` | auth only | BookingRequestIn | - | Connected | services/customerPortalJourneyService.ts |
| POST | `/api/v1/customer-portal/site-visits/{site_visit_id}/feedback` | auth only | VisitFeedbackIn | - | Connected | services/customerPortalJourneyService.ts |

### Customer Portal - Software CRM

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/customer-portal/software/amcs` | auth only | - | - | Implemented now | pages/portal/CustomerPortalWarranties.tsx |
| POST | `/api/v1/customer-portal/software/amcs/{amc_id}/accept` | auth only | - | - | Connected | services/customerPortalSoftwareService.ts |
| POST | `/api/v1/customer-portal/software/change-requests` | auth only | ChangeRequestCreate | - | Connected | services/customerPortalSoftwareService.ts |
| POST | `/api/v1/customer-portal/software/change-requests/{cr_id}/decision` | auth only | ChangeRequestDecision | - | Connected | services/customerPortalSoftwareService.ts |
| GET | `/api/v1/customer-portal/software/contracts/{contract_id}/pdf` | auth only | - | - | Connected | softwareDocumentService (PdfDownloadButton). |
| POST | `/api/v1/customer-portal/software/contracts/{contract_id}/sign` | auth only | ContractSignEvidence | - | Connected | services/customerPortalSoftwareService.ts |
| GET | `/api/v1/customer-portal/software/estimates/{estimate_id}/pdf` | auth only | - | - | Connected | softwareDocumentService (PdfDownloadButton). |
| GET | `/api/v1/customer-portal/software/invoices/{invoice_id}/pdf` | auth only | - | - | Connected | softwareDocumentService (PdfDownloadButton). |
| POST | `/api/v1/customer-portal/software/projects/{project_id}/feedback` | auth only | ProjectFeedbackCreate | - | Connected | services/customerPortalSoftwareService.ts |
| POST | `/api/v1/customer-portal/software/projects/{project_id}/handover/accept` | auth only | - | - | Connected | services/customerPortalSoftwareService.ts |
| GET | `/api/v1/customer-portal/software/projects/{project_id}/meetings` | auth only | - | - | Connected | services/customerPortalSoftwareService.ts |
| POST | `/api/v1/customer-portal/software/projects/{project_id}/milestones/{milestone_id}/approve` | auth only | - | - | Connected | services/customerPortalSoftwareService.ts |
| GET | `/api/v1/customer-portal/software/projects/{project_id}/overview` | auth only | - | - | Connected | services/customerPortalSoftwareService.ts |
| GET | `/api/v1/customer-portal/software/requirements` | auth only | - | - | Connected | services/customerPortalSoftwareService.ts |
| POST | `/api/v1/customer-portal/software/requirements` | auth only | PortalSoftwareRequirementCreate | - | Connected | services/customerPortalSoftwareService.ts |
| POST | `/api/v1/customer-portal/software/requirements/{req_id}/decision` | auth only | RequirementWorkflowAction | - | Connected | services/customerPortalSoftwareService.ts |
| GET | `/api/v1/customer-portal/software/requirements/{req_id}/revisions` | auth only | - | - | Connected | services/customerPortalSoftwareService.ts |
| GET | `/api/v1/customer-portal/software/warranties` | auth only | - | - | Connected | services/customerPortalSoftwareService.ts |

### Customer Support

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/support-tickets` | support_ticket.view | - | SupportTicketListResponse | Connected | services/supportTicketService.ts |
| POST | `/api/v1/support-tickets` | support_ticket.create | SupportTicketCreate | SupportTicketResponse | Connected | services/supportTicketService.ts |
| DELETE | `/api/v1/support-tickets/{ticket_id}` | support_ticket.delete | - | - | Connected | services/supportTicketService.ts |
| GET | `/api/v1/support-tickets/{ticket_id}` | support_ticket.view | - | SupportTicketDetailResponse | Connected | services/supportTicketService.ts |
| PATCH | `/api/v1/support-tickets/{ticket_id}` | support_ticket.update | SupportTicketUpdate | SupportTicketResponse | Connected | services/supportTicketService.ts |
| POST | `/api/v1/support-tickets/{ticket_id}/comments` | support_ticket.update | SupportTicketCommentCreate | SupportTicketCommentResponse | Connected | services/supportTicketService.ts |

### Dashboard

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/dashboard/summary` | auth only | - | - | Not implemented (P3) | Generic CRM summary; every dashboard in the app is industry-specific, so there is no natural slot. |

### Deals

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/deals/` | deal.view [module: deals] | - | list[DealResponse] | Connected | services/dealService.ts |
| POST | `/api/v1/deals/` | deal.create [module: deals] | DealCreate | DealResponse | Connected | services/dealService.ts |
| GET | `/api/v1/deals/my-deals` | deal.view [module: deals] | - | list[DealResponse] | Connected | services/dealService.ts |
| DELETE | `/api/v1/deals/{deal_id}` | deal.delete [module: deals] | - | - | Connected | services/dealService.ts |
| GET | `/api/v1/deals/{deal_id}` | deal.view [module: deals] | - | DealResponse | Connected | services/dealService.ts |
| PUT | `/api/v1/deals/{deal_id}` | deal.update [module: deals] | DealUpdate | DealResponse | Connected | services/dealService.ts |

### Documents

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/documents/` | document.view | - | - | Connected | services/documentService.ts |
| POST | `/api/v1/documents/` | document.create | multipart:Body_upload_document_api_v1_documents__post | - | Connected | services/documentService.ts |
| DELETE | `/api/v1/documents/{document_id}` | document.delete | - | - | Connected | services/documentService.ts |
| GET | `/api/v1/documents/{document_id}` | document.view | - | - | Connected | services/documentService.ts |
| GET | `/api/v1/documents/{document_id}/download` | document.view | - | - | Connected | services/documentService.ts |
| PATCH | `/api/v1/documents/{document_id}/sharing` | document.create | - | - | Connected | services/documentService.ts |

### Dynamic Form Builder

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/form-templates/` | auth only | - | list[FormTemplateResponse] | Connected | services/formTemplateService.ts |
| POST | `/api/v1/form-templates/` | auth only | FormTemplateCreate | FormTemplateResponse | Connected | services/formTemplateService.ts |
| POST | `/api/v1/form-templates/submissions` | auth only | CustomFormSubmissionCreate | - | Connected | services/formTemplateService.ts |
| GET | `/api/v1/form-templates/submissions/{module_name}/{record_id}` | auth only | - | - | Connected | services/formTemplateService.ts |
| GET | `/api/v1/form-templates/{template_id}` | auth only | - | FormTemplateResponse | Connected | services/formTemplateService.ts |
| PATCH | `/api/v1/form-templates/{template_id}` | auth only | FormTemplateUpdate | FormTemplateResponse | Connected | services/formTemplateService.ts |

### Global Collections

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/collections/overdue` | booking.payment_plan.view | - | - | Connected | services/paymentPlanService.ts |

### Global Search

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/search/` | auth only | - | - | Connected | services/searchService.ts |

### Import & Export

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/import-export/leads/export` | lead.view | - | - | Not used (decision) | The app imports/exports client-side (CSV) through the normal create APIs; left unchanged. |
| POST | `/api/v1/import-export/leads/import` | lead.create | multipart:Body_import_leads_api_v1_import_export_leads_import_post | - | Not used (decision) | The app imports/exports client-side (CSV) through the normal create APIs; left unchanged. |
| GET | `/api/v1/import-export/leads/template` | lead.create | - | - | Not used (decision) | The app imports/exports client-side (CSV) through the normal create APIs; left unchanged. |
| GET | `/api/v1/import-export/{module_name}/export` | auth only | - | - | Not used (decision) | The app imports/exports client-side (CSV) through the normal create APIs; left unchanged. |
| POST | `/api/v1/import-export/{module_name}/import` | auth only | multipart:Body_import_module_api_v1_import_export__module_name__import_post | - | Not used (decision) | The app imports/exports client-side (CSV) through the normal create APIs; left unchanged. |
| GET | `/api/v1/import-export/{module_name}/template` | auth only | - | - | Not used (decision) | The app imports/exports client-side (CSV) through the normal create APIs; left unchanged. |

### Industry Configuration

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/industry/config` | auth only | - | - | Connected | services/industryService.ts |
| PATCH | `/api/v1/industry/config` | industry_config.update | IndustryConfigUpdate | - | Connected | services/industryService.ts |
| GET | `/api/v1/industry/packs` | auth only | - | - | Connected | services/industryService.ts |

### Lead Scoring

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/lead-scoring/leaderboard` | lead.view | - | - | Connected | services/leadScoringService.ts |
| GET | `/api/v1/lead-scoring/leads/{lead_id}` | lead.view | - | - | Connected | services/leadScoringService.ts |
| POST | `/api/v1/lead-scoring/leads/{lead_id}/recalculate` | lead.update | - | - | Connected | services/leadScoringService.ts |
| POST | `/api/v1/lead-scoring/recalculate-all` | lead.update | - | - | Connected | services/leadScoringService.ts |

### Leads

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/leads/` | n/a | - | list[LeadResponse] | Connected | services/leadService.ts |
| POST | `/api/v1/leads/` | n/a | LeadCreate | LeadResponse | Connected | services/leadService.ts |
| GET | `/api/v1/leads/assignment-history` | n/a | - | - | Connected | services/leadService.ts |
| GET | `/api/v1/leads/my-leads` | n/a | - | list[LeadResponse] | Connected | services/leadService.ts |
| DELETE | `/api/v1/leads/{lead_id}` | n/a | - | - | Connected | services/leadService.ts |
| GET | `/api/v1/leads/{lead_id}` | n/a | - | LeadResponse | Connected | services/leadService.ts |
| PUT | `/api/v1/leads/{lead_id}` | n/a | LeadUpdate | LeadResponse | Connected | services/leadService.ts |
| POST | `/api/v1/leads/{lead_id}/convert` | n/a | LeadConvertRequest | LeadConvertResponse | Connected | services/leadService.ts |

### Notifications

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/notifications/` | auth only | - | NotificationListResponse | Connected | services/platformNotificationService.ts |
| PATCH | `/api/v1/notifications/read-all` | auth only | - | NotificationReadResponse | Connected | services/notificationService.ts |
| GET | `/api/v1/notifications/unread-count` | auth only | - | - | Connected | services/notificationService.ts |
| PATCH | `/api/v1/notifications/{notification_id}/read` | auth only | - | NotificationReadResponse | Connected | services/notificationService.ts |

### Payment Plans and Collections

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/bookings/{booking_id}/collections` | n/a | - | - | Connected | services/paymentPlanService.ts |
| GET | `/api/v1/bookings/{booking_id}/payment-plan` | n/a | - | - | Connected | services/paymentPlanService.ts |
| PATCH | `/api/v1/bookings/{booking_id}/payment-plan` | n/a | PaymentPlanCreate | - | Connected | services/paymentPlanService.ts |
| POST | `/api/v1/bookings/{booking_id}/payment-plan` | n/a | PaymentPlanCreate | - | Connected | services/paymentPlanService.ts |
| POST | `/api/v1/bookings/{booking_id}/payment-plan/cancel` | n/a | - | - | Connected | services/paymentPlanService.ts |

### Payment Refunds

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/bookings/{booking_id}/payments/{payment_id}/refunds/` | booking.refund.manage | - | list[PaymentRefundResponse] | Connected | services/paymentRefundService.ts |
| POST | `/api/v1/bookings/{booking_id}/payments/{payment_id}/refunds/` | booking.refund.manage | PaymentRefundCreate | PaymentRefundResponse | Connected | services/paymentRefundService.ts |
| PATCH | `/api/v1/bookings/{booking_id}/payments/{payment_id}/refunds/{refund_id}` | booking.refund.manage | PaymentRefundDecision | PaymentRefundResponse | Connected | paymentService.decidePayment / paymentRefundService (URL built from a template). |
| POST | `/api/v1/bookings/{booking_id}/payments/{payment_id}/refunds/{refund_id}/confirm` | booking.refund.manage | PaymentRefundManualConfirmation | PaymentRefundResponse | Connected | paymentService.decidePayment / paymentRefundService (URL built from a template). |

### Pipelines

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/pipelines/` | pipeline.view | - | list[PipelineResponse] | Connected | services/pipelineService.ts |
| POST | `/api/v1/pipelines/` | pipeline.create | PipelineCreate | PipelineResponse | Connected | services/pipelineService.ts |
| DELETE | `/api/v1/pipelines/{pipeline_id}` | pipeline.delete | - | - | Connected | services/pipelineService.ts |
| GET | `/api/v1/pipelines/{pipeline_id}` | pipeline.view | - | PipelineResponse | Connected | services/pipelineService.ts |
| PUT | `/api/v1/pipelines/{pipeline_id}` | pipeline.update | PipelineUpdate | PipelineResponse | Connected | services/pipelineService.ts |
| GET | `/api/v1/pipelines/{pipeline_id}/stages` | pipeline.view | - | list[PipelineStageResponse] | Connected | services/pipelineService.ts |
| POST | `/api/v1/pipelines/{pipeline_id}/stages` | pipeline.update | PipelineStageCreate | PipelineStageResponse | Connected | services/pipelineService.ts |
| DELETE | `/api/v1/pipelines/{pipeline_id}/stages/{stage_id}` | pipeline.update | - | - | Connected | services/pipelineService.ts |
| PUT | `/api/v1/pipelines/{pipeline_id}/stages/{stage_id}` | pipeline.update | PipelineStageUpdate | PipelineStageResponse | Connected | services/pipelineService.ts |

### Projects

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/projects/` | project.view [module: real_estate_projects] | - | list[ProjectResponse] | Connected | services/projectService.ts |
| POST | `/api/v1/projects/` | project.create [module: real_estate_projects] | ProjectCreate | ProjectResponse | Connected | services/projectService.ts |
| DELETE | `/api/v1/projects/{project_id}` | project.delete [module: real_estate_projects] | - | - | Connected | services/projectService.ts |
| GET | `/api/v1/projects/{project_id}` | project.view [module: real_estate_projects] | - | ProjectResponse | Connected | services/projectService.ts |
| PATCH | `/api/v1/projects/{project_id}` | project.update [module: real_estate_projects] | ProjectUpdate | ProjectResponse | Connected | services/projectService.ts |
| GET | `/api/v1/projects/{project_id}/summary` | project.view [module: real_estate_projects] | - | - | Implemented now | components/realEstate/ProjectSummarySection.tsx |

### Properties

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/properties/` | property.view [module: properties] | - | list[PropertyResponse] | Connected | services/customerBookingWorkflowService.ts |
| POST | `/api/v1/properties/` | property.create [module: properties] | PropertyCreate | PropertyResponse | Connected | services/customerBookingWorkflowService.ts |
| DELETE | `/api/v1/properties/{property_id}` | property.delete [module: properties] | - | - | Connected | services/customerBookingWorkflowService.ts |
| GET | `/api/v1/properties/{property_id}` | property.view [module: properties] | - | PropertyResponse | Connected | services/customerBookingWorkflowService.ts |
| PATCH | `/api/v1/properties/{property_id}` | property.update [module: properties] | PropertyUpdate | PropertyResponse | Connected | services/customerBookingWorkflowService.ts |

### Property Images

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/properties/{property_id}/images` | property.view [module: properties] | - | list[PropertyImageResponse] | Connected | services/propertyService.ts |
| POST | `/api/v1/properties/{property_id}/images` | property.update [module: properties] | multipart:Body_upload_property_images_api_v1_properties__property_id__images_post | list[PropertyImageResponse] | Connected | services/propertyService.ts |
| PUT | `/api/v1/properties/{property_id}/images/reorder` | property.update [module: properties] | PropertyImageReorderRequest | list[PropertyImageResponse] | Connected | services/propertyService.ts |
| DELETE | `/api/v1/properties/{property_id}/images/{image_id}` | property.delete [module: properties] | - | - | Connected | services/propertyService.ts |
| PATCH | `/api/v1/properties/{property_id}/images/{image_id}` | property.update [module: properties] | PropertyImageUpdate | PropertyImageResponse | Connected | services/propertyService.ts |

### Property Matches

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| POST | `/api/v1/property-matches/` | property_match.create [module: property_matches] | PropertyMatchCreate | PropertyMatchResponse | Connected | services/propertyMatchService.ts |
| GET | `/api/v1/property-matches/nearby-budget/{requirement_id}` | property_match.view [module: property_matches] | - | list[PropertyResponse] | Implemented now | components/realEstate/NearBudgetSection.tsx |
| GET | `/api/v1/property-matches/potential/{requirement_id}` | property_match.view [module: property_matches] | - | list[PropertyResponse] | Connected | services/propertyMatchService.ts |
| GET | `/api/v1/property-matches/properties/{property_id}` | property_match.view [module: property_matches] | - | list[PropertyMatchResponse] | Connected | services/customerBookingWorkflowService.ts |
| GET | `/api/v1/property-matches/requirements/{requirement_id}` | property_match.view [module: property_matches] | - | list[PropertyMatchResponse] | Connected | services/propertyMatchService.ts |
| POST | `/api/v1/property-matches/requirements/{requirement_id}/auto-match` | property_match.create [module: property_matches] | - | list[PropertyMatchResponse] | Connected | services/propertyMatchService.ts |

### Property Offers

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/property-offers/` | buyer_requirement.view [module: buyer_requirements] | - | list[PropertyOfferResponse] | Connected | services/propertyOfferService.ts |
| POST | `/api/v1/property-offers/` | buyer_requirement.update [module: buyer_requirements] | PropertyOfferCreate | PropertyOfferResponse | Connected | services/propertyOfferService.ts |
| POST | `/api/v1/property-offers/record-buyer-offer` | buyer_requirement.update [module: buyer_requirements] | PropertyOfferCreate | PropertyOfferResponse | Connected | services/propertyOfferService.ts |
| POST | `/api/v1/property-offers/{offer_id}/decision` | buyer_requirement.update [module: buyer_requirements] | PropertyOfferDecision | PropertyOfferResponse | Connected | services/propertyOfferService.ts |
| POST | `/api/v1/property-offers/{offer_id}/owner-approval` | property.update [module: buyer_requirements] | - | PropertyOfferResponse | Connected | services/propertyOfferService.ts |
| GET | `/api/v1/property-offers/{offer_id}/thread` | buyer_requirement.view [module: buyer_requirements] | - | list[PropertyOfferResponse] | Implemented now | components/negotiation/NegotiationPanel.tsx |
| POST | `/api/v1/property-offers/{offer_id}/walk-in-response` | buyer_requirement.update [module: buyer_requirements] | WalkInOfferResponseIn | PropertyOfferResponse | Implemented now | components/negotiation/NegotiationPanel.tsx |

### Public Lead Capture

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| POST | `/api/v1/public/leads/{tenant_slug}` | auth only [module: leads] | PublicLeadCaptureRequest | - | Implemented now | pages/public/PublicLeadCapture.tsx |

### Real Estate Agency Collaboration

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| POST | `/api/v1/agency-auth/login` | auth only | FreeAgencyLoginIn | - | Connected | services/agencyAuthService.ts |
| GET | `/api/v1/agency-auth/me` | auth only | - | - | Connected | services/agencyAuthService.ts |
| POST | `/api/v1/agency-invitations/onboard` | auth only | InvitationOnboardingIn | - | Connected | services/agencyCollaborationService.ts |
| GET | `/api/v1/agency-invitations/preview/{token}` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| GET | `/api/v1/agency/companies/search` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| GET | `/api/v1/agency/connections` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/agency/connections/request` | auth only | AgencyConnectionRequestIn | - | Connected | services/agencyCollaborationService.ts |
| GET | `/api/v1/agency/connections/{connection_id}/agreements` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/agency/connections/{connection_id}/counterpropose` | auth only | AgreementCounterproposalIn | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/agency/connections/{connection_id}/reject` | auth only | ConnectionStatusActionIn | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/agency/connections/{connection_id}/sign` | auth only | AgreementSignIn | - | Connected | services/agencyCollaborationService.ts |
| GET | `/api/v1/agency/notifications` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/agency/notifications/{notification_id}/read` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| GET | `/api/v1/agency/shared-properties` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| GET | `/api/v1/company/agencies/invitations` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/company/agencies/invitations` | auth only | AgencyInviteCreateIn | - | Connected | services/agencyCollaborationService.ts |
| GET | `/api/v1/company/agencies/lookup` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| GET | `/api/v1/company/agency-connections` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/company/agency-connections/{connection_id}/activate` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| GET | `/api/v1/company/agency-connections/{connection_id}/agreements` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/company/agency-connections/{connection_id}/counterpropose` | auth only | AgreementCounterproposalIn | - | Connected | services/agencyCollaborationService.ts |
| PUT | `/api/v1/company/agency-connections/{connection_id}/property-access` | auth only | PropertyShareUpdateIn | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/company/agency-connections/{connection_id}/reject` | auth only | ConnectionStatusActionIn | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/company/agency-connections/{connection_id}/resume` | auth only | ConnectionStatusActionIn | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/company/agency-connections/{connection_id}/sign` | auth only | AgreementSignIn | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/company/agency-connections/{connection_id}/suspend` | auth only | ConnectionStatusActionIn | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/company/agency-connections/{connection_id}/terminate` | auth only | ConnectionStatusActionIn | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/platform/tenants/{tenant_id}/convert-business-type` | platform.tenants.manage | BusinessTypeConversionRequest | - | Not implemented | Mounted, but the platform tenant list it would hang on loads from the unmounted platform_admin router. |
| GET | `/api/v1/real-estate/business-profile` | auth only | - | - | Connected | services/agencyCollaborationService.ts |
| PATCH | `/api/v1/real-estate/business-profile` | auth only | RealEstateBusinessProfileUpdate | - | Connected | services/agencyCollaborationService.ts |

### Real Estate Collaborative Workflows

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/agency-dashboard/summary` | auth only | - | - | Connected | services/agencyWorkflowService.ts |
| GET | `/api/v1/agency/bookings/{booking_id}/payment-summary` | auth only | - | - | Connected | services/agencyWorkflowService.ts |
| GET | `/api/v1/agency/leads` | auth only | - | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/leads` | auth only | AgencyLeadCreateIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/offers` | auth only | AgencyOfferCreateIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/requirements` | auth only | AgencyRequirementCreateIn | - | Connected | services/agencyWorkflowService.ts |
| GET | `/api/v1/agency/requirements/{requirement_id}/matches` | auth only | - | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/sale-booking-requests` | auth only | AgencySaleBookingRequestCreateIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/sale-booking-requests/{request_id}/payment-evidence` | auth only | AgencyPaymentEvidenceIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/sale-booking-requests/{request_id}/sign-agreement` | auth only | SaleAgreementSignIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/shortlists` | auth only | AgencyShortlistAddIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/site-visits/request` | auth only | AgencySiteVisitRequestIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/site-visits/{visit_id}/feedback` | auth only | SiteVisitFeedbackIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/team-members` | auth only | AgencyTeamMemberCreateIn | - | Connected | services/agencyWorkflowService.ts |
| GET | `/api/v1/company-dashboard/summary` | auth only | - | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/company/after-sales/support-requests` | auth only | EntityAwareSupportCreateIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/company/agency-booking-requests/{request_id}/confirm` | auth only | - | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/company/agency-booking-requests/{request_id}/decision` | auth only | CompanySaleBookingDecisionIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/company/offers/{offer_id}/decision` | auth only | CompanyOfferDecisionIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/company/payments/{payment_id}/verify` | auth only | CompanyPaymentVerifyIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/company/site-visits/{visit_id}/decision` | auth only | CompanySiteVisitDecisionIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/company/site-visits/{visit_id}/feedback` | auth only | SiteVisitFeedbackIn | - | Connected | services/agencyWorkflowService.ts |

### Real Estate Finance, Commissions & Owner Portal

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| POST | `/api/v1/agency/commissions/customer-side` | auth only | AgencyCustomerCommissionIn | - | Connected | services/agencyWorkflowService.ts |
| GET | `/api/v1/agency/commissions/summary` | auth only | - | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/commissions/{entry_id}/mark-customer-paid` | auth only | AgencyCustomerCommissionMarkPaidIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/rental-booking-requests` | auth only | AgencyRentalBookingRequestIn | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/agency/upgrade-to-paid` | auth only | FreeAgencyUpgradeIn | - | Connected | services/agencyCollaborationService.ts |
| POST | `/api/v1/company/commissions` | auth only | CommissionCalculateIn | - | Connected | services/agencyWorkflowService.ts |
| GET | `/api/v1/company/commissions/summary` | auth only | - | - | Connected | services/agencyWorkflowService.ts |
| POST | `/api/v1/company/commissions/{entry_id}/action` | auth only | CommissionActionIn | - | Connected | services/agencyWorkflowService.ts |
| GET | `/api/v1/customer-portal/experience-profile` | auth only | - | - | Connected | services/customerPortalBuyerRequirementService.ts |
| POST | `/api/v1/owner-mandates` | auth only | OwnerMandateCreateIn | - | Connected | services/ownerPortalService.ts |
| POST | `/api/v1/owner-payouts` | auth only | OwnerPayoutRecordIn | - | Connected | services/ownerPortalService.ts |
| POST | `/api/v1/owner-payouts/{ledger_id}/mark-paid` | auth only | OwnerPayoutMarkPaidIn | - | Connected | services/ownerPortalService.ts |
| POST | `/api/v1/owner-portal/auth/login` | auth only | OwnerPortalLoginIn | - | Connected | services/ownerPortalService.ts |
| POST | `/api/v1/owner-portal/mandates/{mandate_id}/approve` | auth only | - | - | Connected | services/ownerPortalService.ts |
| GET | `/api/v1/owner-portal/statements` | auth only | - | - | Connected | services/ownerPortalService.ts |
| POST | `/api/v1/property-owners` | auth only | PropertyOwnerCreateIn | - | Connected | services/ownerPortalService.ts |
| POST | `/api/v1/rentals/lease-escalation/preview` | auth only | LeaseEscalationPreviewIn | - | Connected | services/agencyWorkflowService.ts |

### Rentals and Leases

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/rentals/agreements` | booking.view [module: properties] | - | list[RentalAgreementResponse] | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements` | booking.create [module: properties] | RentalAgreementCreate | RentalAgreementResponse | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/agreements/{agreement_id}` | booking.view [module: properties] | - | RentalAgreementResponse | Connected | services/rentalService.ts |
| PATCH | `/api/v1/rentals/agreements/{agreement_id}` | booking.update [module: properties] | RentalAgreementUpdate | RentalAgreementResponse | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/activate` | booking.update [module: properties] | RentalAgreementActivate | RentalAgreementResponse | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/cancel` | booking.update [module: properties] | RentalAgreementCancel | - | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/agreements/{agreement_id}/deposit` | booking.view [module: properties] | - | - | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/deposit-transactions` | booking.update [module: properties] | RentalDepositTransactionCreate | - | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/exit-requests` | booking.update [module: properties] | RentalExitRequestCreate | - | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/generate-schedule` | booking.update [module: properties] | RentalScheduleGenerate | - | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/agreements/{agreement_id}/inspections` | booking.view [module: properties] | - | - | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/inspections` | booking.update [module: properties] | RentalInspectionCreate | - | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/agreements/{agreement_id}/payments` | booking.payment.view [module: properties] | - | list[RentalPaymentResponse] | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/payments` | booking.payment.create [module: properties] | RentalPaymentCreate | RentalPaymentResponse | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/record-walk-in-signature` | booking.update [module: properties] | RentalAgreementWalkInSignature | RentalAgreementResponse | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/renewals` | booking.update [module: properties] | RentalRenewalCreate | - | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/agreements/{agreement_id}/schedule` | booking.view [module: properties] | - | - | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/send-for-signature` | booking.update [module: properties] | RentalAgreementSendForSignature | RentalAgreementResponse | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/settlement/calculate` | booking.update [module: properties] | RentalSettlementCalculate | RentalSettlementResponse | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/agreements/{agreement_id}/settlement/preview` | booking.view [module: properties] | RentalSettlementCalculate | - | Implemented now | components/rentals/RentalSettlementDialogs.tsx |
| GET | `/api/v1/rentals/booking-requests` | booking.view [module: properties] | - | list[RentalBookingRequestResponse] | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/booking-requests` | booking.create [module: properties] | RentalBookingRequestWalkInCreate | RentalBookingRequestResponse | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/booking-requests/{request_id}` | booking.view [module: properties] | - | RentalBookingRequestResponse | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/booking-requests/{request_id}/cancel` | booking.update [module: properties] | RentalBookingRequestCancel | RentalBookingRequestResponse | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/booking-requests/{request_id}/create-agreement` | booking.create [module: properties] | - | RentalAgreementResponse | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/booking-requests/{request_id}/decision` | booking.update [module: properties] | RentalBookingRequestDecision | RentalBookingRequestResponse | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/dashboard/summary` | booking.view [module: properties] | - | - | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/exit-requests` | booking.view [module: properties] | - | - | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/exit-requests/{exit_request_id}/complete-handover` | booking.update [module: properties] | RentalHandoverComplete/null | - | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/exit-requests/{exit_request_id}/decision` | booking.update [module: properties] | RentalExitDecision | - | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/payments/{payment_id}/decision` | booking.payment.verify [module: properties] | RentalPaymentDecision | RentalPaymentResponse | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/payments/{payment_id}/receipt` | booking.payment.view [module: properties] | - | - | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/renewals` | booking.view [module: properties] | - | - | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/renewals/{revision_id}/decision` | booking.update [module: properties] | RentalRenewalDecision | - | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/settlements` | booking.view [module: properties] | - | - | Connected | services/rentalService.ts |
| GET | `/api/v1/rentals/settlements/{settlement_id}` | booking.view [module: properties] | - | RentalSettlementResponse | Implemented now | components/rentals/RentalSettlementDialogs.tsx |
| POST | `/api/v1/rentals/settlements/{settlement_id}/approve` | booking.update [module: properties] | - | RentalSettlementResponse | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/settlements/{settlement_id}/collect` | booking.payment.create [module: properties] | RentalSettlementCollectionCreate | RentalPaymentResponse | Connected | services/rentalService.ts |
| POST | `/api/v1/rentals/settlements/{settlement_id}/refund` | booking.update [module: properties] | RentalRefundCreate | RentalSettlementResponse | Connected | services/rentalService.ts |

### Reports

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/reports/software/contract-value` | software_contract.view | - | - | Implemented now | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/reports/software/estimates-conversion` | software_estimate.view | - | - | Implemented now | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/reports/software/invoice-ageing` | software_invoice.view | - | - | Implemented now | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/reports/software/pipeline` | software_estimate.view | - | - | Implemented now | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/reports/software/project-profitability` | software_project.view | - | - | Implemented now | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/reports/summary` | auth only | - | - | Connected | services/paidAgencyDashboardService.ts |

### Sales Targets & Forecast

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| POST | `/api/v1/sales-targets/` | sales_target.manage | SalesTargetCreateIn | - | Connected | services/salesTargetService.ts |
| POST | `/api/v1/sales-targets/bulk` | sales_target.manage | SalesTargetBulkIn | - | Connected | services/salesTargetService.ts |
| GET | `/api/v1/sales-targets/my` | auth only | - | - | Connected | services/salesTargetService.ts |
| GET | `/api/v1/sales-targets/team-dashboard` | sales_target.manage | - | - | Connected | services/salesTargetService.ts |

### Site Visits

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/site-visits/` | site_visit.view [module: site_visits] | - | list[SiteVisitResponse] | Connected | pages/agency/AgencySiteVisitsOffers.tsx |
| POST | `/api/v1/site-visits/` | site_visit.create [module: site_visits] | SiteVisitCreate | SiteVisitResponse | Connected | pages/agency/AgencySiteVisitsOffers.tsx |
| GET | `/api/v1/site-visits/{visit_id}` | site_visit.view [module: site_visits] | - | SiteVisitResponse | Connected | services/customerBookingWorkflowService.ts |
| PATCH | `/api/v1/site-visits/{visit_id}` | site_visit.update [module: site_visits] | SiteVisitUpdate | SiteVisitResponse | Connected | services/customerBookingWorkflowService.ts |
| GET | `/api/v1/site-visits/{visit_id}/history` | site_visit.view [module: site_visits] | - | - | Connected | services/siteVisitService.ts |

### Software CRM Dashboards

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-dashboards/finance` | software_invoice.view | - | - | Implemented now | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/software-dashboards/management` | software_project.view | - | - | Implemented now | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/software-dashboards/project-manager` | software_project.view | - | - | Implemented now | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/software-dashboards/sales` | software_estimate.view | - | - | Implemented now | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/software-dashboards/support` | support_ticket.view | - | - | Implemented now | components/software-delivery/SoftwareBusinessReports.tsx |

### Software CRM Lifecycle

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-change-requests` | software_project.view | - | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-change-requests` | software_project.update | ChangeRequestCreate | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-change-requests/{cr_id}/decision` | software_project.update | ChangeRequestDecision | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-change-requests/{cr_id}/impact` | software_project.update | ChangeRequestImpactUpdate | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-contracts/{contract_id}/amendments` | software_contract.update | ContractAmendmentCreate | - | Connected | services/softwareContractLifecycleService.ts |
| POST | `/api/v1/software-contracts/{contract_id}/renew` | software_contract.create | ContractRenewalCreate | - | Connected | services/softwareContractLifecycleService.ts |
| POST | `/api/v1/software-contracts/{contract_id}/sign-evidence` | software_contract.update | ContractSignEvidence | - | Connected | services/softwareContractLifecycleService.ts |
| POST | `/api/v1/software-contracts/{contract_id}/terminate` | software_contract.update | ContractTerminationRequest | - | Connected | services/softwareContractLifecycleService.ts |
| GET | `/api/v1/software-contracts/{contract_id}/versions` | software_contract.view | - | - | Connected | services/softwareContractLifecycleService.ts |
| GET | `/api/v1/software-projects/{project_id}/expenses` | software_project.view | - | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-projects/{project_id}/expenses` | software_project.update | ProjectExpenseCreate | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-projects/{project_id}/expenses/{expense_id}/decision` | software_invoice.create | ProjectExpenseDecision | - | Connected | services/softwareLifecycleService.ts |
| GET | `/api/v1/software-projects/{project_id}/financial-dashboard` | software_invoice.view | - | - | Connected | services/softwareLifecycleService.ts |
| PUT | `/api/v1/software-projects/{project_id}/handover` | software_project.update | ProjectHandoverUpsert | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-projects/{project_id}/handover/complete` | software_project.update | - | - | Connected | services/softwareLifecycleService.ts |
| GET | `/api/v1/software-projects/{project_id}/health` | software_project.view | - | - | Connected | services/softwareLifecycleService.ts |
| GET | `/api/v1/software-projects/{project_id}/phases` | software_project.view | - | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-projects/{project_id}/phases` | software_project.update | ProjectPhaseCreate | - | Connected | services/softwareLifecycleService.ts |
| PATCH | `/api/v1/software-projects/{project_id}/phases/{phase_id}` | software_project.update | ProjectPhaseUpdate | - | Connected | services/softwareLifecycleService.ts |
| GET | `/api/v1/software-projects/{project_id}/tasks` | software_project.view | - | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-projects/{project_id}/tasks` | software_project.update | ProjectTaskCreate | - | Connected | services/softwareLifecycleService.ts |
| PATCH | `/api/v1/software-projects/{project_id}/tasks/{task_id}` | software_project.update | ProjectTaskUpdate | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-projects/{project_id}/tasks/{task_id}/attachments` | software_project.update | TaskAttachmentCreate | - | Connected | services/softwareMilestoneService.ts |
| POST | `/api/v1/software-projects/{project_id}/tasks/{task_id}/comments` | software_project.update | TaskCommentCreate | - | Connected | components/software-delivery/TasksTab.tsx |
| POST | `/api/v1/software-projects/{project_id}/tasks/{task_id}/dependencies` | software_project.update | TaskDependencyCreate | - | Connected | components/software-delivery/TasksTab.tsx |
| POST | `/api/v1/software-projects/{project_id}/technical-milestones` | software_project.update | TechnicalMilestoneCreate | - | Connected | services/softwareMilestoneService.ts |
| PATCH | `/api/v1/software-projects/{project_id}/technical-milestones/{milestone_id}` | software_project.update | TechnicalMilestoneUpdate | - | Connected | services/softwareMilestoneService.ts |
| POST | `/api/v1/software-requirements/{req_id}/attachments` | software_requirement.update | RequirementAttachmentCreate | - | Connected | services/softwareRequirementLifecycleService.ts |
| POST | `/api/v1/software-requirements/{req_id}/convert-to-estimate` | software_estimate.create | RequirementConvertToEstimateRequest | - | Connected | services/softwareRequirementLifecycleService.ts |
| GET | `/api/v1/software-requirements/{req_id}/revisions` | software_requirement.view | - | - | Connected | services/softwareRequirementLifecycleService.ts |
| POST | `/api/v1/software-requirements/{req_id}/revisions` | software_requirement.update | RequirementRevisionUpdate | - | Connected | services/softwareRequirementLifecycleService.ts |
| GET | `/api/v1/software-requirements/{req_id}/revisions/compare` | software_requirement.view | - | - | Connected | services/softwareRequirementLifecycleService.ts |
| POST | `/api/v1/software-requirements/{req_id}/workflow` | software_requirement.update | RequirementWorkflowAction | - | Connected | services/softwareRequirementLifecycleService.ts |

### Software Contracts

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-contracts` | software_contract.view [module: software_contracts] | - | list[SoftwareContractResponse] | Connected | services/softwareContractLifecycleService.ts |
| POST | `/api/v1/software-contracts` | software_contract.create [module: software_contracts] | SoftwareContractCreate | SoftwareContractResponse | Connected | services/softwareContractLifecycleService.ts |
| DELETE | `/api/v1/software-contracts/{contract_id}` | software_contract.delete [module: software_contracts] | - | - | Connected | services/softwareContractService.ts |
| GET | `/api/v1/software-contracts/{contract_id}` | software_contract.view [module: software_contracts] | - | SoftwareContractResponse | Connected | services/softwareContractService.ts |
| PATCH | `/api/v1/software-contracts/{contract_id}` | software_contract.update [module: software_contracts] | SoftwareContractUpdate | SoftwareContractResponse | Connected | services/softwareContractService.ts |
| POST | `/api/v1/software-contracts/{contract_id}/milestones/{milestone_id}/invoice` | software_invoice.create [module: software_contracts] | SoftwareContractMilestoneInvoiceRequest | SoftwareContractMilestoneResponse | Connected | services/softwareContractService.ts |
| POST | `/api/v1/software-contracts/{contract_id}/milestones/{milestone_id}/ready` | software_contract.update [module: software_contracts] | SoftwareContractMilestoneReadyRequest | SoftwareContractMilestoneResponse | Connected | services/softwareContractService.ts |
| GET | `/api/v1/software-contracts/{contract_id}/pdf` | software_contract.view [module: software_contracts] | - | - | Connected | softwareDocumentService (PdfDownloadButton). |

### Software Delivery Reports

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-reports/billing/time-summary` | activity.view [module: software_delivery_reports] | - | - | Connected | softwareDeliveryReportService (SoftwareDeliveryReports). |
| GET | `/api/v1/software-reports/projects/{project_id}/tasks` | activity.view [module: software_delivery_reports] | - | - | Connected | softwareDeliveryReportService (SoftwareDeliveryReports). |
| GET | `/api/v1/software-reports/projects/{project_id}/time-summary` | activity.view [module: software_delivery_reports] | - | - | Connected | softwareDeliveryReportService (SoftwareDeliveryReports). |
| GET | `/api/v1/software-reports/sprints/{sprint_id}/time-summary` | activity.view [module: software_delivery_reports] | - | - | Connected | softwareDeliveryReportService (SoftwareDeliveryReports). |
| GET | `/api/v1/software-reports/team/time-summary` | activity.view [module: software_delivery_reports] | - | - | Connected | softwareDeliveryReportService (SoftwareDeliveryReports). |

### Software Estimates

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-estimates/` | software_estimate.view [module: software_estimates] | - | list[SoftwareEstimateResponse] | Connected | services/softwareEstimateService.ts |
| POST | `/api/v1/software-estimates/` | software_estimate.create [module: software_estimates] | SoftwareEstimateCreate | SoftwareEstimateResponse | Connected | services/softwareEstimateService.ts |
| GET | `/api/v1/software-estimates/discount-approvals/pending` | auth only [module: software_estimates] | - | - | Implemented now | components/software-delivery/EstimateDiscountApprovals.tsx |
| DELETE | `/api/v1/software-estimates/{estimate_id}` | software_estimate.delete [module: software_estimates] | - | - | Connected | services/softwareEstimateService.ts |
| GET | `/api/v1/software-estimates/{estimate_id}` | software_estimate.view [module: software_estimates] | - | SoftwareEstimateResponse | Connected | services/softwareEstimateService.ts |
| PUT | `/api/v1/software-estimates/{estimate_id}` | software_estimate.update [module: software_estimates] | SoftwareEstimateUpdate | SoftwareEstimateResponse | Connected | services/softwareEstimateService.ts |
| POST | `/api/v1/software-estimates/{estimate_id}/discount-approvals/request` | software_estimate.update [module: software_estimates] | DiscountApprovalActionIn/null | - | Implemented now | components/software-delivery/EstimateDiscountApprovals.tsx |
| POST | `/api/v1/software-estimates/{estimate_id}/discount-approvals/{approval_id}/approve` | auth only [module: software_estimates] | DiscountApprovalActionIn/null | - | Implemented now | components/software-delivery/EstimateDiscountApprovals.tsx |
| POST | `/api/v1/software-estimates/{estimate_id}/discount-approvals/{approval_id}/reject` | auth only [module: software_estimates] | DiscountApprovalActionIn/null | - | Implemented now | components/software-delivery/EstimateDiscountApprovals.tsx |
| GET | `/api/v1/software-estimates/{estimate_id}/pdf` | software_estimate.view [module: software_estimates] | - | - | Connected | softwareDocumentService (PdfDownloadButton). |
| POST | `/api/v1/software-estimates/{estimate_id}/revisions` | software_estimate.create [module: software_estimates] | - | SoftwareEstimateResponse | Connected | services/softwareEstimateService.ts |

### Software India GST

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-tax/profile` | software_invoice.view | - | - | Connected | services/softwareTaxService.ts |
| PUT | `/api/v1/software-tax/profile` | industry_config.update | TenantTaxProfileUpsert | - | Connected | services/softwareTaxService.ts |
| GET | `/api/v1/software-tax/state-codes` | auth only | - | - | Connected | services/softwareTaxService.ts |

### Software Invoices and Billing

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-invoices/` | software_invoice.view [module: software_invoices] | - | list[SoftwareInvoiceResponse] | Connected | services/softwareInvoiceService.ts |
| POST | `/api/v1/software-invoices/` | software_invoice.create [module: software_invoices] | SoftwareInvoiceCreate | SoftwareInvoiceResponse | Connected | services/softwareInvoiceService.ts |
| POST | `/api/v1/software-invoices/generate-from-time` | software_invoice.create [module: software_invoices] | GenerateInvoiceFromTimeRequest | - | Connected | services/softwareInvoiceService.ts |
| GET | `/api/v1/software-invoices/payments/pending-verification` | software_invoice.view [module: software_invoices] | - | - | Implemented now | components/software-delivery/PaymentVerificationPanel.tsx |
| GET | `/api/v1/software-invoices/summary` | software_invoice.view [module: software_invoices] | - | - | Connected | services/softwareInvoiceService.ts |
| GET | `/api/v1/software-invoices/{invoice_id}` | software_invoice.view [module: software_invoices] | - | SoftwareInvoiceResponse | Connected | services/softwareInvoiceService.ts |
| POST | `/api/v1/software-invoices/{invoice_id}/credit-notes` | software_invoice.credit_note.create [module: software_invoices] | SoftwareCreditNoteCreate | SoftwareInvoiceResponse | Connected | services/softwareInvoiceService.ts |
| POST | `/api/v1/software-invoices/{invoice_id}/payments` | software_invoice.payment.create [module: software_invoices] | SoftwareInvoicePaymentCreate | SoftwareInvoiceResponse | Connected | services/softwareInvoiceService.ts |
| POST | `/api/v1/software-invoices/{invoice_id}/payments/{payment_id}/refunds` | software_invoice.payment.reverse [module: software_invoices] | SoftwareInvoiceRefundCreate | SoftwareInvoiceResponse | Connected | services/softwareInvoiceService.ts |
| POST | `/api/v1/software-invoices/{invoice_id}/payments/{payment_id}/reverse` | software_invoice.payment.reverse [module: software_invoices] | SoftwareInvoicePaymentReverse | SoftwareInvoiceResponse | Connected | services/softwareInvoiceService.ts |
| POST | `/api/v1/software-invoices/{invoice_id}/payments/{payment_id}/verify` | software_invoice.payment.create [module: software_invoices] | SoftwareInvoicePaymentVerify | SoftwareInvoiceResponse | Implemented now | components/software-delivery/PaymentVerifyDialog.tsx |
| GET | `/api/v1/software-invoices/{invoice_id}/pdf` | software_invoice.view [module: software_invoices] | - | - | Connected | softwareDocumentService (PdfDownloadButton). |
| PATCH | `/api/v1/software-invoices/{invoice_id}/status` | auth only [module: software_invoices] | SoftwareInvoiceStatusUpdate | SoftwareInvoiceResponse | Connected | services/softwareInvoiceService.ts |

### Software Meetings & Calls

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-meetings/` | activity.view | - | - | Connected | services/softwareMeetingService.ts |
| POST | `/api/v1/software-meetings/` | activity.create | MeetingCreateIn | - | Connected | services/softwareMeetingService.ts |
| POST | `/api/v1/software-meetings/quick-call` | activity.create | QuickCallLogIn | - | Connected | services/softwareMeetingService.ts |
| GET | `/api/v1/software-meetings/reports/inactive-leads` | lead.view | - | - | Connected | services/softwareMeetingService.ts |
| GET | `/api/v1/software-meetings/reports/outcomes` | activity.view | - | - | Connected | services/softwareMeetingService.ts |
| GET | `/api/v1/software-meetings/reports/weekly-by-user` | activity.view | - | - | Connected | services/softwareMeetingService.ts |
| PATCH | `/api/v1/software-meetings/{meeting_id}` | activity.update | MeetingUpdateIn | - | Connected | services/softwareMeetingService.ts |
| POST | `/api/v1/software-meetings/{meeting_id}/cancel` | activity.update | - | - | Connected | services/softwareMeetingService.ts |
| POST | `/api/v1/software-meetings/{meeting_id}/complete` | activity.update | MeetingCompleteIn | - | Connected | services/softwareMeetingService.ts |

### Software Projects

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-projects` | software_project.view [module: software_projects] | - | list[SoftwareProjectResponse] | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-projects` | software_project.create [module: software_projects] | SoftwareProjectCreate | SoftwareProjectResponse | Connected | services/softwareLifecycleService.ts |
| DELETE | `/api/v1/software-projects/{project_id}` | software_project.delete [module: software_projects] | - | - | Connected | services/softwareProjectService.ts |
| GET | `/api/v1/software-projects/{project_id}` | software_project.view [module: software_projects] | - | SoftwareProjectResponse | Connected | services/softwareProjectService.ts |
| PATCH | `/api/v1/software-projects/{project_id}` | software_project.update [module: software_projects] | SoftwareProjectUpdate | SoftwareProjectResponse | Connected | services/softwareProjectService.ts |
| GET | `/api/v1/software-projects/{project_id}/time-summary` | software_project.view [module: software_projects] | - | ProjectTimeSummaryResponse | Connected | services/softwareProjectService.ts |

### Software Requirements

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-requirements/` | software_requirement.view [module: software_requirements] | - | list[SoftwareRequirementResponse] | Connected | services/softwareRequirementService.ts |
| POST | `/api/v1/software-requirements/` | software_requirement.create [module: software_requirements] | SoftwareRequirementCreate | SoftwareRequirementResponse | Connected | services/softwareRequirementService.ts |
| DELETE | `/api/v1/software-requirements/{requirement_id}` | software_requirement.delete [module: software_requirements] | - | - | Connected | services/softwareRequirementService.ts |
| GET | `/api/v1/software-requirements/{requirement_id}` | software_requirement.view [module: software_requirements] | - | SoftwareRequirementResponse | Connected | services/softwareRequirementService.ts |
| PUT | `/api/v1/software-requirements/{requirement_id}` | software_requirement.update [module: software_requirements] | SoftwareRequirementUpdate | SoftwareRequirementResponse | Connected | services/softwareRequirementService.ts |

### Software Sprints

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-sprints` | software_project.view [module: software_sprints] | - | list[SoftwareSprintResponse] | Connected | services/softwareSprintService.ts |
| POST | `/api/v1/software-sprints` | software_project.create [module: software_sprints] | SoftwareSprintCreate | SoftwareSprintResponse | Connected | services/softwareSprintService.ts |
| DELETE | `/api/v1/software-sprints/{sprint_id}` | software_project.delete [module: software_sprints] | - | - | Connected | services/softwareSprintService.ts |
| GET | `/api/v1/software-sprints/{sprint_id}` | software_project.view [module: software_sprints] | - | SoftwareSprintResponse | Connected | services/softwareSprintService.ts |
| PATCH | `/api/v1/software-sprints/{sprint_id}` | software_project.update [module: software_sprints] | SoftwareSprintUpdate | SoftwareSprintResponse | Connected | services/softwareSprintService.ts |

### Software Support, Warranty, AMC & SLA

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-support/amcs` | software_contract.view | - | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-support/amcs` | software_contract.create | AMCCreate | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-support/amcs/{amc_id}/renew` | software_contract.create | AMCRenewRequest | - | Connected | services/softwareLifecycleService.ts |
| GET | `/api/v1/software-support/sla-policies` | support_ticket.view | - | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-support/sla-policies` | support_ticket.update | SLAPolicyCreate | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-support/tickets` | support_ticket.create | SoftwareSupportTicketCreate | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-support/tickets/{ticket_id}/escalate` | support_ticket.update | - | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-support/tickets/{ticket_id}/first-response` | support_ticket.update | - | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-support/tickets/{ticket_id}/reopen` | support_ticket.update | - | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-support/tickets/{ticket_id}/sla/pause` | support_ticket.update | - | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-support/tickets/{ticket_id}/sla/resume` | support_ticket.update | - | - | Connected | services/softwareLifecycleService.ts |
| GET | `/api/v1/software-support/warranties` | software_project.view | - | - | Connected | services/softwareLifecycleService.ts |
| POST | `/api/v1/software-support/warranties` | software_project.update | WarrantyCreate | - | Connected | services/softwareLifecycleService.ts |

### Software Time Tracking

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/software-time-entries/` | activity.view [module: software_time_entries] | - | list[SoftwareTimeEntryResponse] | Connected | services/softwareTimeEntryService.ts |
| POST | `/api/v1/software-time-entries/manual` | activity.update [module: software_time_entries] | ManualTimeEntryCreate | SoftwareTimeEntryResponse | Connected | services/softwareTimeEntryService.ts |
| POST | `/api/v1/software-time-entries/timer/start` | activity.update [module: software_time_entries] | TimerStartRequest | SoftwareTimeEntryResponse | Connected | services/softwareTimeEntryService.ts |
| DELETE | `/api/v1/software-time-entries/{entry_id}` | activity.delete [module: software_time_entries] | - | - | Implemented now | components/software-delivery/TimeEntryManageDialogs.tsx |
| PATCH | `/api/v1/software-time-entries/{entry_id}` | activity.update [module: software_time_entries] | SoftwareTimeEntryUpdate | SoftwareTimeEntryResponse | Implemented now | components/software-delivery/TimeEntryManageDialogs.tsx |
| POST | `/api/v1/software-time-entries/{entry_id}/approve-billing` | software_contract.update [module: software_time_entries] | - | SoftwareTimeEntryResponse | Connected | services/softwareTimeEntryService.ts |
| POST | `/api/v1/software-time-entries/{entry_id}/reject-billing` | software_contract.update [module: software_time_entries] | - | SoftwareTimeEntryResponse | Connected | services/softwareTimeEntryService.ts |
| POST | `/api/v1/software-time-entries/{entry_id}/timer/stop` | activity.update [module: software_time_entries] | - | SoftwareTimeEntryResponse | Connected | services/softwareTimeEntryService.ts |

### Tenant Billing (Alias)

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/billing/invoices` | auth only | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/billing/invoices/{invoice_id}` | auth only | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/billing/invoices/{invoice_id}/download` | auth only | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/billing/invoices/{invoice_id}/payments` | auth only | TenantManualPaymentSubmitRequest | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/billing/payments` | auth only | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/billing/payments` | auth only | TenantManualPaymentSubmitRequest | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/billing/payments/{payment_id}` | auth only | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/billing/payments/{payment_id}/approve` | auth only | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/billing/plans` | auth only | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/billing/plans/{plan_identifier}` | auth only | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/billing/profile` | auth only | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| PATCH | `/api/v1/billing/profile` | auth only | TenantBillingInfoUpdateRequest | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/billing/select-plan` | auth only | SelectPlanRequest | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/billing/status` | auth only | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |

### Tenant Subscription & Billing

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| POST | `/api/v1/subscription/activate` | n/a | - | - | Backend stub | Returns 403 for tenants by design; no UI is correct. |
| GET | `/api/v1/subscription/billing-profile` | n/a | - | - | Connected | services/authService.ts |
| PATCH | `/api/v1/subscription/billing-profile` | n/a | TenantBillingInfoUpdateRequest | - | Connected | services/authService.ts |
| POST | `/api/v1/subscription/cancel` | n/a | TenantCancelSubscriptionRequest | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/current` | n/a | - | - | Alias, not built | Alias of /subscription/status, which the app already calls. |
| GET | `/api/v1/subscription/events` | n/a | - | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/invoices` | n/a | - | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/invoices/{invoice_id}` | n/a | - | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/invoices/{invoice_id}/download` | n/a | - | - | Connected | services/subscriptionService.ts |
| POST | `/api/v1/subscription/invoices/{invoice_id}/payments` | n/a | TenantManualPaymentSubmitRequest | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/payments` | n/a | - | - | Connected | services/subscriptionService.ts |
| POST | `/api/v1/subscription/payments` | n/a | TenantManualPaymentSubmitRequest | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/payments/{payment_id}` | n/a | - | - | Connected | services/subscriptionService.ts |
| POST | `/api/v1/subscription/payments/{payment_id}/approve` | n/a | - | - | Backend stub | Returns 403 for tenants by design; no UI is correct. |
| POST | `/api/v1/subscription/payments/{payment_id}/proof` | n/a | multipart:Body_upload_payment_proof_api_v1_subscription_payments__payment_id__proof_post | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/plans` | n/a | - | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/plans/{plan_identifier}` | n/a | - | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/resources` | n/a | - | - | Connected | services/subscriptionService.ts |
| POST | `/api/v1/subscription/select-plan` | n/a | SelectPlanRequest | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/selected-plan` | n/a | - | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/status` | n/a | - | - | Connected | services/subscriptionService.ts |
| PATCH | `/api/v1/subscription/status` | n/a | - | - | Connected | services/subscriptionService.ts |
| POST | `/api/v1/subscription/support` | n/a | TenantSupportRequest | - | Connected | services/subscriptionService.ts |
| GET | `/api/v1/subscription/unsubscribe` | n/a | - | - | Connected | services/subscriptionService.ts |
| POST | `/api/v1/subscription/unsubscribe` | n/a | - | - | Connected | services/subscriptionService.ts |

### Tenant Subscription & Billing (Alias)

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| POST | `/api/v1/subscriptions/activate` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/billing-profile` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| PATCH | `/api/v1/subscriptions/billing-profile` | n/a | TenantBillingInfoUpdateRequest | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/subscriptions/cancel` | n/a | TenantCancelSubscriptionRequest | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/current` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/events` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/invoices` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/invoices/{invoice_id}` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/invoices/{invoice_id}/download` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/subscriptions/invoices/{invoice_id}/payments` | n/a | TenantManualPaymentSubmitRequest | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/payments` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/subscriptions/payments` | n/a | TenantManualPaymentSubmitRequest | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/payments/{payment_id}` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/subscriptions/payments/{payment_id}/approve` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/subscriptions/payments/{payment_id}/proof` | n/a | multipart:Body_upload_payment_proof_api_v1_subscriptions_payments__payment_id__proof_post | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/plans` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/plans/{plan_identifier}` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/resources` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/subscriptions/select-plan` | n/a | SelectPlanRequest | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/selected-plan` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/status` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| PATCH | `/api/v1/subscriptions/status` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/subscriptions/support` | n/a | TenantSupportRequest | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| GET | `/api/v1/subscriptions/unsubscribe` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |
| POST | `/api/v1/subscriptions/unsubscribe` | n/a | - | - | Alias, not built | Duplicates the singular /api/v1/subscription/* routes the app already uses. |

### Tenants

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| POST | `/api/v1/tenants/` | platform.tenants.manage | TenantCreate | TenantResponse | Not implemented | Platform-only tenant provisioning; the platform tenant UI depends on the unmounted platform_admin router. |

### Users

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/users/` | user.view | - | - | Connected | services/userService.ts |
| POST | `/api/v1/users/` | user.create | UserCreate | - | Connected | services/userService.ts |
| GET | `/api/v1/users/me` | auth only | - | - | Connected | services/authService.ts |
| PUT | `/api/v1/users/me` | auth only | UserProfileUpdate | - | Connected | services/authService.ts |
| PUT | `/api/v1/users/me/change-password` | auth only | ChangePasswordRequest | - | Connected | services/profileService.ts |
| POST | `/api/v1/users/me/photo` | auth only | multipart:Body_upload_my_profile_photo_api_v1_users_me_photo_post | - | Connected | services/profileService.ts |
| GET | `/api/v1/users/roles` | user.view | - | - | Connected | services/userService.ts |
| DELETE | `/api/v1/users/{user_id}` | user.delete | - | - | Connected | services/userService.ts |
| GET | `/api/v1/users/{user_id}` | user.view | - | - | Connected | services/userService.ts |
| PUT | `/api/v1/users/{user_id}` | user.update | UserUpdate | - | Connected | services/userService.ts |

### Webhooks & Integrations

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/webhooks/` | webhook.manage | - | - | Connected | services/webhookService.ts |
| POST | `/api/v1/webhooks/` | webhook.manage | WebhookCreateIn | - | Connected | services/webhookService.ts |
| GET | `/api/v1/webhooks/inbound` | webhook.manage | - | - | Connected | services/webhookService.ts |
| POST | `/api/v1/webhooks/inbound/github/{project_id}` | auth only | - | - | Not a UI action | Called by GitHub/Jira, not by the browser. |
| POST | `/api/v1/webhooks/inbound/jira/{project_id}` | auth only | - | - | Not a UI action | Called by GitHub/Jira, not by the browser. |
| POST | `/api/v1/webhooks/projects/{project_id}/inbound` | webhook.manage | ProjectInboundWebhookUpsertIn | - | Connected | services/webhookService.ts |
| GET | `/api/v1/webhooks/{endpoint_id}/deliveries` | webhook.manage | - | - | Connected | services/webhookService.ts |
| POST | `/api/v1/webhooks/{endpoint_id}/disable` | webhook.manage | - | - | Connected | services/webhookService.ts |
| POST | `/api/v1/webhooks/{endpoint_id}/rotate-secret` | webhook.manage | - | - | Connected | services/webhookService.ts |
| POST | `/api/v1/webhooks/{endpoint_id}/test` | webhook.manage | - | - | Connected | services/webhookService.ts |

### Workflows

| Method | Endpoint | Permission | Request | Response | Status | Frontend / note |
|---|---|---|---|---|---|---|
| GET | `/api/v1/workflows/` | workflow.view | - | list[WorkflowResponse] | Connected | services/workflowService.ts |
| POST | `/api/v1/workflows/` | workflow.create | WorkflowCreate | WorkflowResponse | Connected | services/workflowService.ts |
| DELETE | `/api/v1/workflows/{workflow_id}` | workflow.delete | - | - | Connected | services/workflowService.ts |
| GET | `/api/v1/workflows/{workflow_id}` | workflow.view | - | WorkflowResponse | Connected | services/workflowService.ts |
| PUT | `/api/v1/workflows/{workflow_id}` | workflow.update | WorkflowUpdate | WorkflowResponse | Connected | services/workflowService.ts |
| PATCH | `/api/v1/workflows/{workflow_id}/activate` | workflow.activate | - | WorkflowResponse | Connected | services/workflowService.ts |
| PATCH | `/api/v1/workflows/{workflow_id}/deactivate` | workflow.activate | - | WorkflowResponse | Connected | services/workflowService.ts |
| GET | `/api/v1/workflows/{workflow_id}/executions` | workflow.execution.view | - | list[WorkflowExecutionResponse] | Connected | services/workflowService.ts |

## 4. Missing functionality identified

Priority: P1 = functionality missing or a major workflow blocked; P2 = exists partly, important information or actions missing; P3 = usability or display.

| # | Gap | Priority |
|---|---|---|
| 1 | Public lead capture page for `POST /api/v1/public/leads/{tenant_slug}` | P1 |
| 2 | Staff verification of customer-submitted invoice payments (queue + approve/reject) | P1 |
| 3 | Estimate discount approvals (pending list, request, approve, reject) | P1 |
| 4 | Change temporary password (a flagged user reached the dashboard and got 403 on every call) | P1 |
| 5 | Accept invitation called two endpoints the backend does not have, so every invitation link failed | P1 |
| 6 | Building unit generation and release for sale; building summary | P1 |
| 7 | Property offer walk-in response | P1 |
| 8 | Customer portal booking final confirmation and confirmation status | P1 |
| 9 | Five software business reports and five software dashboards | P2 |
| 10 | Time entry edit and delete | P2 |
| 11 | Real-estate project summary | P2 |
| 12 | Nearby-budget property matching | P2 |
| 13 | Property offer thread reload path | P2 |
| 14 | Rental settlement preview and settlement details | P2 |
| 15 | Chat attachments (staff and customer) | P2 |
| 16 | Customer portal: submit an invoice payment; list AMCs | P2 |
| 17 | Refund/reverse actions offered for payments the backend rejects (only 'Received' can be reversed or refunded) | P3 |
| 18 | Login banner dropped messages passed by Complete Profile; chat location messages rendered blank | P3 |
| 19 | Receipt payment-status badges were always green | P3 |

## 5. Implemented functionality

Each item below was type-checked (see section 13). None has been exercised against a live backend or in a signed-in browser session.

| Method | Endpoint | Request fields | Backend permission | UI |
|---|---|---|---|---|
| POST | `/api/v1/auth/accept-invitation` | invitation_token, password, confirm_password | auth only | pages/auth/AcceptInvitation.tsx |
| POST | `/api/v1/auth/change-temporary-password` | current_password, new_password, confirm_password | auth only | pages/auth/ChangeTemporaryPassword.tsx |
| POST | `/api/v1/buildings/{building_id}/generate-units` | start_floor, end_floor, units_per_floor, prefix, property_type, listing_type | building.update [module: buildings] | components/buildings/BuildingInventoryPanel.tsx |
| POST | `/api/v1/buildings/{building_id}/release-for-sale` | mark_building_completed | building.update [module: buildings] | components/buildings/BuildingInventoryPanel.tsx |
| GET | `/api/v1/buildings/{building_id}/summary` | - | building.view [module: buildings] | components/buildings/BuildingInventoryPanel.tsx |
| POST | `/api/v1/customer-portal/chat/attachments` | file, caption | auth only | components/chat/ChatThread.tsx (+ CustomerChat.tsx, CustomerPortalChat.tsx) |
| POST | `/api/v1/customer-chat/conversations/{conversation_id}/attachments` | file, caption | n/a | components/chat/ChatThread.tsx (+ CustomerChat.tsx, CustomerPortalChat.tsx) |
| POST | `/api/v1/customer-portal/invoices/{invoice_id}/payments` | amount, payment_method, transaction_reference, payment_date, notes, proof_document_url | auth only | components/portal/PortalInvoicePaymentForm.tsx |
| POST | `/api/v1/customer-portal/booking-requests/{request_id}/confirm` | - | auth only | components/portal/PortalBookingConfirmation.tsx |
| GET | `/api/v1/customer-portal/booking-requests/{request_id}/confirmation-status` | - | auth only | components/portal/PortalBookingConfirmation.tsx |
| GET | `/api/v1/customer-portal/software/amcs` | - | auth only | pages/portal/CustomerPortalWarranties.tsx |
| GET | `/api/v1/projects/{project_id}/summary` | - | project.view [module: real_estate_projects] | components/realEstate/ProjectSummarySection.tsx |
| GET | `/api/v1/property-matches/nearby-budget/{requirement_id}` | - | property_match.view [module: property_matches] | components/realEstate/NearBudgetSection.tsx |
| GET | `/api/v1/property-offers/{offer_id}/thread` | - | buyer_requirement.view [module: buyer_requirements] | components/negotiation/NegotiationPanel.tsx |
| POST | `/api/v1/property-offers/{offer_id}/walk-in-response` | decision, response_notes, counter_price, counter_terms | buyer_requirement.update [module: buyer_requirements] | components/negotiation/NegotiationPanel.tsx |
| POST | `/api/v1/public/leads/{tenant_slug}` | full_name, email, phone, notes, source, website_url | auth only [module: leads] | pages/public/PublicLeadCapture.tsx |
| POST | `/api/v1/rentals/agreements/{agreement_id}/settlement/preview` | exit_request_id, utility_charges, notice_shortfall_charge, other_charges, notes | booking.view [module: properties] | components/rentals/RentalSettlementDialogs.tsx |
| GET | `/api/v1/rentals/settlements/{settlement_id}` | - | booking.view [module: properties] | components/rentals/RentalSettlementDialogs.tsx |
| GET | `/api/v1/reports/software/contract-value` | - | software_contract.view | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/reports/software/estimates-conversion` | - | software_estimate.view | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/reports/software/invoice-ageing` | - | software_invoice.view | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/reports/software/pipeline` | - | software_estimate.view | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/reports/software/project-profitability` | - | software_project.view | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/software-dashboards/finance` | - | software_invoice.view | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/software-dashboards/management` | - | software_project.view | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/software-dashboards/project-manager` | - | software_project.view | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/software-dashboards/sales` | - | software_estimate.view | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/software-dashboards/support` | - | support_ticket.view | components/software-delivery/SoftwareBusinessReports.tsx |
| GET | `/api/v1/software-estimates/discount-approvals/pending` | - | auth only [module: software_estimates] | components/software-delivery/EstimateDiscountApprovals.tsx |
| POST | `/api/v1/software-estimates/{estimate_id}/discount-approvals/request` | - | software_estimate.update [module: software_estimates] | components/software-delivery/EstimateDiscountApprovals.tsx |
| POST | `/api/v1/software-estimates/{estimate_id}/discount-approvals/{approval_id}/approve` | - | auth only [module: software_estimates] | components/software-delivery/EstimateDiscountApprovals.tsx |
| POST | `/api/v1/software-estimates/{estimate_id}/discount-approvals/{approval_id}/reject` | - | auth only [module: software_estimates] | components/software-delivery/EstimateDiscountApprovals.tsx |
| GET | `/api/v1/software-invoices/payments/pending-verification` | - | software_invoice.view [module: software_invoices] | components/software-delivery/PaymentVerificationPanel.tsx |
| POST | `/api/v1/software-invoices/{invoice_id}/payments/{payment_id}/verify` | decision, rejection_reason, notes | software_invoice.payment.create [module: software_invoices] | components/software-delivery/PaymentVerifyDialog.tsx |
| DELETE | `/api/v1/software-time-entries/{entry_id}` | - | activity.delete [module: software_time_entries] | components/software-delivery/TimeEntryManageDialogs.tsx |
| PATCH | `/api/v1/software-time-entries/{entry_id}` | duration_minutes, work_date, notes, is_billable | activity.update [module: software_time_entries] | components/software-delivery/TimeEntryManageDialogs.tsx |

Also changed without a new endpoint: the `AcceptInvitation` page and `authService` now use the real `POST /auth/accept-invitation` (the old `invitation-details` and `set-password` calls were removed because the backend has no such routes); `MFASetup` and `MFA` now keep the onboarding token so Complete Profile works after an invitation; `RefundDialog` and the invoice payment table only offer reverse/refund for payments in status `Received`.

## 6. Existing functionality intentionally left unchanged

- Client-side import/export (CSV) in `ImportExportActions`: it creates records through the normal APIs. The six backend `/api/v1/import-export/*` endpoints are not used; replacing a working flow was out of scope (P3 decision for the product owner).
- `SoftwareCompanyDashboard`: it builds its figures from list endpoints. The five `/software-dashboards/*` endpoints were added as tabs in the software reports view instead of replacing it.
- The paste-a-reference-ID AMC acceptance form on the portal warranties page is kept next to the new AMC list.
- The staff `final-confirm` booking flow and the existing booking, payment, refund, reverse and credit-note UIs.
- All authentication token handling and the separate CRM, customer portal, agency, owner and platform sessions.
- Files with changes that were already in the working tree when this work started (not touched): `components/layout/DashboardLayout.tsx`, `components/webhooks/InboundWebhookPanel.tsx`, `pages/support/SupportTickets.tsx` and `.css`, `services/webhookService.ts`, `types/webhook.ts`.

## 7. Backend routes that return 404 or are missing (frontend calls them)

Reverse check: frontend path strings that match no mounted backend route. 103 strings matched nothing; the table lists the ones that are real calls from the UI. The rest are scanner artifacts (unclosed template strings such as `${qs}`) or fall under the unmounted routers below.

| Frontend path | Called from | Finding |
|---|---|---|
| `/api/v1/agency/leads/{id}` | agencyWorkflowService.ts | Route no longer exists in the backend. |
| `/api/v1/agency/notifications/read-all` | agencyCollaborationService.ts | Route no longer exists in the backend. |
| `/api/v1/agency/own-site-visits` | agencyWorkflowService.ts | Route no longer exists in the backend. |
| `/api/v1/users/roles/catalog` | userService.ts / roleService.ts | Route no longer exists in the backend. |
| `/api/v1/users/{id}/resend-invitation` | userService.ts | Route no longer exists in the backend. |
| `/api/v1/customer-portal/buyer-requirements/{id}/revisions` | customerPortalBuyerRequirementService.ts | Route no longer exists in the backend. |
| `/api/v1/tenant/company` | companyService.ts | Router file exists (backend/app/routes/tenant_company.py) but is not registered in main.py. |
| `/api/v1/auth/check-email` | authService.ts (checkEmail) | Never existed in the backend; no page calls checkEmail, so this is dead code. |

Whole routers that are unmounted, so every call from these services returns 404:

| Router | Frontend service |
|---|---|
| custom-fields | customFieldService.ts |
| emails (email logs + webhook) | emailLogService.ts |
| forecast | forecastService.ts |
| trash | trashService.ts |
| platform admin + operations (69 distinct paths) | platformService.ts, platformApiClient.ts |

These are backend gaps. They cannot be fixed from the frontend, and none of them was worked around.

## 8. Backend limitations that prevent a frontend-only solution

- **Lead capture key:** the backend can require an `X-Lead-Capture-Key` header (tenant setting `public_lead_capture_key`). A key cannot be shipped in browser code, and `CORSMiddleware` in `main.py` does not list that header in `allow_headers`, so a cross-origin browser cannot send it anyway. A tenant that sets a key therefore cannot use the public page; it shows 'This form is unavailable'. Fixing it needs a backend decision.
- **No tenant lookup:** there is no public endpoint that returns a company name or branding for a slug, so the public page shows none. It does not invent any.
- **Estimate discount approval history:** the estimate response carries no approval data and there is no endpoint listing one estimate's approvals, so history cannot be shown. The detail shows only requests made in the current session.
- **Time entry rejection reason:** `reject-billing` takes no body and the entry schema has no reason field, so none is shown.
- **Offer budget figures:** `nearby-budget` returns only the properties, so no tolerance or over-budget amount is shown.
- **Portal payment proof:** `POST /customer-portal/invoices/{id}/payments` accepts a URL only; there is no upload endpoint.
- **Platform tenant conversion:** `convert-business-type` is mounted, but the platform tenant list comes from the unmounted `platform_admin` router, so there are no rows to act on.
- **Subscription activate / approve:** these are explicit 403 stubs for tenants.

## 9. Role and permission mapping

Every new action reuses the existing gates (`hasFeaturePermission`, `hasExtraPermission`, `resolveModulePermissions`, and the per-page permission helpers). No permission was invented. The backend guard for each endpoint is in the 'Permission' column of section 3. Highlights:

| UI action | Backend permission | Frontend gate |
|---|---|---|
| Payment verification queue / approve / reject | `software_invoice.view` / `software_invoice.payment.create` | `hasFeaturePermission`, `canRecordPayment` |
| Request discount approval | `software_estimate.update` | `hasFeaturePermission` |
| Approve / reject discount | tenant-configured level, checked server-side | shown only for rows the server returned |
| Business reports | `software_estimate.view`, `software_contract.view`, `software_project.view`, `software_invoice.view`, `support_ticket.view` | tab hidden without the matching permission |
| Edit / delete time entry | `activity.update` / `activity.delete` | `canLogTime`, `hasFeaturePermission` |
| Generate units / release for sale | `building.update` | building update permission |
| Building / project summary | `building.view` / `project.view` | page view permission |
| Walk-in response | `buyer_requirement.update` | `canManage` and an open Seller offer |
| Rental settlement preview / details | `booking.view` | `perms.view` |
| Portal confirm / confirmation status | customer token | `can_confirm` from the backend |
| Public lead page | none (anonymous) | no gate; share-link button needs lead create permission |

401 and 403 responses show an explicit access-denied message instead of an empty list in the new screens. Backend authorization stays authoritative.

## 10. Public Lead Capture page

- **Route:** `/public/leads/:tenantSlug`, registered in `routes/AppRoutes.tsx` outside every protected wrapper, next to `/accept-invitation`.
- **Files:** `pages/public/PublicLeadCapture.tsx` and `.css`, `services/publicLeadCaptureService.ts` (and `.test.ts`), `types/publicLeadCapture.ts`.
- **No authentication:** the service uses its own bare axios instance with no interceptors, no `Authorization` header and no cookies. The shared `apiClient` was deliberately not used: it attaches the staff token and its 401 handler would try to refresh or sign out a signed-in staff member who opened the page.
- **Fields (backend names and limits):** `full_name` (required, 2 to 150), `email` (optional, valid), `phone` (optional, max 30), `notes` (optional, max 2000), `source` (hidden, default `Website Form`, max 100, can be set with `?source=`), `website_url` (hidden honeypot, always sent, must stay empty).
- **Responses handled:** `created` shows a thank-you and clears the form; `duplicate` shows the backend's own message and does not claim a new lead was created; the honeypot reply (`accepted`) is shown like a normal thank-you so bots learn nothing; 404 shows 'This form is unavailable'; 401 (invalid capture key) shows a configuration message without detail; 429 shows a retry message with a countdown (from `Retry-After` when present); 422 maps the backend's field errors onto the form; network and 5xx show a retry.
- **Repeat submissions:** a ref-based in-flight guard stops double clicks; after success the form is replaced by the confirmation, and sending another enquiry is an explicit button.
- **Design:** self-contained light theme that reads no app tokens (so `body.dark` cannot affect it), responsive, labelled fields with `aria-invalid` and `aria-describedby`, focus moves to the first invalid field, `role=alert` for errors and `role=status` for success.
- **Share link:** the Leads page has a 'Copy public form link' button, shown only to users who can create leads and only when the session holds a tenant id. The link is `<current origin>/public/leads/<tenant uuid>`; the backend accepts the UUID as the slug. A configured `public_lead_capture_slug` cannot be read from the frontend (no settings API), so the UUID is used.

## 11. Files created

- `src/components/buildings/BuildingInventoryPanel.tsx`
- `src/components/portal/PortalBookingConfirmation.tsx`
- `src/components/portal/PortalInvoicePaymentForm.tsx`
- `src/components/realEstate/InventoryFigures.tsx`
- `src/components/realEstate/NearBudgetSection.tsx`
- `src/components/realEstate/ProjectSummarySection.tsx`
- `src/components/realEstate/ReConfirmDialog.tsx`
- `src/components/realEstate/ReModal.tsx`
- `src/components/realEstate/realEstatePanels.css`
- `src/components/rentals/RentalSettlementDialogs.tsx`
- `src/components/software-delivery/EstimateDiscountApprovals.tsx`
- `src/components/software-delivery/PaymentVerificationPanel.tsx`
- `src/components/software-delivery/PaymentVerifyDialog.tsx`
- `src/components/software-delivery/SoftwareBusinessReports.tsx`
- `src/components/software-delivery/TimeEntryManageDialogs.tsx`
- `src/pages/auth/ChangeTemporaryPassword.tsx`
- `src/pages/public/PublicLeadCapture.css`
- `src/pages/public/PublicLeadCapture.tsx`
- `src/services/publicLeadCaptureService.test.ts`
- `src/services/publicLeadCaptureService.ts`
- `src/types/publicLeadCapture.ts`
- `src/utils/chatAttachment.ts`
- `src/utils/realEstateErrors.ts`

## 12. Files modified

- `src/components/chat/ChatThread.css`
- `src/components/chat/ChatThread.tsx`
- `src/components/negotiation/NegotiationPanel.tsx`
- `src/components/software-delivery/RefundDialog.tsx`
- `src/components/software-delivery/lifecycleShared.tsx`
- `src/pages/auth/AcceptInvitation.tsx`
- `src/pages/auth/Login.tsx`
- `src/pages/auth/MFA.tsx`
- `src/pages/auth/MFASetup.tsx`
- `src/pages/buildings/Buildings.tsx`
- `src/pages/buyer-requirements/BuyerRequirements.tsx`
- `src/pages/customer-chat/CustomerChat.tsx`
- `src/pages/leads/Leads.tsx`
- `src/pages/portal/CustomerPortalBookingRequestDetail.tsx`
- `src/pages/portal/CustomerPortalChat.tsx`
- `src/pages/portal/CustomerPortalInvoices.tsx`
- `src/pages/portal/CustomerPortalWarranties.tsx`
- `src/pages/projects/Projects.tsx`
- `src/pages/rentals/RentalAgreementDetail.tsx`
- `src/pages/software/SoftwareDeliveryReports.tsx`
- `src/pages/software/SoftwareEstimates.tsx`
- `src/pages/software/SoftwareInvoices.tsx`
- `src/pages/software/SoftwareTimeTracking.tsx`
- `src/routes/AppRoutes.tsx`
- `src/services/authService.ts`
- `src/services/authSession.ts`
- `src/services/buildingService.ts`
- `src/services/customerChatService.ts`
- `src/services/customerPortalChatService.ts`
- `src/services/customerPortalCommercialService.ts`
- `src/services/customerPortalJourneyService.ts`
- `src/services/customerPortalSoftwareService.ts`
- `src/services/projectService.ts`
- `src/services/propertyMatchService.ts`
- `src/services/propertyOfferService.ts`
- `src/services/rentalService.ts`
- `src/services/softwareDeliveryReportService.ts`
- `src/services/softwareEstimateService.ts`
- `src/services/softwareInvoiceService.ts`
- `src/services/softwareTimeEntryService.ts`
- `src/types/auth.ts`
- `src/types/building.ts`
- `src/types/customerBookingJourney.ts`
- `src/types/customerChat.ts`
- `src/types/customerPortal.ts`
- `src/types/propertyOffer.ts`
- `src/types/rental.ts`
- `src/types/softwareDeliveryReport.ts`
- `src/types/softwareEstimate.ts`
- `src/types/softwareInvoice.ts`
- `src/types/softwareTimeEntry.ts`

Also modified by the follow-up test fix: `components/software-delivery/renderSmoke.test.tsx` (its assertions described the old 'cannot list maintenance offers' page).

## 13. TypeScript, build and test results

**TypeScript** (`tsc --noEmit -p tsconfig.json`):

```
tsc-exit=0
```

**Tests** (every `*.test.ts(x)` script under `src/`, bundled with the repo's esbuild and run with Node; the project has no test runner configured):

```
PASS src/utils/rateLimit.test.ts
PASS src/utils/recordSummary.test.ts
PASS src/utils/softwareDashboardCache.test.ts
PASS src/utils/softwareGst.test.ts
PASS src/utils/softwareProjectAutoComplete.test.ts
PASS src/utils/softwareRetainer.test.ts
PASS src/utils/softwareTimeTracking.test.ts
tests pass=32 fail=0
```

**Production build** (`vite build`, output redirected outside the repo):

```
[2m../../scuilone-verify-tmp/dist/[22m[36massets/react-9_sFSrpW.js                                  [39m[1m[2m142.32 kB[22m[1m[22m[2m │ gzip:  48.23 kB[22m
[2m../../scuilone-verify-tmp/dist/[22m[36massets/CompanyAgencyCollaboration-DUqNPnj2.js             [39m[1m[2m158.97 kB[22m[1m[22m[2m │ gzip:  34.80 kB[22m
[2m../../scuilone-verify-tmp/dist/[22m[36massets/index.es-BETiOqpB.js                               [39m[1m[2m159.79 kB[22m[1m[22m[2m │ gzip:  53.57 kB[22m
[2m../../scuilone-verify-tmp/dist/[22m[36massets/html2canvas.esm-QH1iLAAe.js                        [39m[1m[2m202.38 kB[22m[1m[22m[2m │ gzip:  48.04 kB[22m
[2m../../scuilone-verify-tmp/dist/[22m[36massets/CategoricalChart-d1zUr3Sj.js                       [39m[1m[2m315.97 kB[22m[1m[22m[2m │ gzip:  95.59 kB[22m
[2m../../scuilone-verify-tmp/dist/[22m[36massets/index-ECR1eILw.js                                  [39m[1m[2m374.49 kB[22m[1m[22m[2m │ gzip: 114.60 kB[22m
[2m../../scuilone-verify-tmp/dist/[22m[36massets/jspdf.plugin.autotable-Cdnh0rQK.js                 [39m[1m[2m421.80 kB[22m[1m[22m[2m │ gzip: 138.26 kB[22m
[32m✓ built in 8m 3s[39m
vite-exit=0
BUILD_DONE
```

**Browser check of the public lead page:** the production build was served by a throwaway static server together with a scripted stand-in for `POST /api/v1/public/leads/{slug}`, and driven in headless Chrome. 35 of 35 checks passed: renders with no login and no CRM chrome; missing name and invalid email blocked client-side with nothing sent; success screen; duplicate message; honeypot passthrough and off-screen field; invalid tenant (404), invalid key (401), rate limit (429 with countdown), server error and network failure each with a retry; 422 mapped onto the email field; loading state and one request for a triple click; no `Authorization` header even with a staff token in storage; the staff session untouched; unaffected by the app dark class or a dark OS preference; no horizontal overflow, stacked fields and a full-width button at 390px. The stand-in is not the real backend, so real tenant resolution, real lead creation and the real rate limiter were not exercised.

**Not verified:** nothing else was exercised against a live backend, and none of the other new screens was opened in a signed-in browser session. Real data, permissions per role and the dark theme of the staff screens remain to be checked by a person.

## 14. Remaining limitations

- The section 7 findings (frontend calls to removed or unmounted backend routes) need backend work or a decision to retire those screens.
- Public lead capture does not work for a tenant that has configured a capture key (section 8).
- Discount approval history, rejection reasons and nearby-budget figures are not available from the backend.
- `SoftwareDeliveryReports` still swallows errors on its older delivery loaders (`.catch(() => null)`), so a 403 there shows empty data. Left as found.
- `AcceptInvitation` still shows 'Step 1 of 2' although MFA setup now sits between the steps.
- The `PropertyCard` 'potential' variant carries a fixed '+/-10% budget range' note that also appears on the 'Just above budget' cards (shared component, left as is).
- The software business reports live on the existing delivery reports route; roles that hold only an estimate or invoice permission may not see that sidebar entry.
- The payment verification queue and discount queue depend on backend data that exists only after customers submit payments or discounts are requested; they could not be populated without creating records.
