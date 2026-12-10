# Global AI Toy Finder — Render development build

This package preserves the existing HTML/CSS interface and upgrades the FastAPI backend foundation.

## Included now
- Persistent seller applications using SQLAlchemy (SQLite locally; Render PostgreSQL when deployed).
- Seller applications start as `pending_review`; they are not shown as approved marketplace sellers.
- Duplicate email prevention and basic input validation.
- Product search uses returned shopping listings only; it no longer invents sample products, sellers, or prices.
- Removes the browser-side fake 5% wallet counter. The header now clearly shows the 5% policy and CAD reporting currency.
- An append-only commission ledger API for verified sales/refunds. The sale endpoint calculates 5% commission in CAD from the FX rate supplied by a trusted payment-provider integration.
- Render Blueprint configuration and health endpoint.

## Important limitations
This is a development foundation, not a live marketplace. Search cards are discovery listings and checkout is intentionally disabled. There is no Stripe Connect onboarding, payment capture, webhook signature verification, tax calculation, payout, seller approval admin UI, live FX quote service, or full country/address validation yet. Do not collect real payments or promise seller payouts from this build. Ledger endpoints are admin-key protected but should only be called by a future verified webhook service, not by a browser.

## Deploy to Render
1. Extract the ZIP and upload the project folder to a new private GitHub repository.
2. In Render, choose **New + → Blueprint**, connect that repository, and let Render read `render.yaml`.
3. Render creates the web service and PostgreSQL database. Wait for `/health` to report `status: ok`.
4. Add `SERPAPI_KEY` in the web service Environment tab if you want product search. Obtain it from your SerpApi account.
5. Keep test-only credentials during development. Never paste secret keys into GitHub or the frontend.

## Local test
```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn server:app --reload
```
Open http://127.0.0.1:8000 and http://127.0.0.1:8000/docs.

## Admin ledger API (server-to-server only)
Set a strong `ADMIN_API_KEY` in Render. To record a completed, verified sale, POST `/api/admin/ledger/sale` with header `X-Admin-Key` and JSON:
```json
{
  "provider_reference": "payment-provider-unique-id",
  "seller_id": 123,
  "amount": "100.00",
  "currency": "USD",
  "fx_rate_to_cad": "1.37000000"
}
```
The response includes the original currency, FX rate, gross CAD and 5% commission CAD. Only call this after a payment provider confirms a captured payment and provides a defensible FX rate. A refund is recorded via `/api/admin/ledger/refund` referencing the original sale. Entries are append-only and refunds create negative adjustments.

## Before launch
Implement Stripe Connect Express onboarding for eligible countries, verified webhook processing and idempotency, seller approval/admin authentication, product inventory and ownership, checkout/escrow or direct charges, tax and consumer-law compliance, live FX sourcing with timestamps/fees, payout eligibility checks, fraud controls, privacy/terms review, and end-to-end tests. Worldwide seller applications do not mean Stripe payouts are available in every country.

### Approve a seller during controlled testing
After reviewing a seller application, an authorized operator can set its status with the admin key:
```bash
curl -X POST "https://YOUR-RENDER-SERVICE.onrender.com/api/admin/sellers/SELLER_ID/status" \
  -H "X-Admin-Key: YOUR_ADMIN_API_KEY" -H "Content-Type: application/json" \
  -d '{"status":"approved"}'
```
Use `rejected` or `pending_review` as appropriate. Keep the admin key private and use this endpoint only from a trusted admin environment.
