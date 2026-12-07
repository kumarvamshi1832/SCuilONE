import { portalApiClient } from "./customerPortalAuthService";
import { decidePortalChangeRequest } from "./customerPortalSoftwareService";
import type { PortalNotificationApiItem, PortalNotificationListResponse } from "../types/customerPortalNotifications";

/**
 * Customer change-request workflow built only on existing endpoints.
 *
 * The API has no "list my change requests" endpoint. A customer is told about a change request awaiting approval through a
 * portal notification (backend: notify_software_customer in the impact-assessment step):
 *
 *   notification_type    "software_cr_approval"
 *   related_module       "software_change_requests"
 *   related_record_id    the change request id   <- what the decision endpoint needs
 *   title                "Change Request CR-... Awaiting Approval"
 *   message              "Change request '<title>' has been assessed (<currency> <cost>, +<n> days) and awaits your decision."
 *
 * Endpoints used (customer token):
 *   GET   /customer-portal/notifications?limit&offset      limit 1-100, newest first
 *   POST  /customer-portal/software/change-requests/{id}/decision    409 unless "Awaiting Customer Approval"
 *   PATCH /customer-portal/notifications/{id}/read
 */
export const CR_NOTIFICATION_TYPE = "software_cr_approval";
export const CR_NOTIFICATION_MODULE = "software_change_requests";
const NOTIFICATIONS = "/api/v1/customer-portal/notifications";
const PAGE_SIZE = 100;
const MAX_PAGES = 5;

export interface ChangeRequestNotice {
  notificationId: string;
  changeRequestId: string;
  title: string;
  message: string;
  isRead: boolean;
  createdAt: string;
}

export interface ChangeRequestNoticeResult {
  items: ChangeRequestNotice[];
  /** Notifications examined, and how many the customer has in total (more than `scanned` means older ones were not checked). */
  scanned: number;
  total: number;
}

/**
 * The notification title is "Change Request <number> Awaiting Approval" (written by the backend). The number is only a display
 * convenience taken from that text; the id used for the decision always comes from related_record_id.
 */
export function requestNumberFromTitle(title: string): string | null {
  const match = /\bCR-[A-Z0-9][A-Z0-9-]*/i.exec(title);
  return match ? match[0].toUpperCase() : null;
}

export function toChangeRequestNotice(item: PortalNotificationApiItem): ChangeRequestNotice | null {
  if (item.notification_type !== CR_NOTIFICATION_TYPE) return null;
  if (item.related_module !== CR_NOTIFICATION_MODULE || !item.related_record_id) return null;
  return {
    notificationId: item.id,
    changeRequestId: item.related_record_id,
    title: item.title,
    message: item.message,
    isRead: item.is_read,
    createdAt: item.created_at,
  };
}

/** Pages through the customer's notifications (newest first) and keeps the change-request approval ones. */
export async function listChangeRequestNotices(): Promise<ChangeRequestNoticeResult> {
  const found: ChangeRequestNotice[] = [];
  let scanned = 0;
  let total = 0;
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const response = await portalApiClient.get<PortalNotificationListResponse>(NOTIFICATIONS, {
      params: { limit: PAGE_SIZE, offset: page * PAGE_SIZE },
    });
    const items = response.data?.items ?? [];
    total = response.data?.total ?? 0;
    scanned += items.length;
    for (const item of items) {
      const notice = toChangeRequestNotice(item);
      if (notice) found.push(notice);
    }
    if (items.length < PAGE_SIZE || scanned >= total) break;
  }
  return { items: found, scanned, total };
}

export const decideChangeRequest = decidePortalChangeRequest;

export const markChangeRequestNoticeRead = async (notificationId: string): Promise<void> => {
  await portalApiClient.patch(`${NOTIFICATIONS}/${notificationId}/read`);
};
