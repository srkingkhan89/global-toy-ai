import os, re, secrets, hashlib, logging
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, List

import requests
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, Numeric, Text, UniqueConstraint, select, inspect, text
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
    store_url = Column(String(500), nullable=False, default="")
    store_address = Column(String(500), nullable=False, default="")
    password_hash = Column(String(256), nullable=True)
    seller_channel = Column(String(40), nullable=False, default="Online Store")
    delivery_available = Column(Boolean, nullable=False, default=False)
    in_store_pickup = Column(Boolean, nullable=False, default=False)
    agreed_5pct = Column(Boolean, nullable=False, default=False)
    status = Column(String(24), nullable=False, default="active")
    plan_code = Column(String(24), nullable=False, default="standard")
    subscription_status = Column(String(24), nullable=False, default="not_billed")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class SellerToy(Base):
    __tablename__ = "seller_toys"
    id = Column(Integer, primary_key=True)
    seller_id = Column(Integer, nullable=False, index=True)
    title = Column(String(200), nullable=False)
    price = Column(Numeric(14, 2), nullable=False)
    currency = Column(String(3), nullable=False)
    image_url = Column(String(1000), default="")
    product_url = Column(String(1000), nullable=False, default="")
    category = Column(String(80), nullable=False, default="Educational Toys")
    description = Column(Text, default="")
    age_range = Column(String(24), nullable=False, default="All ages")
    quantity = Column(Integer, nullable=False, default=1)
    status = Column(String(24), nullable=False, default="published")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class SellerSession(Base):
    __tablename__ = "seller_sessions"
    id = Column(Integer, primary_key=True)
    seller_id = Column(Integer, nullable=False, index=True)
    actor_type = Column(String(16), nullable=False, default="owner")
    staff_id = Column(Integer, nullable=True)
    role = Column(String(24), nullable=False, default="owner")
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class ListingView(Base):
    __tablename__ = "listing_views"
    id = Column(Integer, primary_key=True)
    toy_id = Column(Integer, nullable=False, index=True)
    seller_id = Column(Integer, nullable=False, index=True)
    viewed_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)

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


class StoreLocation(Base):
    __tablename__ = "store_locations"
    id = Column(Integer, primary_key=True)
    seller_id = Column(Integer, nullable=False, index=True)
    name = Column(String(160), nullable=False)
    address = Column(String(500), nullable=False)
    city = Column(String(100), nullable=False)
    province = Column(String(100), default="")
    country = Column(String(100), nullable=False)
    postal_code = Column(String(32), default="")
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class SellerStaff(Base):
    __tablename__ = "seller_staff"
    id = Column(Integer, primary_key=True)
    seller_id = Column(Integer, nullable=False, index=True)
    name = Column(String(160), nullable=False)
    email = Column(String(254), nullable=False, unique=True, index=True)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(24), nullable=False, default="manager")
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class Promotion(Base):
    __tablename__ = "seller_promotions"
    id = Column(Integer, primary_key=True)
    seller_id = Column(Integer, nullable=False, index=True)
    toy_id = Column(Integer, nullable=True, index=True)
    title = Column(String(160), nullable=False)
    description = Column(String(1000), default="")
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(24), nullable=False, default="scheduled")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class SupportRequest(Base):
    __tablename__ = "seller_support_requests"
    id = Column(Integer, primary_key=True)
    seller_id = Column(Integer, nullable=False, index=True)
    subject = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    priority = Column(String(20), nullable=False, default="normal")
    status = Column(String(24), nullable=False, default="open")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class VisitorEvent(Base):
    __tablename__ = "visitor_events"
    id = Column(Integer, primary_key=True)
    seller_id = Column(Integer, nullable=False, index=True)
    toy_id = Column(Integer, nullable=True, index=True)
    visitor_hash = Column(String(64), nullable=False, index=True)
    viewed_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)

Base.metadata.create_all(bind=engine)

# Additive migrations keep existing Render databases usable.
def ensure_column(table_name, column_name, sql_type):
    existing = {column["name"] for column in inspect(engine).get_columns(table_name)}
    if column_name not in existing:
        with engine.begin() as connection:
            connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {sql_type}"))

