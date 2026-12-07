function assertEqual<T>(actual: T, expected: T, msg?: string): void {
  if (actual !== expected) {
    throw new Error(
      `Assertion failed: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}. ${msg || ""}`
    );
  }
}

class MemoryStorage implements Storage {
  private store = new Map<string, string>();
  get length(): number {
    return this.store.size;
  }
  clear(): void {
    this.store.clear();
  }
  getItem(key: string): string | null {
    return this.store.has(key) ? this.store.get(key)! : null;
  }
  key(index: number): string | null {
    return Array.from(this.store.keys())[index] ?? null;
  }
  removeItem(key: string): void {
    this.store.delete(key);
  }
  setItem(key: string, value: string): void {
    this.store.set(key, String(value));
  }
}

const tab1Session = new MemoryStorage();
const tab2Session = new MemoryStorage();
const sharedLocal = new MemoryStorage();

let activeSessionStorage: Storage = tab1Session;
const sessionStorageProxy: Storage = {
  get length() {
    return activeSessionStorage.length;
  },
  clear() {
    activeSessionStorage.clear();
  },
  getItem(key: string) {
    return activeSessionStorage.getItem(key);
  },
  key(index: number) {
    return activeSessionStorage.key(index);
  },
  removeItem(key: string) {
    activeSessionStorage.removeItem(key);
  },
  setItem(key: string, value: string) {
    activeSessionStorage.setItem(key, value);
  },
};

(globalThis as any).sessionStorage = sessionStorageProxy;
(globalThis as any).localStorage = sharedLocal;
(globalThis as any).window = {
  location: { pathname: "/agency/dashboard", href: "" },
  dispatchEvent: () => true,
};

