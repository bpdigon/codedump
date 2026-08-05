/**
 * A07:2025 Authentication Failures — Angular token handling.
 *
 * Flow: OIDC Authorization Code + PKCE via a certified library
 * (angular-auth-oidc-client, oidc-client-ts, or auth0/angular). Never
 * implement the protocol by hand, and never use the deprecated implicit flow.
 *
 * Storage hierarchy (best → worst):
 *   1. BFF pattern — tokens never reach the browser; the SPA talks to its
 *      own backend which holds tokens server-side and sets an HttpOnly,
 *      Secure, SameSite=Strict session cookie. XSS cannot steal what the
 *      browser never has. (OAuth 2.0 for Browser-Based Apps, IETF BCP draft.)
 *   2. In-memory only (a service field, as below) + short token lifetime +
 *      refresh over HttpOnly cookie. Survives XSS exfil of storage, not a
 *      full XSS compromise (nothing does).
 *   3. sessionStorage — page-lifetime persistence, still XSS-readable.
 *   4. localStorage — persistent AND XSS-readable. Avoid for tokens.
 */
import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject, Injectable, signal } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, throwError } from 'rxjs';

@Injectable({ providedIn: 'root' })
export class TokenStore {
  // In-memory only — deliberately not mirrored to Web Storage.
  private readonly accessToken = signal<string | null>(null);

  set(token: string | null): void {
    this.accessToken.set(token);
  }
  get(): string | null {
    return this.accessToken();
  }
}

/** Attaches the bearer token to API calls — and ONLY to our API. */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const store = inject(TokenStore);
  const router = inject(Router);
  const token = store.get();

  // Scope check: never leak the token to third-party hosts a component
  // happens to call (analytics, maps, CDNs).
  const isApiCall = req.url.startsWith('https://api.example.com/');

  const authedReq =
    token && isApiCall
      ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } })
      : req;

  return next(authedReq).pipe(
    catchError((err: HttpErrorResponse) => {
      if (err.status === 401 && isApiCall) {
        // Token expired/revoked: drop local state and re-enter the OIDC
        // flow. Do NOT retry-loop — one redirect, with the return URL.
        store.set(null);
        void router.navigate(['/login'], {
          queryParams: { returnUrl: router.url },
        });
      }
      return throwError(() => err);
    })
  );
};

/*
 * Registration:
 *   provideHttpClient(withInterceptors([authInterceptor]))
 *
 * Companion rules:
 * - Logout = revoke server-side (end_session / token revocation endpoint),
 *   then clear memory. Clearing the client alone leaves the grant valid.
 * - Never put tokens in URLs (history, referrer, and proxy logs capture them).
 * - CSRF: bearer-token APIs are CSRF-immune (the browser won't auto-attach
 *   the header), but the moment you switch to the cookie/BFF pattern you need
 *   antiforgery — SameSite plus ASP.NET Core's antiforgery token validation.
 */
