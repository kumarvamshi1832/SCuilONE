/**
 * The actual buyer's details on an agency Sale booking request.
 *
 * Pre-filled from the selected client lead and editable. These are the buyer's own details,
 * never the agency's: the company uses them to add the buyer to its Contacts on approval.
 */
import type { CSSProperties } from "react";

export interface BuyerDetails {
  name: string;
  email: string;
  phone: string;
  altPhone: string;
  address: string;
}

export const EMPTY_BUYER_DETAILS: BuyerDetails = {
  name: "",
  email: "",
  phone: "",
  altPhone: "",
  address: "",
};

export function buyerDetailsFromLead(
  lead: { full_name?: string | null; email?: string | null; phone?: string | null } | undefined
): BuyerDetails {
  return {
    ...EMPTY_BUYER_DETAILS,
    name: lead?.full_name || "",
    email: lead?.email || "",
    phone: lead?.phone || "",
  };
}

const digits = (value: string) => value.replace(/\D/g, "");

/** The first problem with the buyer details, or null when they can be sent. */
export function validateBuyerDetails(
  details: BuyerDetails,
  agencyIdentity?: { emails?: (string | null | undefined)[]; phones?: (string | null | undefined)[] }
): string | null {
  const name = details.name.trim();
  const email = details.email.trim().toLowerCase();
  const phone = details.phone.trim();
  const alt = details.altPhone.trim();
  if (name.length < 2) return "Enter the buyer's full name.";
  if (!phone) return "Enter the buyer's mobile number.";
  if (digits(phone).length < 7 || digits(phone).length > 15) return "Enter a valid buyer mobile number (7 to 15 digits).";
  if (alt && (digits(alt).length < 7 || digits(alt).length > 15)) return "Enter a valid alternative contact number.";
  if (!email) return "Enter the buyer's email address.";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return "Enter a valid buyer email address.";
  const agencyEmails = (agencyIdentity?.emails || []).map((e) => String(e || "").trim().toLowerCase()).filter(Boolean);
  if (agencyEmails.includes(email)) return "That email belongs to your agency. Enter the buyer's own email.";
  const agencyPhones = (agencyIdentity?.phones || []).map((p) => digits(String(p || "")).slice(-10)).filter(Boolean);
  if (agencyPhones.includes(digits(phone).slice(-10))) {
    return "That mobile number belongs to your agency. Enter the buyer's own number.";
  }
  return null;
}

/** API payload fields for the buyer details. */
export function buyerDetailsPayload(details: BuyerDetails) {
  return {
    customer_name: details.name.trim(),
    customer_email: details.email.trim().toLowerCase(),
    customer_phone: details.phone.trim(),
    customer_alt_phone: details.altPhone.trim() || null,
    customer_address: details.address.trim() || null,
  };
}

const inputStyle: CSSProperties = {
  padding: "9px 12px",
  borderRadius: 8,
  background: "var(--ag-input-bg)",
  border: "1px solid var(--ag-border-subtle)",
  color: "var(--ag-text-body)",
  width: "100%",
  boxSizing: "border-box",
};

interface Props {
  value: BuyerDetails;
  onChange: (next: BuyerDetails) => void;
  disabled?: boolean;
}

export default function AgencyBuyerDetailsFields({ value, onChange, disabled }: Props) {
  const set = (key: keyof BuyerDetails) => (e: { target: { value: string } }) =>
    onChange({ ...value, [key]: e.target.value });

  return (
    <fieldset
      style={{
        border: "1px solid var(--ag-border-subtle)",
        borderRadius: 10,
        padding: "12px 12px 4px",
        margin: 0,
        display: "grid",
        gap: 10,
      }}
    >
      <legend style={{ padding: "0 6px", fontSize: "0.8rem", fontWeight: 700, color: "var(--ag-text-body)" }}>
        Buyer details
      </legend>
      <p style={{ margin: 0, fontSize: "0.74rem", color: "var(--ag-text-soft)", lineHeight: 1.45 }}>
        The buyer&apos;s own contact details (not your agency&apos;s). The company adds the buyer to its
        contacts when it approves the booking.
      </p>
      <div className="agency-form-group">
        <label htmlFor="buyer-name">Buyer full name *</label>
        <input id="buyer-name" value={value.name} onChange={set("name")} disabled={disabled} maxLength={150} required style={inputStyle} />
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 10 }}>
        <div className="agency-form-group">
          <label htmlFor="buyer-phone">Mobile number *</label>
          <input
            id="buyer-phone"
            type="tel"
            inputMode="tel"
            value={value.phone}
            onChange={set("phone")}
            disabled={disabled}
            maxLength={30}
            placeholder="+91 98xxx xxxxx"
            required
            style={inputStyle}
          />
        </div>
        <div className="agency-form-group">
          <label htmlFor="buyer-alt-phone">Alternative number</label>
          <input
            id="buyer-alt-phone"
            type="tel"
            inputMode="tel"
            value={value.altPhone}
            onChange={set("altPhone")}
            disabled={disabled}
            maxLength={30}
            placeholder="Optional"
            style={inputStyle}
          />
        </div>
      </div>
      <div className="agency-form-group">
        <label htmlFor="buyer-email">Email address *</label>
        <input
          id="buyer-email"
          type="email"
          value={value.email}
          onChange={set("email")}
          disabled={disabled}
          maxLength={255}
          placeholder="buyer@example.com"
          required
          style={inputStyle}
        />
      </div>
      <div className="agency-form-group">
        <label htmlFor="buyer-address">Address</label>
        <textarea
          id="buyer-address"
          rows={2}
          value={value.address}
          onChange={set("address")}
          disabled={disabled}
          maxLength={1000}
          placeholder="Optional"
          style={inputStyle}
        />
      </div>
    </fieldset>
  );
}
