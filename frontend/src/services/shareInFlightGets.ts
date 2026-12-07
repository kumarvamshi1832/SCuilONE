import axios, { type AxiosAdapter, type AxiosInstance, type AxiosResponse } from "axios";

/**
 * Lets identical GET requests that are in flight at the same moment share one network call.
 *
 * Several components often ask for the same thing on mount (the profile from the layout and from the page,
 * the activity list for both the summary and the recent-activity widget). Without this each one hits the API.
 *
 * It is deliberately not a cache: nothing is stored once the request settles, so callers never see stale data.
 *  - A follower gets its own deep copy of the response data, so one caller mutating a list cannot affect another.
 *  - If the shared request fails, each follower re-issues its own request, so every caller keeps its normal error
 *    handling (including the 401 / token-refresh interceptors).
 *  - Any non-GET request on the client clears the sharing, so a refresh issued after a write never reuses a response
 *    that was requested before that write.
 *  - Requests with an abort signal, a non-JSON response type or download progress callbacks are never shared.
 */
export function shareInFlightGets(client: AxiosInstance): void {
  const baseAdapter: AxiosAdapter = axios.getAdapter(client.defaults.adapter);
  const inFlight = new Map<string, Promise<AxiosResponse>>();

  client.defaults.adapter = (config) => {
    const method = (config.method || "get").toLowerCase();

    if (method !== "get") {
      inFlight.clear();
      return baseAdapter(config);
    }

    const shareable =
      !config.signal &&
      !config.onDownloadProgress &&
      (!config.responseType || config.responseType === "json");
    if (!shareable) {
      return baseAdapter(config);
    }

    const key = `${client.getUri(config)}|${JSON.stringify(config.headers?.toJSON?.() ?? config.headers ?? {})}`;
    const existing = inFlight.get(key);
    if (existing) {
      return existing.then(
        (response) => ({
          ...response,
          config,
          data: response.data === undefined ? response.data : structuredClone(response.data),
        }),
        () => baseAdapter(config)
      );
    }

    const request = baseAdapter(config);
    inFlight.set(key, request);
    const release = () => {
      if (inFlight.get(key) === request) inFlight.delete(key);
    };
    request.then(release, release);
    return request;
  };
}
