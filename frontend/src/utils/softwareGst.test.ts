import {
  getAccountGstChanges,
  getEstimateGst,
  getGstBreakdown,
  getGstinError,
  gstStateLabel,
  isSoftwareWorkspace,
  readAccountGst,
} from "./softwareGst";

// Small local helper: the frontend has no Node type definitions.
function assertSame(actual: unknown, expected: unknown) {
  const a = JSON.stringify(actual);
  const e = JSON.stringify(expected);
  if (a !== e) throw new Error(`expected ${e}, got ${a}`);
}

assertSame(isSoftwareWorkspace("software-company"), true);
assertSame(isSoftwareWorkspace("real-estate"), false);

assertSame(getGstinError(""), null);
assertSame(getGstinError("36ABCDE1234F1Z5"), null);
assertSame(getGstinError("36ABC") === null, false);

const blank = readAccountGst(null);
assertSame(blank, { gstin: "", billing_state_code: "", is_export_sez_zero_rated: false });

// A new account sends only what was filled in
assertSame(getAccountGstChanges(blank), {});
assertSame(getAccountGstChanges({ ...blank, billing_state_code: "29" }), { billing_state_code: "29" });

// An edit sends only what changed; an emptied box clears the value
const saved = { gstin: "36ABCDE1234F1Z5", billing_state_code: "36", is_export_sez_zero_rated: true };
assertSame(getAccountGstChanges(readAccountGst(saved), saved), {});
assertSame(getAccountGstChanges({ ...readAccountGst(saved), gstin: "", is_export_sez_zero_rated: false }, saved), {
  gstin: null,
  is_export_sez_zero_rated: false,
});

assertSame(gstStateLabel("36", [{ code: "36", name: "Telangana" }]), "36 — Telangana");
assertSame(gstStateLabel("36", []), "36");
assertSame(gstStateLabel(null, []), "—");

// Server amounts are shown as stored (they may arrive as strings)
assertSame(getGstBreakdown({ tax_regime: "CGST_SGST", cgst_amount: "90.00", sgst_amount: "90.00" })?.rows, [
  { label: "CGST", amount: 90 },
  { label: "SGST", amount: 90 },
]);
assertSame(getGstBreakdown({ tax_regime: "IGST", igst_amount: "180.00" })?.rows, [{ label: "IGST", amount: 180 }]);
assertSame(getGstBreakdown({ tax_regime: "ZERO_RATED" })?.rows, []);
assertSame(getGstBreakdown({ tax_regime: null }), null);

// Estimates: the rate comes from the saved settings, never from the screen
const profile = { state_code: "36", default_gst_rate: "18.00" };
const states = [{ code: "36", name: "Telangana" }, { code: "29", name: "Karnataka" }];
assertSame(getEstimateGst({ profile: undefined, states }), { rate: null, message: null });
assertSame(getEstimateGst({ profile: null, states }).rate, null);
assertSame(getEstimateGst({ profile, states }).rate, 18);
assertSame(getEstimateGst({ profile, account: { billing_state_code: "36" }, states }).message?.endsWith("CGST + SGST."), true);
assertSame(getEstimateGst({ profile, account: { billing_state_code: "29" }, states }).message?.endsWith("IGST."), true);
assertSame(getEstimateGst({ profile, account: {}, states }).message?.includes("no state code"), true);
assertSame(getEstimateGst({ profile, account: { is_export_sez_zero_rated: true }, states }).rate, 0);

console.log("softwareGst tests passed");
