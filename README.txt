GLOBAL AI TOY FINDER — CORRECTIVE UPDATE
========================================

Included files
--------------
- index.html: corrected search labels, seller UI, privacy/terms notices, password-change form, brown/cream styling.
- server.py: FastAPI backend and additive database updates.
- requirements.txt: actual runtime dependencies (FastAPI, Uvicorn, Requests, SQLAlchemy, psycopg).

Corrections in this update
--------------------------
1. Search-engine shopping results are clearly described as search-area results, NOT verified local stock. City/postal codes are not represented as a retailer inventory filter.
2. Registered seller listings and retailer search results are combined at each fallback level; one seller no longer suppresses retailer results.
3. Retailer buttons use only a direct productLink/product_link field supplied by the search provider. Google Shopping/search redirect links are rejected. If no direct link exists, the card does not pretend a direct product link exists.
4. Retailer age and material are displayed as unverified. Seller listings show the age range supplied by the seller and their actual toy category. The old material/scale filters were not real product attributes; material/scale claims and unsupported scale controls were removed.
5. Seller search filters use the same category names as the seller listing form. Search terms use partial/any-token matching rather than requiring every query word.
6. Out-of-stock seller listings are excluded. Empty toy searches ask the shopper to enter a name instead of silently searching for “Educational Toy”.
7. Seller full street address and email are no longer included in public search results. Additional store locations are used for city/province search matching; public results show location name/city/region only.
8. Product-link analytics are recorded on an actual click, not when a card is rendered. Analytics counts are aggregated in SQL. Visitor hashes are only written if VISITOR_HASH_SECRET is configured; raw IP addresses are not stored in the visitor analytics table. Estimates remain approximate visitor-days.
9. Search requests have a basic in-process rate limit (20/minute per forwarded client address) and a 90-second in-process cache to reduce repeated provider calls. Product-link click events have a basic rate limit.
10. Added a protected GET /api/admin/sellers endpoint and /admin route; admin key is not persisted in sessionStorage. HEAD / returns 200 for uptime checks.
11. Owner password change API and dashboard form added. Seller registration requires acceptance of Terms and Conditions/Privacy Policy.
12. Store country names are saved in title case for new/updated profiles. City matching ignores accents and punctuation (e.g. Québec/Quebec).
13. Promotion status is presented as active/scheduled/expired based on its dates. Account status checks accept both active and approved. The obsolete agreed_5pct database column is retained for migration compatibility but is always false; commission rate remains 0%.
14. Plan listing limits remain 10 / 50 / 250 / unlimited. Prices remain proposed: Standard $4.99, Advance $12.99, Advance Pro $24.99, Pro $49.99 CAD/month. Checkout is NOT connected and no subscription payment is collected.

Important limitations — do not treat this prototype as fully production-ready
-----------------------------------------------------------------------------
- Retailer inventory, postal-code availability, age ratings, materials, safety certification, delivery fees and stock are not verified. Serper/Google Shopping results can be noisy. The provider may not supply a direct merchant product URL; in that case the buy button is unavailable rather than sending shoppers to a Google interstitial.
- Retailer results are search-engine results influenced by the selected area, not guaranteed local inventory. Only registered sellers are matched against saved store locations.
- Billing, recurring renewals, invoices, refunds and payouts are not connected. Higher-tier plans cannot be self-purchased; sellers remain on their currently assigned plan. Do not change plan_code manually for real customers without an entitlement/billing process.
- No email verification or password-reset email workflow is implemented. Owners can change their password while signed in. Staff passwords are initially created by the owner; share them through a secure channel.
- Seller registration still activates accounts immediately and permitted listings publish automatically. The keyword check is only a basic text filter; it does not inspect images, product packaging, external links, multiple languages or every prohibited item. Human moderation/image moderation is needed before public launch.
- Seller sessions still use a 30-day bearer token held in sessionStorage; they are not httpOnly cookies. This is not the strongest production authentication design.
- Rate limits and search cache are in-process only. They reset on restart and do not coordinate across multiple Render instances. The forwarded-client address header must only be trusted when set by your hosting proxy; a production deployment should use a managed rate limiter/cache and trusted-proxy configuration.
- Visitor counts are approximate. Behind proxies, shared networks, VPNs and privacy tools they may not represent unique people. Keep VISITOR_HASH_SECRET private and stable. If missing, visitor hash records are skipped.
- The database search query is capped at the 5,000 most recently updated matching seller rows per request. A larger catalogue needs indexed search/pagination. Seller analytics aggregates event counts in SQL, but listing metadata is still returned as a seller's list.
- CountriesNow remains an external location-directory provider. If it is unavailable, some country/state/city lists may be empty. Postal codes are not globally validated.
- The privacy text now identifies the search/location providers and analytics hashing, but the retention statement is not a fixed deletion schedule. Obtain a privacy/legal review (including applicable Canadian privacy and children's privacy obligations) before public launch.
- No visual browser QA against the live Render site was performed. Local syntax/API tests only; this update has NOT been deployed.

Environment variables
---------------------
Required for live retailer search:
- SERPER_API_KEY (keep private in Render Environment)

Recommended before launch:
- VISITOR_HASH_SECRET (long random value, keep stable and private)
- ADMIN_API_KEY (strong private admin key)
- ALLOWED_ORIGINS (comma-separated trusted website origins; same-origin requests do not need extra CORS origins)
- DATABASE_URL (Render PostgreSQL connection string)

Deployment
----------
1. Back up the current Render project and database first.
2. Replace index.html, server.py and requirements.txt in the GitHub repository.
3. Keep existing Render environment variables; do not paste secrets into source code or chat.
4. Ensure VISITOR_HASH_SECRET and ADMIN_API_KEY are set in Render Environment.
5. Redeploy on Render.
6. Verify /health, HEAD /, seller login, seller listing CRUD, city/province search, branch locations, analytics, staff login, admin seller list and password change.
7. Test the actual retailer result URLs before promoting the site to shoppers.

No Render/GitHub deployment or production database modification was performed by this update.
