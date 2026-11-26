# Security notes (Phase 7)

## Configuration

`SECRET_KEY`, `DEBUG` and `ALLOWED_HOSTS` come from environment variables:

| Variable | Default (offline demo) | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | `django-insecure-local-demo-key-change-me-before-deployment` | Signing key; a real key is **required** when `DEBUG=False` |
| `DJANGO_DEBUG` | `True` | Debug pages and detailed errors |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | Comma-separated host allowlist |

See `.env.example`. There is no `.env` in the repository and `.gitignore` excludes it.
The demo script exports a demo-only key; change it before any real deployment.

Cookie and browser settings: `SESSION_COOKIE_HTTPONLY=True`,
`CSRF_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE='Lax'`,
`CSRF_COOKIE_SAMESITE='Lax'`, `X_FRAME_OPTIONS='DENY'`,
`SECURE_CONTENT_TYPE_NOSNIFF=True`, `SECURE_REFERRER_POLICY='same-origin'`.

`django.middleware.csrf.CsrfViewMiddleware` remains enabled and no view uses
`csrf_exempt`. `tests/test_security_config.py` proves that unauthenticated
POSTs to the login page and authenticated POSTs to venue creation and timetable
generation are rejected with **403** when no CSRF token is supplied. Staff
pages send the token in each form and HTMX requests send it through the global
`hx-headers` attribute in `templates/base.html`.

A password-change page is available at `/password-change/` for every signed-in
user (user menu → **Change password**). It uses Django's built-in
`PasswordChangeView`/`PasswordChangeDoneView` and the project's form styling.
No password-reset email flow exists because notifications are out of scope.
**The demo passwords must be changed before any real deployment.**

## `manage.py check --deploy` output

Default offline-demo configuration (`DEBUG=True`):

```text
System check identified some issues:

WARNINGS:
?: (security.W004) You have not set a value for the SECURE_HSTS_SECONDS setting. If your entire site is served only over SSL, you may want to consider setting a value and enabling HTTP Strict Transport Security. Be sure to read the documentation first; enabling HSTS carelessly can cause serious, irreversible problems.
?: (security.W008) Your SECURE_SSL_REDIRECT setting is not set to True. Unless your site should be available over both SSL and non-SSL connections, you may want to either set this setting True or configure a load balancer or reverse-proxy server to redirect all connections to HTTPS.
?: (security.W009) Your SECRET_KEY has less than 50 characters, less than 5 unique characters, or it's prefixed with 'django-insecure-' indicating that it was generated automatically by Django. Please generate a long and random value, otherwise many of Django's security-critical features will be vulnerable to attack.
?: (security.W012) SESSION_COOKIE_SECURE is not set to True. Using a secure-only session cookie makes it more difficult for network traffic sniffers to hijack user sessions.
?: (security.W016) You have 'django.middleware.csrf.CsrfViewMiddleware' in your MIDDLEWARE, but you have not set CSRF_COOKIE_SECURE to True. Using a secure-only CSRF cookie makes it more difficult for network traffic sniffers to steal the CSRF token.
?: (security.W018) You should not have DEBUG set to True in deployment.

System check identified 6 issues (0 silenced).
```

Production-like configuration (a real 60-character key, `DEBUG=False`,
explicit `ALLOWED_HOSTS`):

```text
System check identified some issues:

WARNINGS:
?: (security.W004) You have not set a value for the SECURE_HSTS_SECONDS setting. If your entire site is served only over SSL, you may want to consider setting a value and enabling HTTP Strict Transport Security. Be sure to read the documentation first; enabling HSTS carelessly can cause serious, irreversible problems.
?: (security.W008) Your SECURE_SSL_REDIRECT setting is not set to True. Unless your site should be available over both SSL and non-SSL connections, you may want to either set this setting True or configure a load balancer or reverse-proxy server to redirect all connections to HTTPS.
?: (security.W012) SESSION_COOKIE_SECURE is not set to True. Using a secure-only session cookie makes it more difficult for network traffic sniffers to hijack user sessions.
?: (security.W016) You have 'django.middleware.csrf.CsrfViewMiddleware' in your MIDDLEWARE, but you have not set CSRF_COOKIE_SECURE to True. Using a secure-only CSRF cookie makes it more difficult for network traffic sniffers to steal the CSRF token.

System check identified 4 issues (0 silenced).
```

Reproduce the second output:

```powershell
$env:DJANGO_DEBUG = 'False'
$env:DJANGO_SECRET_KEY = 'phase7-check-deploy-demo-key-9f1c7b2a4e6d8f0b3c5a7d9e1f2g4h6j8k0m'
$env:DJANGO_ALLOWED_HOSTS = 'localhost,127.0.0.1'
python manage.py check --deploy
```

## Accepted warnings and reasoning

| Warning | Decision |
|---|---|
| W004 (HSTS) | Accepted. HSTS requires an HTTPS-only deployment. Enabling it in an offline HTTP demo would break the app, and enabling it carelessly in production can cause irreversible browser behaviour. Set it in the reverse proxy for a real deployment. |
| W008 (SSL redirect) | Accepted. The demo runs over `http://127.0.0.1:8000`. Terminate TLS at a proxy in deployment and enable the redirect there. |
| W012 / W016 (secure cookies) | Accepted. Secure-only cookies are not sent over plain HTTP, so enabling them here would break local sign-in and CSRF. They must be enabled together with HTTPS in a real deployment. |
| W009 (fallback key) | Accepted only for the offline demo. A real key is mandatory when `DEBUG=False`; settings raise `RuntimeError` otherwise. |
| W018 (`DEBUG=True`) | Accepted for the demo only. Set `DJANGO_DEBUG=False` and a real secret key in deployment; this removes the warning. |

Nothing was weakened to silence a warning: the middleware, cookie `HttpOnly`
flags, same-origin referrer policy and frame-deny header remain active.
