import os, re, secrets, hashlib, logging
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, List

import requests
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, Numeric, Text, UniqueConstraint, select
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.exc import IntegrityError

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./global_toy_finder.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

class Seller(Base):
    __tablename__ = "sellers"
    id = Column(Integer, primary_key=True)
    store_name = Column(String(160), nullable=False)
    owner_name = Column(String(160), nullable=False)
    email = Column(String(254), nullable=False, unique=True, index=True)
    country = Column(String(100), nullable=False)
    province = Column(String(100), default="")
    city = Column(String(100), nullable=False)
    postal_code = Column(String(32), default="")
    store_url = Column(String(500), nullable=False)
    seller_channel = Column(String(40), nullable=False)
    agreed_5pct = Column(Boolean, nullable=False)
    status = Column(String(24), nullable=False, default="pending_review")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class SellerToy(Base):
    __tablename__ = "seller_toys"
    id = Column(Integer, primary_key=True)
    seller_id = Column(Integer, nullable=False, index=True)
    title = Column(String(200), nullable=False)
    price = Column(Numeric(14, 2), nullable=False)
    currency = Column(String(3), nullable=False)
    image_url = Column(String(1000), default="")
    product_url = Column(String(1000), nullable=False)
    status = Column(String(24), nullable=False, default="pending_review")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class CommissionEntry(Base):
    __tablename__ = "commission_ledger"
    id = Column(Integer, primary_key=True)
    provider_reference = Column(String(160), nullable=False, unique=True)
    seller_id = Column(Integer, nullable=False, index=True)
    entry_type = Column(String(16), nullable=False)  # sale or refund
    original_amount = Column(Numeric(14, 2), nullable=False)
    original_currency = Column(String(3), nullable=False)
    fx_rate_to_cad = Column(Numeric(18, 8), nullable=False)
    gross_cad = Column(Numeric(14, 2), nullable=False)
    commission_cad = Column(Numeric(14, 2), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    note = Column(Text, default="")

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Global AI Toy Finder API", version="2.0.0")
logger = logging.getLogger("global_toy_finder.search")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("ALLOWED_ORIGINS", "*").split(","), allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-Admin-Key"])
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "")
COMMISSION_RATE = Decimal("0.05")

COUNTRY_SEARCH = {
    "CANADA": ("ca", "google.ca", "CAD"), "UNITED STATES": ("us", "google.com", "USD"),
    "UNITED KINGDOM": ("uk", "google.co.uk", "GBP"), "AUSTRALIA": ("au", "google.com.au", "AUD"),
    "INDIA": ("in", "google.co.in", "INR"), "PAKISTAN": ("pk", "google.com.pk", "PKR"),
    "BRAZIL": ("br", "google.com.br", "BRL"), "ITALY": ("it", "google.it", "EUR"),
    "SINGAPORE": ("sg", "google.com.sg", "SGD"), "UNITED ARAB EMIRATES": ("ae", "google.ae", "AED"),
    "QATAR": ("qa", "google.com.qa", "QAR"), "SAUDI ARABIA": ("sa", "google.com.sa", "SAR"),
    "KINGDOM OF SAUDI ARABIA": ("sa", "google.com.sa", "SAR"), "OMAN": ("om", "google.com.om", "OMR"),
    "KUWAIT": ("kw", "google.com.kw", "KWD"), "BANGLADESH": ("bd", "google.com.bd", "BDT"),
    "NEPAL": ("np", "google.com.np", "NPR"), "PHILIPPINES": ("ph", "google.com.ph", "PHP"),
    "INDONESIA": ("id", "google.co.id", "IDR"), "SRI LANKA": ("lk", "google.lk", "LKR"),
    "GREENLAND": ("gl", "google.gl", "DKK"), "MALDIVES": ("mv", "google.mv", "MVR"),
    "GERMANY": ("de", "google.de", "EUR"), "FRANCE": ("fr", "google.fr", "EUR"),
    "SPAIN": ("es", "google.es", "EUR"), "NETHERLANDS": ("nl", "google.nl", "EUR"),
    "IRELAND": ("ie", "google.ie", "EUR"), "NEW ZEALAND": ("nz", "google.co.nz", "NZD"),
    "JAPAN": ("jp", "google.co.jp", "JPY"), "SOUTH KOREA": ("kr", "google.co.kr", "KRW"),
    "CHINA": ("cn", "google.com", "CNY"), "MEXICO": ("mx", "google.com.mx", "MXN"),
    "SOUTH AFRICA": ("za", "google.co.za", "ZAR"), "SWEDEN": ("se", "google.se", "SEK"),
    "SWITZERLAND": ("ch", "google.ch", "CHF"), "TURKEY": ("tr", "google.com.tr", "TRY"),
    "THAILAND": ("th", "google.co.th", "THB"), "VIETNAM": ("vn", "google.com.vn", "VND"),
    "POLAND": ("pl", "google.pl", "PLN"), "PORTUGAL": ("pt", "google.pt", "EUR"),
    "BELGIUM": ("be", "google.be", "EUR"), "ARGENTINA": ("ar", "google.com.ar", "ARS"),
    "CHILE": ("cl", "google.cl", "CLP"), "COLOMBIA": ("co", "google.com.co", "COP"),
    "EGYPT": ("eg", "google.com.eg", "EGP"), "NIGERIA": ("ng", "google.com.ng", "NGN"),
}
# Dynamic country / province / city directory. The provider supplies administrative
# divisions and cities; postal codes remain address-specific and are not guessed.
_LOCATION_CACHE = {}
LOCATION_API = "https://countriesnow.space/api/v0.1"

