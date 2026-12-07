import { apiClient } from "./authService";
import type {
  InactiveLeadReport,
  MeetingCompleteInput,
  MeetingCreateInput,
  MeetingListFilters,
  MeetingOutcomeReport,
  MeetingUpdateInput,
  QuickCallInput,
  SoftwareMeeting,
  WeeklyMeetingReport,
} from "../types/softwareMeeting";

/**
 * Software meetings and calls (`/api/v1/software-meetings`).
 * Reads need `activity.view` (the inactive-lead report needs `lead.view`), creating needs `activity.create`, and
 * editing, completing and cancelling need `activity.update`. There is no delete or single-meeting route.
 */
const BASE = "/api/v1/software-meetings";

export const listMeetings = async (filters: MeetingListFilters = {}): Promise<SoftwareMeeting[]> => {
  const params = Object.fromEntries(Object.entries(filters).filter(([, value]) => Boolean(value)));
  return (await apiClient.get<{ items: SoftwareMeeting[] }>(`${BASE}/`, { params })).data.items;
};

export const createMeeting = async (payload: MeetingCreateInput): Promise<SoftwareMeeting> =>
  (await apiClient.post<SoftwareMeeting>(`${BASE}/`, payload)).data;

export const logQuickCall = async (payload: QuickCallInput): Promise<SoftwareMeeting> =>
  (await apiClient.post<SoftwareMeeting>(`${BASE}/quick-call`, payload)).data;

export const updateMeeting = async (meetingId: string, payload: MeetingUpdateInput): Promise<SoftwareMeeting> =>
  (await apiClient.patch<SoftwareMeeting>(`${BASE}/${meetingId}`, payload)).data;

export const completeMeeting = async (meetingId: string, payload: MeetingCompleteInput): Promise<SoftwareMeeting> =>
  (await apiClient.post<SoftwareMeeting>(`${BASE}/${meetingId}/complete`, payload)).data;

export const cancelMeeting = async (meetingId: string): Promise<SoftwareMeeting> =>
  (await apiClient.post<SoftwareMeeting>(`${BASE}/${meetingId}/cancel`)).data;

export const getWeeklyMeetingReport = async (weeks: number): Promise<WeeklyMeetingReport> =>
  (await apiClient.get<WeeklyMeetingReport>(`${BASE}/reports/weekly-by-user`, { params: { weeks } })).data;

export const getMeetingOutcomeReport = async (): Promise<MeetingOutcomeReport> =>
  (await apiClient.get<MeetingOutcomeReport>(`${BASE}/reports/outcomes`)).data;

export const getInactiveLeadReport = async (days: number): Promise<InactiveLeadReport> =>
  (await apiClient.get<InactiveLeadReport>(`${BASE}/reports/inactive-leads`, { params: { days } })).data;
