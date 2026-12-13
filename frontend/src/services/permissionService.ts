export interface PermissionDetail {
  id: string;
  name: string;
  module: string;
  action: string;
  description: string;
}

/**
 * Authoritative system permissions catalog aligned with backend RBAC definitions
 * (app/database/seed_permissions.py & app/core/permissions.py).
 */
export const SYSTEM_PERMISSIONS: PermissionDetail[] = [
  // Industry Config
  { id: "p1", name: "industry_config.update", module: "Industry Configuration", action: "Update", description: "Update tenant industry configuration and module enablement" },

  // Leads
  { id: "p2", name: "lead.view", module: "Leads", action: "View", description: "View leads" },
  { id: "p3", name: "lead.create", module: "Leads", action: "Create", description: "Create leads" },
  { id: "p4", name: "lead.update", module: "Leads", action: "Update", description: "Update leads" },
  { id: "p5", name: "lead.delete", module: "Leads", action: "Delete", description: "Delete leads" },
  { id: "p6", name: "lead.assignment.override", module: "Leads", action: "Override", description: "Override salesperson lead capacity" },

  // Contacts & Accounts
  { id: "p7", name: "contact.view", module: "Contacts", action: "View", description: "View contacts" },
  { id: "p8", name: "contact.create", module: "Contacts", action: "Create", description: "Create contacts" },
  { id: "p9", name: "contact.update", module: "Contacts", action: "Update", description: "Update contacts" },
  { id: "p10", name: "contact.delete", module: "Contacts", action: "Delete", description: "Delete contacts" },
  { id: "p11", name: "account.view", module: "Accounts", action: "View", description: "View accounts" },
  { id: "p12", name: "account.create", module: "Accounts", action: "Create", description: "Create accounts" },
  { id: "p13", name: "account.update", module: "Accounts", action: "Update", description: "Update accounts" },
  { id: "p14", name: "account.delete", module: "Accounts", action: "Delete", description: "Delete accounts" },

  // Deals & Pipelines
  { id: "p15", name: "deal.view", module: "Deals", action: "View", description: "View deals" },
  { id: "p16", name: "deal.create", module: "Deals", action: "Create", description: "Create deals" },
  { id: "p17", name: "deal.update", module: "Deals", action: "Update", description: "Update deals" },
  { id: "p18", name: "deal.delete", module: "Deals", action: "Delete", description: "Delete deals" },
  { id: "p19", name: "pipeline.view", module: "Pipelines", action: "View", description: "View pipelines" },
  { id: "p20", name: "pipeline.create", module: "Pipelines", action: "Create", description: "Create pipelines" },
  { id: "p21", name: "pipeline.update", module: "Pipelines", action: "Update", description: "Update pipelines" },
  { id: "p22", name: "pipeline.delete", module: "Pipelines", action: "Delete", description: "Delete pipelines" },

  // Activities & Tasks
  { id: "p23", name: "activity.view", module: "Activities", action: "View", description: "View activities" },
  { id: "p24", name: "activity.create", module: "Activities", action: "Create", description: "Create activities" },
  { id: "p25", name: "activity.update", module: "Activities", action: "Update", description: "Update activities" },
  { id: "p26", name: "activity.delete", module: "Activities", action: "Delete", description: "Delete activities" },
  { id: "p27", name: "task.view", module: "Tasks", action: "View", description: "View tasks" },
  { id: "p28", name: "task.create", module: "Tasks", action: "Create", description: "Create tasks" },
  { id: "p29", name: "task.update", module: "Tasks", action: "Update", description: "Update tasks" },
  { id: "p30", name: "task.delete", module: "Tasks", action: "Delete", description: "Delete tasks" },

  // Users & Workflows
  { id: "p31", name: "user.view", module: "Users", action: "View", description: "View users" },
  { id: "p32", name: "user.create", module: "Users", action: "Create", description: "Create users" },
  { id: "p33", name: "user.update", module: "Users", action: "Update", description: "Update users" },
  { id: "p34", name: "user.delete", module: "Users", action: "Delete", description: "Deactivate users" },
  { id: "p35", name: "workflow.view", module: "Workflows", action: "View", description: "View workflows" },
  { id: "p36", name: "workflow.create", module: "Workflows", action: "Create", description: "Create workflows" },
  { id: "p37", name: "workflow.update", module: "Workflows", action: "Update", description: "Update workflows" },
  { id: "p38", name: "workflow.delete", module: "Workflows", action: "Delete", description: "Delete workflows" },
  { id: "p39", name: "workflow.activate", module: "Workflows", action: "Activate", description: "Activate and deactivate workflows" },
  { id: "p40", name: "document.view", module: "Documents", action: "View", description: "View documents" },
  { id: "p41", name: "audit.view", module: "Audit", action: "View", description: "View tenant audit logs" },

  // Software Delivery Modules
  { id: "p42", name: "software_requirement.view", module: "Software Requirements", action: "View", description: "View software requirements" },
  { id: "p43", name: "software_requirement.create", module: "Software Requirements", action: "Create", description: "Create software requirements" },
  { id: "p44", name: "software_requirement.update", module: "Software Requirements", action: "Update", description: "Update software requirements" },
  { id: "p45", name: "software_requirement.delete", module: "Software Requirements", action: "Delete", description: "Delete software requirements" },
  { id: "p46", name: "software_estimate.view", module: "Software Estimates", action: "View", description: "View software estimates" },
  { id: "p47", name: "software_estimate.create", module: "Software Estimates", action: "Create", description: "Create software estimates" },
  { id: "p48", name: "software_estimate.update", module: "Software Estimates", action: "Update", description: "Update software estimates" },
  { id: "p49", name: "software_estimate.delete", module: "Software Estimates", action: "Delete", description: "Delete software estimates" },
  { id: "p50", name: "software_contract.view", module: "Software Contracts", action: "View", description: "View software contracts and payment milestones" },
  { id: "p51", name: "software_contract.create", module: "Software Contracts", action: "Create", description: "Create software contracts and milestones" },
  { id: "p52", name: "software_contract.update", module: "Software Contracts", action: "Update", description: "Update software contracts and milestones" },
  { id: "p53", name: "software_contract.delete", module: "Software Contracts", action: "Delete", description: "Delete software contracts" },
  { id: "p54", name: "software_project.view", module: "Software Projects", action: "View", description: "View software projects and architecture" },
  { id: "p55", name: "software_project.create", module: "Software Projects", action: "Create", description: "Create software projects" },
  { id: "p56", name: "software_project.update", module: "Software Projects", action: "Update", description: "Update software projects" },
  { id: "p57", name: "software_project.delete", module: "Software Projects", action: "Delete", description: "Delete software projects" },
  { id: "p58", name: "software_sprint.view", module: "Software Sprints", action: "View", description: "View sprint boards and delivery goals" },
  { id: "p59", name: "software_sprint.create", module: "Software Sprints", action: "Create", description: "Create delivery sprints" },
  { id: "p60", name: "software_sprint.update", module: "Software Sprints", action: "Update", description: "Update delivery sprints" },
  { id: "p61", name: "software_sprint.delete", module: "Software Sprints", action: "Delete", description: "Delete delivery sprints" },
  // Software Invoices
  { id: "p62", name: "software_invoice.view", module: "Software Invoices", action: "View", description: "View software invoices" },
  { id: "p63", name: "software_invoice.create", module: "Software Invoices", action: "Create", description: "Create software invoices" },
  { id: "p64", name: "software_invoice.update", module: "Software Invoices", action: "Update", description: "Update draft software invoices" },
  { id: "p65", name: "software_invoice.delete", module: "Software Invoices", action: "Delete", description: "Delete eligible draft software invoices" },
  { id: "p66", name: "software_invoice.send", module: "Software Invoices", action: "Send", description: "Mark invoices as sent" },
  { id: "p67", name: "software_invoice.payment.view", module: "Software Invoices", action: "View Payments", description: "View invoice payment records" },
  { id: "p68", name: "software_invoice.payment.create", module: "Software Invoices", action: "Record Payment", description: "Record invoice payments" },
  { id: "p69", name: "software_invoice.cancel", module: "Software Invoices", action: "Cancel", description: "Cancel eligible software invoices" },
  { id: "p70", name: "software_invoice.payment.reverse", module: "Software Invoices", action: "Reverse Payment", description: "Reverse recorded invoice payments" },
  { id: "p71", name: "software_invoice.credit_note.create", module: "Software Invoices", action: "Credit Note", description: "Issue credit notes against invoices" },

  // Customer Support & Portal
  { id: "p72", name: "support_ticket.view", module: "Customer Support", action: "View", description: "View client support tickets" },
  { id: "p73", name: "support_ticket.create", module: "Customer Support", action: "Create", description: "Create and route support tickets" },
  { id: "p74", name: "support_ticket.update", module: "Customer Support", action: "Update", description: "Update support tickets and SLAs" },
  { id: "p75", name: "support_ticket.delete", module: "Customer Support", action: "Delete", description: "Delete closed support tickets" },
  { id: "p76", name: "customer_portal.invite", module: "Customer Portal", action: "Invite", description: "Invite customer contacts to the portal" },
  { id: "p77", name: "customer_portal.manage", module: "Customer Portal", action: "Manage", description: "Manage customer portal access and user invitations" },
  { id: "p78", name: "customer_chat.access", module: "Customer Chat", action: "Access", description: "Access assigned independent customer conversations" },
  { id: "p79", name: "customer_chat.manage", module: "Customer Chat", action: "Manage", description: "Manage customer conversation assignments and participants" },

  // Documents & Workflows Extended
  { id: "p80", name: "document.create", module: "Documents", action: "Create", description: "Upload documents" },
  { id: "p81", name: "document.delete", module: "Documents", action: "Delete", description: "Delete documents" },
  { id: "p82", name: "workflow.execution.view", module: "Workflows", action: "History", description: "View workflow execution history" },

  // Real Estate
  { id: "p83", name: "property.view", module: "Properties", action: "View", description: "View properties" },
  { id: "p84", name: "property.create", module: "Properties", action: "Create", description: "Create properties" },
  { id: "p85", name: "property.update", module: "Properties", action: "Update", description: "Update properties" },
  { id: "p86", name: "property.delete", module: "Properties", action: "Delete", description: "Delete properties" },
  { id: "p87", name: "project.view", module: "Projects", action: "View", description: "View projects" },
  { id: "p88", name: "project.create", module: "Projects", action: "Create", description: "Create projects" },
  { id: "p89", name: "project.update", module: "Projects", action: "Update", description: "Update projects" },
  { id: "p90", name: "project.delete", module: "Projects", action: "Delete", description: "Delete projects" },
  { id: "p91", name: "building.view", module: "Buildings", action: "View", description: "View buildings" },
  { id: "p92", name: "building.create", module: "Buildings", action: "Create", description: "Create buildings" },
  { id: "p93", name: "building.update", module: "Buildings", action: "Update", description: "Update buildings" },
  { id: "p94", name: "building.delete", module: "Buildings", action: "Delete", description: "Delete buildings" },
  { id: "p95", name: "buyer_requirement.view", module: "Buyer Requirements", action: "View", description: "View buyer requirements" },
  { id: "p96", name: "buyer_requirement.create", module: "Buyer Requirements", action: "Create", description: "Create buyer requirements" },
  { id: "p97", name: "buyer_requirement.update", module: "Buyer Requirements", action: "Update", description: "Update buyer requirements" },
  { id: "p98", name: "buyer_requirement.delete", module: "Buyer Requirements", action: "Delete", description: "Delete buyer requirements" },
  { id: "p99", name: "property_match.view", module: "Property Matches", action: "View", description: "View property matches" },
  { id: "p100", name: "property_match.create", module: "Property Matches", action: "Create", description: "Create property matches" },
  { id: "p101", name: "property_match.update", module: "Property Matches", action: "Update", description: "Update property matches" },
  { id: "p102", name: "property_match.delete", module: "Property Matches", action: "Delete", description: "Delete property matches" },
  { id: "p103", name: "site_visit.view", module: "Site Visits", action: "View", description: "View site visits" },
  { id: "p104", name: "site_visit.create", module: "Site Visits", action: "Create", description: "Create site visits" },
  { id: "p105", name: "site_visit.update", module: "Site Visits", action: "Update", description: "Update site visits" },
  { id: "p106", name: "site_visit.delete", module: "Site Visits", action: "Delete", description: "Delete site visits" },
  { id: "p107", name: "booking.view", module: "Bookings", action: "View", description: "View bookings" },
  { id: "p108", name: "booking.create", module: "Bookings", action: "Create", description: "Create bookings" },
  { id: "p109", name: "booking.update", module: "Bookings", action: "Update", description: "Update bookings" },
  { id: "p110", name: "booking.cancel", module: "Bookings", action: "Cancel", description: "Cancel bookings" },
  { id: "p111", name: "booking.payment.view", module: "Bookings", action: "View Payments", description: "View booking payments" },
  { id: "p112", name: "booking.payment.create", module: "Bookings", action: "Record Payment", description: "Record booking payments" },
  { id: "p113", name: "booking.payment.verify", module: "Bookings", action: "Verify Payment", description: "Verify booking payments" },
  { id: "p114", name: "booking.payment_plan.view", module: "Bookings", action: "View Payment Plans", description: "View booking payment plans and collections" },
  { id: "p115", name: "booking.payment_plan.create", module: "Bookings", action: "Create Payment Plans", description: "Create seller-approved booking payment plans" },
  { id: "p116", name: "booking.payment_plan.edit", module: "Bookings", action: "Edit Payment Plans", description: "Edit booking payment plans" },
  { id: "p117", name: "booking.payment_plan.cancel", module: "Bookings", action: "Cancel Payment Plans", description: "Cancel booking payment plans" },
  { id: "p118", name: "booking.refund.manage", module: "Bookings", action: "Manage Refunds", description: "Manage booking refunds" },
  { id: "p119", name: "booking.sale.complete", module: "Bookings", action: "Complete Sale", description: "Complete property sales" },

  // Software Extended
  { id: "p120", name: "software_sprint.manage_tasks", module: "Software Sprints", action: "Manage Tasks", description: "Add or remove tasks from software sprints" },
  { id: "p121", name: "software_sprint.start", module: "Software Sprints", action: "Start", description: "Start software sprints" },
  { id: "p122", name: "software_sprint.complete", module: "Software Sprints", action: "Complete", description: "Complete software sprints" },
  { id: "p123", name: "software_time.view", module: "Software Time", action: "View", description: "View software time entries and time reports" },
  { id: "p124", name: "software_time.create", module: "Software Time", action: "Create", description: "Create manual time entries and start timers" },
  { id: "p125", name: "software_time.update", module: "Software Time", action: "Update", description: "Update or stop own time entries" },
  { id: "p126", name: "software_time.delete", module: "Software Time", action: "Delete", description: "Delete software time entries" },
  { id: "p127", name: "software_time.approve", module: "Software Time", action: "Approve", description: "Approve or reject time entries for billing" },

  // CRM Tools & Settings
  { id: "p128", name: "custom_field.view", module: "Custom Fields", action: "View", description: "View custom field definitions" },
  { id: "p129", name: "custom_field.manage", module: "Custom Fields", action: "Manage", description: "Create, change and retire custom fields" },
  { id: "p130", name: "email.view", module: "Emails", action: "View", description: "View logged emails" },
  { id: "p131", name: "email.create", module: "Emails", action: "Create", description: "Log or send emails from the CRM" },
  { id: "p132", name: "email.delete", module: "Emails", action: "Delete", description: "Delete logged emails" },
  { id: "p133", name: "email.manage", module: "Emails", action: "Manage", description: "Manage email settings and the inbound webhook" },
  { id: "p134", name: "forecast.view", module: "Forecast", action: "View", description: "View the sales forecast" },
  { id: "p135", name: "trash.view", module: "Trash", action: "View", description: "View deleted records" },
  { id: "p136", name: "trash.restore", module: "Trash", action: "Restore", description: "Restore deleted records" },
  { id: "p137", name: "trash.purge", module: "Trash", action: "Purge", description: "Permanently delete records from the trash" },
  { id: "p138", name: "sales_target.manage", module: "Sales Targets", action: "Manage", description: "Manage sales targets and view team forecast" },
  { id: "p139", name: "webhook.manage", module: "Webhooks", action: "Manage", description: "Manage outgoing and inbound webhooks" },
];

/**
 * Returns the system permissions catalog.
 */
export const getPermissions = async (): Promise<PermissionDetail[]> => {
  return SYSTEM_PERMISSIONS;
};

/**
 * Returns permissions granted to the currently authenticated session.
 */
export const getAuthenticatedUserPermissions = (): string[] => {
  try {
    const userStr = sessionStorage.getItem("user") || localStorage.getItem("user");
    if (!userStr) return [];
    const user = JSON.parse(userStr);
    return user.permissions || [];
  } catch {
    return [];
  }
};
