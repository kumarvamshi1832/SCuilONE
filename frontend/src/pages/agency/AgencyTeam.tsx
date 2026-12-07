import { useEffect, useState, type FormEvent } from "react";
import { useOutletContext } from "react-router-dom";
import {
  createAgencyTeamMember,
  getAgencyDashboardSummary,
} from "../../services/agencyWorkflowService";
import type { AgencyActorMeResponse } from "../../types/agency";
import type { AgencyTeamMember } from "../../types/agencyWorkflow";
import {
  UsersIcon,
  UserPlusIcon,
  AlertCircleIcon,
  CheckCircleIcon,
  XIcon,
} from "../../components/common/SupportPortalIcons";
import PageHeader from "../../components/common/PageHeader";

/** Display-only: "agency_owner" -> "Agency Owner". The stored role value is untouched. */
function formatRoleLabel(role?: string | null): string {
  if (!role) return "—";
  return role
    .split("_")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export default function AgencyTeam() {
  const outletContext = useOutletContext<{ agencyMe?: AgencyActorMeResponse | null } | null>();
  const agencyMe = outletContext?.agencyMe;
  // Backend (add_agency_team_member): only an agency_owner may add members; everyone else receives HTTP 403.
  const isAgencyOwner = agencyMe?.role === "agency_owner";

  const [activeCount, setActiveCount] = useState<number>(1);
  const [recentMembers, setRecentMembers] = useState<AgencyTeamMember[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"agency_agent" | "agency_owner">("agency_agent");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadSummary = async () => {
    try {
      const s = await getAgencyDashboardSummary();
      setActiveCount(s.team_members_active);
    } catch {
      /* ignore */
    }
  };

  useEffect(() => {
    void loadSummary();
  }, []);

  const handleAddMember = async (e: FormEvent) => {
    e.preventDefault();
    if (!isAgencyOwner) {
      setError("Only agency owners can add team members.");
      return;
    }
    if (!fullName.trim() || !email.trim() || password.length < 12) {
      setError("Full name, valid email, and a password of at least 12 characters are required.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const created = await createAgencyTeamMember({
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        phone: phone.trim() || undefined,
        password,
        role,
      });
      setRecentMembers((prev) => [created, ...prev]);
      setShowModal(false);
      setFullName("");
      setEmail("");
      setPhone("");
      setPassword("");
      setNotice(`Team member ${created.full_name} added!`);
      void loadSummary();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to add team member.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="ag-page">
      <PageHeader
        title="Agency Team Members"
        subtitle="Manage agency agents and co-owners collaborating on shared company listings."
        actions={
          isAgencyOwner ? (
            <button
              type="button"
              className="agency-btn-action"
              onClick={() => setShowModal(true)}
            >
              <UserPlusIcon size={16} />
              <span>Add Team Member</span>
            </button>
          ) : undefined
        }
      />

      {notice && (
        <div className="agency-login-alert is-success" role="status">
          <CheckCircleIcon size={18} />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div className="agency-login-alert">
          <AlertCircleIcon size={18} />
          <span>{error}</span>
        </div>
      )}

      <div className="agency-stat-grid">
        <div className="agency-stat-card">
          <span className="agency-stat-label">Active Team Members</span>
          <span className="agency-stat-value ag-tone-accent">{activeCount}</span>
          <span className="agency-stat-sub">
            {agencyMe?.operating_mode === "free_external"
              ? "Free External workspaces have a team-size limit enforced by the server"
              : "Paid Workspace: Unlimited members"}
          </span>
        </div>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Your Role</span>
          <span className="agency-stat-value agency-stat-value-text ag-tone-success">
            {formatRoleLabel(agencyMe?.role)}
          </span>
          <span className="agency-stat-sub">
            {isAgencyOwner ? "Only agency owners can add members" : "Only an agency owner can add members"}
          </span>
        </div>
      </div>

      <div className="agency-card">
        <div className="agency-card-head">
          <div>
            <h2 className="agency-card-title">Team Directory</h2>
            <p className="agency-card-desc">Active members added in this session appear below.</p>
          </div>
        </div>
        {recentMembers.length === 0 ? (
          <div className="agency-empty-state">
            <div className="agency-empty-icon">
              <UsersIcon size={28} />
            </div>
            <h3>No new team members added in this session</h3>
            <p>
              Current active team count: {activeCount}. Invite agency agents or co-owners to collaborate under your roster.
            </p>
            {isAgencyOwner && (
              <button type="button" className="agency-btn-action" onClick={() => setShowModal(true)}>
                <UserPlusIcon size={15} />
                <span>Add Team Member</span>
              </button>
            )}
          </div>
        ) : (
          <div className="agency-table-wrap">
            <table className="agency-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {recentMembers.map((m) => (
                  <tr key={m.id}>
                    <td><strong>{m.full_name}</strong></td>
                    <td>{m.email}</td>
                    <td>{formatRoleLabel(m.role)}</td>
                    <td><span className="agency-badge active">{m.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showModal && (
        <div className="agency-modal-backdrop" role="presentation">
          <div className="agency-modal" role="dialog" aria-modal="true" aria-labelledby="agency-team-add-title">
            <div className="agency-modal-head">
              <h3 id="agency-team-add-title">Add Agency Team Member</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setShowModal(false)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleAddMember}>
              <div className="agency-modal-body">
                <div className="agency-form-group">
                  <label htmlFor="agency-team-name">Full Name *</label>
                  <input id="agency-team-name" type="text" value={fullName} onChange={(e) => setFullName(e.target.value)} required className="agency-form-control" />
                </div>
                <div className="agency-form-group">
                  <label htmlFor="agency-team-email">Email *</label>
                  <input id="agency-team-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required className="agency-form-control" />
                </div>
                <div className="agency-form-grid-2">
                  <div className="agency-form-group">
                    <label htmlFor="agency-team-phone">Phone</label>
                    <input id="agency-team-phone" type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} className="agency-form-control" />
                  </div>
                  <div className="agency-form-group">
                    <label htmlFor="agency-team-role">Role</label>
                    <select id="agency-team-role" value={role} onChange={(e) => setRole(e.target.value as "agency_agent" | "agency_owner")} className="agency-form-control">
                      <option value="agency_agent">Agency Agent</option>
                      <option value="agency_owner">Agency Owner</option>
                    </select>
                  </div>
                </div>
                <div className="agency-form-group">
                  <label htmlFor="agency-team-password">Password (min 12 chars) *</label>
                  <input id="agency-team-password" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={12} className="agency-form-control" />
                </div>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setShowModal(false)}>Cancel</button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>{submitting ? "Adding..." : "Add Member"}</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
