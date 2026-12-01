# Email and password accounts — 2026-12-01

Issues #69, #70 and #71 track implementation and real browser acceptance.
The user's request adds self-registration alongside the existing Google flow.

## Behavior

The sign-in page offers email/password login and a registration form with name,
email, password and confirmation. Passwords require 15–128 characters. A new
account is a marketer assigned only to a newly created empty KZT client/workspace.
It can create campaigns and daily results there, and cannot access another
client or administrative account management. Existing administrator-approved
accounts cannot be claimed or assigned a password by unauthenticated signup.
Their existing Google access remains unchanged. Email ownership is not verified;
registration must not be treated as proof of ownership when granting privileges.

`POST /api/auth/register` and `POST /api/auth/login` require an exact allowed
Origin and reject unexpected JSON fields. Both rotate the previous session and
set the existing HttpOnly/SameSite session cookie (Secure on HTTPS), returning a
CSRF token for later authenticated mutations. Logout/revocation are unchanged.

## Storage and limits

Alembic revision 0002 adds a separate password_credentials table. Existing rows
and migration history are preserved. Hashes use PBKDF2-HMAC-SHA256, 600,000 rounds
and random 128-bit salts using Python's standard library; neither passwords nor
hashes appear in public user responses. See the
[OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
The offline SQLite importer preserves credential hashes when the source table
exists, while still invalidating sessions. No plaintext credentials enter git.

Wrong passwords, unknown emails and disabled accounts receive the same login
error, with a dummy hash for unknown/passwordless accounts. Per-process fixed
15-minute limits allow 10 attempts per email and 30 logins/10 registrations per
source address. The ledger retains only hashed keys, is capped at 10,000 active
keys and fails closed when full. Hash concurrency is capped at two. Limits reset
on process restart and are not shared between workers; a scaled deployment must
use a shared limiter. Render currently runs one application worker. Proxied
clients can share an address and therefore share an IP limit.

There is no email delivery, verification or password reset service in this
change. Do not claim those features exist. Never seed an administrator password
in public source or derive one from the bootstrap email setting.

## Validation and deployment

Run `make verify`, `npm run e2e` and PostgreSQL integration through CI.
Playwright E18/E19 use disposable synthetic accounts and actual browser forms.
API tests cover memory and migrated SQLite, role/client isolation, credential
claim prevention, validation, cookie/logout behavior, revoked users, salts and
rate limits. PostgreSQL acceptance also reopens the repository and logs in again.
All evidence is orchestrator self-verification, not independent QA approval.

Render runs migrations before Uvicorn. Deploy only after required CI is green.
The deployment is a Dockerfile application plus managed PostgreSQL, not direct
Docker Compose hosting. The development URL is
https://signaldesk-development-m70a.onrender.com/ . The free database currently
expires December 31, 2026; no paid upgrade is enabled by this change.