@app.get("/api/locations/{country}/states")
def location_states(country: str):
    key = (country.strip().lower(), "states")
    if key in _LOCATION_CACHE:
        return {"country": country, "states": _LOCATION_CACHE[key]}
    try:
        response = requests.post(f"{LOCATION_API}/countries/states", json={"country": country.title()}, timeout=12)
        response.raise_for_status()
        payload = response.json()
        raw = (payload.get("data") or {}).get("states") or []
        states = sorted({(item.get("name") if isinstance(item, dict) else str(item)).strip() for item in raw if item})
        if not states:
            raise ValueError("No state list returned")
        _LOCATION_CACHE[key] = states
        return {"country": country, "states": states}
    except (requests.RequestException, ValueError, TypeError):
        # Existing curated directory is a reliable fallback for the countries it covers.
        fallback = []
        # worldData remains a front-end fallback; return a clear empty list otherwise.
        return {"country": country, "states": fallback, "source": "fallback"}

@app.get("/api/locations/{country}/cities")
def location_cities(country: str, state: str = Query(..., min_length=1, max_length=120)):
    key = (country.strip().lower(), state.strip().lower(), "cities")
    if key in _LOCATION_CACHE:
        return {"country": country, "state": state, "cities": _LOCATION_CACHE[key]}
    try:
        response = requests.post(f"{LOCATION_API}/countries/state/cities", json={"country": country.title(), "state": state}, timeout=12)
        response.raise_for_status()
        payload = response.json()
        raw = payload.get("data") or []
        cities = sorted({str(item).strip() for item in raw if item})
        if not cities:
            raise ValueError("No city list returned")
        _LOCATION_CACHE[key] = cities
        return {"country": country, "state": state, "cities": cities}
    except (requests.RequestException, ValueError, TypeError):
        return {"country": country, "state": state, "cities": [], "source": "fallback"}

AGE_KEYWORDS = {"0-3 Years":"baby toddler 0-3 years", "4-7 Years":"kids 4-7 years", "8-12 Years":"kids 8-12 years", "13-17 Years":"teen 13-17 years", "18+ Years":"adult collector 18+"}
MATERIAL_KEYWORDS = {"Educational Toys":"educational STEM learning", "Baby Toys":"baby infant sensory", "Mind Testing Toys":"brain teaser puzzle logic", "Die-Cast Metal (3+ Yrs)":"die-cast metal", "Stainless Steel (8+ Yrs)":"stainless steel", "Collector Alloy (18+ Yrs)":"collector alloy", "BPA-Free Plastic (0+ Yrs)":"BPA-free plastic"}

class SellerToySubmission(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    price: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)
    image_url: str = Field(default="", max_length=1000)
    product_url: str = Field(min_length=8, max_length=1000)

class SellerRegistration(BaseModel):
    store_name: str = Field(min_length=2, max_length=160)
    owner_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=254)
    country: str = Field(min_length=2, max_length=100)
    province: str = Field(min_length=1, max_length=100)
    city: str = Field(min_length=1, max_length=100)
    postal_code: str = Field(min_length=2, max_length=32)
    store_url: str = Field(min_length=8, max_length=500)
    toys: List[SellerToySubmission] = Field(min_length=1, max_length=50)

class SaleRecord(BaseModel):
    provider_reference: str = Field(min_length=4, max_length=160)
    seller_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)
    fx_rate_to_cad: Decimal = Field(gt=0, max_digits=18, decimal_places=8)

