import os
from pathlib import Path
from urllib.parse import urlparse

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import Boolean, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

BASE_DIR = Path(__file__).resolve().parent
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'local_dev.db'}")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

engine_options = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False}
engine = create_engine(DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

class Seller(Base):
    __tablename__ = "sellers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_name: Mapped[str] = mapped_column(String(160), nullable=False)
    owner_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    store_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    seller_channel: Mapped[str] = mapped_column(String(80), nullable=False)
    agreed_5pct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending_review")

class SellerRegistration(BaseModel):
    store_name: str = Field(min_length=2, max_length=160)
    owner_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    country: str = Field(min_length=2, max_length=100)
    city: str = Field(min_length=1, max_length=120)
    store_url: str = Field(min_length=4, max_length=2048)
    seller_channel: str = Field(min_length=1, max_length=80)
    agreed_5pct: bool

app = FastAPI(title="Global AI Toy Finder", version="0.2.0")
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")
COUNTRY_CONFIG = {
    "UNITED STATES": {"gl": "us", "domain": "google.com", "sym": "$", "curr": "USD"},
    "CANADA": {"gl": "ca", "domain": "google.ca", "sym": "CA$", "curr": "CAD"},
    "BRAZIL": {"gl": "br", "domain": "google.com.br", "sym": "R$", "curr": "BRL"},
    "UNITED KINGDOM": {"gl": "uk", "domain": "google.co.uk", "sym": "£", "curr": "GBP"},
    "GREENLAND": {"gl": "dk", "domain": "google.dk", "sym": "DKK ", "curr": "DKK"},
    "SCOTLAND": {"gl": "uk", "domain": "google.co.uk", "sym": "£", "curr": "GBP"},
    "QATAR": {"gl": "qa", "domain": "google.com.qa", "sym": "QAR ", "curr": "QAR"},
    "UNITED ARAB EMIRATES": {"gl": "ae", "domain": "google.ae", "sym": "AED ", "curr": "AED"},
    "KINGDOM OF SAUDI ARABIA": {"gl": "sa", "domain": "google.com.sa", "sym": "SAR ", "curr": "SAR"},
    "DAMMAM": {"gl": "sa", "domain": "google.com.sa", "sym": "SAR ", "curr": "SAR"},
    "OMAN": {"gl": "om", "domain": "google.com.om", "sym": "OMR ", "curr": "OMR"},
    "YEMEN": {"gl": "ye", "domain": "google.com", "sym": "YER ", "curr": "YER"},
    "KUWAIT": {"gl": "kw", "domain": "google.com.kw", "sym": "KWD ", "curr": "KWD"},
    "ITALY": {"gl": "it", "domain": "google.it", "sym": "€", "curr": "EUR"},
    "INDIA": {"gl": "in", "domain": "google.co.in", "sym": "₹", "curr": "INR"},
    "PAKISTAN": {"gl": "pk", "domain": "google.com.pk", "sym": "Rs ", "curr": "PKR"},
    "BANGLADESH": {"gl": "bd", "domain": "google.com.bd", "sym": "৳", "curr": "BDT"},
    "NEPAL": {"gl": "np", "domain": "google.com.np", "sym": "NPR ", "curr": "NPR"},
    "PHILIPPINES": {"gl": "ph", "domain": "google.com.ph", "sym": "₱", "curr": "PHP"},
    "INDONESIA": {"gl": "id", "domain": "google.co.id", "sym": "Rp ", "curr": "IDR"},
    "SINGAPORE": {"gl": "sg", "domain": "google.com.sg", "sym": "S$", "curr": "SGD"},
    "AUSTRALIA": {"gl": "au", "domain": "google.com.au", "sym": "A$", "curr": "AUD"},
    "MALDIVES": {"gl": "mv", "domain": "google.mv", "sym": "MVR ", "curr": "MVR"},
    "SRI LANKA": {"gl": "lk", "domain": "google.lk", "sym": "LKR ", "curr": "LKR"}
}

AGE_KEYWORDS = {
    "0-3 Years": "toddler baby 0-3 years",
    "4-7 Years": "kids 4-7 years",
    "8-12 Years": "kids 8-12 years",
    "13-17 Years": "teen 13+ years",
    "18+ Years": "adult collector 18+ scale model"
}

MATERIAL_KEYWORDS = {
    "Educational Toys": "educational STEM learning",
    "Baby Toys": "baby infant sensory safe",
    "Mind Testing Toys": "brain teaser puzzle logic IQ",
    "Die-Cast Metal (3+ Yrs)": "die-cast metal",
    "Stainless Steel (8+ Yrs)": "stainless steel metal construction",
    "Collector Alloy (18+ Yrs)": "diecast alloy collector metal",
    "BPA-Free Plastic (0+ Yrs)": "BPA free plastic"
}

@app.on_event("startup")
def create_tables():
    Base.metadata.create_all(bind=engine)

@app.get("/health")
def health():
    return {"status": "ok", "environment": os.getenv("RENDER", "local")}

@app.get("/")
def serve_homepage():
    return FileResponse(BASE_DIR / "index.html", headers={"Cache-Control": "no-store"})

@app.post("/api/register-seller")
def register_seller(seller: SellerRegistration):
    if not seller.agreed_5pct:
        raise HTTPException(status_code=400, detail="You must agree to the 5% commission policy.")
    candidate = seller.store_url.strip()
    if not candidate.startswith(("https://", "http://")):
        candidate = "https://" + candidate
    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(status_code=400, detail="Enter a valid store website URL.")
    with SessionLocal() as db:
        existing = db.scalar(select(Seller).where(Seller.email == str(seller.email).lower()))
        if existing:
            raise HTTPException(status_code=409, detail="A seller account with this email already exists.")
        record = Seller(
            store_name=seller.store_name.strip(), owner_name=seller.owner_name.strip(),
            email=str(seller.email).lower(), country=seller.country.strip(), city=seller.city.strip(),
            store_url=candidate, seller_channel=seller.seller_channel.strip(),
            agreed_5pct=True, status="pending_review"
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return {"status": "success", "seller_id": record.id,
                "message": f"Thanks, {record.store_name}. Your application was received and is pending review."}

@app.get("/api/search-toys")
def search_toys(query: str = "car", country: str = "CANADA", province: str = "",
                city: str = "", postal_code: str = "", age: str = "All", metal: str = "All"):
    country_key = country.strip().upper()
    cfg = COUNTRY_CONFIG.get(country_key, COUNTRY_CONFIG["CANADA"])
    if not SERPAPI_KEY:
        raise HTTPException(status_code=503, detail="Product search is not configured yet. Add SERPAPI_KEY in Render environment variables.")
    age_term = AGE_KEYWORDS.get(age, "")
    material_term = MATERIAL_KEYWORDS.get(metal, "")
    search_text = " ".join(x for x in (query.strip(), age_term, material_term, "toy") if x)
    location = ", ".join(x for x in (city.strip(), province.strip(), postal_code.strip(), country.strip()) if x)
    endpoint = "https://serpapi.com/search.json"

    def shopping(params):
        response = requests.get(endpoint, params={**params, "engine": "google_shopping", "hl": "en", "api_key": SERPAPI_KEY}, timeout=20)
        response.raise_for_status()
        payload = response.json()
        if payload.get("error"):
            raise HTTPException(status_code=502, detail="The product search provider returned an error.")
        return payload.get("shopping_results", [])

    try:
        local = shopping({"q": f"{search_text} {city}".strip(), "gl": cfg["gl"], "google_domain": cfg["domain"]})
        other_gl = "us" if cfg["gl"] != "us" else "gb"
        international = shopping({"q": f"{search_text} international shipping", "gl": other_gl})
    except requests.RequestException:
        raise HTTPException(status_code=502, detail="Product search is temporarily unavailable. Please try again.")

    def normalize(item, label):
        return {
            "title": item.get("title", "Product"),
            "seller": item.get("source", "Seller not specified"),
            "price": item.get("price", "Price unavailable"),
            "extracted_price": item.get("extracted_price"),
            "delivery": item.get("delivery", "Shipping details must be confirmed by the seller"),
            "city_badge": label, "image_url": item.get("thumbnail", ""),
            "buy_link": "", "seller_type": "External search result",
            "age_category": age, "metal_years": metal
        }

    return {"area_label": location,
            "local_offers": [normalize(x, f"Search result for {country}") for x in local[:10]],
            "international_offers": [normalize(x, "International search result") for x in international[:8]],
            "notice": "Search listings are discovery results, not verified marketplace inventory. On-site checkout is not enabled yet."}
