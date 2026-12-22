from app.database.connection import SessionLocal
from app.models.role import Role
from app.models.permission import Permission
from app.models.role_permission import RolePermission


role_permissions = {
    "Tenant Owner": [
        "custom_field.view", "custom_field.manage", "email.view", "email.create", "email.delete", "email.manage", "forecast.view",
        "sales_target.manage", "trash.view", "trash.restore", "trash.purge",
        "sales_target.manage",
        "webhook.manage",
        "industry_config.update",
        "lead.view", "lead.create", "lead.update", "lead.delete", "lead.assignment.override",
        "contact.view", "contact.create", "contact.update", "contact.delete",
        "account.view", "account.create", "account.update", "account.delete",
        "deal.view", "deal.create", "deal.update", "deal.delete",
        "task.view", "task.create", "task.update", "task.delete",
        "activity.view", "activity.create", "activity.update", "activity.delete",
        "pipeline.view", "pipeline.create", "pipeline.update", "pipeline.delete",
        "user.view", "user.create", "user.update", "user.delete",
        "workflow.view", "workflow.create", "workflow.update", "workflow.delete", "workflow.activate",
        "workflow.execution.view",
        "document.view", "document.create", "document.delete",
        "audit.view",
        "property.view", "property.create", "property.update", "property.delete",
        "project.view", "project.create", "project.update", "project.delete",
        "building.view", "building.create", "building.update", "building.delete",
        "buyer_requirement.create", "buyer_requirement.view", "buyer_requirement.update", "buyer_requirement.delete",
        "property_match.view", "property_match.create", "property_match.update", "property_match.delete",
        "site_visit.view", "site_visit.create", "site_visit.update", "site_visit.delete",

        "booking.view", "booking.create", "booking.update", "booking.cancel",
        "booking.payment.view", "booking.payment.create", "booking.payment.verify",
        "booking.payment_plan.view", "booking.payment_plan.create", "booking.payment_plan.edit", "booking.payment_plan.cancel",
        "booking.refund.manage", "booking.sale.complete",

        "software_requirement.view", "software_requirement.create",
        "software_requirement.update", "software_requirement.delete",

        "software_estimate.view", "software_estimate.create",
        "software_estimate.update", "software_estimate.delete",

        "software_contract.view", "software_contract.create",
        "software_contract.update", "software_contract.delete",

        "software_project.view", "software_project.create",
        "software_project.update", "software_project.delete",

        "software_time.view", "software_time.create",
        "software_time.update", "software_time.delete",
        "software_time.approve",

        "software_invoice.view", "software_invoice.create",
        "software_invoice.update", "software_invoice.delete",
        "software_invoice.send", "software_invoice.payment.view",
        "software_invoice.payment.create", "software_invoice.cancel",
        "software_invoice.payment.reverse",
        "software_invoice.credit_note.create",

        "software_sprint.view", "software_sprint.create", "software_sprint.update",
        "software_sprint.delete", "software_sprint.manage_tasks", "software_sprint.start",
        "software_sprint.complete",

        "support_ticket.view", "support_ticket.create", "support_ticket.update", "support_ticket.delete",
        "customer_portal.invite", "customer_portal.manage",
        "customer_chat.access",
        "customer_chat.manage",
        "ins_profile.view", "ins_profile.manage",
        "ins_plan.view", "ins_plan.create", "ins_plan.update", "ins_plan.delete",
        "ins_rider.view", "ins_rider.create", "ins_rider.update", "ins_rider.delete",
        "ins_rate.view", "ins_rate.create", "ins_rate.update", "ins_rate.delete",
        "ins_hospital.view", "ins_hospital.create", "ins_hospital.update", "ins_hospital.delete",
        "ins_commission.view", "ins_commission.create", "ins_commission.update", "ins_commission.delete",
        "ins_customer.view", "ins_customer.create", "ins_customer.update", "ins_customer.delete",
        "ins_member.view", "ins_member.create", "ins_member.update", "ins_member.delete",
        "ins_condition.view", "ins_condition.create", "ins_condition.update", "ins_condition.delete",
        "ins_lead.view", "ins_lead.create", "ins_lead.update", "ins_lead.delete",
        "ins_requirement.view", "ins_requirement.create", "ins_requirement.update",
        "ins_suggestion.view", "ins_suggestion.create", "ins_suggestion.update",
        "ins_proposal.view", "ins_proposal.create", "ins_proposal.update",
        "ins_underwriting.view", "ins_underwriting.decide",
        "ins_policy.view", "ins_policy.create", "ins_policy.update", "ins_policy.verify_payment",
        "ins_claim.view", "ins_claim.create", "ins_claim.update", "ins_claim.adjudicate",
        "ins_commission.payout",
        "ins_endorsement.view", "ins_endorsement.create", "ins_endorsement.decide",
        "ins_analytics.view",
        "tl_plan.view", "tl_plan.create", "tl_plan.update",
        "tl_proposal.view", "tl_proposal.create", "tl_proposal.update",
        "tl_underwriting.view", "tl_underwriting.decide",
        "tl_policy.view", "tl_policy.create", "tl_policy.update", "tl_policy.verify_payment",
        "tl_claim.view", "tl_claim.create", "tl_claim.update", "tl_claim.adjudicate", "tl_claim.settle",
        "portal_user.manage_status",
        "pa_plan.view", "pa_plan.create", "pa_plan.update",
        "pa_proposal.view", "pa_proposal.create", "pa_proposal.update",
        "pa_policy.view", "pa_policy.create", "pa_policy.update", "pa_policy.verify_payment",
        "pa_claim.view", "pa_claim.create", "pa_claim.update", "pa_claim.adjudicate", "pa_claim.settle",
        "motor_plan.view", "motor_plan.create", "motor_plan.update",
        "motor_proposal.view", "motor_proposal.create", "motor_proposal.update",
        "motor_policy.view", "motor_policy.create", "motor_policy.update", "motor_policy.verify_payment",
        "motor_claim.view", "motor_claim.create", "motor_claim.update", "motor_claim.adjudicate", "motor_claim.settle",
    ],

    "Tenant Admin": [
        "custom_field.view", "custom_field.manage", "email.view", "email.create", "email.delete", "email.manage", "forecast.view",
        "sales_target.manage", "trash.view", "trash.restore", "trash.purge",
        "sales_target.manage",
        "webhook.manage",
        "industry_config.update",
        "lead.view", "lead.create", "lead.update", "lead.delete", "lead.assignment.override",
        "contact.view", "contact.create", "contact.update", "contact.delete",
        "account.view", "account.create", "account.update", "account.delete",
        "deal.view", "deal.create", "deal.update", "deal.delete",
        "task.view", "task.create", "task.update", "task.delete",
        "activity.view", "activity.create", "activity.update", "activity.delete",
        "pipeline.view", "pipeline.create", "pipeline.update", "pipeline.delete",
        "user.view", "user.create", "user.update", "user.delete",
        "workflow.view", "workflow.create", "workflow.update", "workflow.delete", "workflow.activate",
        "workflow.execution.view",
        "document.view", "document.create", "document.delete",
        "audit.view",
        "property.view", "property.create", "property.update", "property.delete",
        "project.view", "project.create", "project.update", "project.delete",
        "building.view", "building.create", "building.update", "building.delete",
        "buyer_requirement.create", "buyer_requirement.view", "buyer_requirement.update", "buyer_requirement.delete",
        "property_match.view", "property_match.create", "property_match.update", "property_match.delete",
        "site_visit.view", "site_visit.create", "site_visit.update", "site_visit.delete",

        "booking.view", "booking.create", "booking.update", "booking.cancel",
        "booking.payment.view", "booking.payment.create", "booking.payment.verify",
        "booking.payment_plan.view", "booking.payment_plan.create", "booking.payment_plan.edit", "booking.payment_plan.cancel",
        "booking.refund.manage", "booking.sale.complete",

        "software_requirement.view", "software_requirement.create",
        "software_requirement.update", "software_requirement.delete",

        "software_estimate.view", "software_estimate.create",
        "software_estimate.update", "software_estimate.delete",

        "software_contract.view", "software_contract.create",
        "software_contract.update", "software_contract.delete",

        "software_project.view", "software_project.create",
        "software_project.update", "software_project.delete",

        "software_sprint.view", "software_sprint.create", "software_sprint.update",
        "software_sprint.delete", "software_sprint.manage_tasks", "software_sprint.start",
        "software_sprint.complete",

        "software_time.view", "software_time.create",
        "software_time.update", "software_time.delete",
        "software_time.approve",

        "software_invoice.view", "software_invoice.create",
        "software_invoice.update", "software_invoice.delete",
        "software_invoice.send", "software_invoice.payment.view",
        "software_invoice.payment.create", "software_invoice.cancel",
        "software_invoice.payment.reverse",
        "software_invoice.credit_note.create",

        "support_ticket.view", "support_ticket.create", "support_ticket.update", "support_ticket.delete",
        "customer_portal.invite", "customer_portal.manage",
        "customer_chat.access",
        "customer_chat.manage",
        "ins_profile.view", "ins_profile.manage",
        "ins_plan.view", "ins_plan.create", "ins_plan.update", "ins_plan.delete",
        "ins_rider.view", "ins_rider.create", "ins_rider.update", "ins_rider.delete",
        "ins_rate.view", "ins_rate.create", "ins_rate.update", "ins_rate.delete",
        "ins_hospital.view", "ins_hospital.create", "ins_hospital.update", "ins_hospital.delete",
        "ins_commission.view", "ins_commission.create", "ins_commission.update", "ins_commission.delete",
        "ins_customer.view", "ins_customer.create", "ins_customer.update", "ins_customer.delete",
        "ins_member.view", "ins_member.create", "ins_member.update", "ins_member.delete",
        "ins_condition.view", "ins_condition.create", "ins_condition.update", "ins_condition.delete",
        "ins_lead.view", "ins_lead.create", "ins_lead.update", "ins_lead.delete",
        "ins_requirement.view", "ins_requirement.create", "ins_requirement.update",
        "ins_suggestion.view", "ins_suggestion.create", "ins_suggestion.update",
        "ins_proposal.view", "ins_proposal.create", "ins_proposal.update",
        "ins_underwriting.view", "ins_underwriting.decide",
        "ins_policy.view", "ins_policy.create", "ins_policy.update", "ins_policy.verify_payment",
        "ins_claim.view", "ins_claim.create", "ins_claim.update", "ins_claim.adjudicate",
        "ins_commission.payout",
        "ins_endorsement.view", "ins_endorsement.create", "ins_endorsement.decide",
        "ins_analytics.view",
        "tl_plan.view", "tl_plan.create", "tl_plan.update",
        "tl_proposal.view", "tl_proposal.create", "tl_proposal.update",
        "tl_underwriting.view", "tl_underwriting.decide",
        "tl_policy.view", "tl_policy.create", "tl_policy.update", "tl_policy.verify_payment",
        "tl_claim.view", "tl_claim.create", "tl_claim.update", "tl_claim.adjudicate", "tl_claim.settle",
        "portal_user.manage_status",
        "pa_plan.view", "pa_plan.create", "pa_plan.update",
        "pa_proposal.view", "pa_proposal.create", "pa_proposal.update",
        "pa_policy.view", "pa_policy.create", "pa_policy.update", "pa_policy.verify_payment",
        "pa_claim.view", "pa_claim.create", "pa_claim.update", "pa_claim.adjudicate", "pa_claim.settle",
        "motor_plan.view", "motor_plan.create", "motor_plan.update",
        "motor_proposal.view", "motor_proposal.create", "motor_proposal.update",
        "motor_policy.view", "motor_policy.create", "motor_policy.update", "motor_policy.verify_payment",
        "motor_claim.view", "motor_claim.create", "motor_claim.update", "motor_claim.adjudicate", "motor_claim.settle",
    ],

    "Manager": [
        "custom_field.view", "email.view", "email.create", "forecast.view",
        "sales_target.manage", "trash.view", "trash.restore",
        "lead.view", "lead.create", "lead.update", "lead.delete", "lead.assignment.override",
        "contact.view", "contact.create", "contact.update", "contact.delete",
        "account.view", "account.create", "account.update", "account.delete",
        "deal.view", "deal.create", "deal.update", "deal.delete",
        "task.view", "task.create", "task.update", "task.delete",
        "activity.view", "activity.create", "activity.update", "activity.delete",
        "pipeline.view", "pipeline.create", "pipeline.update", "pipeline.delete",
        "user.view",
        "workflow.view", "workflow.create", "workflow.update", "workflow.delete", "workflow.activate",
        "workflow.execution.view",
        "document.view", "document.create", "document.delete",
        "audit.view",
        "property.view", "property.create", "property.update", "property.delete",
        "project.view", "project.create", "project.update", "project.delete",
        "building.view", "building.create", "building.update", "building.delete",
        "buyer_requirement.create", "buyer_requirement.view", "buyer_requirement.update", "buyer_requirement.delete",
        "property_match.view", "property_match.create", "property_match.update", "property_match.delete",
        "site_visit.view", "site_visit.create", "site_visit.update", "site_visit.delete",

        "booking.view", "booking.create", "booking.update", "booking.cancel",
        "booking.payment.view", "booking.payment.create", "booking.payment.verify",
        "booking.payment_plan.view", "booking.payment_plan.create", "booking.payment_plan.edit", "booking.payment_plan.cancel",
        "booking.refund.manage", "booking.sale.complete",

        "software_requirement.view", "software_requirement.create",
        "software_requirement.update", "software_requirement.delete",

        "software_estimate.view", "software_estimate.create",
        "software_estimate.update", "software_estimate.delete",

        "software_contract.view", "software_contract.create",
        "software_contract.update", "software_contract.delete",

        "software_project.view", "software_project.create",
        "software_project.update", "software_project.delete",

        "software_sprint.view", "software_sprint.create", "software_sprint.update",
        "software_sprint.delete", "software_sprint.manage_tasks", "software_sprint.start",
        "software_sprint.complete",

        "software_time.view", "software_time.create",
        "software_time.update", "software_time.delete",
        "software_time.approve",

        "software_invoice.view", "software_invoice.create",
        "software_invoice.update", "software_invoice.delete",
        "software_invoice.send", "software_invoice.payment.view",
        "software_invoice.payment.create", "software_invoice.cancel",
        "software_invoice.payment.reverse",
        "software_invoice.credit_note.create",

        "support_ticket.view", "support_ticket.create", "support_ticket.update", "support_ticket.delete",
        "customer_portal.invite", "customer_portal.manage",
        "customer_chat.access",
        "customer_chat.manage",
    ],

    "Sales User": [
        "custom_field.view", "email.view", "email.create",
        "lead.view", "lead.create", "lead.update",
        "contact.view", "contact.create", "contact.update",
        "account.view", "account.create", "account.update",
        "deal.view", "deal.create", "deal.update",
        "task.view", "task.create", "task.update",
        "activity.view", "activity.create", "activity.update",
        "pipeline.view",
        "user.view",
        "document.view", "document.create",
        "property.view", "property.create", "property.update",
        "project.view", "project.create", "project.update",
        "building.view", "building.create", "building.update",
        "buyer_requirement.create", "buyer_requirement.view", "buyer_requirement.update",
        "property_match.view", "property_match.create", "property_match.update",
        "site_visit.view", "site_visit.create", "site_visit.update",

        "booking.view", "booking.create", "booking.update",
        "booking.payment.view", "booking.payment.create", "booking.payment_plan.view",

        "software_requirement.view", "software_requirement.create",
        "software_requirement.update",

        "software_estimate.view", "software_estimate.create",
        "software_estimate.update",

        "software_contract.view", "software_contract.create", "software_contract.update",

        "software_project.view", "software_project.create", "software_project.update",

        "software_sprint.view", "software_invoice.view",
        "support_ticket.view", "support_ticket.create", "customer_portal.invite",
        "customer_chat.access",
    ],

    "Operations User": [
        "lead.view",
        "contact.view", "contact.create", "contact.update",
        "account.view", "account.create", "account.update",
        "deal.view",
        "task.view", "task.create", "task.update", "task.delete",
        "activity.view", "activity.create", "activity.update", "activity.delete",
        "pipeline.view",
        "user.view",
        "document.view", "document.create",
        "property.view", "property.create", "property.update",
        "project.view", "project.create", "project.update",
        "building.view", "building.create", "building.update",
        "buyer_requirement.view",
        "property_match.view", "property_match.create",
        "site_visit.view", "site_visit.create",

        "booking.view", "booking.update", "booking.cancel",
        "booking.payment.view", "booking.payment.verify",
        "booking.payment_plan.view",
        "booking.refund.manage", "booking.sale.complete",

        "software_requirement.view", "software_requirement.create",
        "software_requirement.update",

        "software_estimate.view", "software_estimate.create",
        "software_estimate.update",

        "software_contract.view", "software_contract.create", "software_contract.update",

        "software_project.view", "software_project.create", "software_project.update",

        "software_sprint.view", "software_sprint.manage_tasks",

        "software_time.view", "software_time.create", "software_time.update",
        "support_ticket.view", "support_ticket.create", "support_ticket.update",
        "customer_chat.access",
    ],

    "Support User": [
        "lead.view",
        "contact.view", "contact.create", "contact.update",
        "account.view", "account.create", "account.update",
        "deal.view",
        "task.view", "task.create", "task.update",
        "activity.view", "activity.create", "activity.update",
        "pipeline.view",
        "user.view",
        "document.view", "document.create",
        "property.view",
        "project.view",
        "building.view",
        "buyer_requirement.view",
        "property_match.view",
        "site_visit.view",
        "booking.view", "booking.payment.view", "booking.payment_plan.view",
        "software_requirement.view",

        "software_estimate.view",
        "software_contract.view",

        "software_project.view",
        "software_sprint.view",
        "software_invoice.view", "software_invoice.payment.view",
        "support_ticket.view", "support_ticket.create", "support_ticket.update",
        "customer_portal.invite",
        "customer_chat.access",
    ],

    "Read-only / Auditor": [
        "lead.view",
        "contact.view",
        "account.view",
        "deal.view",
        "task.view",
        "activity.view",
        "pipeline.view",
        "user.view",
        "document.view",
        "audit.view",
        "property.view",
        "project.view",
        "building.view",
        "buyer_requirement.view",
        "property_match.view",
        "site_visit.view",
        "booking.view", "booking.payment.view", "booking.payment_plan.view",
        "software_requirement.view",
        "software_estimate.view",
        "software_contract.view",
        "software_project.view",
        "software_sprint.view",
        "software_time.view", "software_invoice.view", "software_invoice.payment.view",
        "support_ticket.view",
    ],

    "product_manager": [
        "ins_profile.view", "ins_profile.manage",
        "ins_plan.view", "ins_plan.create", "ins_plan.update", "ins_plan.delete",
        "ins_rider.view", "ins_rider.create", "ins_rider.update", "ins_rider.delete",
        "ins_rate.view", "ins_rate.create", "ins_rate.update", "ins_rate.delete",
        "ins_hospital.view", "ins_hospital.create", "ins_hospital.update", "ins_hospital.delete",
        "ins_commission.view", "ins_commission.create", "ins_commission.update", "ins_commission.delete",
        "ins_requirement.view", "ins_suggestion.view",
        "ins_proposal.view", "ins_policy.view", "ins_claim.view",
        "tl_plan.view", "tl_plan.create", "tl_plan.update",
        "tl_proposal.view", "tl_policy.view", "tl_claim.view",
        "pa_plan.view", "pa_plan.create", "pa_plan.update",
        "pa_proposal.view", "pa_policy.view", "pa_claim.view",
        "motor_plan.view", "motor_plan.create", "motor_plan.update",
        "motor_proposal.view", "motor_policy.view", "motor_claim.view",
    ],

    "sales_agent": [
        "lead.view", "lead.create", "lead.update",
        "contact.view", "contact.create", "contact.update",
        "activity.view", "activity.create", "activity.update",
        "ins_profile.view",
        "ins_plan.view",
        "ins_rider.view",
        "ins_rate.view",
        "ins_hospital.view",
        "ins_commission.view",
        "ins_customer.view", "ins_customer.create", "ins_customer.update",
        "ins_member.view", "ins_member.create", "ins_member.update",
        "ins_lead.view", "ins_lead.create", "ins_lead.update",
        "ins_requirement.view", "ins_requirement.create", "ins_requirement.update",
        "ins_suggestion.view", "ins_suggestion.create",
        "ins_proposal.view", "ins_proposal.create", "ins_proposal.update",
        "ins_policy.view", "ins_policy.create",
        "ins_claim.view", "ins_claim.create",
        "ins_endorsement.view", "ins_endorsement.create",
        "tl_plan.view",
        "tl_proposal.view", "tl_proposal.create", "tl_proposal.update",
        "tl_policy.view", "tl_policy.create",
        "tl_claim.view", "tl_claim.create",
        "pa_plan.view",
        "pa_proposal.view", "pa_proposal.create", "pa_proposal.update",
        "pa_policy.view", "pa_policy.create",
        "pa_claim.view", "pa_claim.create",
        "motor_plan.view",
        "motor_proposal.view", "motor_proposal.create", "motor_proposal.update",
        "motor_policy.view", "motor_policy.create",
        "motor_claim.view", "motor_claim.create",
    ],

    "underwriter": [
        "ins_profile.view",
        "ins_plan.view",
        "ins_rider.view",
        "ins_rate.view",
        "ins_hospital.view",
        "ins_customer.view",
        "ins_member.view",
        "ins_condition.view", "ins_condition.create", "ins_condition.update", "ins_condition.delete",
        "ins_lead.view",
        "ins_requirement.view", "ins_suggestion.view",
        "ins_proposal.view", "ins_underwriting.view", "ins_underwriting.decide",
        "ins_policy.view", "ins_claim.view", "ins_claim.adjudicate",
        "ins_endorsement.view", "ins_analytics.view",
        "tl_plan.view",
        "tl_proposal.view",
        "tl_underwriting.view", "tl_underwriting.decide",
        "tl_policy.view",
        "tl_claim.view", "tl_claim.adjudicate",
        "pa_plan.view",
        "pa_proposal.view",
        "pa_policy.view",
        "pa_claim.view", "pa_claim.adjudicate",
        "motor_plan.view",
        "motor_proposal.view",
        "motor_policy.view",
        "motor_claim.view", "motor_claim.adjudicate",
    ],
}


def seed_role_permissions_data(db) -> None:
    for role_name, permission_names in role_permissions.items():
        role = db.query(Role).filter(Role.name == role_name).first()
        if not role:
            continue
        for permission_name in dict.fromkeys(permission_names):
            permission = db.query(Permission).filter(Permission.name == permission_name).first()
            if not permission:
                continue
            existing = db.query(RolePermission).filter(
                RolePermission.role_id == role.id,
                RolePermission.permission_id == permission.id,
            ).first()
            if not existing:
                db.add(RolePermission(role_id=role.id, permission_id=permission.id))
    db.flush()


if __name__ == "__main__":
    db = SessionLocal()

    try:
        seed_role_permissions_data(db)
        db.commit()
        print("Role permissions seeded successfully")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