class RefundRecord(BaseModel):
    provider_reference: str = Field(min_length=4, max_length=160)
    original_sale_reference: str = Field(min_length=4, max_length=160)
    refund_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)

class SellerStatusUpdate(BaseModel):
    status: str


def money(v):
    return Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def require_admin(key):
    if not ADMIN_API_KEY or not secrets.compare_digest(key or "", ADMIN_API_KEY):
        raise HTTPException(401, "Admin authentication failed.")

def valid_store_url(url):
    return bool(re.match(r"^https?://", url, re.I)) and not any(x in url for x in [" ", "\n"])

@app.get("/health")
def health():
    return {"status":"ok", "service":"Global AI Toy Finder", "database":"configured"}

@app.get("/")
def homepage():
    return FileResponse(os.path.join(APP_DIR, "index.html"), headers={"Cache-Control":"no-store"})

@app.post("/api/register-seller")
def register_seller(payload: SellerRegistration):
    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", payload.email):
        raise HTTPException(422, "Enter a valid email address.")
    if not valid_store_url(payload.store_url):
        raise HTTPException(422, "Store website must start with https:// or http://.")
    for toy in payload.toys:
        if not valid_store_url(toy.product_url):
            raise HTTPException(422, "Every toy must have a valid product website link.")
        if toy.image_url and not valid_store_url(toy.image_url):
            raise HTTPException(422, "Toy image links must start with https:// or http://.")
        if not re.match(r"^[A-Z]{3}$", toy.currency.upper()):
            raise HTTPException(422, "Toy currency must be a three-letter currency code.")
    db = SessionLocal()
    try:
        seller = Seller(store_name=payload.store_name, owner_name=payload.owner_name,
            email=payload.email.lower(), country=payload.country, province=payload.province,
            city=payload.city, postal_code=payload.postal_code, store_url=payload.store_url,
            seller_channel="Online Website", agreed_5pct=False, status="pending_review")
        db.add(seller); db.flush()
        for item in payload.toys:
            db.add(SellerToy(seller_id=seller.id, title=item.title, price=item.price,
                currency=item.currency.upper(), image_url=item.image_url, product_url=item.product_url,
                status="pending_review"))
        db.commit(); db.refresh(seller)
        return {"status":"pending_review", "message":"Your seller profile and toy listings have been submitted for review. They will appear in toy search after approval.", "seller_id":seller.id, "toys_submitted":len(payload.toys)}
    except IntegrityError:
        db.rollback(); raise HTTPException(409, "A seller account with this email already exists.")
    finally:
        db.close()