for table_name, column_name, sql_type in [
    ("sellers", "store_address", "VARCHAR(500) NOT NULL DEFAULT ''"),
    ("sellers", "password_hash", "VARCHAR(256)"),
    ("sellers", "delivery_available", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("sellers", "in_store_pickup", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("seller_toys", "category", "VARCHAR(80) NOT NULL DEFAULT 'Educational Toys'"),
    ("seller_toys", "description", "TEXT"),
    ("seller_toys", "age_range", "VARCHAR(24) NOT NULL DEFAULT 'All ages'"),
    ("seller_toys", "quantity", "INTEGER NOT NULL DEFAULT 1"),
    ("sellers", "plan_code", "VARCHAR(24) NOT NULL DEFAULT 'standard'"),
    ("sellers", "subscription_status", "VARCHAR(24) NOT NULL DEFAULT 'not_billed'"),
    ("seller_sessions", "actor_type", "VARCHAR(16) NOT NULL DEFAULT 'owner'"),
    ("seller_sessions", "staff_id", "INTEGER"),
    ("seller_sessions", "role", "VARCHAR(24) NOT NULL DEFAULT 'owner'"),
]:
    ensure_column(table_name, column_name, sql_type)

app = FastAPI(title="Global AI Toy Finder API", version="2.0.0")
logger = logging.getLogger("global_toy_finder.search")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("ALLOWED_ORIGINS", "*").split(","), allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"], allow_headers=["Content-Type", "X-Admin-Key", "Authorization"])
SERPER_API_KEY = os.getenv("SERPER_API_KEY", "")
# Optional legacy fallback; Serper is the primary shopping provider.
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "")
COMMISSION_RATE = Decimal("0.00")
PLAN_CATALOG = {
    "standard": {"name": "Standard", "price_cad": "4.99", "active_listing_limit": 10},
    "advance": {"name": "Advance", "price_cad": "12.99", "active_listing_limit": 50},
    "advance_pro": {"name": "Advance Pro", "price_cad": "24.99", "active_listing_limit": 250},
    "pro": {"name": "Pro", "price_cad": "49.99", "active_listing_limit": None},
}

COUNTRY_ISO = {"AFGHANISTAN": "af", "ALBANIA": "al", "ALGERIA": "dz", "AMERICAN SAMOA": "as", "ANDORRA": "ad", "ANGOLA": "ao", "ANGUILLA": "ai", "ANTARCTICA": "aq", "ANTIGUA AND BARBUDA": "ag", "ARGENTINA": "ar", "ARMENIA": "am", "ARUBA": "aw", "AUSTRALIA": "au", "AUSTRIA": "at", "AZERBAIJAN": "az", "BAHAMAS": "bs", "BAHRAIN": "bh", "BANGLADESH": "bd", "BARBADOS": "bb", "BELARUS": "by", "BELGIUM": "be", "BELIZE": "bz", "BENIN": "bj", "BERMUDA": "bm", "BHUTAN": "bt", "BOLIVIA": "bo", "BOLIVIA, PLURINATIONAL STATE OF": "bo", "BONAIRE, SINT EUSTATIUS AND SABA": "bq", "BOSNIA AND HERZEGOVINA": "ba", "BOTSWANA": "bw", "BOUVET ISLAND": "bv", "BRAZIL": "br", "BRITISH INDIAN OCEAN TERRITORY": "io", "BRUNEI": "bn", "BRUNEI DARUSSALAM": "bn", "BULGARIA": "bg", "BURKINA FASO": "bf", "BURUNDI": "bi", "CABO VERDE": "cv", "CAMBODIA": "kh", "CAMEROON": "cm", "CANADA": "ca", "CAPE VERDE": "cv", "CAYMAN ISLANDS": "ky", "CENTRAL AFRICAN REPUBLIC": "cf", "CHAD": "td", "CHILE": "cl", "CHINA": "cn", "CHRISTMAS ISLAND": "cx", "COCOS (KEELING) ISLANDS": "cc", "COLOMBIA": "co", "COMOROS": "km", "CONGO": "cg", "CONGO, THE DEMOCRATIC REPUBLIC OF THE": "cd", "COOK ISLANDS": "ck", "COSTA RICA": "cr", "CROATIA": "hr", "CUBA": "cu", "CURAÇAO": "cw", "CYPRUS": "cy", "CZECH REPUBLIC": "cz", "CZECHIA": "cz", "CÔTE D'IVOIRE": "ci", "DENMARK": "dk", "DJIBOUTI": "dj", "DOMINICA": "dm", "DOMINICAN REPUBLIC": "do", "ECUADOR": "ec", "EGYPT": "eg", "EL SALVADOR": "sv", "EQUATORIAL GUINEA": "gq", "ERITREA": "er", "ESTONIA": "ee", "ESWATINI": "sz", "ETHIOPIA": "et", "FALKLAND ISLANDS (MALVINAS)": "fk", "FAROE ISLANDS": "fo", "FIJI": "fj", "FINLAND": "fi", "FRANCE": "fr", "FRENCH GUIANA": "gf", "FRENCH POLYNESIA": "pf", "FRENCH SOUTHERN TERRITORIES": "tf", "GABON": "ga", "GAMBIA": "gm", "GEORGIA": "ge", "GERMANY": "de", "GHANA": "gh", "GIBRALTAR": "gi", "GREECE": "gr", "GREENLAND": "gl", "GRENADA": "gd", "GUADELOUPE": "gp", "GUAM": "gu", "GUATEMALA": "gt", "GUERNSEY": "gg", "GUINEA": "gn", "GUINEA-BISSAU": "gw", "GUYANA": "gy", "HAITI": "ht", "HEARD ISLAND AND MCDONALD ISLANDS": "hm", "HOLY SEE (VATICAN CITY STATE)": "va", "HONDURAS": "hn", "HONG KONG": "hk", "HUNGARY": "hu", "ICELAND": "is", "INDIA": "in", "INDONESIA": "id", "IRAN": "ir", "IRAN, ISLAMIC REPUBLIC OF": "ir", "IRAQ": "iq", "IRELAND": "ie", "ISLE OF MAN": "im", "ISRAEL": "il", "ITALY": "it", "IVORY COAST": "ci", "JAMAICA": "jm", "JAPAN": "jp", "JERSEY": "je", "JORDAN": "jo", "KAZAKHSTAN": "kz", "KENYA": "ke", "KIRIBATI": "ki", "KOREA, DEMOCRATIC PEOPLE'S REPUBLIC OF": "kp", "KOREA, REPUBLIC OF": "kr", "KUWAIT": "kw", "KYRGYZSTAN": "kg", "LAO PEOPLE'S DEMOCRATIC REPUBLIC": "la", "LAOS": "la", "LATVIA": "lv", "LEBANON": "lb", "LESOTHO": "ls", "LIBERIA": "lr", "LIBYA": "ly", "LIECHTENSTEIN": "li", "LITHUANIA": "lt", "LUXEMBOURG": "lu", "MACAO": "mo", "MACEDONIA": "mk", "MADAGASCAR": "mg", "MALAWI": "mw", "MALAYSIA": "my", "MALDIVES": "mv", "MALI": "ml", "MALTA": "mt", "MARSHALL ISLANDS": "mh", "MARTINIQUE": "mq", "MAURITANIA": "mr", "MAURITIUS": "mu", "MAYOTTE": "yt", "MEXICO": "mx", "MICRONESIA, FEDERATED STATES OF": "fm", "MOLDOVA": "md", "MOLDOVA, REPUBLIC OF": "md", "MONACO": "mc", "MONGOLIA": "mn", "MONTENEGRO": "me", "MONTSERRAT": "ms", "MOROCCO": "ma", "MOZAMBIQUE": "mz", "MYANMAR": "mm", "NAMIBIA": "na", "NAURU": "nr", "NEPAL": "np", "NETHERLANDS": "nl", "NEW CALEDONIA": "nc", "NEW ZEALAND": "nz", "NICARAGUA": "ni", "NIGER": "ne", "NIGERIA": "ng", "NIUE": "nu", "NORFOLK ISLAND": "nf", "NORTH KOREA": "kp", "NORTH MACEDONIA": "mk", "NORTHERN MARIANA ISLANDS": "mp", "NORWAY": "no", "OMAN": "om", "PAKISTAN": "pk", "PALAU": "pw", "PALESTINE, STATE OF": "ps", "PANAMA": "pa", "PAPUA NEW GUINEA": "pg", "PARAGUAY": "py", "PERU": "pe", "PHILIPPINES": "ph", "PITCAIRN": "pn", "POLAND": "pl", "PORTUGAL": "pt", "PUERTO RICO": "pr", "QATAR": "qa", "ROMANIA": "ro", "RUSSIA": "ru", "RUSSIAN FEDERATION": "ru", "RWANDA": "rw", "RÉUNION": "re", "SAINT BARTHÉLEMY": "bl", "SAINT HELENA, ASCENSION AND TRISTAN DA CUNHA": "sh", "SAINT KITTS AND NEVIS": "kn", "SAINT LUCIA": "lc", "SAINT MARTIN (FRENCH PART)": "mf", "SAINT PIERRE AND MIQUELON": "pm", "SAINT VINCENT AND THE GRENADINES": "vc", "SAMOA": "ws", "SAN MARINO": "sm", "SAO TOME AND PRINCIPE": "st", "SAUDI ARABIA": "sa", "SENEGAL": "sn", "SERBIA": "rs", "SEYCHELLES": "sc", "SIERRA LEONE": "sl", "SINGAPORE": "sg", "SINT MAARTEN (DUTCH PART)": "sx", "SLOVAKIA": "sk", "SLOVENIA": "si", "SOLOMON ISLANDS": "sb", "SOMALIA": "so", "SOUTH AFRICA": "za", "SOUTH GEORGIA AND THE SOUTH SANDWICH ISLANDS": "gs", "SOUTH KOREA": "kr", "SOUTH SUDAN": "ss", "SPAIN": "es", "SRI LANKA": "lk", "SUDAN": "sd", "SURINAME": "sr", "SVALBARD AND JAN MAYEN": "sj", "SWAZILAND": "sz", "SWEDEN": "se", "SWITZERLAND": "ch", "SYRIA": "sy", "SYRIAN ARAB REPUBLIC": "sy", "TAIWAN": "tw", "TAIWAN, PROVINCE OF CHINA": "tw", "TAJIKISTAN": "tj", "TANZANIA": "tz", "TANZANIA, UNITED REPUBLIC OF": "tz", "THAILAND": "th", "TIMOR-LESTE": "tl", "TOGO": "tg", "TOKELAU": "tk", "TONGA": "to", "TRINIDAD AND TOBAGO": "tt", "TUNISIA": "tn", "TURKMENISTAN": "tm", "TURKS AND CAICOS ISLANDS": "tc", "TUVALU": "tv", "TÜRKIYE": "tr", "UGANDA": "ug", "UKRAINE": "ua", "UNITED ARAB EMIRATES": "ae", "UNITED KINGDOM": "gb", "UNITED STATES": "us", "UNITED STATES MINOR OUTLYING ISLANDS": "um", "URUGUAY": "uy", "UZBEKISTAN": "uz", "VANUATU": "vu", "VENEZUELA": "ve", "VENEZUELA, BOLIVARIAN REPUBLIC OF": "ve", "VIET NAM": "vn", "VIRGIN ISLANDS, BRITISH": "vg", "VIRGIN ISLANDS, U.S.": "vi", "WALLIS AND FUTUNA": "wf", "WESTERN SAHARA": "eh", "YEMEN": "ye", "ZAMBIA": "zm", "ZIMBABWE": "zw", "ÅLAND ISLANDS": "ax"}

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

AGE_KEYWORDS = {"0-3 Years":"baby toddler 0-3 years", "4-7 Years":"kids 4-7 years", "8-12 Years":"kids 8-12 years", "13-17 Years":"teen toys 13-17 years"}
MATERIAL_KEYWORDS = {"Educational Toys":"educational STEM learning", "Baby Toys":"baby infant sensory", "Mind Testing Toys":"brain teaser puzzle logic", "Die-Cast Metal (3+ Yrs)":"die-cast toy vehicles", "Stainless Steel (8+ Yrs)":"stainless steel toy"}

ALLOWED_TOY_CATEGORIES = {
    "Educational Toys", "Baby & Toddler Toys", "Building & Construction Toys",
    "Dolls & Action Figures", "Plush & Soft Toys", "Puzzles & Board Games",
    "Outdoor & Sports Toys", "Arts, Crafts & Creative Toys", "Musical Toys",
    "Remote-Control Toys", "Vehicles & Toy Models", "Pretend Play Toys",
    "Collectible Toys (Under 18)", "Other Children's Toys"
}
ALLOWED_AGE_RANGES = {"All ages", "0-3 Years", "4-7 Years", "8-12 Years", "13-17 Years"}
BLOCKED_PRODUCT_TERMS = re.compile(
    r"\b(adult|18\s*\+|18\s+and\s+up|ages?\s+18|xxx|sex(?:ual)?|porn(?:ography)?|erotic|lingerie|"
    r"vibrator|dildo|fetish|weapon|firearm|ammunition|gun|rifle|pistol|knife|"
    r"switchblade|taser|pepper spray|cigarette|tobacco|vape|alcohol|cannabis|"
    r"marijuana|thc|cocaine|heroin|drug paraphernalia)\b", re.I
)

def validate_toy_content(title: str, description: str, category: str, age_range: str):
    if category not in ALLOWED_TOY_CATEGORIES:
        raise HTTPException(422, "Choose a permitted children's toy category.")
    if age_range not in ALLOWED_AGE_RANGES:
        raise HTTPException(422, "Toy age range must be suitable for ages 0–17.")
    if BLOCKED_PRODUCT_TERMS.search(f"{title} {description}"):
        raise HTTPException(422, "This listing is not permitted. Global AI Toy Finder accepts children's toys only.")
    if len(title.strip()) < 2:
        raise HTTPException(422, "Enter a valid toy name.")

class SellerToySubmission(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    category: str = Field(default="Educational Toys", max_length=80)
    age_range: str = Field(default="All ages", max_length=24)
    price: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)
    quantity: int = Field(default=1, ge=0, le=100000)
    image_url: str = Field(default="", max_length=1000)
    product_url: str = Field(default="", max_length=1000)

class SellerRegistration(BaseModel):
    store_name: str = Field(min_length=2, max_length=160)
    owner_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=10, max_length=128)
    country: str = Field(min_length=2, max_length=100)
    province: str = Field(default="", max_length=100)
    city: str = Field(min_length=1, max_length=100)
    store_address: str = Field(min_length=5, max_length=500)
    postal_code: str = Field(default="", max_length=32)
    store_url: str = Field(default="", max_length=500)
    delivery_available: bool = False
    in_store_pickup: bool = False

