from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.auth import router as auth_router
from app.routes.users import router as user_router
from app.routes.tenants import router as tenants_router, company_router as tenant_company_router
from app.models.tenant import ensure_tenant_company_columns
from app.models.site_visit import ensure_site_visit_images_table
from app.routes.leads import router as lead_router, public_router as public_lead_router
from app.routes.contacts import router as contact_router
from app.routes.accounts import router as account_router
from app.routes import deals
from app.routes.activities import router as activities_router
from app.routes.pipelines import router as pipelines_router
from app.routes.form_templates import router as form_templates_router
from app.routes.workflows import router as workflows_router
from app.routes.notifications import router as notifications_router
from app.routes.dashboard import router as dashboard_router
from app.routes.reports import router as reports_router
from app.routes.documents import router as documents_router
from app.routes.search import router as search_router
from app.routes.import_export import router as import_export_router
from app.routes.import_export_extended import router as import_export_extended_router
from app.routes.audit_logs import router as audit_logs_router
from app.routes.properties import router as properties_router
from app.routes.property_images import router as property_images_router
from app.routes.projects import router as projects_router
from app.routes.buildings import router as bulidings_router
from app.routes.building_images import router as building_images_router
from app.routes.buyer_requirements import router as buyer_requirements_router
from app.routes.property_matches import router as property_matches_router
from app.routes.site_visits import router as site_visits_router
from app.routes.property_offers import router as property_offers_router
from app.routes.bookings import router as bookings_router
from app.routes.rentals import router as rentals_router
from app.routes.payments import router as payments_router
from app.routes.payment_refunds import router as payment_refunds_router
from app.routes.payment_plans import (
    router as payment_plans_router,
    global_router as global_collections_router,
)
from app.routes.software_requirements import (
    router as software_requirements_router,
)
from app.routes.software_estimates import router as software_estimates_router
from app.routes.software_contracts import router as software_contracts_router
from app.routes.software_projects import router as software_projects_router
from app.routes.software_sprints import router as software_sprints_router
from app.routes.industry_config import router as industry_config_router
from app.routes.software_time_entries import router as software_time_entries_router
from app.routes.software_delivery_reports import (
    router as software_delivery_reports_router,
)
from app.routes.software_invoices import router as software_invoices_router
from app.routes.software_tax import router as software_tax_router
from app.routes.software_meetings import router as software_meetings_router
from app.routes.sales_targets import router as sales_targets_router
from app.routes.webhooks import router as webhooks_router
from app.routes.software_delivery_lifecycle import router as software_delivery_lifecycle_router
from app.routes.software_support_sla import router as software_support_sla_router
from app.routes.software_portal import router as software_portal_router, portal_pdf_router as software_portal_pdf_router
from app.routes.software_dashboards import router as software_dashboards_router

