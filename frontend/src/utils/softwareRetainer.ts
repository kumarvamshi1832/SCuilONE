import type {
  SoftwareBillingCycle,
  SoftwareBillingType,
  SoftwareRetainerTerms,
} from "../types/softwareEstimate";

const CYCLE_UNIT: Record<SoftwareBillingCycle, string> = {
  Monthly: "month",
  Quarterly: "quarter",
  Annual: "year",
};

const MAX_AMOUNT = 999999999999.99;

/** "month", "quarter" or "year" for the chosen billing cycle. */
export function retainerCycleUnit(cycle?: SoftwareBillingCycle | null): string {
  return CYCLE_UNIT[cycle || "Monthly"] || "month";
}

/** First problem with the retainer fields, or null when they can be saved. */
export function getRetainerError(terms: SoftwareRetainerTerms): string | null {
  const fee = terms.retainer_amount;
  if (fee == null || !(fee > 0)) {
    return "Retainer fee is required and must be greater than 0 for Monthly Retainer estimates.";
  }
  if (fee > MAX_AMOUNT) return "Retainer fee exceeds maximum allowed value.";

  const hours = terms.included_hours;
  if (hours != null && !(hours >= 0)) return "Included hours cannot be negative.";

  const extraRate = terms.overage_hourly_rate;
  if (extraRate != null && !(extraRate > 0)) {
    return "Extra hour rate must be greater than 0, or left empty.";
  }
  if (extraRate != null && extraRate > MAX_AMOUNT) {
    return "Extra hour rate exceeds maximum allowed value.";
  }
  return null;
}

/**
 * Retainer fields to send to the API. Other billing types must send nulls,
 * so switching a Draft away from Monthly Retainer clears the old values.
 */
export function getRetainerPayload(
  billingType: SoftwareBillingType,
  terms: SoftwareRetainerTerms
): SoftwareRetainerTerms {
  if (billingType !== "Monthly Retainer") {
    return {
      retainer_amount: null,
      billing_cycle: null,
      included_hours: null,
      overage_hourly_rate: null,
      unused_hours_policy: null,
    };
  }
  return {
    retainer_amount: terms.retainer_amount,
    billing_cycle: terms.billing_cycle || "Monthly",
    included_hours: terms.included_hours,
    overage_hourly_rate: terms.overage_hourly_rate,
    unused_hours_policy: terms.unused_hours_policy || "Expire",
  };
}

/** Reads the retainer fields of a saved estimate (amounts may arrive as strings). */
export function readRetainerTerms(source: Partial<SoftwareRetainerTerms>): SoftwareRetainerTerms {
  const toNumber = (value: number | null | undefined) => (value != null ? Number(value) : null);
  return {
    retainer_amount: toNumber(source.retainer_amount),
    billing_cycle: source.billing_cycle || "Monthly",
    included_hours: toNumber(source.included_hours),
    overage_hourly_rate: toNumber(source.overage_hourly_rate),
    unused_hours_policy: source.unused_hours_policy || "Expire",
  };
}
