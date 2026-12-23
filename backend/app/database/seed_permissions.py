from app.database.connection import SessionLocal
from app.models.permission import Permission


permissions = [
    ("industry_config.update", "Update this tenant industry configuration"),
    ("lead.view", "View leads"),
    ("lead.create", "Create leads"),
    ("lead.update", "Update leads"),
    ("lead.delete", "Delete leads"),
    ("lead.assignment.override", "Override salesperson lead capacity"),

    ("contact.view", "View contacts"),
    ("contact.create", "Create contacts"),
    ("contact.update", "Update contacts"),
    ("contact.delete", "Delete contacts"),

    ("account.view", "View accounts"),
    ("account.create", "Create accounts"),
    ("account.update", "Update accounts"),
    ("account.delete", "Delete accounts"),

    ("deal.view", "View deals"),
    ("deal.create", "Create deals"),
    ("deal.update", "Update deals"),
    ("deal.delete", "Delete deals"),

    ("activity.view", "View activities"),
    ("activity.create", "Create activities"),
    ("activity.update", "Update activities"),
    ("activity.delete", "Delete activities"),

    ("task.view", "View tasks"),
    ("task.create", "Create tasks"),
    ("task.update", "Update tasks"),
    ("task.delete", "Delete tasks"),

    ("pipeline.view", "View pipelines"),
    ("pipeline.create", "Create pipelines"),
    ("pipeline.update", "Update pipelines"),
    ("pipeline.delete", "Delete pipelines"),

    ("user.view", "View users"),
    ("user.create", "Create users"),
    ("user.update", "Update users"),
    ("user.delete", "Deactivate users"),

    ("workflow.view", "View workflows"),
    ("workflow.create", "Create workflows"),
    ("workflow.update", "Update workflows"),
    ("workflow.delete", "Delete workflows"),
    ("workflow.activate", "Activate and deactivate workflows"),
    ("workflow.execution.view", "View workflow execution history"),

    ("document.view", "View documents"),
    ("document.create", "Upload documents"),
    ("document.delete", "Delete documents"),

    ("audit.view", "View tenant audit logs"),

    ("property.view", "View properties"),
    ("property.create", "Create properties"),
    ("property.update", "Update properties"),
    ("property.delete", "Delete properties"),

    ("project.view", "View projects"),
    ("project.create", "Create projects"),
    ("project.update", "Update projects"),
    ("project.delete", "Delete projects"),

    ("building.view", "View buildings"),
    ("building.create", "Create buildings"),
    ("building.update", "Update buildings"),
    ("building.delete", "Delete buildings"),

    ("buyer_requirement.create", "Create buyer requirements"),
    ("buyer_requirement.view", "View buyer requirements"),
    ("buyer_requirement.update", "Update buyer requirements"),
    ("buyer_requirement.delete", "Delete buyer requirements"),

    ("property_match.view", "View property matches"),
    ("property_match.create", "Create property matches"),
    ("property_match.update", "Update property matches"),
    ("property_match.delete", "Delete property matches"),

    ("site_visit.view", "View site visits"),
    ("site_visit.create", "Create site visits"),
    ("site_visit.update", "Update site visits"),
    ("site_visit.delete", "Delete site visits"),

    ("booking.view", "View bookings"),
    ("booking.create", "Create bookings"),
    ("booking.update", "Update bookings"),
    ("booking.cancel", "Cancel bookings"),
    ("booking.payment.view", "View booking payments"),
    ("booking.payment.create", "Record booking payments"),
    ("booking.payment.verify", "Verify booking payments"),

    ("booking.payment_plan.view", "View booking payment plans and collections"),
    ("booking.payment_plan.create", "Create seller-approved booking payment plans"),
    ("booking.payment_plan.edit", "Edit booking payment plans"),
    ("booking.payment_plan.cancel", "Cancel booking payment plans"),

    ("booking.refund.manage", "Manage booking refunds"),
    ("booking.sale.complete", "Complete property sales"),

    ("software_requirement.view", "View software requirements"),
    ("software_requirement.create", "Create software requirements"),
    ("software_requirement.update", "Update software requirements"),
    ("software_requirement.delete", "Delete software requirements"),

    ("software_estimate.view", "View software estimates"),
    ("software_estimate.create", "Create software estimates"),
    ("software_estimate.update", "Update software estimates"),
    ("software_estimate.delete", "Delete software estimates"),

    ("software_contract.view", "View software contracts"),
    ("software_contract.create", "Create software contracts"),
    ("software_contract.update", "Update software contracts"),
    ("software_contract.delete", "Delete software contracts"),

    ("software_project.view", "View software projects"),
    ("software_project.create", "Create software projects"),
    ("software_project.update", "Update software projects"),
    ("software_project.delete", "Delete software projects"),

    ("software_sprint.view", "View software sprints"),
    ("software_sprint.create", "Create software sprints"),
    ("software_sprint.update", "Update software sprints"),
    ("software_sprint.delete", "Delete software sprints"),
    ("software_sprint.manage_tasks", "Add or remove tasks from software sprints"),
    ("software_sprint.start", "Start software sprints"),
    ("software_sprint.complete", "Complete software sprints"),

    ("software_time.view", "View software time entries and time reports"),
    ("software_time.create", "Create manual time entries and start timers"),
    ("software_time.update", "Update or stop own time entries"),
    ("software_time.delete", "Delete software time entries"),
    ("software_time.approve", "Approve or reject time entries for billing"),

    ("software_invoice.view", "View software invoices"),
    ("software_invoice.create", "Create software invoices"),
    ("software_invoice.update", "Update draft software invoices"),
    ("software_invoice.delete", "Delete eligible draft software invoices"),
    ("software_invoice.send", "Mark invoices as sent"),
    ("software_invoice.payment.view", "View invoice payment records"),
    ("software_invoice.payment.create", "Record invoice payments"),
    ("software_invoice.cancel", "Cancel eligible software invoices"),
    ("software_invoice.payment.reverse", "Reverse recorded invoice payments"),
    ("software_invoice.credit_note.create", "Issue credit notes against invoices"),

    ("support_ticket.view", "View support tickets"),
    ("support_ticket.create", "Create support tickets"),
    ("support_ticket.update", "Update and comment on support tickets"),
    ("support_ticket.delete", "Delete closed support tickets"),

    ("customer_portal.invite", "Invite customer contacts to the portal"),
    ("customer_portal.manage", "Suspend or reactivate customer portal users"),
    ("customer_chat.access", "Access assigned independent customer conversations"),
    ("customer_chat.manage", "Manage customer conversation assignments and participants"),

    ("custom_field.view", "View custom field definitions"),
    ("custom_field.manage", "Create, change and retire custom fields"),
    ("email.view", "View logged emails"),
    ("email.create", "Log or send emails from the CRM"),
    ("email.delete", "Delete logged emails"),
    ("email.manage", "Manage email settings and the inbound webhook"),
    ("forecast.view", "View the sales forecast"),
    ("trash.view", "View deleted records"),
    ("trash.restore", "Restore deleted records"),
    ("trash.purge", "Permanently delete records from the trash"),
    ("sales_target.manage", "Manage sales targets and view team forecast"),
    ("webhook.manage", "Manage outgoing and inbound webhooks"),

   
    ("ins_profile.view", "View insurer company profile"),
    ("ins_profile.manage", "Create or update insurer company profile"),
    ("ins_plan.view", "View health insurance plans"),
    ("ins_plan.create", "Create health insurance plans"),
    ("ins_plan.update", "Update health insurance plans"),
    ("ins_plan.delete", "Delete health insurance plans"),
    ("ins_rider.view", "View plan riders"),
    ("ins_rider.create", "Create plan riders"),
    ("ins_rider.update", "Update plan riders"),
    ("ins_rider.delete", "Delete plan riders"),
    ("ins_rate.view", "View premium rate tariff tables"),
    ("ins_rate.create", "Create premium rate rows"),
    ("ins_rate.update", "Update premium rate rows"),
    ("ins_rate.delete", "Delete premium rate rows"),
    ("ins_hospital.view", "View network hospitals"),
    ("ins_hospital.create", "Add network hospitals"),
    ("ins_hospital.update", "Update network hospitals"),
    ("ins_hospital.delete", "Delete network hospitals"),
    ("ins_commission.view", "View partner agency plan commissions"),
    ("ins_commission.create", "Create partner agency plan commissions"),
    ("ins_commission.update", "Update partner agency plan commissions"),
    ("ins_commission.delete", "Delete partner agency plan commissions"),
    ("ins_customer.view", "View insurance customers"),
    ("ins_customer.create", "Create insurance customers"),
    ("ins_customer.update", "Update insurance customers"),
    ("ins_customer.delete", "Delete insurance customers"),
    ("ins_member.view", "View insured family members"),
    ("ins_member.create", "Create insured family members"),
    ("ins_member.update", "Update insured family members"),
    ("ins_member.delete", "Delete insured family members"),
    ("ins_condition.view", "View member medical conditions (restricted)"),
    ("ins_condition.create", "Create member medical conditions (restricted)"),
    ("ins_condition.update", "Update member medical conditions (restricted)"),
    ("ins_condition.delete", "Delete member medical conditions (restricted)"),
    ("ins_lead.view", "View insurance leads"),
    ("ins_lead.create", "Create insurance leads"),
    ("ins_lead.update", "Update insurance leads"),
    ("ins_lead.delete", "Delete insurance leads"),
    ("ins_requirement.view", "View insurance plan requirements"),
    ("ins_requirement.create", "Create insurance plan requirements"),
    ("ins_requirement.update", "Update insurance plan requirements"),
    ("ins_suggestion.view", "View insurance plan suggestions"),
    ("ins_suggestion.create", "Create insurance plan suggestions"),
    ("ins_suggestion.update", "Update insurance plan suggestions"),
    ("ins_proposal.view", "View insurance proposals"),
    ("ins_proposal.create", "Create insurance proposals"),
    ("ins_proposal.update", "Update and submit insurance proposals"),
    ("ins_underwriting.view", "View insurance underwriting queue"),
    ("ins_underwriting.decide", "Decide insurance underwriting proposals"),
    ("ins_policy.view", "View insurance policies"),
    ("ins_policy.create", "Create insurance policies"),
    ("ins_policy.update", "Update insurance policies"),
    ("ins_policy.verify_payment", "Verify manual insurance policy payments"),
    ("ins_claim.view", "View insurance claims"),
    ("ins_claim.create", "Submit insurance claims"),
    ("ins_claim.update", "Update insurance claims"),
    ("ins_claim.adjudicate", "Adjudicate and settle insurance claims"),
    ("ins_commission.payout", "Approve and record payouts for commission ledger entries"),
    ("ins_endorsement.view", "View policy endorsement requests"),
    ("ins_endorsement.create", "Create policy endorsement requests"),
    ("ins_endorsement.decide", "Approve or reject policy endorsement requests"),
    ("ins_analytics.view", "View health insurance KPI analytics summary"),
    # Term Life / Death Insurance
    ("tl_plan.view", "View term life plans, rates, and riders"),
    ("tl_plan.create", "Create term life plans, rates, and riders"),
    ("tl_plan.update", "Update, activate, or retire term life plans, rates, and riders"),
    ("tl_proposal.view", "View term life proposals"),
    ("tl_proposal.create", "Create term life proposals"),
    ("tl_proposal.update", "Update or submit term life proposals"),
    ("tl_underwriting.view", "View term life underwriting queue"),
    ("tl_underwriting.decide", "Decide term life underwriting proposals"),
    ("tl_policy.view", "View term life policies and nominees"),
    ("tl_policy.create", "Issue or renew term life policies"),
    ("tl_policy.update", "Update term life policies and nominees"),
    ("tl_policy.verify_payment", "Verify manual term life policy payments"),
    ("tl_claim.view", "View term life death claims"),
    ("tl_claim.create", "Intimate term life death claims"),
    ("tl_claim.update", "Update term life death claim documents or queries"),
    ("tl_claim.adjudicate", "Adjudicate term life death claims"),
    ("tl_claim.settle", "Settle approved term life death claims"),
    ("portal_user.manage_status", "Deactivate or reactivate customer portal user status"),
    # Personal Accident (PA) Insurance
    ("pa_plan.view", "View personal accident plans and rates"),
    ("pa_plan.create", "Create personal accident plans and rates"),
    ("pa_plan.update", "Update, activate, or retire personal accident plans and rates"),
    ("pa_proposal.view", "View personal accident proposals"),
    ("pa_proposal.create", "Create personal accident proposals"),
    ("pa_proposal.update", "Update or submit personal accident proposals"),
    ("pa_policy.view", "View personal accident policies and nominees"),
    ("pa_policy.create", "Issue personal accident policies"),
    ("pa_policy.update", "Update personal accident policies"),
    ("pa_policy.verify_payment", "Verify manual personal accident policy payments"),
    ("pa_claim.view", "View personal accident claims"),
    ("pa_claim.create", "Intimate personal accident claims"),
    ("pa_claim.update", "Update personal accident claim documents"),
    ("pa_claim.adjudicate", "Adjudicate personal accident claims"),
    ("pa_claim.settle", "Settle approved personal accident claims"),
    # Motor / Vehicle Insurance
    ("motor_plan.view", "View motor insurance plans, rates, and add-ons"),
    ("motor_plan.create", "Create motor insurance plans, rates, and add-ons"),
    ("motor_plan.update", "Update, activate, or retire motor insurance plans and rates"),
    ("motor_proposal.view", "View motor insurance proposals and requirements"),
    ("motor_proposal.create", "Create motor insurance proposals and requirements"),
    ("motor_proposal.update", "Update or submit motor insurance proposals"),
    ("motor_policy.view", "View motor insurance policies, endorsements, and commissions"),
    ("motor_policy.create", "Issue or renew motor insurance policies"),
    ("motor_policy.update", "Update, cancel, or endorse motor insurance policies"),
    ("motor_policy.verify_payment", "Verify motor policy payments and commission payouts"),
    ("motor_claim.view", "View motor insurance claims"),
    ("motor_claim.create", "Intimate motor insurance claims"),
    ("motor_claim.update", "Update motor insurance claim documents"),
    ("motor_claim.adjudicate", "Adjudicate motor insurance claims"),
    ("motor_claim.settle", "Settle approved motor insurance claims"),
    # Travel Insurance
    ("travel_plan.view", "View travel insurance plans, rates, and add-ons"),
    ("travel_plan.create", "Create travel insurance plans, rates, and add-ons"),
    ("travel_plan.update", "Update, activate, or archive travel insurance plans and rates"),
    ("travel_proposal.view", "View travel insurance proposals and requirements"),
    ("travel_proposal.create", "Create travel insurance proposals and requirements"),
    ("travel_proposal.update", "Update or submit travel insurance proposals"),
    ("travel_policy.view", "View travel insurance policies, endorsements, and commissions"),
    ("travel_policy.create", "Issue travel insurance policies"),
    ("travel_policy.update", "Update, cancel, or endorse travel insurance policies"),
    ("travel_policy.verify_payment", "Verify travel policy payments and commission payouts"),
    ("travel_claim.view", "View travel insurance claims"),
    ("travel_claim.create", "Intimate travel insurance claims"),
    ("travel_claim.update", "Update travel insurance claim documents"),
    ("travel_claim.adjudicate", "Adjudicate travel insurance claims"),
    ("travel_claim.settle", "Settle approved travel insurance claims"),
    # Cross-vertical Insurance Grievances & Appeals
    ("ins_grievance.view", "View insurance grievances and customer appeals"),
    ("ins_grievance.create", "Create insurance grievances and customer appeals"),
    ("ins_grievance.update", "Assign, review, escalate, or update insurance grievances"),
    ("ins_grievance.resolve", "Resolve, reject, or close insurance grievances"),
]


def seed_permissions_data(db) -> None:
    for name, description in permissions:
        existing_permission = db.query(Permission).filter(
            Permission.name == name
        ).first()
        if not existing_permission:
            db.add(Permission(name=name, description=description))
    db.flush()


if __name__ == "__main__":
    db = SessionLocal()

    try:
        seed_permissions_data(db)
        db.commit()
        print("Permissions seeded successfully")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
