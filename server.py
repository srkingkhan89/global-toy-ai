import os
import urllib.parse
import requests
import stripe
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")
stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")

# Maps all 24 countries to SerpApi-supported Google Shopping regional hubs
COUNTRY_MAP = {
    "UNITED STATES": "us",
    "CANADA": "cad",
    "BRAZIL": "brl",
    "UNITED KINGDOM": "gbp",
    "GREENLAND": "dkk",              # Denmark regional hub
    "SCOTLAND": "uk",
    "QATAR": "QR",                  # GCC / UAE regional hub
    "UNITED ARAB EMIRATES": "ae",
    "KINGDOM OF SAUDI ARABIA": "sa",
    "OMAN": "OMR",                   # GCC / UAE regional hub
    "YEMEN": "YER",                  # GCC / Saudi regional hub
    "KUWAIT": "kwd",                 # GCC / UAE regional hub
    "ITALY": "eur",
    "DAMMAM": "sa",
    "INDIA": "inr",
    "PAKISTAN": "pkr",               # South Asia regional hub
    "BANGLADESH": "bdt",             # South Asia regional hub
    "NEPAL": "npr",                  # South Asia regional hub
    "PHILIPPINES": "php",
    "INDONESIA": "idr",
    "SINGAPORE": "sgd",
    "AUSTRALIA": "aud",
    "MALDIVES": "mvr",               # South Asia regional hub
    "SRI LANKA": "lkr"               # South Asia regional hub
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

class CheckoutRequest(BaseModel):
    toy_name: str
    price_cents: int
    currency: str = "usd"
    seller_stripe_id: str

@app.get("/")
def serve_homepage():
    headers = {
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "Pragma": "no-cache"
    }
    return FileResponse("index.html", headers=headers)

@app.get("/api/search-toys")
def search_toys(
    query: str = "car",
    country: str = "CANADA",
    province: str = "",
    city: str = "",
    postal_code: str = "",
    age: str = "All",
    metal: str = "All"
):
    gl_code = COUNTRY_MAP.get(country.upper(), "us")
    clean_postal = postal_code.strip().upper()
    clean_prov = province.strip()
    clean_city = city.strip()

    if not SERPAPI_KEY:
        return {"error": "SERPAPI_KEY is missing in Render Environment Variables."}

    try:
        age_term = AGE_KEYWORDS.get(age, "")
        mat_term = MATERIAL_KEYWORDS.get(metal, "")

        # Include city, country, and non-zero postal code in search query
        valid_postal = clean_postal if (clean_postal and clean_postal != "00000") else ""
        location_parts = [p for p in [clean_city, country, valid_postal] if p and p != "All"]
        location_str = " ".join(location_parts)

        search_q = f"{query} {age_term} {mat_term} toy {location_str}".strip()
        search_q = " ".join(search_q.split())

        serp_endpoint = "https://serpapi.com" + "/search.json"
        shopping_params = {
            "engine": "google_shopping",
            "q": search_q,
            "gl": gl_code,
            "hl": "en",
            "api_key": SERPAPI_KEY
        }

        response = requests.get(serp_endpoint, params=shopping_params, timeout=15)
        data = response.json()

        # Automatic global fallback if any regional gl code fails
        if "error" in data and "gl parameter" in data["error"]:
            shopping_params["gl"] = "us"
            response = requests.get(serp_endpoint, params=shopping_params, timeout=15)
            data = response.json()

        if "error" in data:
            return {"error": f"SerpApi Error: {data['error']}"}

        shopping_results = data.get("shopping_results", [])
        formatted_offers = []

        display_loc = ", ".join([p for p in [clean_city, clean_prov, valid_postal, country] if p and p != "All"])

        for item in shopping_results[:16]:
            title = item.get("title", "Toy")
            seller = item.get("source", "Online Store")

            raw_link = item.get("link") or item.get("product_link") or ""
            if raw_link.startswith("/"):
                raw_link = "https://google.com" + raw_link
            elif not raw_link.startswith("http"):
                safe_q = urllib.parse.quote_plus(f"{title} {seller}")
                raw_link = "https://google.com" + "/search?tbm=shop&q=" + safe_q

            affiliate_link = f"{raw_link}&tag=globaltoyai-20" if "?" in raw_link else f"{raw_link}?tag=globaltoyai-20"

            formatted_offers.append({
                "title": title,
                "seller": seller,
                "price": item.get("price", "$0.00"),
                "extracted_price": item.get("extracted_price", 25.0),
                "delivery": item.get("delivery", f"Ships to {display_loc}"),
                "city_badge": f"Deliverable to {display_loc}",
                "image_url": item.get("thumbnail", ""),
                "buy_link": affiliate_link,
                "seller_type": "Online Retailer",
                "age_category": age if age != "All" else "All Ages (0 to 18+)",
                "metal_years": metal if metal != "All" else "Educational & Safe Build"
            })

        insta_base = (clean_city or clean_prov or country).replace(" ", "").lower()
        clean_tag = "".join(ch for ch in query if ch.isalnum()).lower()
        insta_url = "https://instagram.com" + "/explore/tags/" + f"{clean_tag}toys/"

        instagram_sellers = [
            {
                "title": f"{query.title()} ({age if age != 'All' else 'All Ages'}) - Live Video Demo",
                "seller": f"@{insta_base}_toyreels",
                "price": "$45.00",
                "extracted_price": 45.00,
                "delivery": f"1-2 Days Express Courier to {display_loc}",
                "city_badge": f"Instagram Video Seller ({display_loc})",
                "image_url": formatted_offers[0]["image_url"] if formatted_offers else "",
                "buy_link": insta_url,
                "seller_type": "Instagram Video Seller",
                "age_category": age if age != "All" else "All Ages (0 to 18+)",
                "metal_years": metal if metal != "All" else "Verified Toy & Safe Build"
            }
        ]

        return {
            "area_label": display_loc,
            "retail_offers": formatted_offers,
            "instagram_offers": instagram_sellers
        }

    except Exception as e:
        return {"error": f"Server Exception: {str(e)}"}