@app.get("/api/search-toys")
def search_toys(query: str = Query(..., min_length=2, max_length=120), country: str = "CANADA", province: str = "", city: str = "", postal_code: str = "", age: str = "All", metal: str = "All"):
    country_key = country.strip().upper()
    local_cfg = COUNTRY_SEARCH.get(country_key)
    terms = [query.strip(), AGE_KEYWORDS.get(age, ""), MATERIAL_KEYWORDS.get(metal, "")]
    base_query = " ".join(x for x in terms if x)
    endpoint = "https://serpapi.com/search.json"

    # Search the selected country plus only Google Shopping markets supported by SerpApi.
    # A market failure must never cancel successful results from other countries.
    supported_gl = {
        "ai", "ar", "aw", "au", "at", "be", "bm", "br", "io", "ca", "ky", "cl",
        "cx", "cc", "co", "cz", "dk", "fk", "fi", "fr", "gf", "pf", "tf", "de",
        "gr", "gp", "hm", "hk", "hu", "in", "id", "ie", "it", "jp", "kr", "my",
        "mq", "yt", "mx", "ms", "nl", "nc", "nz", "nf", "no", "ph", "pl", "pt",
        "re", "ro", "ru", "pm", "sa", "sg", "sk", "za", "gs", "es", "se", "ch",
        "tw", "th", "tk", "tr", "tc", "ua", "ae", "uk", "gb", "us", "vn", "vg", "wf"
    }
    markets = []
    if SERPAPI_KEY and local_cfg and local_cfg[0] in supported_gl:
        markets = [(country_key, local_cfg, "local")]
        seen = {local_cfg[0]}
        for name, cfg in COUNTRY_SEARCH.items():
            if cfg[0] in supported_gl and cfg[0] not in seen:
                markets.append((name, cfg, "international"))
                seen.add(cfg[0])

    local, international, failed_markets = [], [], []
    def search_market(market):
        market_name, (gl, domain, currency), bucket = market
        params = {"engine":"google_shopping", "q":base_query, "gl":gl,
                  "hl":"en", "api_key":SERPAPI_KEY, "num":10}
        try:
            resp = requests.get(endpoint, params=params, timeout=25)
            resp.raise_for_status()
            data = resp.json()
            if data.get("error"):
                return market_name, bucket, [], str(data.get("error"))
            found = []
            for item in data.get("shopping_results", [])[:10]:
                price = item.get("price")
                amount = item.get("extracted_price")
                link = item.get("link") or item.get("product_link")
                if not price or amount is None or not link or not link.startswith("https://"):
                    continue
                found.append({"title":item.get("title", "Product listing"),
                    "seller":item.get("source", "Retailer"), "price":price,
                    "extracted_price":amount, "currency":item.get("currency", currency),
                    "market":market_name, "delivery":"Shipping to your postal code is not verified; check retailer.",
                    "city_badge":("Selected country market: " if bucket == "local" else "International search market: ") + market_name,
                    "image_url":item.get("thumbnail", ""), "buy_link":link,
                    "seller_type":"Retailer", "age_category":age, "metal_years":metal})
            return market_name, bucket, found, None
        except (requests.RequestException, ValueError, TypeError) as exc:
            return market_name, bucket, [], str(exc)

    # Parallel retailer lookups; unavailable markets are skipped without affecting seller listings.
    if markets:
        with ThreadPoolExecutor(max_workers=10) as pool:
            for market_name, bucket, found, error in pool.map(search_market, markets):
                if error:
                    failed_markets.append(market_name)
                    logger.warning("Shopping search failed for market %s: %s", market_name, error)
                    continue
                (local if bucket == "local" else international).extend(found)

    # Approved seller products are merged into the same toy result sections.
    db = SessionLocal()
    try:
        seller_rows = db.execute(select(Seller, SellerToy).join(SellerToy, SellerToy.seller_id == Seller.id).where(
            Seller.status == "approved", SellerToy.status == "approved")).all()
        query_terms = [part for part in re.findall(r"[a-z0-9]+", query.lower()) if len(part) > 1]
        for seller, toy in seller_rows:
            title_lower = toy.title.lower()
            if query_terms and not all(term in title_lower for term in query_terms):
                continue
            bucket = "local" if seller.country.strip().upper() == country_key else "international"
            listing = {"title":toy.title, "seller":seller.store_name,
                "price":f"{toy.price} {toy.currency}", "extracted_price":float(toy.price),
                "currency":toy.currency, "market":seller.country,
                "delivery":f"Seller location: {seller.city}, {seller.province}, {seller.country}. Contact seller to confirm shipping.",
                "city_badge":f"Registered seller · {seller.city}, {seller.province}",
                "image_url":toy.image_url or "", "buy_link":toy.product_url,
                "seller_type":"Registered Seller", "age_category":age, "metal_years":metal,
                "seller_id":seller.id, "store_website":seller.store_url}
            (local if bucket == "local" else international).append(listing)
    finally:
        db.close()

    available_countries = sorted({item["market"] for item in international})
    note = "Approved seller toy listings are included with retailer offers. Seller prices are shown in the seller's selected currency; contact the seller to confirm delivery and final cost. Retailer shipping is not verified."
    if not SERPAPI_KEY:
        note = "Showing approved registered-seller toy listings. Live retailer search is not configured yet; add SERPAPI_KEY to enable retailer offers."
    if failed_markets:
        note += f" Some international markets were temporarily unavailable ({len(failed_markets)} skipped); successful country results are still shown."
    if SERPAPI_KEY and local_cfg and local_cfg[0] not in supported_gl:
        note += f" Live retailer search is not supported for {country}; approved seller listings can still appear."
    if not local and not international:
        empty_note = "No matching priced listings were returned. Try a broader toy name."
        if failed_markets:
            empty_note += " Some shopping markets could not be reached; please try again shortly."
        return {"area_label":", ".join(x for x in [city, province, postal_code, country] if x),
                "local_offers":[], "international_offers":[],
                "international_countries":[], "note":empty_note}
    return {"area_label":", ".join(x for x in [city, province, postal_code, country] if x),
            "local_offers":local, "international_offers":international,
            "international_countries":available_countries, "note":note}

