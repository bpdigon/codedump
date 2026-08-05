/**
 * A09:2025 Security Logging and Alerting Failures — client-side telemetry.
 *
 * Perspective matters: the browser is attacker territory, so client reports
 * are TELEMETRY (leading indicators, debugging), never the security log of
 * record — an attacker simply doesn't send them. The authoritative security
 * log lives server-side (see ../dotnet/SecurityEventLogging.cs).
 *
 * Still worth shipping: CSP violation reports (early warning of injection
 * attempts or a compromised third-party script) and unexpected runtime
 * errors (a spike can indicate an exploit being probed).
 */
import { ErrorHandler, Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';

@Injectable()
export class ReportingErrorHandler implements ErrorHandler {
  private http = inject(HttpClient);

  handleError(error: unknown): void {
    const err = error instanceof Error ? error : new Error(String(error));

    // Strip anything resembling sensitive material before it leaves the
    // device: tokens in URLs, query strings, emails in messages.
    const report = {
      message: scrub(err.message).slice(0, 500),
      // Stack traces reference minified bundles — fine to send; symbolicate
      // server-side with the (privately held) sourcemaps. See A02.
      stack: err.stack ? scrub(err.stack).slice(0, 4000) : undefined,
      url: scrub(location.pathname), // path only — never query/fragment
      ts: new Date().toISOString(),
    };

    // Fire-and-forget; sendBeacon survives page unload. The /client-reports
    // endpoint is rate-limited (A06) and treats the body as untrusted input
    // (A05) — client reports are attacker-writable by definition.
    navigator.sendBeacon?.('/api/client-reports', JSON.stringify(report)) ||
      this.http.post('/api/client-reports', report).subscribe({ error: () => {} });

    console.error(err); // still visible locally for developers
  }
}

function scrub(text: string): string {
  return text
    .replace(/[?#][^\s"']*/g, '')                                  // query strings & fragments
    .replace(/\beyJ[\w-]+\.[\w-]+\.[\w-]+/g, '[jwt]')              // JWT-shaped strings
    .replace(/[\w.+-]+@[\w-]+\.[\w.]+/g, '[email]');               // email addresses
}

/*
 * Registration:
 *   { provide: ErrorHandler, useClass: ReportingErrorHandler }
 *
 * CSP violation reporting (configured in the CSP header, A02):
 *   Content-Security-Policy: ...; report-to csp-endpoint
 *   Reporting-Endpoints: csp-endpoint="https://api.example.com/csp-reports"
 * A trickle of violations = misconfig; a spike on one page = investigate as
 * a possible injection or rogue third-party script.
 */
