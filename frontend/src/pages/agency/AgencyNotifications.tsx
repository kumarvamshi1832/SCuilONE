import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AGENCY_ACTIVITY_EVENT, useLiveRefresh } from "../../hooks/useLiveRefresh";
import { Link, useNavigate } from "react-router-dom";
import {
  agencyListNotifications,
  agencyMarkAllNotificationsRead,
  agencyMarkNotificationRead,
} from "../../services/agencyCollaborationService";
import type { AgencyNotificationItem } from "../../types/agency";
import { Pagination } from "../../components/common/Pagination";
import { ShortId } from "../../components/common/ShortId";
import PageHeader from "../../components/common/PageHeader";
import {
  formatNotificationCompactTimeIst,
  formatNotificationMessage,
  groupNotificationsByDay,
  resolveNotificationDestination,
} from "../../utils/agencyCollaborationView";
import {
  BellIcon,
  RefreshIcon,
  AlertCircleIcon,
  CheckCheckIcon,
  CheckIcon,
  ClockIcon,
  BuildingIcon,
  CheckCircleIcon,
  ReceiptIcon,
  ShieldCheckIcon,
} from "../../components/common/SupportPortalIcons";

const PAGE_SIZE_OPTIONS = [10, 20, 50] as const;

export default function AgencyNotifications() {
  const navigate = useNavigate();
  const [items, setItems] = useState<AgencyNotificationItem[]>([]);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState<number>(10);
  const [totalItems, setTotalItems] = useState(0);
  const [allCount, setAllCount] = useState(0);
  const [unreadCount, setUnreadCount] = useState(0);
  const [isServerPaginated, setIsServerPaginated] = useState(true);
  const [loading, setLoading] = useState(true);
  const [markingAll, setMarkingAll] = useState(false);
  const [markingId, setMarkingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const requestSeqRef = useRef(0);

  const loadNotifications = useCallback(
    async (filterUnread: boolean, pageNum: number, size: number, options?: { silent?: boolean }) => {
      const silent = Boolean(options?.silent);
      const seq = ++requestSeqRef.current;
      if (!silent) {
        setLoading(true);
        setError(null);
      }
      try {
        const res = await agencyListNotifications(filterUnread, {
          skip: (pageNum - 1) * size,
          limit: size,
        });
        if (seq !== requestSeqRef.current) return;

        const fetchedItems = Array.isArray(res.items) ? res.items : [];
        if (typeof res.total === "number") {
          setIsServerPaginated(true);
          setItems(fetchedItems);
          setTotalItems(res.total);
          if (typeof res.all_count === "number") {
            setAllCount(res.all_count);
          } else if (!filterUnread) {
            setAllCount(res.total);
          }
          if (typeof res.unread_count === "number") {
            setUnreadCount(res.unread_count);
          } else if (filterUnread) {
            setUnreadCount(res.total);
          }
          window.dispatchEvent(new CustomEvent("agency:notifications-updated"));

          if (fetchedItems.length === 0 && res.total > 0 && pageNum > 1) {
            setCurrentPage(Math.max(1, Math.ceil(res.total / size)));
          }
        } else {
          // Graceful fallback if API omits total pagination metadata
          setIsServerPaginated(false);
          setItems(fetchedItems);
          setTotalItems(fetchedItems.length);
          if (!filterUnread) {
            setAllCount(fetchedItems.length);
            setUnreadCount(fetchedItems.filter((n) => !n.is_read).length);
          } else {
            setUnreadCount(fetchedItems.length);
          }
          window.dispatchEvent(new CustomEvent("agency:notifications-updated"));
        }
      } catch (err: any) {
        if (seq !== requestSeqRef.current) return;
        if (silent) throw err;
        setError(err.response?.data?.detail || "Failed to load notifications.");
      } finally {
        if (seq === requestSeqRef.current) {
          setLoading(false);
        }
      }
    },
    []
  );

  useEffect(() => {
    void loadNotifications(unreadOnly, currentPage, pageSize);
  }, [unreadOnly, currentPage, pageSize, loadNotifications]);

  // New alerts appear on their own: when the layout's notification poll sees a newer
  // one, the page being viewed is re-read in place (no spinner, same page and filter).
  const refreshCurrentPageSilently = useCallback(
    () => loadNotifications(unreadOnly, currentPage, pageSize, { silent: true }),
    [loadNotifications, unreadOnly, currentPage, pageSize]
  );
  useLiveRefresh(refreshCurrentPageSilently, {
    intervalMs: 0,
    refreshOnFocus: false,
    events: [AGENCY_ACTIVITY_EVENT],
    enabled: !loading && !markingAll && !markingId,
  });

  const displayedItems = useMemo(() => {
    if (isServerPaginated) return items;
    const start = (currentPage - 1) * pageSize;
    return items.slice(start, start + pageSize);
  }, [isServerPaginated, items, currentPage, pageSize]);

  const handleTabSwitch = (nextUnreadOnly: boolean) => {
    if (nextUnreadOnly === unreadOnly) return;
    setCurrentPage(1);
    setUnreadOnly(nextUnreadOnly);
  };

  const handlePageSizeChange = (nextSize: number) => {
    setPageSize(nextSize);
    setCurrentPage(1);
  };

  const handlePageChange = (newPage: number) => {
    setCurrentPage(newPage);
    document.querySelector(".agency-content")?.scrollTo({ top: 0, behavior: "smooth" });
  };

  const groupedDisplayedItems = useMemo(
    () => groupNotificationsByDay(displayedItems),
    [displayedItems]
  );

  const showPerPageSelector =
    Math.max(allCount, totalItems, items.length) > 10 || pageSize > 10;

  const handleNotificationClick = async (n: AgencyNotificationItem) => {
    const dest = resolveNotificationDestination(n);
    if (!n.is_read) {
      setItems((prev) => prev.map((it) => (it.id === n.id ? { ...it, is_read: true } : it)));
      setUnreadCount((prev) => Math.max(0, prev - 1));
      void agencyMarkNotificationRead(n.id)
        .then(() => {
          window.dispatchEvent(new CustomEvent("agency:notifications-updated"));
        })
        .catch(() => undefined);
    }
    navigate(dest.pathname, dest.state ? { state: dest.state } : undefined);
  };

  const handleMarkRead = async (id: string) => {
    try {
      setMarkingId(id);
      await agencyMarkNotificationRead(id);
      window.dispatchEvent(new CustomEvent("agency:notifications-updated"));
      setUnreadCount((prev) => Math.max(0, prev - 1));
      if (unreadOnly) {
        const nextTotal = Math.max(0, totalItems - 1);
        const maxPage = Math.max(1, Math.ceil(nextTotal / pageSize));
        if (currentPage > maxPage) {
          setCurrentPage(maxPage);
        } else {
          await loadNotifications(true, currentPage, pageSize);
        }
      } else {
        setItems((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to mark notification read.");
    } finally {
      setMarkingId(null);
    }
  };

  const handleMarkAllRead = async () => {
    if (unreadCount === 0) return;
    try {
      setMarkingAll(true);
      try {
        await agencyMarkAllNotificationsRead();
      } catch (bulkErr: any) {
        if (bulkErr?.response?.status === 404) {
          const unreadItems = items.filter((n) => !n.is_read);
          await Promise.all(unreadItems.map((n) => agencyMarkNotificationRead(n.id)));
        } else {
          throw bulkErr;
        }
      }
      window.dispatchEvent(new CustomEvent("agency:notifications-updated"));
      setUnreadCount(0);
      if (unreadOnly) {
        setCurrentPage(1);
        await loadNotifications(true, 1, pageSize);
      } else {
        await loadNotifications(false, currentPage, pageSize);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to mark all notifications as read.");
    } finally {
      setMarkingAll(false);
    }
  };

  const formatDateTime = (dtStr: string | null) => {
    return formatNotificationCompactTimeIst(dtStr);
  };

  const getEventMeta = (eventType: string) => {
    const lower = (eventType || "").toLowerCase();
    if (lower.includes("released") || lower.includes("available")) {
      return {
        label: "Property Available",
        badgeClass: "agency-badge active",
        iconBoxClass: "success",
        icon: <BuildingIcon size={20} />,
      };
    }
    if (lower.includes("held") || lower.includes("hold") || lower.includes("reserved")) {
      return {
        label: "Reserved (Hold)",
        badgeClass: "agency-badge pending",
        iconBoxClass: "warning",
        icon: <BuildingIcon size={20} />,
      };
    }
    if (lower.includes("site_visit") || lower.includes("visit")) {
      const isApprove = lower.includes("approve");
      const isReject = lower.includes("reject");
      return {
        label: isApprove ? "Visit Approved" : isReject ? "Visit Rejected" : "Site Visit",
        badgeClass: isApprove
          ? "agency-badge active"
          : isReject
          ? "agency-badge rejected"
          : "agency-badge pending",
        iconBoxClass: isApprove ? "success" : isReject ? "danger" : "warning",
        icon: isApprove ? <CheckCircleIcon size={20} /> : <ClockIcon size={20} />,
      };
    }
    if (lower.includes("counteroffer") || lower.includes("offer")) {
      return {
        label: lower.includes("counter") ? "Counter Offer" : "Offer Update",
        badgeClass: "agency-badge pending",
        iconBoxClass: "warning",
        icon: <ReceiptIcon size={20} />,
      };
    }
    if (lower.includes("commission")) {
      const isPaid = lower.includes("paid");
      const isApproved = lower.includes("approved");
      const isRejected = lower.includes("reversed") || lower.includes("reject");
      return {
        label: isPaid
          ? "Commission Paid"
          : isApproved
          ? "Commission Approved"
          : isRejected
          ? "Commission Rejected"
          : "Commission Eligible",
        badgeClass: isPaid
          ? "agency-badge active"
          : isApproved
          ? "agency-badge info"
          : isRejected
          ? "agency-badge rejected"
          : "agency-badge pending",
        iconBoxClass: isPaid ? "success" : isRejected ? "danger" : "warning",
        icon: isPaid ? <CheckCircleIcon size={20} /> : <ReceiptIcon size={20} />,
      };
    }
    if (lower.includes("connection") || lower.includes("activate")) {
      return {
        label: "Connection Active",
        badgeClass: "agency-badge active",
        iconBoxClass: "success",
        icon: <ShieldCheckIcon size={20} />,
      };
    }
    // Generic fallback
    const formatted = eventType
      ? eventType.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
      : "Notification";
    return {
      label: formatted,
      badgeClass: "agency-badge info",
      iconBoxClass: "",
      icon: <BellIcon size={20} />,
    };
  };

  return (
    <div className="ag-page">
      <PageHeader
        title="Agency Notifications"
        subtitle="Real-time alerts for company invitations, agreement updates, property availability changes, and payout approvals."
      />

      {error && (
        <div className="agency-login-alert">
          <AlertCircleIcon size={18} />
          <span>{error}</span>
        </div>
      )}

      <div className="agency-card">
        {/* Toolbar with tabs & action controls */}
        <div className="agency-notif-toolbar">
          <div className="agency-notif-tabs">
            <button
              type="button"
              className={`agency-notif-tab ${!unreadOnly ? "active" : ""}`}
              onClick={() => handleTabSwitch(false)}
            >
              <span>All Notifications</span>
              <span className="agency-notif-tab-count">{allCount}</span>
            </button>
            <button
              type="button"
              className={`agency-notif-tab ${unreadOnly ? "active" : ""}`}
              onClick={() => handleTabSwitch(true)}
            >
              <span>Unread</span>
              {unreadCount > 0 && (
                <span className="agency-notif-tab-count">{unreadCount}</span>
              )}
            </button>
          </div>

          <div className="agency-notif-actions">
            {showPerPageSelector && (
              <label className="agency-notif-per-page">
                <span>Show</span>
                <select
                  value={pageSize}
                  onChange={(e) => handlePageSizeChange(Number(e.target.value))}
                  aria-label="Notifications per page"
                  className="agency-notif-size-select"
                >
                  {PAGE_SIZE_OPTIONS.map((sizeOpt) => (
                    <option key={sizeOpt} value={sizeOpt}>
                      {sizeOpt} / page
                    </option>
                  ))}
                </select>
              </label>
            )}
            {unreadCount > 0 && (
              <button
                type="button"
                className="agency-btn-secondary agency-btn-sm"
                onClick={() => void handleMarkAllRead()}
                disabled={markingAll}
              >
                <CheckCheckIcon size={14} />
                <span>{markingAll ? "Marking..." : "Mark all as read"}</span>
              </button>
            )}
            <button
              type="button"
              className="agency-btn-secondary agency-btn-sm"
              onClick={() => void loadNotifications(unreadOnly, currentPage, pageSize)}
              disabled={loading}
              title="Refresh notifications"
            >
              <RefreshIcon size={14} />
              <span>Refresh</span>
            </button>
          </div>
        </div>

        {/* Content list */}
        {loading ? (
          <div style={{ padding: "48px 0", textAlign: "center", color: "var(--ag-text-muted)" }}>
            <p style={{ margin: 0 }}>Loading notifications...</p>
          </div>
        ) : displayedItems.length === 0 ? (
          <div className="agency-empty-state">
            <div className="agency-empty-icon">
              <BellIcon size={26} />
            </div>
            <h3>
              {unreadOnly ? "No unread notifications" : "You're all caught up!"}
            </h3>
            <p>
              {unreadOnly
                ? "There are no unread notifications right now."
                : "Company updates on shared properties, visits, offers, bookings, and commissions will appear here."}
            </p>
            {unreadOnly ? (
              <button
                type="button"
                className="agency-btn-secondary"
                onClick={() => handleTabSwitch(false)}
              >
                Show All Notifications
              </button>
            ) : (
              <Link
                to="/agency/properties"
                className="agency-btn-secondary"
              >
                Browse Shared Properties
              </Link>
            )}
          </div>
        ) : (
          <>
            <div className="agency-notif-groups">
              {groupedDisplayedItems.map((group) => (
                <section key={group.label} className="agency-notif-group">
                  <div className="agency-notif-group-head">
                    <span>{group.label}</span>
                    <span className="agency-notif-group-count">{group.items.length}</span>
                  </div>
                  <div className="agency-notif-list">
                    {group.items.map((n) => {
                      const meta = getEventMeta(n.event_type);
                      const dest = resolveNotificationDestination(n);
                      const isMarking = markingId === n.id;
                      return (
                        <div
                          key={n.id}
                          role="button"
                          tabIndex={0}
                          onClick={() => void handleNotificationClick(n)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" || e.key === " ") {
                              e.preventDefault();
                              void handleNotificationClick(n);
                            }
                          }}
                          className={`agency-notif-item clickable ${!n.is_read ? "unread" : "read"}`}
                          title={`${dest.actionLabel}`}
                        >
                          <div className={`agency-notif-icon-box ${meta.iconBoxClass}`}>
                            {meta.icon}
                          </div>

                          <div className="agency-notif-body">
                            <div className="agency-notif-header">
                              <h4 className="agency-notif-title">{n.title}</h4>
                              <span className={meta.badgeClass}>{meta.label}</span>
                              {n.property_id && (
                                <ShortId id={n.property_id} prefix="Prop:" titlePrefix="Property UUID" />
                              )}
                              {typeof n.payload?.commission_entry_id === "string" && n.payload.commission_entry_id && (
                                <ShortId id={n.payload.commission_entry_id} prefix="Comm:" titlePrefix="Commission Entry UUID" />
                              )}
                              {typeof n.payload?.booking_id === "string" && n.payload.booking_id && (
                                <ShortId id={n.payload.booking_id} prefix="Booking:" titlePrefix="Booking UUID" />
                              )}
                            </div>
                            {(() => {
                              const fmt = formatNotificationMessage(n.message, {
                                eventType: n.event_type,
                                rejectionReason:
                                  (n.payload?.rejection_reason as string | undefined) ||
                                  (n.payload?.reason as string | undefined),
                              });
                              return (
                                <>
                                  <p className="agency-notif-desc">{fmt.text}</p>
                                  {fmt.reasonLine && (
                                    <p
                                      className="agency-notif-desc"
                                      style={{ color: "var(--ag-danger)", marginTop: 4, fontWeight: 500 }}
                                    >
                                      {fmt.reasonLine}
                                    </p>
                                  )}
                                </>
                              );
                            })()}
                            <div className="agency-notif-dest-hint">{dest.actionLabel}</div>
                          </div>

                          <div className="agency-notif-meta-col" onClick={(e) => e.stopPropagation()}>
                            <span className="agency-notif-time">
                              <ClockIcon size={12} />
                              <span>{formatDateTime(n.created_at)}</span>
                            </span>
                            {!n.is_read ? (
                              <button
                                type="button"
                                className="agency-btn-secondary agency-btn-sm"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  void handleMarkRead(n.id);
                                }}
                                disabled={isMarking}
                              >
                                <CheckCheckIcon size={13} />
                                <span>{isMarking ? "Saving..." : "Mark read"}</span>
                              </button>
                            ) : (
                              <span className="agency-notif-read-status">
                                <CheckIcon size={13} />
                                <span>Read</span>
                              </span>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </section>
              ))}
            </div>

            <Pagination
              currentPage={currentPage}
              totalItems={totalItems}
              pageSize={pageSize}
              onPageChange={handlePageChange}
              entityName="notifications"
              className="agency-pagination-bar"
              showPageIndicator
            />
          </>
        )}
      </div>
    </div>
  );
}
