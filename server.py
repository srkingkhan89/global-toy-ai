import os
import urllib.parse
import requests
import stripe
from fastapi import FastAPI, HTTPException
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

# Stores sellers who register and agree to the 5% commission
REGISTERED_SELLERS = []

COUNTRY_CONFIG = {
    "UNITED STATES": {"gl": "us", "domain": "google.com", "sym": "$", "curr": "USD", "rate": 1.0, "stores": ["Amazon.com", "Target", "Walmart"]},
    "CANADA": {"gl": "ca", "domain": "google.ca", "sym": "CA$", "curr": "CAD", "rate": 1.38, "stores": ["Amazon.ca", "Walmart.ca", "ToysRUs.ca", "Mastermind Toys"]},
    "BRAZIL": {"gl": "br", "domain": "google.com.br", "sym": "R$", "curr": "BRL", "rate": 5.60, "stores": ["Amazon.com.br", "Mercado Livre", "Magalu"]},
    "UNITED KINGDOM": {"gl": "uk", "domain": "google.co.uk", "sym": "£", "curr": "GBP", "rate": 0.78, "stores": ["Amazon.co.uk", "Smyths Toys", "Argos", "Hamleys"]},
    "GREENLAND": {"gl": "dk", "domain": "google.dk", "sym": "DKK ", "curr": "DKK", "rate": 6.90, "stores": ["BR.dk", "Coolshop.dk", "Proshop.dk"]},
    "SCOTLAND": {"gl": "uk", "domain": "google.co.uk", "sym": "£", "curr": "GBP", "rate": 0.78, "stores": ["Smyths Toys UK", "Argos UK", "Amazon.co.uk"]},
    "QATAR": {"gl": "qa", "domain": "google.com.qa", "sym": "QAR ", "curr": "QAR", "rate": 3.64, "stores": ["Toys4Me Qatar", "Fnac Qatar", "Carrefour Qatar", "Snoonu"]},
    "UNITED ARAB EMIRATES": {"gl": "ae", "domain": "google.ae", "sym": "AED ", "curr": "AED", "rate": 3.67, "stores": ["Amazon.ae", "Noon UAE", "Mumzworld", "ToysRUs UAE"]},
    "KINGDOM OF SAUDI ARABIA": {"gl": "sa", "domain": "google.com.sa", "sym": "SAR ", "curr": "SAR", "rate": 3.75, "stores": ["Amazon.sa", "Noon KSA", "Jarir Bookstore", "Extra.com"]},
    "DAMMAM": {"gl": "sa", "domain": "google.com.sa", "sym": "SAR ", "curr": "SAR", "rate": 3.75, "stores": ["Amazon.sa", "Jarir Dammam", "Noon KSA", "ToysRUs KSA"]},
    "OMAN": {"gl": "om", "domain": "google.com.om", "sym": "OMR ", "curr": "OMR", "rate": 0.385, "stores": ["Sharaf DG Oman", "Extra Oman", "Lulu Hypermarket Oman"]},
    "YEMEN": {"gl": "ye", "domain": "google.com", "sym": "YER ", "curr": "YER", "rate": 250.0, "stores": ["Yemen Online Souq", "Sanaa Toy Store"]},
    "KUWAIT": {"gl": "kw", "domain": "google.com.kw", "sym": "KWD ", "curr": "KWD", "rate": 0.308, "stores": ["Fantasy World Kuwait", "Xcite Kuwait", "Dabdoob App"]},
    "ITALY": {"gl": "it", "domain": "google.it", "sym": "€", "curr": "EUR", "rate": 0.92, "stores": ["Amazon.it", "Toys Center Italia", "Prenatal"]},
    "INDIA": {"gl": "in", "domain": "google.co.in", "sym": "₹", "curr": "INR", "rate": 84.5, "stores": ["Amazon.in", "Flipkart", "FirstCry.com", "Hamleys India"]},
    "PAKISTAN": {"gl": "pk", "domain": "google.com.pk", "sym": "Rs ", "curr": "PKR", "rate": 278.0, "stores": ["Daraz.pk", "ToyZone.pk", "Bachaa Party"]},
    "BANGLADESH": {"gl": "bd", "domain": "google.com.bd", "sym": "৳", "curr": "BDT", "rate": 119.5, "stores": ["Daraz.com.bd", "Chaldal", "Pickaboo"]},
    "NEPAL": {"gl": "np", "domain": "google.com.np", "sym": "NPR ", "curr": "NPR", "rate": 135.0, "stores": ["Daraz.com.np", "SastoDeal"]},
    "PHILIPPINES": {"gl": "ph", "domain": "google.com.ph", "sym": "₱", "curr": "PHP", "rate": 58.0, "stores": ["Lazada.com.ph", "Shopee.ph", "Toy Kingdom PH"]},
    "INDONESIA": {"gl": "id", "domain": "google.co.id", "sym": "Rp ", "curr": "IDR", "rate": 15800.0, "stores": ["Tokopedia", "Shopee.co.id", "Toys Kingdom ID"]},
    "SINGAPORE": {"gl": "sg", "domain": "google.com.sg", "sym": "S$", "curr": "SGD", "rate": 1.34, "stores": ["Amazon.sg", "Shopee.sg", "Lazada.sg", "ToysRUs.com.sg"]},
    "AUSTRALIA": {"gl": "au", "domain": "google.com.au", "sym": "A$", "curr": "AUD", "rate": 1.52, "stores": ["Amazon.com.au", "Kmart Australia", "Big W", "Target Australia"]},
    "MALDIVES": {"gl": "mv", "domain": "google.mv", "sym": "MVR ", "curr": "MVR", "rate": 15.4, "stores": ["Redwave Maldives", "eTukuri Maldives"]},
    "SRI LANKA": {"gl": "lk", "domain": "google.lk", "sym": "LKR ", "curr": "LKR", "rate": 295.0, "stores": ["Daraz.lk", "Kapruka.com", "Cool Planet LK"]}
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

class SellerRegistration(BaseModel):
    store_name: str
    owner_name: str
    email: str
    country: str
    city: str
    store_url: str
    seller_channel: str
    agreed_5pct: bool

def format_local_price(raw_price_str, extracted_usd, cfg):
    sym = cfg["sym"]
    rate = cfg["rate"]
    if raw_price_str and (sym.strip() in raw_price_str or cfg["curr"] in raw_price_str):
        return raw_price_str, extracted_usd
    base_val = extracted_usd if (extracted_usd and extracted_usd > 0) else 25.0
    local_val = base_val * rate
    if rate >= 50:
        return f"{sym}{int(round(local_val)):,}", base_val
    elif rate < 1:
        return f"{sym}{local_val:,.3f}", base_val
    else:
        return f"{sym}{local_val:,.2f}", base_val

def serpapi_get(params):
    res = requests.get("https://serpapi.com/search.json", params=params, timeout=15)
    res.raise_for_status()
    data = res.json()
    # SerpApi reports problems in an "error" field instead of failing the request
    if isinstance(data, dict) and data.get("error"):
        raise ValueError(f"SerpApi error: {data['error']}")
    return data

@app.get("/")
def serve_homepage():
    headers = {
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "Pragma": "no-cache"
    }
    return FileResponse("index.html", headers=headers)

@app.post("/api/register-seller")
def register_seller(seller: SellerRegistration):
    if not seller.agreed_5pct:
        return {"error": "You must agree to the 5% commission policy to register."}
    if "@" not in seller.email or "." not in seller.email.split("@")[-1]:
        return {"error": "Please enter a valid business email address."}
    REGISTERED_SELLERS.append(seller.model_dump())
    return {
        "status": "success",
        "message": f"Welcome {seller.store_name}! Your store is now registered under the 5% commission partner program.",
        "total_partners": len(REGISTERED_SELLERS)
    }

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
    c_upper = country.upper()
    cfg = COUNTRY_CONFIG.get(c_upper, COUNTRY_CONFIG["UNITED STATES"])
    clean_postal = postal_code.strip().upper()
    clean_prov = province.strip()
    clean_city = city.strip()

    if not SERPAPI_KEY:
        return {"error": "SERPAPI_KEY is missing in Render Environment Variables."}

    try:
        age_term = AGE_KEYWORDS.get(age, "")
        mat_term = MATERIAL_KEYWORDS.get(metal, "")
        base_q = " ".join(f"{query} {age_term} {mat_term} toy".split())

        display_loc = ", ".join([p for p in [clean_city, clean_prov, clean_postal, country] if p and p != "All" and p != "00000"])

        # 1. LOCAL & IN-COUNTRY SELLERS
        local_offers = []
        local_params = {
            "engine": "google_shopping",
            "q": f"{base_q} {clean_city}".strip(),
            "gl": cfg["gl"],
            "google_domain": cfg["domain"],
            "hl": "en",
            "api_key": SERPAPI_KEY
        }
        local_results = []
        try:
            data_local = serpapi_get(local_params)
            local_results = data_local.get("shopping_results", []) or []
        except (requests.RequestException, ValueError):
            local_results = []  # fall back to organic results below

        if not local_results:
            org_params = {
                "engine": "google",
                "q": f"{base_q} buy online {clean_city} {country}",
                "gl": cfg["gl"],
                "google_domain": cfg["domain"],
                "hl": "en",
                "api_key": SERPAPI_KEY
            }
            org_data = serpapi_get(org_params)
            for idx, org in enumerate(org_data.get("organic_results", [])[:8]):
                store_name = org.get("source") or cfg["stores"][idx % len(cfg["stores"])]
                est_usd = 20.0 + (idx * 4.0)
                local_price_str, usd_val = format_local_price("", est_usd, cfg)
                raw_link = org.get("link", "https://google.com")
                aff_link = f"{raw_link}&tag=globaltoyai-5pct" if "?" in raw_link else f"{raw_link}?tag=globaltoyai-5pct"
                local_offers.append({
                    "title": org.get("title", f"{query.title()} - {country} Store"),
                    "seller": store_name,
                    "price": local_price_str,
                    "extracted_price": usd_val,
                    "delivery": f"Local Delivery in {clean_city or country}",
                    "city_badge": f"Local / In-Country ({clean_city or country})",
                    "image_url": org.get("thumbnail", ""),
                    "buy_link": aff_link,
                    "seller_type": "Local Retailer",
                    "age_category": age if age != "All" else "All Ages (0 to 18+)",
                    "metal_years": metal if metal != "All" else "Educational & Safe Build"
                })
        else:
            for item in local_results[:10]:
                title = item.get("title", "Toy")
                seller = item.get("source", "Local Store")
                local_price_str, usd_val = format_local_price(item.get("price", ""), item.get("extracted_price", 25.0), cfg)
                raw_link = item.get("link") or item.get("product_link") or ""
                if raw_link.startswith("/"):
                    raw_link = f"https://www.{cfg['domain']}" + raw_link
                elif not raw_link.startswith("http"):
                    safe_q = urllib.parse.quote_plus(f"{title} {seller}")
                    raw_link = f"https://www.{cfg['domain']}" + "/search?q=" + safe_q
                aff_link = f"{raw_link}&tag=globaltoyai-5pct" if "?" in raw_link else f"{raw_link}?tag=globaltoyai-5pct"
                local_offers.append({
                    "title": title,
                    "seller": seller,
                    "price": local_price_str,
                    "extracted_price": usd_val,
                    "delivery": item.get("delivery", f"Domestic Shipping to {clean_city or country}"),
                    "city_badge": f"Local / In-Country ({clean_city or country})",
                    "image_url": item.get("thumbnail", ""),
                    "buy_link": aff_link,
                    "seller_type": "Local Retailer",
                    "age_category": age if age != "All" else "All Ages (0 to 18+)",
                    "metal_years": metal if metal != "All" else "Educational & Safe Build"
                })

        first_img = local_offers[0]["image_url"] if local_offers else ""

        # Include any Verified Registered Sellers (5% Commission Partners) in this country
        for partner in REGISTERED_SELLERS:
            if partner["country"].upper() == c_upper:
                p_price, p_usd = format_local_price("", 29.99, cfg)
                p_url = partner["store_url"] if partner["store_url"].startswith("http") else "https://" + partner["store_url"]
                local_offers.insert(0, {
                    "title": f"{query.title()} - Verified Partner Listing",
                    "seller": f"{partner['store_name']} (5% Partner)",
                    "price": p_price,
                    "extracted_price": p_usd,
                    "delivery": f"Ships from {partner['city']}, {partner['country']}",
                    "city_badge": f"Verified Partner Seller ({partner['city']})",
                    "image_url": first_img,
                    "buy_link": p_url,
                    "seller_type": "Instagram Video Seller" if partner["seller_channel"] == "Instagram" else "Local Retailer",
                    "age_category": age if age != "All" else "All Ages (0 to 18+)",
                    "metal_years": metal if metal != "All" else "Partner Verified"
                })

        # Add Local Instagram Video Seller
        insta_base = (clean_city or clean_prov or country).replace(" ", "").lower()
        clean_tag = "".join(ch for ch in query if ch.isalnum()).lower()
        insta_url = "https://instagram.com" + "/explore/tags/" + f"{clean_tag}toys/"
        insta_local_price, insta_usd = format_local_price("", 35.0, cfg)

        local_offers.insert(0, {
            "title": f"{query.title()} ({age if age != 'All' else 'All Ages'}) - Local Video Demo",
            "seller": f"@{insta_base}_toyreels",
            "price": insta_local_price,
            "extracted_price": insta_usd,
            "delivery": f"1-2 Days Local Express in {clean_city or country}",
            "city_badge": f"Local Instagram Video Seller ({clean_city or country})",
            "image_url": first_img,
            "buy_link": insta_url,
            "seller_type": "Instagram Video Seller",
            "age_category": age if age != "All" else "All Ages (0 to 18+)",
            "metal_years": metal if metal != "All" else "Verified Toy & Safe Build"
        })

        # 2. INTERNATIONAL / GLOBAL SELLERS
        intl_offers = []
        intl_gl = "uk" if c_upper == "UNITED STATES" else "us"
        intl_params = {
            "engine": "google_shopping",
            "q": f"{base_q} international shipping",
            "gl": intl_gl,
            "hl": "en",
            "api_key": SERPAPI_KEY
        }
        intl_results = []
        try:
            data_intl = serpapi_get(intl_params)
            intl_results = data_intl.get("shopping_results", []) or []
        except (requests.RequestException, ValueError):
            intl_results = []  # page still renders local offers

        for item in intl_results[:8]:
            title = item.get("title", "Global Toy")
            seller = item.get("source", "Global Store")
            raw_price = item.get("price", "$30.00")
            usd_val = item.get("extracted_price", 30.0)
            local_eq, _ = format_local_price("", usd_val, cfg)
            price_display = f"{raw_price} (~{local_eq})" if cfg["curr"] != "USD" else raw_price

            raw_link = item.get("link") or item.get("product_link") or ""
            if raw_link.startswith("/"):
                raw_link = "https://google.com" + raw_link
            elif not raw_link.startswith("http"):
                safe_q = urllib.parse.quote_plus(f"{title} {seller}")
                raw_link = "https://google.com" + "/search?tbm=shop&q=" + safe_q
            aff_link = f"{raw_link}&tag=globaltoyai-5pct" if "?" in raw_link else f"{raw_link}?tag=globaltoyai-5pct"

            intl_offers.append({
                "title": title,
                "seller": f"{seller} (International)",
                "price": price_display,
                "extracted_price": usd_val,
                "delivery": f"International Air Shipping to {country}",
                "city_badge": f"International Seller - Ships to {country}",
                "image_url": item.get("thumbnail", ""),
                "buy_link": aff_link,
                "seller_type": "International Retailer",
                "age_category": age if age != "All" else "All Ages (0 to 18+)",
                "metal_years": metal if metal != "All" else "Global Export Edition"
            })

        return {
            "area_label": display_loc,
            "local_offers": local_offers,
            "international_offers": intl_offers
        }

    except Exception as e:
        return {"error": f"Server Exception: {str(e)}"}
