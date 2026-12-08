/**
 * Rules for the Software dashboard's in-memory cache: it must never show another login's data,
 * old data, or data fetched before a write.
 */
const values = new Map<string, string>();
const storage = {
  getItem: (key: string) => values.get(key) ?? null,
  setItem: (key: string, value: string) => void values.set(key, value),
  removeItem: (key: string) => void values.delete(key),
};
Object.assign(globalThis, { sessionStorage: storage, localStorage: storage });

let failures = 0;
function check(label: string, passed: boolean) {
  console.log(`${passed ? "PASS" : "FAIL"}  ${label}`);
  if (!passed) failures += 1;
}

async function run() {
  const { readDashboardList, startDashboardList, clearSoftwareDashboardCache } = await import(
    "../services/softwareDashboardCache"
  );
  const { apiClient } = await import("../services/authService");

  const list = [{ id: "p1" }] as any;
  const call = (method: "get" | "post") =>
    apiClient.request({
      method,
      url: "/x",
      adapter: async (config) => ({ data: {}, status: 200, statusText: "OK", headers: {}, config }),
    });

  startDashboardList("projects").save(list);
  check("nothing is kept without a signed-in session", readDashboardList("projects") === undefined);

  storage.setItem("access_token", "user-a");
  startDashboardList("projects").save(list);
  check("a saved list is read back", readDashboardList("projects") === list);

  await call("get");
  check("a read request keeps it", readDashboardList("projects") === list);

  await call("post");
  check("a write clears it", readDashboardList("projects") === undefined);

  const running = startDashboardList("projects");
  await call("post");
  running.save(list);
  check("a request started before a write is not kept", readDashboardList("projects") === undefined);

  startDashboardList("projects").save(list);
  storage.setItem("access_token", "user-b");
  check("another login never sees it", readDashboardList("projects") === undefined);

  const lateForA = startDashboardList("deals");
  storage.setItem("access_token", "user-c");
  lateForA.save(list);
  check("a late response is not filed under a new login", readDashboardList("deals") === undefined);

  startDashboardList("projects").save(list);
  const realNow = Date.now;
  Date.now = () => realNow() + 5 * 60_000 + 1;
  check("it expires after 5 minutes", readDashboardList("projects") === undefined);
  Date.now = realNow;

  startDashboardList("projects").save(list);
  startDashboardList("projects").forget();
  check("refused access forgets the list", readDashboardList("projects") === undefined);

  startDashboardList("projects").save(list);
  clearSoftwareDashboardCache();
  check("clearing removes everything", readDashboardList("projects") === undefined);

  if (failures) throw new Error(`${failures} check(s) failed`);
}

void run();
