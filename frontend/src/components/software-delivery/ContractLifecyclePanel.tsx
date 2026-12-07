import { useMemo, useState } from "react";
import {
  createContractAmendment,
  getContractVersions,
  recordContractSignEvidence,
  renewSoftwareContract,
  terminateSoftwareContract,
} from "../../services/softwareContractLifecycleService";
import { DEFAULT_CONSENT_TEXT } from "../../types/softwareContractLifecycle";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import {
  Dialog,
  EmptyState,
  LoadingRows,
  Metric,
  Notice,
  StatusBadge,
  blankToNull,
  formatDate,
  formatDateTime,
  formatMoney,
  useAction,
  useLoad,
} from "./lifecycleShared";
import PdfDownloadButton from "./PdfDownloadButton";
import "../../pages/software/SoftwareLifecycle.css";

interface ContractLike {
  id: string;
  contract_number: string;
  title: string;
  status: string;
  currency: string;
  contract_value: number;
  start_date?: string | null;
  end_date?: string | null;
}

interface ContractLifecyclePanelProps {
  contract: ContractLike;
  /** Called after any change so the parent can reload the contract and the list. */
  onChanged: (message?: string) => void;
}

/** Statuses from which a signature may still be recorded (the backend itself does not restrict this). */
const SIGNABLE = new Set(["Draft", "Sent", "Under Review"]);
const NOT_RENEWABLE = new Set(["Draft", "Cancelled", "Terminated"]);
const CLOSED = new Set(["Cancelled", "Terminated"]);

const todayIso = (): string => {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
};

type DialogKind = "amend" | "sign" | "renew" | "terminate" | null;

const shortHash = (hash: string | null): string => (hash ? `${hash.slice(0, 10)}…` : "—");