from app.routes.support_tickets import router as support_tickets_router
from app.routes.customer_portal import router as customer_portal_router
from app.routes.insurance_catalog import router as insurance_catalog_router
from app.routes.insurance_crm import router as insurance_crm_router
from app.routes.insurance_agency import router as insurance_agency_router
from app.routes.insurance_requirements import router as insurance_requirements_router
from app.routes.insurance_proposals import router as insurance_proposals_router
from app.routes.insurance_policies import router as insurance_policies_router
from app.routes.insurance_claims import router as insurance_claims_router
from app.routes.insurance_day4 import router as insurance_day4_router
from app.routes.customer_portal_insurance import router as customer_portal_insurance_router
from app.routes.term_life_catalog import router as term_life_catalog_router
from app.routes.term_life_policies import router as term_life_policies_router
from app.routes.term_life_claims import (
    portal_router as term_life_claims_portal_router,
    router as term_life_claims_router,
)
from app.routes.pa_catalog import router as pa_catalog_router
from app.routes.pa_policies import router as pa_policies_router
from app.routes.pa_claims import (
    portal_router as pa_claims_portal_router,
    router as pa_claims_router,
)
from app.routes.motor_catalog import router as motor_catalog_router
from app.routes.motor_policies import router as motor_policies_router
from app.routes.motor_claims import router as motor_claims_router
from app.routes.travel_catalog import router as travel_catalog_router
from app.routes.travel_policies import router as travel_policies_router
from app.routes.travel_claims import router as travel_claims_router, portal_router as travel_claims_portal_router
from app.routes.insurance_customer360 import router as insurance_customer360_router
from app.routes.insurance_grievance import router as insurance_grievance_router, portal_router as insurance_grievance_portal_router
from app.routes.insurance_reports import router as insurance_reports_router
from app.routes.travel_requirements import (
    portal_router as travel_requirements_portal_router,
    router as travel_requirements_router,
)
from app.routes.motor_requirements import (
    portal_router as motor_requirements_portal_router,
    router as motor_requirements_router,
)
from app.routes.customer_chat import staff_router as customer_chat_staff_router, portal_router as customer_chat_portal_router
from app.routes.customer_booking_journey import router as customer_booking_journey_router
from app.routes.customer_portal_lifecycle import router as customer_portal_lifecycle_router
from app.routes.agency_collaboration import router as agency_collaboration_router, extensions_router as agency_collaboration_extensions_router
from app.routes.agency_workflow import router as agency_workflow_router, extensions_router as agency_workflow_extensions_router
from app.routes.finance_portals import router as finance_portals_router
from app.routes.tasks import router as tasks_router
from app.routes.trash import router as trash_router
from app.routes.forecast import router as forecast_router
from app.routes.email_logs import router as email_logs_router, webhook_router as email_webhook_router
from app.routes.custom_fields import router as custom_fields_router
from app.routes.lead_scoring import router as lead_scoring_router  # also registers the auto-score listener
from app.routes.platform_admin import router as platform_admin_router
from app.routes.platform_operations import router as platform_operations_router
from app.routes.subscriptions import (
    router as subscription_router,
    alias_router as subscription_alias_router,
    billing_alias_router,
)

from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.monitoring_middleware import TechnicalMonitoringMiddleware
from app.core.rate_limiter import limiter

app = FastAPI(
    title="SCuilONE — Multi-Industry Multi-Tenant CRM & Platform Admin API",
    version="1.0.0",
)

from fastapi.openapi.utils import get_openapi


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        openapi_version=app.openapi_version,
        description=app.description,
        routes=app.routes,
    )

    for path, path_item in schema.get("paths", {}).items():
        if path.endswith("/images") and "post" in path_item:
            operation = path_item["post"]
            request_body = operation.get("requestBody", {})
            content = request_body.get("content", {})
            multipart = content.get("multipart/form-data", {})
            schema_ref = multipart.get("schema", {}).get("$ref")

            if schema_ref:
                schema_name = schema_ref.rsplit("/", 1)[-1]
                body_schema = schema.get("components", {}).get(
                    "schemas", {}
                ).get(schema_name, {})

                files_schema = body_schema.get("properties", {}).get("files", {})
                if files_schema.get("type") == "array":
                    files_schema["items"] = {
                        "type": "string",
                        "format": "binary",
                    }

    app.openapi_schema = schema
    return app.openapi_schema


app.openapi = custom_openapi

app.state.limiter = limiter
app.add_exception_handler(
    RateLimitExceeded,
    _rate_limit_exceeded_handler,
)

import logging as _logging
import os as _os
from app.database.connection import settings as _settings, engine as _engine
ensure_tenant_company_columns(_engine)
ensure_site_visit_images_table(_engine)

_cors_logger = _logging.getLogger("scuilone.startup")
origins = [o.strip() for o in _settings.CORS_ORIGINS.split(",") if o.strip()]
_scuilone_env = _os.getenv("SCUILONE_ENV", "development").strip().lower()
if _scuilone_env == "production":
    if not origins:
        _cors_logger.warning(
            "SCUILONE_ENV=production but CORS_ORIGINS is empty; browser requests will be blocked by CORS."
        )
    elif any("localhost" in o.lower() or "127.0.0.1" in o for o in origins):
        _cors_logger.warning(
            "SCUILONE_ENV=production but CORS_ORIGINS contains localhost/127.0.0.1 (%s). "
            "Remove local origins in production.",
            origins,
        )

app.add_middleware(TechnicalMonitoringMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept", "Origin", "X-Correlation-ID", "X-Request-ID"],
)

