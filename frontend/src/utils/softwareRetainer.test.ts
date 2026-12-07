import {
  getRetainerError,
  getRetainerPayload,
  readRetainerTerms,
  retainerCycleUnit,
} from "./softwareRetainer";
import type { SoftwareRetainerTerms } from "../types/softwareEstimate";

// Small local helpers: the frontend has no Node type definitions.
const assert = {
  equal(actual: unknown, expected: unknown) {
    if (actual !== expected) throw new Error(`expected ${String(expected)}, got ${String(actual)}`);
  },
  deepEqual(actual: unknown, expected: unknown) {
    this.equal(JSON.stringify(actual), JSON.stringify(expected));
  },
  match(actual: string, pattern: RegExp) {
    if (!pattern.test(actual)) throw new Error(`"${actual}" does not match ${String(pattern)}`);
  },
};

const filled: SoftwareRetainerTerms = {
  retainer_amount: 50000,
  billing_cycle: "Quarterly",
  included_hours: 40,
  overage_hourly_rate: 1500,
  unused_hours_policy: "Carry Forward",
};

assert.equal(retainerCycleUnit(null), "month");
assert.equal(retainerCycleUnit("Monthly"), "month");
assert.equal(retainerCycleUnit("Quarterly"), "quarter");
assert.equal(retainerCycleUnit("Annual"), "year");

assert.equal(getRetainerError(filled), null);
assert.equal(getRetainerError({ ...filled, included_hours: null, overage_hourly_rate: null }), null);
assert.equal(getRetainerError({ ...filled, included_hours: 0 }), null);
assert.match(getRetainerError({ ...filled, retainer_amount: null })!, /Retainer fee is required/);
assert.match(getRetainerError({ ...filled, retainer_amount: 0 })!, /Retainer fee is required/);
assert.match(getRetainerError({ ...filled, included_hours: -1 })!, /Included hours/);
assert.match(getRetainerError({ ...filled, overage_hourly_rate: 0 })!, /Extra hour rate/);

// A retainer estimate keeps its terms
assert.deepEqual(getRetainerPayload("Monthly Retainer", filled), filled);

// Other billing types must clear every retainer field
for (const type of ["Fixed Price", "Time & Material"] as const) {
  assert.deepEqual(getRetainerPayload(type, filled), {
    retainer_amount: null,
    billing_cycle: null,
    included_hours: null,
    overage_hourly_rate: null,
    unused_hours_policy: null,
  });
}

// Defaults for a new form, and string amounts from the API
assert.deepEqual(readRetainerTerms({}), {
  retainer_amount: null,
  billing_cycle: "Monthly",
  included_hours: null,
  overage_hourly_rate: null,
  unused_hours_policy: "Expire",
});
assert.equal(readRetainerTerms({ retainer_amount: "50000.00" as unknown as number }).retainer_amount, 50000);

console.log("softwareRetainer tests passed");