export default function ContractLifecyclePanel({ contract, onChanged }: ContractLifecyclePanelProps) {
  const canView = hasFeaturePermission("software_contract.view");
  const canUpdate = hasFeaturePermission("software_contract.update");
  const canCreate = hasFeaturePermission("software_contract.create");

  const [reloadKey, setReloadKey] = useState(0);
  const versions = useLoad(() => getContractVersions(contract.id), [contract.id, contract.status, reloadKey], canView);
  const action = useAction();
  const [dialog, setDialog] = useState<DialogKind>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [amend, setAmend] = useState({ reason: "", cost: "0", days: "0", url: "", warranty: "", ip: "", confidentiality: "", support: "" });
  const [sign, setSign] = useState({ name: "", reference: "", url: "", consent: false, consentText: DEFAULT_CONSENT_TEXT });
  const [renew, setRenew] = useState({ start: "", end: "", value: "", warranty: "", support: "", notes: "" });
  const [terminate, setTerminate] = useState({ date: todayIso(), reason: "", confirmed: false });

  const rows = versions.data ?? [];
  const closed = CLOSED.has(contract.status);
  const currentVersion = rows.length ? Math.max(...rows.map((v) => v.version_number)) : 1;
  const amendments = rows.filter((v) => v.is_amendment);
  const totals = useMemo(
    () => ({
      cost: amendments.reduce((sum, v) => sum + Number(v.additional_cost || 0), 0),
      days: amendments.reduce((sum, v) => sum + Number(v.additional_days || 0), 0),
    }),
    [amendments]
  );
  const signedVersion = [...rows].reverse().find((v) => v.signed_at);

  const close = () => {
    if (action.busy) return;
    setDialog(null);
    action.setError(null);
  };

  const finish = (message: string) => {
    setDialog(null);
    setNotice(message);
    setReloadKey((key) => key + 1);
    onChanged(message);
  };

  const openAmend = () => {
    action.setError(null);
    setAmend({ reason: "", cost: "0", days: "0", url: "", warranty: "", ip: "", confidentiality: "", support: "" });
    setDialog("amend");
  };
  const openSign = () => {
    action.setError(null);
    setSign({ name: "", reference: "", url: "", consent: false, consentText: DEFAULT_CONSENT_TEXT });
    setDialog("sign");
  };
  const openRenew = () => {
    action.setError(null);
    setRenew({ start: contract.end_date ?? "", end: "", value: String(contract.contract_value ?? ""), warranty: "", support: "", notes: "" });
    setDialog("renew");
  };
  const openTerminate = () => {
    action.setError(null);
    setTerminate({ date: todayIso(), reason: "", confirmed: false });
    setDialog("terminate");
  };

  const submitAmend = () =>
    action.run(
      () =>
        createContractAmendment(contract.id, {
          amendment_reason: amend.reason.trim(),
          additional_cost: Number(amend.cost || 0),
          additional_days: Math.trunc(Number(amend.days || 0)),
          document_url: blankToNull(amend.url),
          warranty_terms: blankToNull(amend.warranty),
          ip_ownership_terms: blankToNull(amend.ip),
          confidentiality_terms: blankToNull(amend.confidentiality),
          support_maintenance_terms: blankToNull(amend.support),
        }),
      (result) => finish(`Amendment v${result.version_number} created as a draft.`)
    );

  const submitSign = () =>
    action.run(
      () =>
        recordContractSignEvidence(contract.id, {
          signer_name: sign.name.trim(),
          signer_reference: blankToNull(sign.reference),
          document_url: blankToNull(sign.url),
          consent_accepted: sign.consent,
          consent_text: sign.consentText.trim() || DEFAULT_CONSENT_TEXT,
        }),
      (result) => finish(`Signature recorded for ${result.signer_name}. Integrity hash ${shortHash(result.signed_document_sha256)}.`)
    );

  const submitRenew = () =>
    action.run(
      () =>
        renewSoftwareContract(contract.id, {
          new_start_date: renew.start,
          new_end_date: renew.end,
          new_contract_value: Number(renew.value),
          warranty_terms: blankToNull(renew.warranty),
          support_maintenance_terms: blankToNull(renew.support),
          notes: blankToNull(renew.notes),
        }),
      (result) => finish(`Renewal contract ${result.contract_number} created as a draft. Find it in the contract list.`)
    );

  const submitTerminate = () =>
    action.run(
      () => terminateSoftwareContract(contract.id, { termination_date: terminate.date, termination_reason: terminate.reason.trim() }),
      // Only what the server returned is reported: its resulting status and the termination date it stored.
      (result) =>
        finish(
          `Server confirmed: ${contract.contract_number} is now ${result.status}` +
            (result.termination_date ? `, termination date ${formatDate(result.termination_date)}.` : ".")
        )
    );

  const amendInvalid = amend.reason.trim().length < 3 || Number(amend.cost) < 0 || Number(amend.days) < 0 || Number.isNaN(Number(amend.cost));
  const signInvalid = sign.name.trim().length < 2 || !sign.consent;
  const renewValue = Number(renew.value);
  const renewInvalid = !renew.start || !renew.end || renew.end < renew.start || !(renewValue > 0);
  const terminateInvalid = !terminate.date || terminate.reason.trim().length < 5 || !terminate.confirmed;

  if (!canView) return null;

  return (
    <section className="swl-panel" aria-label="Contract lifecycle">
      <div className="swl-panel-head">
        <div>
          <h3>Contract lifecycle</h3>
          <p>Versions, amendments, signature evidence, renewal and termination.</p>
        </div>
        <div className="swl-toolbar">
          <PdfDownloadButton kind="contract" id={contract.id} reference={contract.contract_number} audience="staff" />
          {canUpdate && !closed && (
            <button type="button" className="sw-btn-secondary" onClick={openAmend}>
              Create amendment
            </button>
          )}
          {canUpdate && SIGNABLE.has(contract.status) && (
            <button type="button" className="sw-btn-primary" onClick={openSign}>
              Record signature
            </button>
          )}
          {canCreate && !NOT_RENEWABLE.has(contract.status) && (
            <button type="button" className="sw-btn-secondary" onClick={openRenew}>
              Renew
            </button>
          )}
          {canUpdate && !closed && (
            <button type="button" className="sw-btn-secondary" onClick={openTerminate}>
              Terminate
            </button>
          )}
        </div>
      </div>

      {notice && <Notice>{notice}</Notice>}
      {closed && (
        <Notice tone="warn">
          This contract is terminated (status {contract.status}). Only its history can be viewed. The contract record does not return the
          termination date or reason, so they are shown only in the confirmation right after termination.
        </Notice>
      )}
      {versions.forbidden && <Notice tone="warn">You do not have permission to view contract versions.</Notice>}
      {versions.error && !versions.forbidden && <Notice tone="warn">{versions.error}</Notice>}

      <div className="swl-metrics" style={{ marginBottom: 14 }}>
        <Metric
          label="Highest recorded version"
          value={rows.length ? `v${currentVersion}` : "—"}
          sub={
            rows.length
              ? `${amendments.length} amendment${amendments.length === 1 ? "" : "s"} · counted from the history; the contract record does not return its version`
              : "No version history recorded yet"
          }
        />
        <Metric label="Contract value" value={formatMoney(contract.contract_value, contract.currency)} sub="As recorded on the contract" />
        <Metric label="Amendment cost (cumulative)" value={formatMoney(totals.cost, contract.currency)} sub={`${totals.days} extra day${totals.days === 1 ? "" : "s"} · not added to the contract value`} />
        <Metric
          label="Signature"
          value={signedVersion ? "Signed" : contract.status === "Signed" ? "Signed" : "Not signed"}
          sub={
            signedVersion
              ? `${signedVersion.signer_name ?? "Signer not recorded"} · ${formatDateTime(signedVersion.signed_at)}`
              : contract.status === "Signed"
              ? "Signer details are not in the version history"
              : `No signature evidence recorded (contract status: ${contract.status})`
          }
        />
      </div>
      {totals.cost > 0 && (
        <Notice>
          Amendment costs are tracked on each version. They are not added to the contract value automatically; the value above is the
          figure stored on the contract.
        </Notice>
      )}

      {versions.loading ? (
        <LoadingRows rows={3} />
      ) : rows.length === 0 && !versions.error ? (
        <EmptyState title="No version history yet">
          A baseline version is created with the first amendment or when the contract is signed.
        </EmptyState>
      ) : (
        <>
          <Notice>
            The API returns each version&apos;s details but not a copy of the contract terms at that version, so a field-by-field comparison
            between versions is not available. Who created each version is not returned either.
          </Notice>
          <ol className="swl-timeline" aria-label="Contract version history">
            {[...rows].reverse().map((version, index) => (
              <li key={version.id}>
                <div className="swl-timeline-head">
                  <strong>
                    Version {version.version_number}
                    {version.is_amendment ? " · Amendment" : " · Original"}
                  </strong>
                  {index === 0 ? <span className="sw-badge swl-tone-info">Latest</span> : null}
                  <StatusBadge status={version.status} />
                  <span className="swl-muted">Created {formatDateTime(version.created_at)}</span>
                </div>
                <div className="swl-version-card">
                  {version.is_amendment ? (
                    <p>
                      {version.amendment_reason || "No reason recorded."}{" "}
                      <span className="swl-muted">
                        (+{formatMoney(version.additional_cost, contract.currency)}, +{version.additional_days ?? 0} day
                        {(version.additional_days ?? 0) === 1 ? "" : "s"})
                      </span>
                    </p>
                  ) : null}
                  <div className="swl-version-meta">
                    <span>
                      Signed by: {version.signer_name ? `${version.signer_name} on ${formatDateTime(version.signed_at)}` : "not signed"}
                    </span>
                    {version.document_url ? (
                      <a href={version.document_url} target="_blank" rel="noopener noreferrer">
                        Open document
                      </a>
                    ) : (
                      <span>No document linked</span>
                    )}
                  </div>
                  {version.document_sha256 ? (
                    <div className="swl-version-hash" title={version.document_sha256}>
                      Integrity hash (SHA-256): {version.document_sha256}
                    </div>
                  ) : null}
                </div>
              </li>
            ))}
          </ol>
        </>
      )}

      {dialog === "amend" && (
        <Dialog title="Create contract amendment" submitLabel="Create amendment" onClose={close} onSubmit={submitAmend} busy={action.busy} error={action.error} submitDisabled={amendInvalid} wide>
          <Notice>The amendment is created as the next draft version. Existing signed versions stay unchanged.</Notice>
          <div className="sw-form-group">
            <label htmlFor="am-reason">Reason for amendment *</label>
            <textarea id="am-reason" className="sw-form-textarea" value={amend.reason} onChange={(e) => setAmend({ ...amend, reason: e.target.value })} required />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="am-cost">Additional cost ({contract.currency})</label>
              <input id="am-cost" className="sw-form-input" type="number" min="0" step="0.01" value={amend.cost} onChange={(e) => setAmend({ ...amend, cost: e.target.value })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="am-days">Additional days</label>
              <input id="am-days" className="sw-form-input" type="number" min="0" step="1" value={amend.days} onChange={(e) => setAmend({ ...amend, days: e.target.value })} />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="am-url">Amendment document URL</label>
            <input id="am-url" className="sw-form-input" type="url" placeholder="https://" value={amend.url} onChange={(e) => setAmend({ ...amend, url: e.target.value })} />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="am-war">Warranty terms</label>
              <textarea id="am-war" className="sw-form-textarea" value={amend.warranty} onChange={(e) => setAmend({ ...amend, warranty: e.target.value })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="am-sup">Support &amp; maintenance terms</label>
              <textarea id="am-sup" className="sw-form-textarea" value={amend.support} onChange={(e) => setAmend({ ...amend, support: e.target.value })} />
            </div>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="am-ip">IP ownership terms</label>
              <textarea id="am-ip" className="sw-form-textarea" value={amend.ip} onChange={(e) => setAmend({ ...amend, ip: e.target.value })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="am-conf">Confidentiality terms</label>
              <textarea id="am-conf" className="sw-form-textarea" value={amend.confidentiality} onChange={(e) => setAmend({ ...amend, confidentiality: e.target.value })} />
            </div>
          </div>
          <p className="swl-muted">Leave a terms field empty to keep the contract's current terms.</p>
        </Dialog>
      )}

      {dialog === "sign" && (
        <Dialog title="Record contract signature" submitLabel="Record signature" onClose={close} onSubmit={submitSign} busy={action.busy} error={action.error} submitDisabled={signInvalid}>
          <Notice>This marks the contract as Signed and stores a tamper-evident hash of its current terms. It cannot be undone from this screen.</Notice>
          <div className="sw-form-group">
            <label htmlFor="sg-name">Signer name *</label>
            <input id="sg-name" className="sw-form-input" minLength={2} maxLength={180} value={sign.name} onChange={(e) => setSign({ ...sign, name: e.target.value })} required />
          </div>
          <div className="sw-form-group">
            <label htmlFor="sg-ref">Signer reference</label>
            <input id="sg-ref" className="sw-form-input" maxLength={255} placeholder="Email, title or ID" value={sign.reference} onChange={(e) => setSign({ ...sign, reference: e.target.value })} />
          </div>
          <div className="sw-form-group">
            <label htmlFor="sg-url">Signed document URL</label>
            <input id="sg-url" className="sw-form-input" type="url" placeholder="https://" value={sign.url} onChange={(e) => setSign({ ...sign, url: e.target.value })} />
          </div>
          <div className="sw-form-group">
            <label htmlFor="sg-consent-text">Consent statement</label>
            <textarea id="sg-consent-text" className="sw-form-textarea" value={sign.consentText} onChange={(e) => setSign({ ...sign, consentText: e.target.value })} />
          </div>
          <label className="swl-checkbox">
            <input type="checkbox" checked={sign.consent} onChange={(e) => setSign({ ...sign, consent: e.target.checked })} />
            <span>The signer has explicitly accepted the statement above. *</span>
          </label>
        </Dialog>
      )}

      {dialog === "renew" && (
        <Dialog title="Renew contract" submitLabel="Create renewal" onClose={close} onSubmit={submitRenew} busy={action.busy} error={action.error} submitDisabled={renewInvalid} wide>
          <Notice>A new draft contract and an accepted renewal estimate are created. The original contract is not changed.</Notice>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="rn-start">New start date *</label>
              <input id="rn-start" className="sw-form-input" type="date" value={renew.start} onChange={(e) => setRenew({ ...renew, start: e.target.value })} required />
            </div>
            <div className="sw-form-group">
              <label htmlFor="rn-end">New end date *</label>
              <input id="rn-end" className="sw-form-input" type="date" min={renew.start || undefined} value={renew.end} onChange={(e) => setRenew({ ...renew, end: e.target.value })} required />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="rn-value">New contract value ({contract.currency}) *</label>
            <input id="rn-value" className="sw-form-input" type="number" min="0.01" step="0.01" value={renew.value} onChange={(e) => setRenew({ ...renew, value: e.target.value })} required />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="rn-war">Warranty terms</label>
              <textarea id="rn-war" className="sw-form-textarea" value={renew.warranty} onChange={(e) => setRenew({ ...renew, warranty: e.target.value })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="rn-sup">Support &amp; maintenance terms</label>
              <textarea id="rn-sup" className="sw-form-textarea" value={renew.support} onChange={(e) => setRenew({ ...renew, support: e.target.value })} />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="rn-notes">Notes</label>
            <textarea id="rn-notes" className="sw-form-textarea" value={renew.notes} onChange={(e) => setRenew({ ...renew, notes: e.target.value })} />
          </div>
        </Dialog>
      )}

      {dialog === "terminate" && (
        <Dialog title="Terminate contract" submitLabel="Terminate contract" onClose={close} onSubmit={submitTerminate} busy={action.busy} error={action.error} submitDisabled={terminateInvalid}>
          <Notice tone="warn">
            Terminating {contract.contract_number} sets its status to Cancelled and cannot be reversed from this screen. Check that this is the
            right contract before continuing.
          </Notice>
          <div className="sw-form-group">
            <label htmlFor="tm-date">Termination date *</label>
            <input id="tm-date" className="sw-form-input" type="date" value={terminate.date} onChange={(e) => setTerminate({ ...terminate, date: e.target.value })} required />
          </div>
          <div className="sw-form-group">
            <label htmlFor="tm-reason">Reason * (at least 5 characters)</label>
            <textarea id="tm-reason" className="sw-form-textarea" value={terminate.reason} onChange={(e) => setTerminate({ ...terminate, reason: e.target.value })} required />
            {terminate.reason.trim().length > 0 && terminate.reason.trim().length < 5 && <span className="swl-field-error">Add a little more detail (5 characters minimum).</span>}
          </div>
          <label className="swl-checkbox">
            <input type="checkbox" checked={terminate.confirmed} onChange={(e) => setTerminate({ ...terminate, confirmed: e.target.checked })} />
            <span>
              I confirm that I want to terminate <strong>{contract.contract_number}</strong> ({contract.title}). *
            </span>
          </label>
        </Dialog>
      )}
    </section>
  );
}
