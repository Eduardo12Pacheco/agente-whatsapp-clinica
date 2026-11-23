/**
 * CSP note: the server sends `style-src 'self'` (D34) and it is not loosened.
 * Radix `react-remove-scroll` injects a `<style>` element that Chromium blocks;
 * the only effect is losing the body scroll lock, so exactly that message is
 * ignored.
 *
 * Auth note: Chromium logs a resource error for every non-2xx response. The
 * login screen intentionally receives 401 for `/auth/me` and for a wrong
 * password, so only those two expected 401 responses are ignored (the URL is
 * checked, any other 4xx/5xx still fails the test).
 */
const IGNORED_CSP_STYLE =
  /^(?:Refused to apply inline style because it violates the following Content Security Policy directive: "style-src 'self'"|Applying inline style violates the following Content Security Policy directive 'style-src 'self''\.)/;
const EXPECTED_AUTH_401 =
  /^Failed to load resource: the server responded with a status of 401 \(Unauthorized\)$/;

export function isIgnoredConsoleError(message: string, url = ""): boolean {
  if (IGNORED_CSP_STYLE.test(message)) return true;
  return EXPECTED_AUTH_401.test(message) && /\/api\/v1\/auth\/(me|login)$/.test(url);
}
