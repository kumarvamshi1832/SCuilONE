import { useEffect, useState } from "react";
import { getGstStates } from "../../services/softwareTaxService";
import type { GstState } from "../../types/softwareTax";
import type { AccountGstFields as Fields } from "../../utils/softwareGst";

interface Props {
  value: Fields;
  disabled?: boolean;
  gstinError?: string;
  stateError?: string;
  onChange: (next: Fields) => void;
}

/** Customer GST details on the account form. Invoices take the place of supply from here. */
export default function AccountGstFields({ value, disabled, gstinError, stateError, onChange }: Props) {
  const [states, setStates] = useState<GstState[]>([]);
  const [loadFailed, setLoadFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getGstStates()
      .then((items) => {
        if (!cancelled) setStates(items);
      })
      .catch(() => {
        if (!cancelled) setLoadFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const changeGstin = (input: string) => {
    const gstin = input.toUpperCase().replace(/\s+/g, "");
    const prefix = gstin.slice(0, 2);
    const matches = states.some((state) => state.code === prefix);
    onChange({
      ...value,
      gstin,
      billing_state_code: matches && !value.billing_state_code ? prefix : value.billing_state_code,
    });
  };

  const differs =
    value.gstin.length >= 2 &&
    value.billing_state_code !== "" &&
    value.gstin.slice(0, 2) !== value.billing_state_code;

  return (
    <div className="crm-subsection">
      <h3 className="crm-subsection-title">GST Details</h3>
      <p className="crm-muted-text crm-subsection-desc">Used on invoices to choose CGST + SGST or IGST.</p>

      <div className="crm-stack">
        <div className="crm-form-grid">
          <div className="crm-field">
            <label htmlFor="account-gstin">Customer GSTIN</label>
            <input
              id="account-gstin"
              value={value.gstin}
              maxLength={15}
              autoComplete="off"
              spellCheck={false}
              placeholder="Leave empty if not registered"
              disabled={disabled}
              className={gstinError ? "input-error" : ""}
              onChange={(event) => changeGstin(event.target.value)}
            />
            {gstinError && <span className="crm-field-error">{gstinError}</span>}
          </div>

          <div className="crm-field">
            <label htmlFor="account-gst-state">GST State (place of supply)</label>
            <select
              id="account-gst-state"
              value={value.billing_state_code}
              disabled={disabled || states.length === 0}
              className={stateError ? "input-error" : ""}
              onChange={(event) => onChange({ ...value, billing_state_code: event.target.value })}
            >
              <option value="">{loadFailed ? "State list unavailable" : "-- Not set --"}</option>
              {states.map((state) => (
                <option key={state.code} value={state.code}>
                  {state.code} — {state.name}
                </option>
              ))}
              {/* Keeps a saved code selected while the list loads or if it fails */}
              {value.billing_state_code && !states.some((s) => s.code === value.billing_state_code) && (
                <option value={value.billing_state_code}>{value.billing_state_code}</option>
              )}
            </select>
            {stateError && <span className="crm-field-error">{stateError}</span>}
            {differs && (
              <span className="crm-muted-text">The GSTIN starts with {value.gstin.slice(0, 2)}. Check the state.</span>
            )}
            {!value.billing_state_code && (
              <span className="crm-muted-text">If not set, invoices treat this customer as being in your state.</span>
            )}
          </div>
        </div>

        <div className="crm-field">
          <label htmlFor="account-gst-zero">Export / SEZ customer (zero-rated, no GST)</label>
          <input
            id="account-gst-zero"
            type="checkbox"
            checked={value.is_export_sez_zero_rated}
            disabled={disabled}
            onChange={(event) => onChange({ ...value, is_export_sez_zero_rated: event.target.checked })}
          />
        </div>
      </div>
    </div>
  );
}