app.include_router(auth_router)
app.include_router(user_router)
app.include_router(tenants_router)
app.include_router(tenant_company_router)
app.include_router(subscription_router)
app.include_router(subscription_alias_router)
app.include_router(billing_alias_router)
app.include_router(lead_router)
app.include_router(public_lead_router)
app.include_router(contact_router)
app.include_router(account_router)
app.include_router(deals.router)
app.include_router(activities_router)
app.include_router(industry_config_router)
app.include_router(pipelines_router)
app.include_router(form_templates_router)
app.include_router(workflows_router)
app.include_router(notifications_router)
app.include_router(dashboard_router) 
app.include_router(reports_router)
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(import_export_router)
app.include_router(import_export_extended_router)
app.include_router(audit_logs_router)
app.include_router(properties_router)
app.include_router(property_images_router)
app.include_router(projects_router)
app.include_router(bulidings_router)
app.include_router(building_images_router)
app.include_router(buyer_requirements_router)
app.include_router(property_matches_router)
app.include_router(site_visits_router)
app.include_router(property_offers_router)
app.include_router(bookings_router)
app.include_router(rentals_router)
app.include_router(payments_router)
app.include_router(payment_refunds_router)
app.include_router(payment_plans_router)
app.include_router(global_collections_router)
app.include_router(software_requirements_router)
app.include_router(software_estimates_router)
app.include_router(software_contracts_router)
app.include_router(software_projects_router)
app.include_router(software_sprints_router)
app.include_router(software_time_entries_router)
app.include_router(software_delivery_reports_router)
app.include_router(software_invoices_router)
app.include_router(software_tax_router)
app.include_router(software_meetings_router)
app.include_router(sales_targets_router)
app.include_router(webhooks_router)
app.include_router(software_delivery_lifecycle_router)
app.include_router(software_support_sla_router)
app.include_router(software_portal_router)
app.include_router(software_portal_pdf_router)
app.include_router(software_dashboards_router)

app.include_router(support_tickets_router)
app.include_router(tasks_router)
app.include_router(trash_router)
app.include_router(forecast_router)
app.include_router(email_logs_router)
app.include_router(email_webhook_router)
app.include_router(custom_fields_router)
app.include_router(lead_scoring_router)
app.include_router(customer_portal_router)
app.include_router(customer_chat_staff_router)
app.include_router(customer_chat_portal_router)
app.include_router(customer_booking_journey_router)
app.include_router(customer_portal_lifecycle_router)
app.include_router(agency_collaboration_router)
app.include_router(agency_collaboration_extensions_router)
app.include_router(agency_workflow_router)
app.include_router(agency_workflow_extensions_router)
app.include_router(finance_portals_router)
app.include_router(insurance_catalog_router)
app.include_router(insurance_crm_router)
app.include_router(insurance_agency_router)
app.include_router(insurance_requirements_router)
app.include_router(insurance_proposals_router)
app.include_router(insurance_policies_router)
app.include_router(insurance_claims_router)
app.include_router(insurance_day4_router)
app.include_router(customer_portal_insurance_router)
app.include_router(term_life_catalog_router)
app.include_router(term_life_policies_router)
app.include_router(term_life_claims_router)
app.include_router(term_life_claims_portal_router)
app.include_router(pa_catalog_router)
app.include_router(pa_policies_router)
app.include_router(pa_claims_router)
app.include_router(pa_claims_portal_router)
app.include_router(motor_catalog_router)
app.include_router(motor_policies_router)
app.include_router(motor_claims_router)
app.include_router(travel_catalog_router)
app.include_router(travel_policies_router)
app.include_router(travel_claims_router)
app.include_router(travel_claims_portal_router)
app.include_router(insurance_customer360_router)
app.include_router(insurance_grievance_router)
app.include_router(insurance_grievance_portal_router)
app.include_router(insurance_reports_router)
app.include_router(travel_requirements_router)
app.include_router(travel_requirements_portal_router)
app.include_router(motor_requirements_router)
app.include_router(motor_requirements_portal_router)
# app.include_router(platform_admin_router)
# app.include_router(platform_operations_router)


@app.get("/")
def home():
    return {
        "message": "SCuilONE CRM Backend Running",
    }