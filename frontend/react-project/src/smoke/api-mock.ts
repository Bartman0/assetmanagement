// A stand-in for services/api-request/api-request in the page smoke tests: it answers from
// api-fixtures.json, the GET responses of the e2e backend with the fixed demo data, recorded
// by the browser smoke run (e2e/, RECORD_API=1, then e2e/make-jest-fixtures.mjs).
import fixtures from "./api-fixtures.json";

interface Fixture {
  status: number;
  body: unknown;
}

const table = fixtures as { [key: string]: Fixture };

export const apiState = {
  /** Requests not answered yet. */
  pending: 0,
  /** Requests without a fixture, answered as an HTTP 404 would be. */
  unmatched: new Set<string>(),
};

/** "GET api/v1/x/?a=1&b=2": the path without a leading slash and the query sorted. */
export function fixtureKey(method: string, url: string, params?: { [key: string]: any }): string {
  const parsed = new URL(url.replace(/^\/+/, ""), "http://api.invalid/");
  Object.entries(params || {}).forEach(([key, value]) => {
    if (value === null || value === undefined) return;
    if (Array.isArray(value)) value.forEach((v) => parsed.searchParams.append(`${key}[]`, String(v)));
    else parsed.searchParams.append(key, String(value));
  });
  parsed.searchParams.sort();
  const query = parsed.searchParams.toString();
  return `${method.toUpperCase()} ${parsed.pathname.replace(/^\//, "")}${query ? `?${query}` : ""}`;
}

/** Same signature and result shape as initApiRequest (resolved response, or the error object it throws). */
export function mockApiRequest(
  apiDetails: { controllerName: string },
  _requestData: unknown,
  requestMethod: string,
  params?: { [key: string]: any }
): Promise<any> {
  const key = fixtureKey(requestMethod || "GET", apiDetails.controllerName, params);
  const fixture = table[key];
  if (!fixture) apiState.unmatched.add(key);
  apiState.pending += 1;
  return new Promise((resolve, reject) => {
    setTimeout(() => {
      apiState.pending -= 1;
      if (fixture && fixture.status < 400) {
        resolve({ data: fixture.body, status: fixture.status, statusText: "OK", headers: {}, config: {} });
      } else {
        reject({
          message: "Request failed",
          data: fixture ? fixture.body : null,
          // manageErrorResponse in api-request.ts gives every failed request status 400 (only a
          // timeout keeps its code), so the app always sees 400.
          status: 400,
          noconnection: false,
          config: {},
          isAxiosError: true,
        });
      }
    }, 0);
  });
}
