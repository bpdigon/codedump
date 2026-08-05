/**
 * A05:2025 Injection — XSS prevention in Angular.
 *
 * Angular's template compiler treats ALL bound values as untrusted and
 * contextually escapes them. XSS in Angular apps almost always enters through
 * one of the explicit escape hatches shown below — the review checklist is
 * short: grep for [innerHTML], bypassSecurityTrust, nativeElement, and
 * document.* usage.
 */
import { Component, ElementRef, inject, SecurityContext, viewChild } from '@angular/core';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';

@Component({
  selector: 'app-xss-demo',
  standalone: true,
  template: `
    <!-- ✅ SAFE: interpolation is HTML-escaped. If userComment contains
         "<img src=x onerror=alert(1)>", the literal text renders. -->
    <p>{{ userComment }}</p>

    <!-- ✅ SAFE-ish: [innerHTML] runs Angular's HTML sanitizer, which strips
         script tags, event handlers, and javascript: URLs. Layout survives;
         active content does not. Use only when you must render rich text. -->
    <div [innerHTML]="richTextFromCms"></div>

    <!-- ✅ SAFE: attribute/property bindings are context-escaped too. -->
    <a [href]="profileUrl">Profile</a>
    <!-- Angular sanitizes URL contexts: javascript:alert(1) becomes
         "unsafe:javascript:alert(1)" and is inert. -->

    <!-- Target for the imperative examples below. -->
    <div #container></div>
  `,
})
export class XssDemoComponent {
  userComment = ''; // arbitrary user input — safe via interpolation
  richTextFromCms = ''; // sanitized on binding
  profileUrl = '';

  private sanitizer = inject(DomSanitizer);
  private container = viewChild<ElementRef<HTMLElement>>('container');

  // -------------------------------------------------------------------------
  // ❌ DANGEROUS: bypassSecurityTrustHtml disables sanitization entirely.
  // The value is marked "trusted" and injected verbatim. Only ever call
  // bypass* on fully server-controlled constants — never on data that any
  // user, CMS author, or query parameter influenced.
  // -------------------------------------------------------------------------
  trustedHtml(html: string): SafeHtml {
    return this.sanitizer.bypassSecurityTrustHtml(html); // audit every call site
  }

  // -------------------------------------------------------------------------
  // ❌ DANGEROUS: direct DOM APIs skip Angular's sanitizer completely.
  // -------------------------------------------------------------------------
  renderBad(userInput: string): void {
    // this.container()!.nativeElement.innerHTML = userInput;  // XSS
    // document.write(userInput);                              // XSS
    // el.setAttribute('onclick', userInput);                  // XSS
  }

  // If you must set HTML imperatively, sanitize explicitly first:
  renderSanitized(userInput: string): void {
    const clean = this.sanitizer.sanitize(SecurityContext.HTML, userInput);
    this.container()!.nativeElement.innerHTML = clean ?? '';
  }
}

/*
 * Defense-in-depth beyond the framework:
 *
 * 1. CSP (served by the backend, see A02): `script-src 'self'` means even a
 *    successful HTML injection cannot execute attacker script.
 * 2. Trusted Types (see A08): makes raw string→innerHTML assignments throw
 *    at the platform level, converting latent XSS into loud errors.
 * 3. Never build templates from user input at runtime. Angular AOT apps
 *    don't ship the JIT compiler, so template injection is structurally
 *    impossible — keep it that way (no dynamic Component compilation from
 *    user data).
 * 4. Stored XSS is a full-stack concern: the API should validate/normalize
 *    rich text on write (e.g. server-side HTML sanitizer like Ganss.Xss
 *    HtmlSanitizer for .NET) — don't rely on every future client being
 *    Angular.
 */
