/**
 * A01:2025 Broken Access Control — Angular route guards (Angular 17+, standalone).
 *
 * IMPORTANT: client-side guards are a UX affordance, not a security control.
 * Anything shipped to the browser can be bypassed (DevTools, curl against the
 * API). Guards keep honest users out of broken screens; the ASP.NET Core API
 * must independently authorize every request.
 */
import { inject } from '@angular/core';
import {
  CanActivateFn,
  CanMatchFn,
  Router,
  Route,
  UrlSegment,
} from '@angular/router';
import { AuthService } from './auth.service';

/** Blocks navigation for unauthenticated users; preserves the return URL. */
export const authGuard: CanActivateFn = (route, state) => {
  const auth = inject(AuthService);
  const router = inject(Router);

  return auth.isAuthenticated()
    ? true
    : router.createUrlTree(['/login'], {
        queryParams: { returnUrl: state.url },
      });
};

/**
 * Role-aware guard driven by route data. canMatch (vs canActivate) also
 * prevents the lazy chunk for the admin area from ever being downloaded,
 * which keeps admin-only code paths out of the public bundle.
 */
export const roleGuard: CanMatchFn = (route: Route, _segments: UrlSegment[]) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const required = (route.data?.['roles'] as string[] | undefined) ?? [];

  return required.some((r) => auth.hasRole(r))
    ? true
    : router.createUrlTree(['/forbidden']);
};

/* Route configuration:
 *
 * export const routes: Routes = [
 *   {
 *     path: 'admin',
 *     canMatch: [roleGuard],
 *     data: { roles: ['Admin'] },
 *     loadChildren: () => import('./admin/admin.routes').then(m => m.ADMIN_ROUTES),
 *   },
 *   {
 *     path: 'documents',
 *     canActivate: [authGuard],
 *     loadComponent: () => import('./documents/documents.component')
 *       .then(m => m.DocumentsComponent),
 *   },
 * ];
 *
 * In templates, hide (don't just disable) privileged actions:
 *   @if (auth.hasRole('Admin')) {
 *     <button (click)="deleteUser(user.id)">Delete</button>
 *   }
 *
 * The server still re-checks the role on DELETE /api/users/{id} — the
 * template check only prevents a confusing 403 for honest users.
 */
