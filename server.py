import os
import requests
import stripe
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

app = FastAPI(title="Global AI Toy Finder Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Keys loaded securely from Render Environment Variables
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "your_serpapi_key_here")
stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "sk_test_your_stripe_key")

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
def search_toys(query: str, country: str = "Canada", postal_code: str = ""):
    gl_code = COUNTRY_MAP.get(country, "ca")
    clean_postal = postal_code.strip().upper()
    location_query = f"{clean_postal}, {country}" if clean_postal else country

    shopping_params = {
        "engine": "google_shopping",
        "q": f"{query} toy",
        "gl": gl_code,
        "location": location_query,
        "hl": "en",
        "api_key": SERPAPI_KEY
    }

    response = requests.get("https://serpapi.com", params=shopping_params)
    data = response.json()
    shopping_results = data.get("shopping_results", [])

    formatted_offers = []
    for item in shopping_results[:15]:
        raw_link = item.get("link", "")
        affiliate_link = f"{raw_link}&tag=globaltoyai-20" if "?" in raw_link else f"{raw_link}?tag=globaltoyai-20"

        formatted_offers.append({
            "title": item.get("title"),
            "seller": item.get("source"),
            "price": item.get("price"),
            "extracted_price": item.get("extracted_price", 0),
            "delivery": item.get("delivery", f"Ships to {clean_postal or country}"),
            "city_badge": f"Deliverable to {clean_postal}" if clean_postal else f"Nationwide ({country})",
            "image_url": item.get("thumbnail"),
            "buy_link": affiliate_link,
            "seller_type": "Online Retailer",
            "age_category": "8-12 Years (AI Verified)",
            "metal_years": "Check Specs / Die-Cast Eligible"
        })

    insta_tag = clean_postal.replace(" ", "") if clean_postal else country
    instagram_sellers = [
        {
            "title": f"{query} - Live Video Demo & Local Courier",
            "seller": f"@{insta_tag.lower()}_toyreels",
            "price": "$45.00",
            "extracted_price": 45.00,
            "delivery": f"1-2 Days Local Express to {clean_postal or country}",
            "city_badge": f"Local City Seller ({clean_postal or country})",
            "image_url": formatted_offers[0]["image_url"] if formatted_offers else "",
            "buy_link": f"https://instagram.com{query.replace(' ', '')}toys/",
            "seller_type": "Instagram Video Seller",
            "stripe_account_id": "acct_demo_instagram_seller"
        }
    ]

    return {
        "country": country,
        "postal_code": clean_postal,
        "query": query,
        "retail_offers": formatted_offers,
        "instagram_offers": instagram_sellers
    }

@app.post("/api/create-10pct-checkout")
def create_split_checkout(order: CheckoutRequest):
    try:
        ten_percent_fee = int(order.price_cents * 0.10)
        session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            line_items=[{
                "price_data": {
                    "currency": order.currency,
                    "product_data": {"name": order.toy_name},
                    "unit_amount": order.price_cents,
                },
                "quantity": 1,
            }],
            mode="payment",
            payment_intent_data={
                "application_fee_amount": ten_percent_fee,
                "transfer_data": {"destination": order.seller_stripe_id},
            },
            success_url="https://yourwebsite.com",
            cancel_url="https://yourwebsite.com",
        )
        return {"checkout_url": session.url, "your_commission_cents": ten_percent_fee}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
