import { useEffect, useMemo, useState } from "react";
import { getLookupAccounts as getAccounts } from "../../services/softwareLookupCache";
import { getGstStates, getTaxProfile } from "../../services/softwareTaxService";
import type { Account } from "../../types/account";
import type { GstState, TaxProfile } from "../../types/softwareTax";
import { getEstimateGst, type EstimateGst } from "../../utils/softwareGst";

interface Loaded {
  /** null: not saved yet. undefined: not loaded, or this user may not read it. */
  profile?: TaxProfile | null;
  accounts: Account[];
  states: GstState[];
}

/** The GST rate and note for the estimate being filled in, read from the server each time the form opens. */
export function useEstimateGst(active: boolean, accountId: string | null | undefined): EstimateGst {
  const [loaded, setLoaded] = useState<Loaded>({ accounts: [], states: [] });

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    Promise.all([
      getTaxProfile()
        .then((response) => (response.configured ? response.profile : null))
        .catch(() => undefined),
      getAccounts().catch((): Account[] => []),
      getGstStates().catch((): GstState[] => []),
    ]).then(([profile, accounts, states]) => {
      if (!cancelled) setLoaded({ profile, accounts, states });
    });
    return () => {
      cancelled = true;
    };
  }, [active]);

  return useMemo(
    () =>
      getEstimateGst({
        profile: loaded.profile,
        account: loaded.accounts.find((account) => account.id === accountId),
        states: loaded.states,
      }),
    [loaded, accountId]
  );
}