async function runCrossTabTests() {
  const axiosModule = await import("axios");
  const axios = axiosModule.default;
  const { apiClient } = await import("./authService");
  const {
    completeAuthenticatedLogin,
    invalidateVerifiedSessionCache,
    signOutAndRedirect,
    verifyExistingSession,
  } = await import("./authSession");
  const {
    AGENCY_ACCESS_TOKEN_KEY,
    agencyApiClient,
    agencyLogout,
    getAgencyAccessToken,
    getCachedAgencyActorMe,
    hasDedicatedAgencyToken,
    hasPaidAgencyCrmSession,
    hasSessionScopedAgencyAuth,
    setAgencyAuthSession,
  } = await import("./agencyAuthService");

  const recordedAuthHeaders: Array<{ url: string; auth: string }> = [];
  const revokedRefreshTokens: string[] = [];
  let paidRefreshCount = 0;
  let forceNextPaid401 = false;

  const getHeader = (config: any, name: string): string => {
    if (!config?.headers) return "";
    if (typeof config.headers.get === "function") {
      return String(config.headers.get(name) || "");
    }
    return String(config.headers[name] || config.headers[name.toLowerCase()] || "");
  };

  const mockAdapter = async (config: any) => {
    const url = String(config.url || "");
    const auth = getHeader(config, "Authorization");
    recordedAuthHeaders.push({ url, auth });

    if (url.includes("/api/v1/auth/logout")) {
      const payload = typeof config.data === "string" ? JSON.parse(config.data) : config.data;
      if (payload?.refresh_token) revokedRefreshTokens.push(payload.refresh_token);
      return { data: { message: "Logged out successfully." }, status: 200, statusText: "OK", headers: {}, config };
    }

    if (url.includes("/api/v1/auth/refresh")) {
      paidRefreshCount += 1;
      const payload = typeof config.data === "string" ? JSON.parse(config.data) : config.data;
      if (payload?.refresh_token === "paid-rt-1") {
        return {
          data: { access_token: "paid-crm-jwt-refreshed", refresh_token: "paid-rt-2" },
          status: 200,
          statusText: "OK",
          headers: {},
          config,
        };
      }
      throw Object.assign(new Error("Invalid refresh"), { response: { status: 401, data: { detail: "Invalid" } }, config });
    }

    if (url.includes("/api/v1/auth/me")) {
      if (auth === "Bearer paid-crm-jwt-1" || auth === "Bearer paid-crm-jwt-refreshed") {
        return {
          data: {
            user: {
              user_id: "u-paid-1",
              tenant_id: "t-paid-1",
              role: "Tenant Owner",
              email: "paid@agency.test",
              full_name: "Paid Owner",
              must_change_password: false,
            },
          },
          status: 200,
          statusText: "OK",
          headers: {},
          config,
        };
      }
      throw Object.assign(new Error("401"), { response: { status: 401 }, config });
    }

    if (url.includes("/api/v1/subscription/billing-profile")) {
      return {
        data: { tenant_id: "t-paid-1", company_name: "Paid Brokerage Co", industry: "Real Estate" },
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      };
    }

    if (url.includes("/api/v1/real-estate/business-profile")) {
      return {
        data: {
          tenant_id: "t-paid-1",
          tenant_name: "Paid Brokerage Co",
          industry: "Real Estate",
          business_type: "real_estate_agency",
          dashboard_type: "real_estate_agency",
          agency_id: "ag-paid-1",
          agency_code: "AGN-PAID-1",
          profile: null,
        },
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      };
    }

    if (url.includes("/api/v1/agency-auth/me")) {
      if (auth === "Bearer paid-crm-jwt-1" || auth === "Bearer paid-crm-jwt-refreshed") {
        return {
          data: {
            agency_id: "ag-paid-1",
            agency_code: "AGN-PAID-1",
            display_name: "Paid Brokerage Co",
            operating_mode: "paid_tenant",
            tenant_id: "t-paid-1",
            email: "paid@agency.test",
            role: "agency_owner",
            can_manage_independent_crm: true,
          },
          status: 200,
          statusText: "OK",
          headers: {},
          config,
        };
      }
      if (auth === "Bearer free-agency-jwt-2" || auth === "Bearer free-tab1-jwt") {
        return {
          data: {
            agency_id: "ag-free-2",
            agency_code: "AGN-FREE-2",
            display_name: "Free Collab Partner",
            operating_mode: "free_external",
            tenant_id: null,
            email: "free@agency.test",
            role: "agency_owner",
            can_manage_independent_crm: false,
          },
          status: 200,
          statusText: "OK",
          headers: {},
          config,
        };
      }
      throw Object.assign(new Error("401"), { response: { status: 401 }, config });
    }

    if (url.includes("/api/v1/agency/shared-properties")) {
      if (forceNextPaid401 && auth === "Bearer paid-crm-jwt-1") {
        forceNextPaid401 = false;
        throw Object.assign(new Error("Expired"), { response: { status: 401 }, config });
      }
      return { data: { items: [], total: 0 }, status: 200, statusText: "OK", headers: {}, config };
    }

    return { data: {}, status: 200, statusText: "OK", headers: {}, config };
  };

  axios.defaults.adapter = mockAdapter;
  apiClient.defaults.adapter = mockAdapter;
  agencyApiClient.defaults.adapter = mockAdapter;

  // ── Case 1: Tab 1 Paid Collaboration login -> Tab 2 Free Collaboration login ──
  tab1Session.clear();
  tab2Session.clear();
  sharedLocal.clear();
  invalidateVerifiedSessionCache();

  activeSessionStorage = tab1Session;
  const paidLogin = await completeAuthenticatedLogin({
    access_token: "paid-crm-jwt-1",
    refresh_token: "paid-rt-1",
    token_type: "bearer",
    message: "ok",
  });
  assertEqual(paidLogin.ok, true, "Tab 1 Paid login must succeed");
  assertEqual(sharedLocal.getItem("access_token"), null, "Paid login must not write access_token to shared localStorage");
  assertEqual(tab1Session.getItem("access_token"), "paid-crm-jwt-1");
  assertEqual(hasPaidAgencyCrmSession(), true);
  assertEqual(hasDedicatedAgencyToken(), false);
  assertEqual(getAgencyAccessToken(), "paid-crm-jwt-1");

  // Switch to Tab 2 and log into Free Collaboration
  activeSessionStorage = tab2Session;
  setAgencyAuthSession({
    access_token: "free-agency-jwt-2",
    refresh_token: "free-rt-2",
    refresh_token_expires_at: "2099-01-01T00:00:00Z",
    token_type: "bearer",
    agency: {
      id: "ag-free-2",
      agency_code: "AGN-FREE-2",
      display_name: "Free Collab Partner",
      operating_mode: "free_external",
    },
    member: {
      id: "mem-free-2",
      full_name: "Free Agent",
      email: "free@agency.test",
      role: "agency_owner",
    },
  });

  assertEqual(
    sharedLocal.getItem(AGENCY_ACCESS_TOKEN_KEY),
    null,
    "Free login must store dedicated token in tab sessionStorage, NOT shared localStorage"
  );
  assertEqual(hasDedicatedAgencyToken(), true);
  assertEqual(hasPaidAgencyCrmSession(), false);
  assertEqual(getAgencyAccessToken(), "free-agency-jwt-2");
  assertEqual(getCachedAgencyActorMe()?.operating_mode, "free_external");

  // Switch back to Tab 1 (Paid Collaboration) and simulate refresh / navigation / API call
  activeSessionStorage = tab1Session;
  invalidateVerifiedSessionCache();
  assertEqual(hasPaidAgencyCrmSession(), true, "Tab 1 Paid session must remain active after Tab 2 Free login");
  assertEqual(hasDedicatedAgencyToken(), false, "Tab 1 Paid session must not be shadowed by Tab 2 Free login");
  assertEqual(getAgencyAccessToken(), "paid-crm-jwt-1");
  assertEqual(getCachedAgencyActorMe()?.operating_mode, "paid_tenant");

  const paidReload = await verifyExistingSession({ force: true });
  assertEqual(paidReload.status, "authenticated", "Tab 1 refresh verification must stay authenticated");
  if (paidReload.status === "authenticated") {
    assertEqual(paidReload.session.destination, "/agency/dashboard");
  }

  recordedAuthHeaders.length = 0;
  await agencyApiClient.get("/api/v1/agency/shared-properties");
  assertEqual(recordedAuthHeaders[0]?.auth, "Bearer paid-crm-jwt-1", "Paid Tab 1 API request must use Paid credentials");

  // Verify Tab 2 Free API call uses Free credentials
  activeSessionStorage = tab2Session;
  recordedAuthHeaders.length = 0;
  await agencyApiClient.get("/api/v1/agency/shared-properties");
  assertEqual(recordedAuthHeaders[0]?.auth, "Bearer free-agency-jwt-2", "Free Tab 2 API request must use Free credentials");

  // ── Case 2: Token refresh on Tab 1 Paid does not touch Tab 2 Free ──
  activeSessionStorage = tab1Session;
  forceNextPaid401 = true;
  await agencyApiClient.get("/api/v1/agency/shared-properties");
  assertEqual(paidRefreshCount, 1, "Paid Tab 1 should refresh its expired token");
  assertEqual(tab1Session.getItem("access_token"), "paid-crm-jwt-refreshed");
  activeSessionStorage = tab2Session;
  assertEqual(getAgencyAccessToken(), "free-agency-jwt-2", "Tab 2 Free session must remain untouched after Tab 1 refresh");

  // ── Case 3: Stale localStorage token must never shadow Tab 1 Paid session ──
  sharedLocal.setItem(AGENCY_ACCESS_TOKEN_KEY, "stale-free-token-in-local");
  activeSessionStorage = tab1Session;
  assertEqual(hasPaidAgencyCrmSession(), true, "sessionStorage Paid session must outrank stale localStorage Free token");
  assertEqual(getAgencyAccessToken(), "paid-crm-jwt-refreshed");
  sharedLocal.removeItem(AGENCY_ACCESS_TOKEN_KEY);

  // ── Case 4 (Scenario A): Logout from Free Collaboration in Tab 2 leaves Paid Tab 1 logged in ──
  activeSessionStorage = tab2Session;
  const tab2IsPaidBeforeLogout = hasPaidAgencyCrmSession();
  assertEqual(tab2IsPaidBeforeLogout, false);
  agencyLogout({
    includePaidCrm: tab2IsPaidBeforeLogout,
    scope: hasSessionScopedAgencyAuth() ? "session" : "all",
  });
  assertEqual(getAgencyAccessToken(), null, "Tab 2 Free session must be cleared on Free logout");
  assertEqual(revokedRefreshTokens.length, 0, "Free logout must NOT revoke Tab 1 Paid server session");

  activeSessionStorage = tab1Session;
  assertEqual(hasPaidAgencyCrmSession(), true, "Tab 1 Paid session must stay active after Tab 2 Free logout");
  assertEqual(getAgencyAccessToken(), "paid-crm-jwt-refreshed");

  // ── Case 5 (Scenario B): Reverse login order (Free in Tab 1 -> Paid in Tab 2), then Paid logout in Tab 2 ──
  tab1Session.clear();
  tab2Session.clear();
  sharedLocal.clear();
  invalidateVerifiedSessionCache();

  activeSessionStorage = tab1Session;
  setAgencyAuthSession({
    access_token: "free-tab1-jwt",
    refresh_token: "free-tab1-rt",
    refresh_token_expires_at: "2099-01-01T00:00:00Z",
    token_type: "bearer",
    agency: {
      id: "ag-free-2",
      agency_code: "AGN-FREE-2",
      display_name: "Free Collab Partner",
      operating_mode: "free_external",
    },
    member: {
      id: "mem-free-2",
      full_name: "Free Agent",
      email: "free@agency.test",
      role: "agency_owner",
    },
  });

  activeSessionStorage = tab2Session;
  const paidTab2Login = await completeAuthenticatedLogin({
    access_token: "paid-crm-jwt-1",
    refresh_token: "paid-rt-tab2",
    token_type: "bearer",
    message: "ok",
  });
  assertEqual(paidTab2Login.ok, true);

  // Tab 1 Free must still be intact
  activeSessionStorage = tab1Session;
  assertEqual(hasDedicatedAgencyToken(), true);
  assertEqual(getAgencyAccessToken(), "free-tab1-jwt");

  // Logout from Paid Tab 2
  activeSessionStorage = tab2Session;
  const tab2IsPaid = hasPaidAgencyCrmSession();
  assertEqual(tab2IsPaid, true);
  await signOutAndRedirect();
  agencyLogout({ includePaidCrm: tab2IsPaid, scope: "session" });
  assertEqual(getAgencyAccessToken(), null, "Tab 2 Paid session must be cleared on logout");
  assertEqual(revokedRefreshTokens[0], "paid-rt-tab2", "Only Tab 2 Paid refresh token must be revoked");

  // Tab 1 Free must STILL be active
  activeSessionStorage = tab1Session;
  assertEqual(hasDedicatedAgencyToken(), true, "Tab 1 Free session must survive Tab 2 Paid logout");
  assertEqual(getAgencyAccessToken(), "free-tab1-jwt");

  console.log("=== All Cross-Tab Free & Paid Collaboration Auth Isolation Tests Passed! ===");
}

runCrossTabTests().catch((err) => {
  console.error(err);
  throw err;
});