class SellerFulfilmentUpdate(BaseModel):
    delivery_available: bool = False
    in_store_pickup: bool = False

class SellerLogin(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

class SellerProfileUpdate(BaseModel):
    store_name: str = Field(min_length=2, max_length=160)
    owner_name: str = Field(min_length=2, max_length=160)
    country: str = Field(min_length=2, max_length=100)
    province: str = Field(default="", max_length=100)
    city: str = Field(min_length=1, max_length=100)
    store_address: str = Field(min_length=5, max_length=500)
    postal_code: str = Field(default="", max_length=32)
    store_url: str = Field(default="", max_length=500)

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


def seller_plan_info(db, seller):
    code = seller.plan_code if seller.plan_code in PLAN_CATALOG else "standard"
    plan = PLAN_CATALOG[code]
    active_count = len(db.scalars(select(SellerToy).where(SellerToy.seller_id == seller.id, SellerToy.status == "published")).all())
    return {"plan_code": code, "plan_name": plan["name"], "price_cad_per_month": plan["price_cad"],
            "active_listing_limit": plan["active_listing_limit"], "active_listings": active_count,
            "subscription_status": seller.subscription_status, "billing_enabled": False}

def money(v):
    return Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def require_admin(key):
    if not ADMIN_API_KEY or not secrets.compare_digest(key or "", ADMIN_API_KEY):
        raise HTTPException(401, "Admin authentication failed.")

def valid_store_url(url):
    return bool(re.match(r"^https?://", url, re.I)) and not any(x in url for x in [" ", "\n"])


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240000)
    return "pbkdf2_sha256$240000$" + salt.hex() + "$" + digest.hex()

def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations))
        return secrets.compare_digest(candidate.hex(), digest_hex)
    except (ValueError, TypeError):
        return False

