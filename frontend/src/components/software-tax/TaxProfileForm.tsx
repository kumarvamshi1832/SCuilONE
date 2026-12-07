import { useState } from "react";
import { saveTaxProfile } from "../../services/softwareTaxService";
import type { GstState, TaxProfile } from "../../types/softwareTax";
import { blankToNull, useAction } from "../software-delivery/lifecycleShared";
import GstStateSelector from "./GstStateSelector";

interface Props {
  profile: TaxProfile | null;
  states: GstState[];
  onSaved: (profile: TaxProfile) => void;
}

/** Shape check only; the server also verifies the GSTIN's check character. */
const GSTIN_FORMAT = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

export default function TaxProfileForm({ profile, states, onSaved }: Props) {
  const [legalName, setLegalName] = useState(profile?.legal_name ?? "");
  const [gstin, setGstin] = useState(profile?.gstin ?? "");
  const [stateCode, setStateCode] = useState(profile?.state_code ?? "");
  const [address, setAddress] = useState(profile?.registered_address ?? "");
  // "998314" and 18 are the API's own defaults for a new profile.
  const [sac, setSac] = useState(profile ? profile.default_sac_code ?? "" : "998314");
  const [rate, setRate] = useState(profile?.default_gst_rate ?? "18.00");
  const action = useAction();

  const changeGstin = (value: string) => {
    const next = value.toUpperCase().replace(/\s+/g, "");
    setGstin(next);
    const prefix = next.slice(0, 2);
    if (prefix.length === 2 && states.some((s) => s.code === prefix)) setStateCode(prefix);
  };

  const mismatch = gstin.length >= 2 && stateCode !== "" && gstin.slice(0, 2) !== stateCode;

  const submit = () => {
    if (legalName.trim().length < 2) {
      action.setError("Enter the registered legal name.");
      return;
    }
    if (!GSTIN_FORMAT.test(gstin)) {
      action.setError("Enter a 15-character GSTIN: state code, PAN, entity number, Z and check character.");
      return;
    }
    if (!stateCode) {
      action.setError("Select the registration state.");
      return;
    }
    if (mismatch) {
      action.setError("The first two digits of the GSTIN must match the selected state code.");
      return;
    }
    const numericRate = Number(rate);
    if (rate.trim() === "" || !Number.isFinite(numericRate) || numericRate < 0 || numericRate > 100) {
      action.setError("The GST rate must be between 0 and 100.");
      return;
    }
    void action.run(
      () =>
        saveTaxProfile({
          legal_name: legalName.trim(),
          gstin,
          state_code: stateCode,
          registered_address: blankToNull(address),
          default_sac_code: blankToNull(sac),
          default_gst_rate: numericRate.toFixed(2),
        }),
      (saved) => {
        if (saved.profile) onSaved(saved.profile);
      }
    );
  };

  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      {action.error && <div className="sw-error-banner" role="alert">{action.error}</div>}
      <div className="swl-form-grid">
        <div className="sw-form-group">
          <label htmlFor="tax-name">Legal name *</label>
          <input id="tax-name" className="sw-form-input" value={legalName} maxLength={200} onChange={(e) => setLegalName(e.target.value)} />
        </div>
        <div className="sw-form-group">
          <label htmlFor="tax-gstin">GSTIN *</label>
          <input id="tax-gstin" className="sw-form-input" value={gstin} maxLength={15} autoComplete="off" spellCheck={false} onChange={(e) => changeGstin(e.target.value)} />
        </div>
        <div className="sw-form-group">
          <label htmlFor="tax-state">Registration state *</label>
          <GstStateSelector id="tax-state" states={states} value={stateCode} onChange={setStateCode} />
          {mismatch && <span className="swl-field-error">Does not match the GSTIN prefix {gstin.slice(0, 2)}.</span>}
        </div>
        <div className="sw-form-group">
          <label htmlFor="tax-sac">Default SAC code</label>
          <input id="tax-sac" className="sw-form-input" value={sac} maxLength={20} onChange={(e) => setSac(e.target.value)} />
        </div>
        <div className="sw-form-group">
          <label htmlFor="tax-rate">Default GST rate (%) *</label>
          <input id="tax-rate" type="number" min={0} max={100} step="0.01" className="sw-form-input" value={rate} onChange={(e) => setRate(e.target.value)} />
        </div>
      </div>
      <div className="sw-form-group" style={{ margin: "14px 0" }}>
        <label htmlFor="tax-address">Registered address</label>
        <textarea id="tax-address" className="sw-form-textarea" rows={3} value={address} maxLength={1000} onChange={(e) => setAddress(e.target.value)} />
      </div>
      <button type="submit" className="sw-btn-primary" disabled={action.busy}>
        {action.busy ? "Saving…" : profile ? "Save changes" : "Save tax profile"}
      </button>
    </form>
  );
}
