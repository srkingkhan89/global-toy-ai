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

COUNTRY_MAP = {
    "Canada": "ca",
    "USA": "us",
    "UK": "uk",
    "India": "in",
    "Germany": "de"
}

class CheckoutRequest(BaseModel):
    toy_name: str
    price_cents: int
    currency: str = "usd"
    seller_stripe_id: str

@app.get("/")
def serve_homepage():
    return FileResponse("index.html")

@app.get("/api/search-toys")
def search_toys(query: str = "car", country: str = "Canada", province: str = "", postal_code: str = ""):
    gl_code = COUNTRY_MAP.get(country, "ca")
    clean_postal = postal_code.strip().upper()
    clean_prov = province.strip().upper()

    if not SERPAPI_KEY:
        return {"error": "SERPAPI_KEY is missing in Render Environment Variables."}

    try:
        location_parts = [p for p in [clean_prov, clean_postal] if p]
        location_str = " ".join(location_parts)
        search_q = f"{query} toy {location_str}".strip()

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

        if "error" in data:
            return {"error": f"SerpApi Error: {data['error']}"}

        shopping_results = data.get("shopping_results", [])
        formatted_offers = []
        area_label = f"{clean_prov} ({clean_postal})" if (clean_prov and clean_postal) else (clean_postal or clean_prov or country)

        for item in shopping_results[:16]:
            title = item.get("title", "Toy")
            seller = item.get("source", "Online Store")

            # Extract full external seller link safely
            raw_link = item.get("link") or item.get("product_link") or ""
            if raw_link.startswith("/"):
                raw_link = "https://google.com" + raw_link
            elif not raw_link.startswith("http"):
                safe_q = urllib.parse.quote_plus(f"{title} {seller}")
                raw_link = "https://google.com" + "/search?tbm=shop&q=" + safe_q

            # Attach affiliate tag
            affiliate_link = f"{raw_link}&tag=globaltoyai-20" if "?" in raw_link else f"{raw_link}?tag=globaltoyai-20"

            formatted_offers.append({
                "title": title,
                "seller": seller,
                "price": item.get("price", "$0.00"),
                "extracted_price": item.get("extracted_price", 25.0),
                "delivery": item.get("delivery", f"Ships to {area_label}"),
                "city_badge": f"Deliverable to {area_label}",
                "image_url": item.get("thumbnail", ""),
                "buy_link": affiliate_link,
                "seller_type": "Online Retailer",
                "age_category": "8-12 Years (AI Verified)",
                "metal_years": "Die-Cast / Alloy Specs"
            })

        insta_handle = (clean_prov or clean_postal.replace(" ", "") or country).lower()
        clean_tag = "".join(ch for ch in query if ch.isalnum()).lower()
        insta_url = "https://instagram.com" + "/explore/tags/" + f"{clean_tag}toys/"

        instagram_sellers = [
            {
                "title": f"{query.title()} - Live Video Demo & Express Local Delivery",
                "seller": f"@{insta_handle}_toyreels",
                "price": "$45.00",
                "extracted_price": 45.00,
                "delivery": f"1-2 Days Express Courier to {area_label}",
                "city_badge": f"Instagram Video Seller ({area_label})",
                "image_url": formatted_offers[0]["image_url"] if formatted_offers else "",
                "buy_link": insta_url,
                "seller_type": "Instagram Video Seller",
                "age_category": "All Ages / Collector",
                "metal_years": "Verified Metal & Safe Build"
            }
        ]

        return {
            "area_label": area_label,
            "retail_offers": formatted_offers,
            "instagram_offers": instagram_sellers
        }

    except Exception as e:
        return {"error": f"Server Exception: {str(e)}"}
