import { useState } from "react";
import { EmptyState, LoadingRows, Notice, useLoad } from "../../components/software-delivery/lifecycleShared";
import { Forbidden, LoadError, Toast, useToast } from "../../components/software-growth/growthShared";
import TaxProfileForm from "../../components/software-tax/TaxProfileForm";
import { getGstStates, getTaxProfile } from "../../services/softwareTaxService";
import type { TaxProfile } from "../../types/softwareTax";
import { canManageIndustryConfig } from "../../utils/industryAccess";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import { formatServerDateTime } from "../../utils/serverDate";

/** The tenant's India GST profile. Backend: /api/v1/software-tax. */
export default function SoftwareTaxSettings() {
  const canView = hasFeaturePermission("software_invoice.view");
  // Saving needs industry_config.update, the same grant the Industry & Module Settings screen checks.
  const canEdit = canManageIndustryConfig();
  const profileState = useLoad(getTaxProfile, [], canView);
  const states = useLoad(getGstStates, [], canView);
  const [saved, setSaved] = useState<TaxProfile | null>(null);
  const { toast, show, dismiss } = useToast();

  if (!canView) return <Forbidden>Your role does not include access to GST settings.</Forbidden>;

  const profile = saved ?? profileState.data?.profile ?? null;

  return (
    <div className="sw-module-page">
      <div className="sw-module-header">
        <div className="sw-module-title-box">
          <h1>GST &amp; Tax Settings</h1>
          <p>Your organization's India GST registration and the defaults used for software billing.</p>
        </div>
      </div>

      {profileState.error ? (
        <LoadError message={profileState.error} forbidden={profileState.forbidden} onRetry={profileState.reload} />
      ) : profileState.loading || states.loading ? (
        <LoadingRows />
      ) : (
        <>
          {states.error && <LoadError message={states.error} forbidden={states.forbidden} onRetry={states.reload} />}
          {profile?.compliance_note && <Notice>{profile.compliance_note}</Notice>}
          <section className="swl-panel" aria-labelledby="tax-profile">
            <div className="swl-panel-head">
              <div>
                <h3 id="tax-profile">Tax profile</h3>
                <p>{profile ? `Last updated ${formatServerDateTime(profile.updated_at)}` : "Not configured yet."}</p>
              </div>
            </div>
            {canEdit ? (
              <TaxProfileForm
                key={profile?.updated_at ?? "new"}
                profile={profile}
                states={states.data ?? []}
                onSaved={(next) => {
                  setSaved(next);
                  show("Tax profile saved.");
                }}
              />
            ) : profile ? (
              <dl className="swl-kv">
                <div><dt>Legal name</dt><dd>{profile.legal_name}</dd></div>
                <div><dt>GSTIN</dt><dd>{profile.gstin}</dd></div>
                <div><dt>Registration state</dt><dd>{profile.state_code}{profile.state_name ? ` — ${profile.state_name}` : ""}</dd></div>
                <div><dt>Default SAC code</dt><dd>{profile.default_sac_code || "—"}</dd></div>
                <div><dt>Default GST rate</dt><dd>{profile.default_gst_rate}%</dd></div>
                <div><dt>Registered address</dt><dd style={{ whiteSpace: "pre-wrap" }}>{profile.registered_address || "—"}</dd></div>
              </dl>
            ) : (
              <EmptyState title="No tax profile">A Tenant Owner or Tenant Admin can set it up.</EmptyState>
            )}
            {!canEdit && profile && <p className="swl-muted">Only a Tenant Owner or Tenant Admin can change these details.</p>}
          </section>
        </>
      )}

      <Toast toast={toast} onDismiss={dismiss} />
    </div>
  );
}
