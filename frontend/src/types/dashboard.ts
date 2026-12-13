export interface DashboardSummary {
  totalProperties: number | null;
  activeListings: number | null;
  totalLeads: number | null;
  openDeals: number | null;
  siteVisits: number | null;
  bookings: number | null;

  qualifiedLeads: number | null;
  totalContacts: number | null;
  totalAccounts: number | null;
  totalDeals: number | null;
  wonRevenue: number | null;
  pendingTasks: number | null;
  completedTasks: number | null;
  overdueTasks: number | null;

  leadStatusBreakdown: {
    status: string;
    count: number;
  }[];

  dealStageBreakdown: {
    stage: string;
    count: number;
  }[];
}

export interface TenantDetails {
  id: string;
  name: string;
  industry: string;
  logo_url?: string | null;
}

export interface CompanyDetails {
  id: string;
  name: string;
  industry: string;
  business_type?: string | null;
  city: string | null;
  state: string | null;
  country: string | null;
  address: string | null;
  logo_url?: string | null;
}

export interface CompanyUpdatePayload {
  name: string;
  city: string | null;
  state: string | null;
  country: string | null;
  address: string | null;
}

export interface Activity {
  id: string;
  description: string;
  timestamp: string;
}