def create_seller_session(db, seller_id: int, actor_type="owner", staff_id=None, role="owner"):
    raw_token = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    db.add(SellerSession(seller_id=seller_id, actor_type=actor_type, staff_id=staff_id, role=role, token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(days=30)))
    return raw_token

def require_seller(authorization: Optional[str], db):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Please sign in to your seller account.")
    raw_token = authorization.split(" ", 1)[1].strip()
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    session = db.scalar(select(SellerSession).where(SellerSession.token_hash == token_hash))
    if not session:
        raise HTTPException(401, "Seller session is invalid. Please sign in again.")
    expiry = session.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if expiry <= datetime.now(timezone.utc):
        db.delete(session); db.commit()
        raise HTTPException(401, "Seller session expired. Please sign in again.")
    seller = db.get(Seller, session.seller_id)
    if not seller or seller.status not in {"active", "approved"}:
        raise HTTPException(403, "This seller account is not active.")
    if getattr(session, "actor_type", "owner") == "staff":
        staff = db.get(SellerStaff, session.staff_id) if session.staff_id else None
        if not staff or not staff.active:
            db.delete(session); db.commit()
            raise HTTPException(403, "This staff account is disabled.")
        session.role = staff.role
    return seller, session

def require_role(session, allowed):
    role = getattr(session, "role", "owner") or "owner"
    if role not in allowed:
        raise HTTPException(403, "Your staff role does not have permission to perform this action.")

def seller_public(seller):
    return {"id": seller.id, "store_name": seller.store_name, "owner_name": seller.owner_name,
        "email": seller.email, "country": seller.country, "province": seller.province or "",
        "city": seller.city, "store_address": seller.store_address or "",
        "postal_code": seller.postal_code or "", "store_url": seller.store_url or "",
        "delivery_available": bool(seller.delivery_available), "in_store_pickup": bool(seller.in_store_pickup),
        "status": seller.status, "plan_code": seller.plan_code or "standard",
        "plan_name": PLAN_CATALOG.get(seller.plan_code or "standard", PLAN_CATALOG["standard"])["name"]}

@app.get("/seller-registration")
@app.get("/seller-dashboard")
@app.get("/subscription")
@app.get("/about")
@app.get("/privacy-policy")
@app.get("/terms")
def public_page():
    return FileResponse(os.path.join(APP_DIR, "index.html"), headers={"Cache-Control":"no-store"})