@app.post("/api/admin/sellers/{seller_id}/status")
def update_seller_status(seller_id: int, payload: SellerStatusUpdate, x_admin_key: Optional[str] = Header(default=None)):
    require_admin(x_admin_key)
    if payload.status not in {"approved", "rejected", "pending_review"}:
        raise HTTPException(422, "Status must be approved, rejected, or pending_review.")
    db = SessionLocal()
    try:
        seller = db.get(Seller, seller_id)
        if not seller:
            raise HTTPException(404, "Seller not found.")
        seller.status = payload.status
        toy_rows = db.scalars(select(SellerToy).where(SellerToy.seller_id == seller.id)).all()
        for toy in toy_rows:
            toy.status = "approved" if payload.status == "approved" else payload.status
        db.commit()
        return {"seller_id": seller.id, "status": seller.status, "toy_listings_updated": len(toy_rows)}
    finally:
        db.close()

@app.post("/api/admin/ledger/sale")
def record_sale(payload: SaleRecord, x_admin_key: Optional[str] = Header(default=None)):
    require_admin(x_admin_key)
    if not re.match(r"^[A-Z]{3}$", payload.currency.upper()):
        raise HTTPException(422, "Currency must be a three-letter ISO code.")
    db = SessionLocal()
    try:
        seller = db.get(Seller, payload.seller_id)
        if not seller or seller.status != "approved":
            raise HTTPException(404, "Approved seller not found.")
        gross_cad = money(payload.amount * payload.fx_rate_to_cad)
        commission_cad = money(gross_cad * COMMISSION_RATE)
        row = CommissionEntry(provider_reference=payload.provider_reference, seller_id=seller.id, entry_type="sale", original_amount=payload.amount, original_currency=payload.currency.upper(), fx_rate_to_cad=payload.fx_rate_to_cad, gross_cad=gross_cad, commission_cad=commission_cad)
        db.add(row); db.commit(); db.refresh(row)
        return {"entry_id":row.id, "original_amount":str(row.original_amount), "original_currency":row.original_currency, "fx_rate_to_cad":str(row.fx_rate_to_cad), "gross_cad":str(row.gross_cad), "commission_rate":"5%", "commission_cad":str(row.commission_cad)}
    except IntegrityError:
        db.rollback(); raise HTTPException(409, "This payment reference has already been recorded.")
    finally:
        db.close()

@app.post("/api/admin/ledger/refund")
def record_refund(payload: RefundRecord, x_admin_key: Optional[str] = Header(default=None)):
    require_admin(x_admin_key)
    db = SessionLocal()
    try:
        sale = db.scalar(select(CommissionEntry).where(CommissionEntry.provider_reference == payload.original_sale_reference, CommissionEntry.entry_type == "sale"))
        if not sale:
            raise HTTPException(404, "Original sale was not found.")
        prior_refunds = db.scalars(select(CommissionEntry).where(CommissionEntry.note == f"Refund against {payload.original_sale_reference}")).all()
        refunded_so_far = sum((abs(r.original_amount) for r in prior_refunds), Decimal("0.00"))
        if refunded_so_far + payload.refund_amount > sale.original_amount:
            raise HTTPException(422, "Cumulative refunds cannot exceed the original sale amount.")
        already = db.scalar(select(CommissionEntry).where(CommissionEntry.provider_reference == payload.provider_reference))
        if already:
            raise HTTPException(409, "This refund reference has already been recorded.")
        gross_cad = money(payload.refund_amount * sale.fx_rate_to_cad)
        commission_adjustment = money(gross_cad * COMMISSION_RATE)
        row = CommissionEntry(provider_reference=payload.provider_reference, seller_id=sale.seller_id, entry_type="refund", original_amount=payload.refund_amount, original_currency=sale.original_currency, fx_rate_to_cad=sale.fx_rate_to_cad, gross_cad=-gross_cad, commission_cad=-commission_adjustment, note=f"Refund against {payload.original_sale_reference}")
        db.add(row); db.commit(); db.refresh(row)
        return {"entry_id":row.id, "refund_amount":str(row.original_amount), "currency":row.original_currency, "gross_cad_adjustment":str(row.gross_cad), "commission_cad_adjustment":str(row.commission_cad)}
    finally:
        db.close()

@app.get("/api/admin/ledger/summary")
def ledger_summary(x_admin_key: Optional[str] = Header(default=None)):
    require_admin(x_admin_key)
    db = SessionLocal()
    try:
        rows = db.scalars(select(CommissionEntry)).all()
        total = sum((r.commission_cad for r in rows), Decimal("0.00"))
        return {"currency":"CAD", "commission_total_cad":str(money(total)), "entries":len(rows), "note":"Append-only payment/refund records. Only record verified payment-provider events."}
    finally:
        db.close()
