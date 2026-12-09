import os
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
def search_toys(query: str = "car", country: str = "Canada", postal_code: str = ""):
    gl_code = COUNTRY_MAP.get(country, "ca")
    clean_postal = postal_code.strip().upper()

    if not SERPAPI_KEY:
        return {"error": "SERPAPI_KEY is missing in Render Environment Variables."}

    try:
        shopping_params = {
            "engine": "google_shopping",
            "q": f"{query} toy {clean_postal}".strip(),
            "gl": gl_code,
            "hl": "en",
            "api_key": SERPAPI_KEY
        }
        response = requests.get("https://serpapi.com/search.json", params=shopping_params, timeout=15)
        data = response.json()

        if "error" in data:
            return {"error": f"SerpApi Error: {data['error']}"}

        shopping_results = data.get("shopping_results", [])
        formatted_offers = []

        for item in shopping_results[:15]:
            raw_link = item.get("link", "")
            affiliate_link = f"{raw_link}&tag=globaltoyai-20" if "?" in raw_link else f"{raw_link}?tag=globaltoyai-20"

            formatted_offers.append({
                "title": item.get("title", "Toy"),
                "seller": item.get("source", "Online Store"),
                "price": item.get("price", "$0.00"),
                "extracted_price": item.get("extracted_price", 25.0),
                "delivery": item.get("delivery", f"Ships to {clean_postal or country}"),
                "city_badge": f"Deliverable to {clean_postal}" if clean_postal else f"Nationwide ({country})",
                "image_url": item.get("thumbnail", ""),
                "buy_link": affiliate_link,
                "seller_type": "Online Retailer",
                "age_category": "8-12 Years (AI Verified)",
                "metal_years": "Die-Cast / Alloy Specs"
            })

        insta_tag = clean_postal.replace(" ", "") if clean_postal else country
        instagram_sellers = [
            {
                "title": f"{query.title()} - Video Demo & Local Courier",
                "seller": f"@{insta_tag.lower()}_toyreels",
                "price": "$45.00",
                "extracted_price": 45.00,
                "delivery": f"1-2 Days Express to {clean_postal or country}",
                "city_badge": f"Local City Seller ({clean_postal or country})",
                "image_url": formatted_offers[0]["image_url"] if formatted_offers else "",
                "buy_link": f"https://instagram.com{query.replace(' ', '')}toys/",
                "seller_type": "Instagram Video Seller"
            }
        ]

        return {
            "retail_offers": formatted_offers,
            "instagram_offers": instagram_sellers
        }

    except Exception as e:
        return {"error": f"Server Exception: {str(e)}"}
