# Global AI Toy Finder — Render test build

This is the first infrastructure/safety upgrade of the existing project. The existing HTML design and search filters are retained.

## Included in this test build

- FastAPI app with `/health` health check for Render.
- Seller applications saved to a database instead of a temporary in-memory list.
- Seller applications start as `pending_review`; they are not automatically treated as verified sellers.
- Duplicate seller email protection and basic field/URL validation.
- Product discovery results no longer invent fallback prices or synthetic Instagram/partner offers.
- The old browser-only 5% wallet counter and off-site buy redirect are disabled. The interface clearly says checkout is not ready; no fake commission is recorded.
- Commission currency is labelled CAD in the existing wallet area. Actual CAD commission accounting will be implemented with real transaction records in the payments phase, not estimated from search listings.

## Deploy to Render

1. Put the project files in a GitHub repository: `server.py`, `index.html`, `requirements.txt`, `render.yaml`, and this README.
2. In Render, create a **PostgreSQL** database for this project.
3. Create a Web Service from the repository. Use the settings in `render.yaml`, or set:
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn server:app --host 0.0.0.0 --port $PORT`
   - Health check path: `/health`
4. Add `DATABASE_URL` using the database's **Internal Database URL** from Render. Do not commit database credentials.
5. Add `SERPAPI_KEY` only if you want to test product discovery.
6. Deploy and open `/health`. It should return `{"status":"ok", ...}`.

## Local run

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn server:app --reload
```

Open `http://127.0.0.1:8000`.

## Important limitations — not a production marketplace yet

- Payments, checkout, refunds, chargebacks, seller payouts, tax calculation, and payment webhooks are **not implemented**.
- Seller identity/business verification, authentication, admin roles, and seller dashboard are **not implemented**.
- Product search results are third-party discovery results, not verified seller catalogue inventory. They cannot be purchased through this build.
- Global address/country autocomplete and live FX rates are not implemented yet. The old hard-coded conversion assumptions are not used for commission accounting.
- Before production, add database migrations, automated tests, rate limiting, secure admin access, privacy/terms review, and a payment-provider design that supports the platform's Canadian legal entity and each seller's payout country.

Do not enable real payments or advertise seller listings as verified until those phases are complete.
