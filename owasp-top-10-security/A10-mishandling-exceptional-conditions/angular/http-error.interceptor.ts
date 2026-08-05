/**
 * A10:2025 Mishandling of Exceptional Conditions — Angular HTTP error
 * handling.
 *
 * Client-side goals: coherent behavior on every failure path (no dead
 * screens, no infinite spinners), no rendering of server internals, and no
 * retry storms that turn one backend hiccup into a self-inflicted DoS.
 */
import {
  HttpErrorResponse,
  HttpInterceptorFn,
  HttpRequest,
} from '@angular/common/http';
import { catchError, retry, throwError, timer } from 'rxjs';

/** Shape components receive — never the raw server error body. */
export interface UiError {
  status: number;
  title: string;
  correlationId?: string;
}

export const httpErrorInterceptor: HttpInterceptorFn = (req, next) => {
  return next(req).pipe(
    // Bounded retry with exponential backoff + jitter, and ONLY for
    // idempotent requests on transient failures. Retrying POSTs can
    // duplicate orders; retrying 4xx is pointless by definition.
    retry({
      count: 2,
      delay: (error: HttpErrorResponse, retryCount: number) =>
        isTransient(error) && isIdempotent(req)
          ? timer(2 ** retryCount * 300 + Math.random() * 200)
          : throwError(() => error),
    }),
    // catchError AFTER retry, so mapping doesn't swallow retryable errors.
    // Central mapping happens here; components never parse raw errors.
    catchError((error: HttpErrorResponse) => throwError((): UiError => ({
      status: error.status,
      // Only whitelisted ProblemDetails fields surface to the UI — never
      // `detail`, stacks, or raw bodies (see rules below).
      title: typeof error.error?.title === 'string'
        ? error.error.title
        : 'Something went wrong.',
      correlationId: typeof error.error?.correlationId === 'string'
        ? error.error.correlationId
        : undefined,
    }))),
  );
};

function isTransient(error: HttpErrorResponse): boolean {
  // 0 = network failure/CORS; 502/503/504 = upstream trouble; 429 = back off
  // (honor Retry-After rather than hammering — see A06 rate limiting).
  return [0, 502, 503, 504].includes(error.status);
}

function isIdempotent(req: HttpRequest<unknown>): boolean {
  return ['GET', 'HEAD', 'OPTIONS'].includes(req.method);
}

/**
 * Component-facing rules:
 *
 * 1. Render the server's ProblemDetails `title` + `correlationId` at most:
 *      "Something went wrong (ref: 0HN4V…). Try again or contact support."
 *    Never render `detail`, stack fragments, or raw error bodies — if the
 *    backend ever regresses and leaks internals (A02/A10 server-side), the
 *    client shouldn't amplify them to the user/screenshotter.
 *
 * 2. Every async view has three states designed up front: loading, error,
 *    success. An unhandled error must land in the error state, not freeze
 *    the loading state (the UI equivalent of a swallowed exception).
 *
 * 3. Security-relevant statuses route, they don't toast:
 *      401 -> re-authenticate (see A07 interceptor)
 *      403 -> "not available" page — do not enumerate what exists (A01)
 *
 * 4. Report unexpected errors to telemetry (A09 global-error-handler.ts) —
 *    scrubbed, rate-limited, fire-and-forget.
 */
