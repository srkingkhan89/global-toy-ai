GLOBAL AI TOY FINDER — STAGE 1 SECURITY UPDATE
================================================

Project files
-------------
- index.html: Global Toy Finder website and seller dashboard.
- server.py: FastAPI backend, seller authentication, listings, search and admin APIs.
- requirements.txt: Python dependencies.

Business model
--------------
- Platform commission: 0%.
- Proposed monthly subscription prices are in CAD:
  Standard $4.99 (10 active listings)
  Advance $12.99 (50 active listings)
  Advance Pro $24.99 (250 active listings)
  Pro $49.99 (unlimited active listings)
- Checkout, recurring billing, invoices, refunds and seller payouts are not connected.
- Sellers stay on their assigned plan until a real billing/entitlement integration is configured.

Stage 1 changes in this package
-------------------------------
1. Seller sessions are issued in a server-set HttpOnly cookie. Session tokens are not returned in registration/login JSON or stored in browser sessionStorage.
2. The cookie is Secure by default, HttpOnly, SameSite=Strict, path=/, and expires after 12 hours. Set COOKIE_SECURE=false only for local HTTP development; keep it true on Render/HTTPS.
3. Seller API authentication is cookie-only. Client-supplied Authorization bearer headers are stripped so legacy browser tokens cannot authenticate seller requests.
4. State-changing requests carrying a seller session cookie require an Origin matching ALLOWED_ORIGINS. This adds a CSRF check alongside SameSite=Strict.
5. Sessions expire server-side after 12 hours. Logout revokes the current session; password change revokes all sessions for that seller.
6. Passwords are hashed using PBKDF2-HMAC-SHA256 with per-password random salts. Login throttling allows at most eight failures per client-address/email pair in a 15-minute window.
7. Login throttling is process-local and resets on restart. It is not a distributed production rate limiter; a multi-instance deployment needs a shared limiter.
8. Public-safe seller serialization omits owner email, full street address and postal code. Authenticated seller profile responses retain the details needed by the seller dashboard. Admin-only seller records still include account email.
9. Seller search cards expose store name and general city/region details, not seller email or full street address. Retailer inventory is not verified by this security update.
10. HEAD / returns HTTP 200 for uptime monitors.
11. Existing database tables, seller accounts and toy listings are preserved. Migrations are additive; no destructive database migration is included.

Required / recommended Render environment variables
---------------------------------------------------
- SERPER_API_KEY: private key for live retailer search (if used).
- VISITOR_HASH_SECRET: long random private secret; keep stable and never put it in source code or chat.
- ADMIN_API_KEY: strong private admin key.
- ALLOWED_ORIGINS: comma-separated trusted website origins, without trailing slashes. Include every custom domain used by the frontend. Same-origin deployment is preferred.
- DATABASE_URL: Render PostgreSQL connection string.
- COOKIE_SECURE: keep true on Render. Defaults to true.
- TRUST_PROXY_HEADERS: leave false unless you have verified the proxy chain and that it overwrites the forwarded header.

Important remaining Stage 1 work / launch limitations
----------------------------------------------------
- Email verification and password-reset email delivery are not enabled. They require an email provider, verified sending domain and private credentials. Registration still activates an account immediately; do not treat this as production identity verification.
- Login throttling is process-local. A multi-instance deployment needs a shared rate limiter (for example Redis or a database-backed limiter).
- Visitor estimates depend on the connection address available to the app. Behind a proxy, multiple visitors may be grouped unless a trusted proxy configuration is explicitly enabled. Estimates are not exact people or sales.
- The admin UI asks for ADMIN_API_KEY when opened. Do not share the key or commit it to GitHub. Admin routes must remain protected by this key.
- The toy-only text checks do not inspect uploaded/linked images, packaging, external links or every language. Human and image moderation are still needed before public launch.
- The privacy policy and terms need legal review for applicable Canadian privacy and children's privacy obligations, retention periods and vendor disclosures.
- No deployment to Render/GitHub was performed. No live database was modified. Local backend/API tests, Python compilation and JavaScript syntax checks passed for this package. Visual browser QA against the live site was not performed.

Deployment safety
-----------------
1. Back up the current Render project and database.
2. Replace index.html, server.py and requirements.txt in the repository with these files.
3. Keep existing environment variables. Confirm VISITOR_HASH_SECRET and ADMIN_API_KEY are set privately in Render.
4. Keep COOKIE_SECURE=true on Render. Set ALLOWED_ORIGINS to the exact production site origin(s), e.g. https://global-toy-ai.onrender.com. Do not add secrets to source files.
5. Deploy only after reviewing the changes. Existing sellers will need to sign in again because browser bearer-token sessions have been replaced by HttpOnly cookies; their accounts and listings remain in the database.
6. After deployment, test registration, login, dashboard refresh, logout, password change, staff login, admin access, and seller listing CRUD.

This is a Stage 1 security increment, not a declaration that the entire site is production-ready. Email verification, password reset, shared rate limiting and full security review remain outstanding.
