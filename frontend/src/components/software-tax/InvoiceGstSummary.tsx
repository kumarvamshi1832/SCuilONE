import { useEffect, useState } from "react";
import { getGstStates } from "../../services/softwareTaxService";
import type { SoftwareInvoice } from "../../types/softwareInvoice";
import type { GstState } from "../../types/softwareTax";
import { getGstBreakdown, gstStateLabel } from "../../utils/softwareGst";

interface Props {
  invoice: SoftwareInvoice;
  formatAmount: (amount: number, currency: string) => string;
}

const labelStyle = { fontSize: "0.75rem", color: "#64748b", fontWeight: 600 };
const valueStyle = { fontWeight: 600, marginTop: "2px" };
const gridStyle = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))",
  gap: "10px",
  marginTop: "10px",
};

/** The GST the server stored on this invoice. Nothing is calculated here. */
export default function InvoiceGstSummary({ invoice, formatAmount }: Props) {
  const [states, setStates] = useState<GstState[]>([]);

  useEffect(() => {
    let cancelled = false;
    getGstStates()
      .then((items) => {
        if (!cancelled) setStates(items);
      })
      .catch(() => {
        // The state code is shown without its name.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const breakdown = getGstBreakdown(invoice);
  const money = (amount: number | string) => formatAmount(Number(amount || 0), invoice.currency);

  const figures: [string, string][] = [
    ["Taxable amount", money(invoice.subtotal)],
    ...(breakdown?.rows ?? []).map((row): [string, string] => [row.label, money(row.amount)]),
    ["Total tax", money(invoice.tax_total)],
    ["Invoice total", money(invoice.total_amount)],
  ];
  const parties: [string, string][] = breakdown
    ? [
        ["Supplier GSTIN", invoice.supplier_gstin || "—"],
        ["Customer GSTIN", invoice.customer_gstin || "—"],
        ["Place of supply", gstStateLabel(invoice.place_of_supply, states)],
      ]
    : [];

  return (
    <section aria-label="GST breakdown" style={{ marginBottom: "20px" }}>
      <h4 style={{ margin: "0 0 8px 0" }}>GST Breakdown{breakdown ? ` — ${breakdown.label}` : ""}</h4>
      {!breakdown && (
        <p style={{ margin: "0 0 8px 0", fontSize: "0.82rem", color: "#64748b" }}>
          No CGST / SGST / IGST split was saved for this invoice.
        </p>
      )}
      {/* Registration details and money are kept in separate rows */}
      {[parties, figures].map(
        (group, index) =>
          group.length > 0 && (
            <div key={index} style={gridStyle}>
              {group.map(([label, value]) => (
                <div key={label}>
                  <div style={labelStyle}>{label}</div>
                  <div style={valueStyle}>{value}</div>
                </div>
              ))}
            </div>
          )
      )}
    </section>
  );
}