@app.get("/robots.txt")
def robots_txt(request: Request):
    base = str(request.base_url).rstrip("/")
    return PlainTextResponse(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n")

@app.get("/sitemap.xml")
def sitemap_xml(request: Request):
    base = str(request.base_url).rstrip("/")
    paths = ["/", "/seller-registration", "/subscription", "/about", "/privacy-policy", "/terms"]
    entries = "".join(f"<url><loc>{base}{path}</loc></url>" for path in paths)
    xml = '<?xml version="1.0" encoding="UTF-8"?>' + f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>'
    return Response(content=xml, media_type="application/xml")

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
    if payload.store_url and not valid_store_url(payload.store_url):
        raise HTTPException(422, "Store website must start with https:// or http://.")
    if not (payload.delivery_available or payload.in_store_pickup):
        raise HTTPException(422, "Choose delivery, in-store purchase, or both.")
    db = SessionLocal()
    try:
        seller = Seller(store_name=payload.store_name.strip(), owner_name=payload.owner_name.strip(),
            email=payload.email.lower().strip(), country=payload.country.strip(),
            province=payload.province.strip(), city=payload.city.strip(),
            postal_code=payload.postal_code.strip(), store_address=payload.store_address.strip(),
            store_url=payload.store_url.strip(), password_hash=hash_password(payload.password),
            delivery_available=payload.delivery_available, in_store_pickup=payload.in_store_pickup,
            seller_channel="Online Store", agreed_5pct=False, status="active", plan_code="standard", subscription_status="not_billed")
        db.add(seller); db.flush()
        token = create_seller_session(db, seller.id)
        db.commit(); db.refresh(seller)
        return {"status":"active", "message":"Your seller account is ready. Your dashboard is opening now. Permitted toy listings publish automatically.",
                "seller_id":seller.id, "access_token":token, "seller":seller_public(seller)}
    except IntegrityError:
        db.rollback(); raise HTTPException(409, "A seller account with this email already exists. Please sign in instead.")
    finally:
        db.close()

@app.post("/api/seller/login")
def seller_login(payload: SellerLogin):
    db = SessionLocal()
    try:
        email = payload.email.lower().strip()
        seller = db.scalar(select(Seller).where(Seller.email == email))
        if seller and seller.password_hash and verify_password(payload.password, seller.password_hash):
            if seller.status not in {"active", "approved"}:
                raise HTTPException(403, "This seller account is not active.")
            token = create_seller_session(db, seller.id)
            db.commit()
            return {"access_token":token, "seller":seller_public(seller), "actor":{"type":"owner","role":"owner"}}
        staff = db.scalar(select(SellerStaff).where(SellerStaff.email == email, SellerStaff.active == True))
        if staff and verify_password(payload.password, staff.password_hash):
            seller = db.get(Seller, staff.seller_id)
            if not seller or seller.status not in {"active", "approved"}:
                raise HTTPException(403, "This store account is not active.")
            token = create_seller_session(db, seller.id, "staff", staff.id, staff.role)
            db.commit()
            return {"access_token":token, "seller":seller_public(seller), "actor":{"type":"staff","name":staff.name,"role":staff.role}}
        raise HTTPException(401, "Email or password is incorrect. Existing accounts created before seller login was added may need account migration.")
    finally:
        db.close()

@app.get("/api/seller/profile")
def get_seller_profile(authorization: Optional[str] = Header(default=None)):
    db = SessionLocal()
    try:
        seller, _ = require_seller(authorization, db)
        return {"seller":seller_public(seller)}
    finally:
        db.close()

@app.put("/api/seller/profile")
def update_seller_profile(payload: SellerProfileUpdate, authorization: Optional[str] = Header(default=None)):
    if payload.store_url and not valid_store_url(payload.store_url):
        raise HTTPException(422, "Store website must be a valid http or https URL.")
    db = SessionLocal()
    try:
        seller, actor = require_seller(authorization, db)
        require_role(actor, {"owner"})
        for field in ["store_name","owner_name","country","province","city","store_address","postal_code","store_url"]:
            setattr(seller, field, getattr(payload, field).strip())
        db.commit(); db.refresh(seller)
        return {"seller":seller_public(seller), "message":"Seller profile updated."}
    finally:
        db.close()

@app.put("/api/seller/fulfilment")
def update_seller_fulfilment(payload: SellerFulfilmentUpdate, authorization: Optional[str] = Header(default=None)):
    if not (payload.delivery_available or payload.in_store_pickup):
        raise HTTPException(422, "Choose delivery, in-store purchase, or both.")
    db = SessionLocal()
    try:
        seller, actor = require_seller(authorization, db)
        require_role(actor, {"owner"})
        seller.delivery_available = payload.delivery_available
        seller.in_store_pickup = payload.in_store_pickup
        db.commit(); db.refresh(seller)
        return {"seller": seller_public(seller), "message": "Delivery and in-store purchase options updated."}
    finally:
        db.close()

@app.post("/api/seller/logout")
def seller_logout(authorization: Optional[str] = Header(default=None)):
    db = SessionLocal()
    try:
        _, session = require_seller(authorization, db)
        db.delete(session); db.commit()
        return {"message":"Signed out."}
    finally:
        db.close()

def seller_toy_public(toy):
    return {"id":toy.id, "title":toy.title, "description":toy.description or "",
        "category":toy.category, "age_range":toy.age_range, "price":str(toy.price),
        "currency":toy.currency, "quantity":toy.quantity, "image_url":toy.image_url or "",
        "product_url":toy.product_url or "", "status":toy.status}

@app.get("/api/seller/subscription")
def get_seller_subscription(authorization: Optional[str] = Header(default=None)):
    db = SessionLocal()
    try:
        seller, _ = require_seller(authorization, db)
        return {"subscription": seller_plan_info(db, seller), "plans": PLAN_CATALOG,
                "notice": "Plan prices are proposed in CAD. Checkout and automatic billing are not connected yet; no subscription payment is being collected."}
    finally:
        db.close()

@app.get("/api/seller/analytics")
def get_seller_analytics(authorization: Optional[str] = Header(default=None), days: int = Query(30, ge=7, le=365)):
    db = SessionLocal()
    try:
        seller, actor = require_seller(authorization, db)
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        toys = db.scalars(select(SellerToy).where(SellerToy.seller_id == seller.id)).all()
        rows = []
        for toy in toys:
            views = db.scalars(select(ListingView).where(ListingView.toy_id == toy.id, ListingView.viewed_at >= cutoff)).all()
            visitors = db.scalars(select(VisitorEvent).where(VisitorEvent.toy_id == toy.id, VisitorEvent.viewed_at >= cutoff)).all()
            rows.append({"toy_id": toy.id, "title": toy.title, "status": toy.status, "views": len(views),
                         "visitor_days": len({v.visitor_hash for v in visitors})})
        plan_code = seller.plan_code if seller.plan_code in PLAN_CATALOG else "standard"
        basic_enabled = plan_code in {"advance", "advance_pro", "pro"}
        advanced_enabled = plan_code in {"advance_pro", "pro"}
        all_events = db.scalars(select(VisitorEvent).where(VisitorEvent.seller_id == seller.id, VisitorEvent.viewed_at >= cutoff)).all() if advanced_enabled else []
        if not basic_enabled:
            rows = [{"toy_id": x["toy_id"], "title": x["title"], "status": x["status"], "views": 0, "visitor_days": 0} for x in rows]
        return {"plan": seller_plan_info(db, seller), "period_days": days,
                "basic_analytics_enabled": basic_enabled, "advanced_analytics_enabled": advanced_enabled,
                "total_views": sum(x["views"] for x in rows), "visitor_days": len({v.visitor_hash for v in all_events}),
                "listings": rows, "note": "Visitor counts are daily unique visitor estimates (visitor-days), using a daily salted hash of the visitor IP. A returning visitor on another day may be counted again; these are not exact people or sales."}
    finally:
        db.close()

@app.post("/api/listings/{toy_id}/view")
def record_listing_view(toy_id: int, request: Request):
    db = SessionLocal()
    try:
        toy = db.get(SellerToy, toy_id)
        if not toy or toy.status != "published":
            raise HTTPException(404, "Published listing not found.")
        db.add(ListingView(toy_id=toy.id, seller_id=toy.seller_id))
        # Hash the client address with a daily salt; never store the raw address.
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        visitor_source = request.client.host if request.client else "anonymous"
        visitor_hash = hashlib.sha256((day + visitor_source + os.getenv("VISITOR_HASH_SECRET", "local-salt-change-before-launch")).encode()).hexdigest()
        db.add(VisitorEvent(seller_id=toy.seller_id, toy_id=toy.id, visitor_hash=visitor_hash))
        db.commit()
        return {"recorded": True}
    finally:
        db.close()

@app.get("/api/seller/toys")
def seller_list_toys(authorization: Optional[str] = Header(default=None)):
    db = SessionLocal()
    try:
        seller, _ = require_seller(authorization, db)
        toys = db.scalars(select(SellerToy).where(SellerToy.seller_id == seller.id).order_by(SellerToy.created_at.desc())).all()
        return {"toys":[seller_toy_public(toy) for toy in toys]}
    finally:
        db.close()

def save_seller_toy(db, seller, payload, toy=None):
    validate_toy_content(payload.title, payload.description, payload.category, payload.age_range)
    if payload.image_url and not valid_store_url(payload.image_url):
        raise HTTPException(422, "Toy image URL must start with http:// or https://.")
    if payload.product_url and not valid_store_url(payload.product_url):
        raise HTTPException(422, "Product link must start with http:// or https://.")
    if not re.match(r"^[A-Z]{3}$", payload.currency.upper()):
        raise HTTPException(422, "Currency must be a three-letter code such as CAD or USD.")
    if toy is None:
        plan_code = seller.plan_code if seller.plan_code in PLAN_CATALOG else "standard"
        limit = PLAN_CATALOG[plan_code]["active_listing_limit"]
        active_count = len(db.scalars(select(SellerToy).where(SellerToy.seller_id == seller.id, SellerToy.status == "published")).all())
        if limit is not None and active_count >= limit:
            raise HTTPException(403, f"Your {PLAN_CATALOG[plan_code]['name']} plan allows {limit} active toy listings. Higher-tier plan activation requires subscription billing.")
        toy = SellerToy(seller_id=seller.id)
        db.add(toy)
    toy.title = payload.title.strip()
    toy.description = payload.description.strip()
    toy.category = payload.category
    toy.age_range = payload.age_range
    toy.price = payload.price
    toy.currency = payload.currency.upper()
    toy.quantity = payload.quantity
    toy.image_url = payload.image_url.strip()
    toy.product_url = payload.product_url.strip()
    toy.status = "published"
    return toy

@app.post("/api/seller/toys")
def seller_add_toy(payload: SellerToySubmission, authorization: Optional[str] = Header(default=None)):
    db = SessionLocal()
    try:
        seller, actor = require_seller(authorization, db)
        require_role(actor, {"owner", "manager"})
        toy = save_seller_toy(db, seller, payload)
        db.commit(); db.refresh(toy)
        return {"toy":seller_toy_public(toy), "message":"Toy published and added to search results."}
    finally:
        db.close()

@app.put("/api/seller/toys/{toy_id}")
def seller_edit_toy(toy_id: int, payload: SellerToySubmission, authorization: Optional[str] = Header(default=None)):
    db = SessionLocal()
    try:
        seller, actor = require_seller(authorization, db)
        require_role(actor, {"owner", "manager"})
        toy = db.scalar(select(SellerToy).where(SellerToy.id == toy_id, SellerToy.seller_id == seller.id))
        if not toy:
            raise HTTPException(404, "Toy listing not found.")
        save_seller_toy(db, seller, payload, toy)
        db.commit(); db.refresh(toy)
        return {"toy":seller_toy_public(toy), "message":"Toy listing updated."}
    finally:
        db.close()

@app.delete("/api/seller/toys/{toy_id}")
def seller_delete_toy(toy_id: int, authorization: Optional[str] = Header(default=None)):
    db = SessionLocal()
    try:
        seller, actor = require_seller(authorization, db)
        require_role(actor, {"owner", "manager"})
        toy = db.scalar(select(SellerToy).where(SellerToy.id == toy_id, SellerToy.seller_id == seller.id))
        if not toy:
            raise HTTPException(404, "Toy listing not found.")
        db.delete(toy); db.commit()
        return {"message":"Toy listing deleted."}
    finally:
        db.close()


class LocationInput(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    address: str = Field(min_length=5, max_length=500)
    city: str = Field(min_length=1, max_length=100)
    province: str = Field(default="", max_length=100)
    country: str = Field(min_length=2, max_length=100)
    postal_code: str = Field(default="", max_length=32)

class StaffInput(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=10, max_length=128)
    role: str = Field(default="manager")

class StaffLogin(BaseModel):
    email: str
    password: str

class PromotionInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=1000)
    toy_id: Optional[int] = None
    starts_at: datetime
    ends_at: datetime

class SupportInput(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=10, max_length=5000)

@app.get("/api/seller/locations")
def seller_locations(authorization: Optional[str] = Header(default=None)):
    db=SessionLocal()
    try:
        seller, actor=require_seller(authorization,db)
        rows=db.scalars(select(StoreLocation).where(StoreLocation.seller_id==seller.id).order_by(StoreLocation.id)).all()
        return {"locations":[{"id":x.id,"name":x.name,"address":x.address,"city":x.city,"province":x.province,"country":x.country,"postal_code":x.postal_code,"active":x.active} for x in rows]}
    finally: db.close()

@app.post("/api/seller/locations")
def add_seller_location(payload: LocationInput, authorization: Optional[str] = Header(default=None)):
    db=SessionLocal()
    try:
        seller,actor=require_seller(authorization,db); require_role(actor,{"owner"})
        count=db.scalar(select(StoreLocation).where(StoreLocation.seller_id==seller.id,StoreLocation.active==True))
        if seller.plan_code != "pro": raise HTTPException(403,"Multiple store locations are included in Pro. Upgrade after billing is connected.")
        row=StoreLocation(seller_id=seller.id,**payload.model_dump()); db.add(row); db.commit(); db.refresh(row)
        return {"location":{"id":row.id,"name":row.name},"message":"Store location added."}
    finally: db.close()

@app.delete("/api/seller/locations/{location_id}")
def delete_seller_location(location_id:int, authorization: Optional[str] = Header(default=None)):
    db=SessionLocal()
    try:
        seller,actor=require_seller(authorization,db); require_role(actor,{"owner"})
        row=db.scalar(select(StoreLocation).where(StoreLocation.id==location_id,StoreLocation.seller_id==seller.id))
        if not row: raise HTTPException(404,"Location not found.")
        db.delete(row); db.commit(); return {"message":"Location removed."}
    finally: db.close()

@app.get("/api/seller/staff")
def list_seller_staff(authorization: Optional[str] = Header(default=None)):
    db=SessionLocal()
    try:
        seller,actor=require_seller(authorization,db); require_role(actor,{"owner"})
        rows=db.scalars(select(SellerStaff).where(SellerStaff.seller_id==seller.id)).all()
        return {"staff":[{"id":x.id,"name":x.name,"email":x.email,"role":x.role,"active":x.active} for x in rows]}
    finally: db.close()

@app.post("/api/seller/staff")
def add_seller_staff(payload: StaffInput, authorization: Optional[str] = Header(default=None)):
    db=SessionLocal()
    try:
        seller,actor=require_seller(authorization,db); require_role(actor,{"owner"})
        if seller.plan_code != "pro": raise HTTPException(403,"Multiple staff accounts are included in Pro. Upgrade after billing is connected.")
        if payload.role not in {"manager","viewer"}: raise HTTPException(422,"Role must be manager or viewer.")
        row=SellerStaff(seller_id=seller.id,name=payload.name.strip(),email=payload.email.lower().strip(),password_hash=hash_password(payload.password),role=payload.role)
        db.add(row); db.commit(); db.refresh(row)
        return {"staff":{"id":row.id,"name":row.name,"email":row.email,"role":row.role},"message":"Staff account created. Share the sign-in details with the staff member through a secure channel."}
    except IntegrityError:
        db.rollback(); raise HTTPException(409,"A staff or seller account already uses this email.")
    finally: db.close()

@app.delete("/api/seller/staff/{staff_id}")
def remove_seller_staff(staff_id:int, authorization: Optional[str] = Header(default=None)):
    db=SessionLocal()
    try:
        seller,actor=require_seller(authorization,db); require_role(actor,{"owner"})
        row=db.scalar(select(SellerStaff).where(SellerStaff.id==staff_id,SellerStaff.seller_id==seller.id))
        if not row: raise HTTPException(404,"Staff member not found.")
        row.active=False; db.commit(); return {"message":"Staff access disabled."}
    finally: db.close()

@app.post("/api/staff/login")
def staff_login(payload: StaffLogin):
    db=SessionLocal()
    try:
        staff=db.scalar(select(SellerStaff).where(SellerStaff.email==payload.email.lower().strip(),SellerStaff.active==True))
        if not staff or not verify_password(payload.password,staff.password_hash): raise HTTPException(401,"Email or password is incorrect.")
        seller=db.get(Seller,staff.seller_id)
        if not seller or seller.status not in {"active","approved"}: raise HTTPException(403,"Store account is not active.")
        token=create_seller_session(db,seller.id,"staff",staff.id,staff.role); db.commit()
        return {"access_token":token,"seller":seller_public(seller),"staff":{"name":staff.name,"role":staff.role}}
    finally: db.close()

@app.get("/api/seller/promotions")
def seller_promotions(authorization: Optional[str] = Header(default=None)):
    db=SessionLocal()
    try:
        seller,actor=require_seller(authorization,db)
        rows=db.scalars(select(Promotion).where(Promotion.seller_id==seller.id).order_by(Promotion.starts_at.desc())).all()
        return {"promotions":[{"id":x.id,"title":x.title,"description":x.description,"toy_id":x.toy_id,"starts_at":x.starts_at.isoformat(),"ends_at":x.ends_at.isoformat(),"status":x.status} for x in rows]}
    finally: db.close()

@app.post("/api/seller/promotions")
def create_seller_promotion(payload: PromotionInput, authorization: Optional[str] = Header(default=None)):
    db=SessionLocal()
    try:
        seller,actor=require_seller(authorization,db); require_role(actor,{"owner","manager"})
        if seller.plan_code not in {"advance_pro","pro"}: raise HTTPException(403,"Promotional listings and campaigns are included in Advance Pro and Pro. Billing must be connected to activate upgrades.")
        if payload.ends_at <= payload.starts_at: raise HTTPException(422,"Campaign end must be after its start.")
        if payload.toy_id and not db.scalar(select(SellerToy).where(SellerToy.id==payload.toy_id,SellerToy.seller_id==seller.id)): raise HTTPException(404,"Toy listing not found.")
        row=Promotion(seller_id=seller.id,toy_id=payload.toy_id,title=payload.title,description=payload.description,starts_at=payload.starts_at,ends_at=payload.ends_at,status="scheduled")
        db.add(row); db.commit(); db.refresh(row); return {"promotion_id":row.id,"message":"Campaign scheduled."}
    finally: db.close()

@app.delete("/api/seller/promotions/{promotion_id}")
def delete_seller_promotion(promotion_id:int, authorization: Optional[str] = Header(default=None)):
    db=SessionLocal()
    try:
        seller,actor=require_seller(authorization,db); require_role(actor,{"owner","manager"})
        row=db.scalar(select(Promotion).where(Promotion.id==promotion_id,Promotion.seller_id==seller.id))
        if not row: raise HTTPException(404,"Campaign not found.")
        db.delete(row); db.commit(); return {"message":"Campaign cancelled."}
    finally: db.close()

@app.get("/api/admin/support")
def admin_support_queue(x_admin_key: Optional[str] = Header(default=None)):
    require_admin(x_admin_key)
    db=SessionLocal()
    try:
        rows=db.scalars(select(SupportRequest).order_by(SupportRequest.priority.desc(),SupportRequest.created_at.asc())).all()
        return {"requests":[{"id":x.id,"seller_id":x.seller_id,"subject":x.subject,"message":x.message,"priority":x.priority,"status":x.status,"created_at":x.created_at.isoformat()} for x in rows]}
    finally: db.close()

@app.get("/api/seller/support")
def seller_support_requests(authorization: Optional[str] = Header(default=None)):
    db=SessionLocal()
    try:
        seller,actor=require_seller(authorization,db)
        rows=db.scalars(select(SupportRequest).where(SupportRequest.seller_id==seller.id).order_by(SupportRequest.created_at.desc())).all()
        return {"requests":[{"id":x.id,"subject":x.subject,"message":x.message,"priority":x.priority,"status":x.status,"created_at":x.created_at.isoformat()} for x in rows]}
    finally: db.close()

@app.post("/api/seller/support")
def create_seller_support(payload: SupportInput, authorization: Optional[str] = Header(default=None)):
    db=SessionLocal()
    try:
        seller,actor=require_seller(authorization,db)
        priority="priority" if seller.plan_code=="pro" else "normal"
        row=SupportRequest(seller_id=seller.id,subject=payload.subject,message=payload.message,priority=priority)
        db.add(row); db.commit(); db.refresh(row)
        return {"request_id":row.id,"priority":priority,"message":"Support request submitted. Priority tagging does not guarantee a response-time SLA."}
    finally: db.close()

@app.get("/api/search-toys")
def search_toys(
    query: str = Query(..., min_length=2, max_length=120),
    country: str = "CANADA", province: str = "", city: str = "", postal_code: str = "",
    age: str = "All", metal: str = "All", international_country: str = "",
):
    country_key = country.strip().upper()
    province_value = province.strip()
    city_value = city.strip()
    postal_value = postal_code.strip()
    international_key = international_country.strip().upper()
    local_cfg = COUNTRY_SEARCH.get(country_key) or ((COUNTRY_ISO.get(country_key), "google.com", "USD") if COUNTRY_ISO.get(country_key) else None)
    terms = [query.strip(), AGE_KEYWORDS.get(age, ""), MATERIAL_KEYWORDS.get(metal, "")]
    base_query = " ".join(x for x in terms if x)

    def parse_price(price_text):
        if not price_text:
            return None
        raw = str(price_text).replace(",", "")
        match = re.search(r"-?\d+(?:\.\d{1,2})?", raw)
        if not match:
            return None
        try:
            return float(match.group(0))
        except (TypeError, ValueError):
            return None

    def search_market(market_name, cfg, search_query, scope_label):
        gl, domain, currency = cfg
        try:
            if SERPER_API_KEY:
                resp = requests.post(
                    "https://google.serper.dev/shopping",
                    headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
                    json={"q": search_query, "gl": gl, "hl": "en", "num": 10},
                    timeout=25,
                )
                resp.raise_for_status()
                raw_items = resp.json().get("shopping", [])
            elif SERPAPI_KEY:
                resp = requests.get(
                    "https://serpapi.com/search.json",
                    params={"engine": "google_shopping", "q": search_query, "gl": gl,
                            "google_domain": domain, "hl": "en", "api_key": SERPAPI_KEY, "num": 10},
                    timeout=25,
                )
                resp.raise_for_status()
                data = resp.json()
                if data.get("error"):
                    return [], str(data.get("error"))
                raw_items = data.get("shopping_results", [])
            else:
                return [], None

            found = []
            for item in raw_items[:10]:
                title = str(item.get("title") or "Product listing")
                price = item.get("price")
                amount = item.get("extracted_price")
                if amount is None:
                    amount = parse_price(price)
                link = item.get("link") or item.get("product_link")
                if not price or amount is None or not link or not str(link).startswith(("https://", "http://")):
                    continue
                if BLOCKED_PRODUCT_TERMS.search(title):
                    continue
                found.append({
                    "title": title, "seller": item.get("source", "Retailer"),
                    "price": str(price), "extracted_price": amount,
                    "currency": item.get("currency") or currency, "market": market_name,
                    "delivery": item.get("delivery") or "Shipping to your postal code is not verified; check retailer.",
                    "city_badge": scope_label,
                    "image_url": item.get("imageUrl") or item.get("thumbnail") or "",
                    "buy_link": link, "seller_type": "International Retailer" if market_name != country_key else "Retailer",
                    "age_category": age, "metal_years": metal,
                    "rating": item.get("rating"), "rating_count": item.get("ratingCount"),
                })
            return found, None
        except (requests.RequestException, ValueError, TypeError) as exc:
            logger.warning("Shopping search failed for market %s (%s): %s", market_name, scope_label, exc)
            return [], str(exc)

    # Get eligible seller listings once, then apply the same location fallback order.
    db = SessionLocal()
    try:
        seller_rows = db.execute(select(Seller, SellerToy).join(SellerToy, SellerToy.seller_id == Seller.id).where(
            Seller.status.in_(["active", "approved"]), SellerToy.status.in_(["published", "approved"]))).all()
    finally:
        db.close()

    query_terms = [part for part in re.findall(r"[a-z0-9]+", query.lower()) if len(part) > 1]
    def seller_listing(seller, toy):
        return {
            "title": toy.title, "seller": seller.store_name,
            "price": f"{toy.price} {toy.currency}", "extracted_price": float(toy.price),
            "currency": toy.currency, "market": seller.country,
            "delivery": f"Store: {seller.store_address}, {seller.city}, {seller.province}, {seller.country}. Confirm availability and payment details with seller.",
            "city_badge": f"Registered seller · {seller.city}, {seller.province}",
            "image_url": toy.image_url or "", "buy_link": toy.product_url or "",
            "seller_type": "Registered Seller", "age_category": toy.age_range, "metal_years": toy.category,
            "listing_id": toy.id, "seller_id": seller.id, "store_website": seller.store_url or "", "seller_email": seller.email,
            "delivery_available": bool(seller.delivery_available), "in_store_pickup": bool(seller.in_store_pickup),
            "store_locations": locations_by_seller.get(seller.id, []), "promoted": toy.id in active_promoted_ids or seller.id in active_promoted_seller_ids,
        }

    db = SessionLocal()
    try:
        now_utc = datetime.now(timezone.utc)
        active_promotions = db.scalars(select(Promotion).where(Promotion.status == "scheduled", Promotion.starts_at <= now_utc, Promotion.ends_at >= now_utc)).all()
        active_promoted_ids = {p.toy_id for p in active_promotions if p.toy_id}
        active_promoted_seller_ids = {p.seller_id for p in active_promotions if p.toy_id is None}
        location_rows = db.scalars(select(StoreLocation).where(StoreLocation.active == True)).all()
        locations_by_seller = {}
        for loc in location_rows:
            locations_by_seller.setdefault(loc.seller_id, []).append({"name":loc.name,"address":loc.address,"city":loc.city,"province":loc.province,"country":loc.country,"postal_code":loc.postal_code})
    finally:
        db.close()

    matching_sellers = []
    for seller, toy in seller_rows:
        if age != "All" and toy.age_range not in {"All ages", age}:
            continue
        title_lower = (toy.title + " " + (toy.description or "") + " " + (toy.category or "")).lower()
        if BLOCKED_PRODUCT_TERMS.search(title_lower):
            continue
        if query_terms and not all(term in title_lower for term in query_terms):
            continue
        matching_sellers.append((seller, toy))
    matching_sellers.sort(key=lambda pair: pair[1].id in active_promoted_ids or pair[0].id in active_promoted_seller_ids, reverse=True)

    local, international, failed_searches = [], [], []
    local_scope = "country"
    if international_key:
        # International search is deliberately opt-in: only search the country selected
        # in the international dropdown. No other overseas market is queried.
        if international_key == country_key:
            raise HTTPException(422, "Choose a country different from your selected home country.")
        intl_cfg = COUNTRY_SEARCH.get(international_key)
        if not intl_cfg:
            raise HTTPException(422, f"International shopping search is not configured for {international_country} yet.")
        international, error = search_market(
            international_key, intl_cfg, f"{base_query} {international_key}",
            f"International search market: {international_key}",
        )
        if error:
            failed_searches.append(international_key)
        for seller, toy in matching_sellers:
            if seller.country.strip().upper() == international_key:
                international.append(seller_listing(seller, toy))
        available_countries = sorted(name for name in COUNTRY_SEARCH if name != country_key)
    else:
        # Strict fallback: city/postal area -> province/state -> rest of selected country.
        tiers = []
        if city_value or postal_value:
            local_text = " ".join(x for x in [city_value, province_value, postal_value] if x)
            local_label = city_value or postal_value
            tiers.append(("local", local_text, f"Local area: {local_label}"))
        if province_value:
            tiers.append(("province", " ".join(x for x in [province_value, country_key] if x), f"Province/state: {province_value}"))
        tiers.append(("country", country_key, f"Same country: {country_key}"))

        for tier_name, location_text, badge in tiers:
            tier_sellers = []
            for seller, toy in matching_sellers:
                if seller.country.strip().upper() != country_key:
                    continue
                seller_city = (seller.city or "").strip().casefold()
                seller_province = (seller.province or "").strip().casefold()
                seller_postal = (seller.postal_code or "").strip().casefold().replace(" ", "")
                shopper_postal = postal_value.casefold().replace(" ", "")
                if tier_name == "local" and ((city_value and seller_city == city_value.casefold()) or
                        (shopper_postal and seller_postal and seller_postal == shopper_postal)):
                    tier_sellers.append(seller_listing(seller, toy))
                elif tier_name == "province" and seller_province == province_value.casefold():
                    tier_sellers.append(seller_listing(seller, toy))
                elif tier_name == "country":
                    tier_sellers.append(seller_listing(seller, toy))
            tier_offers = tier_sellers
            if not tier_offers and (SERPER_API_KEY or SERPAPI_KEY) and local_cfg:
                tier_query = f"{base_query} {location_text}".strip()
                found, error = search_market(country_key, local_cfg, tier_query, badge)
                tier_offers.extend(found)
                if error:
                    failed_searches.append(tier_name)
            if tier_offers:
                local = tier_offers
                local_scope = tier_name
                break
        available_countries = sorted(name for name in COUNTRY_SEARCH if name != country_key)

    note = "Local search falls back from city to province/state to the rest of the selected country. Retailer shipping and stock are not verified."
    if not SERPER_API_KEY and not SERPAPI_KEY:
        note = "Showing published registered-seller toy listings. Live retailer search is not configured yet; add SERPER_API_KEY to enable Serper Shopping offers."
    elif SERPER_API_KEY:
        note += " Only the selected local fallback level is searched; international markets are searched only after you choose one from the dropdown."
    if failed_searches:
        note += " Some requested searches were temporarily unavailable; please try again shortly."
    if not local and not international:
        note += " No matching priced listings were returned. Try a broader toy name."
    return {
        "area_label": ", ".join(x for x in [city_value, province_value, postal_value, country_key] if x),
        "local_scope": local_scope,
        "local_offers": local,
        "international_offers": international,
        "international_countries": available_countries,
        "note": note,
    }

@app.post("/api/admin/sellers/{seller_id}/status")
def update_seller_status(seller_id: int, payload: SellerStatusUpdate, x_admin_key: Optional[str] = Header(default=None)):
    require_admin(x_admin_key)
    if payload.status not in {"active", "approved", "rejected", "pending_review"}:
        raise HTTPException(422, "Status must be approved, rejected, or pending_review.")
    db = SessionLocal()
    try:
        seller = db.get(Seller, seller_id)
        if not seller:
            raise HTTPException(404, "Seller not found.")
        seller.status = payload.status
        toy_rows = db.scalars(select(SellerToy).where(SellerToy.seller_id == seller.id)).all()
        for toy in toy_rows:
            toy.status = "published" if payload.status in {"active", "approved"} else payload.status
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
        return {"entry_id":row.id, "original_amount":str(row.original_amount), "original_currency":row.original_currency, "fx_rate_to_cad":str(row.fx_rate_to_cad), "gross_cad":str(row.gross_cad), "commission_rate":"0%", "commission_cad":str(row.commission_cad)}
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
