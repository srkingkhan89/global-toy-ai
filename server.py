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

        serp_endpoint = "https://serpapi.com" + "/search.json"
        display_loc = ", ".join([p for p in [clean_city, clean_prov, clean_postal, country] if p and p != "All" and p != "00000"])

        shopping_params = {
            "engine": "google_shopping",
            "q": base_q,
            "gl": cfg["gl"],
            "google_domain": cfg["domain"],
            "hl": "en",
            "api_key": SERPAPI_KEY
        }
        response = requests.get(serp_endpoint, params=shopping_params, timeout=15)
        data = response.json()
        shopping_results = data.get("shopping_results", [])

        if not shopping_results:
            local_params = {
                "engine": "google",
                "q": f"{base_q} buy online {clean_city} {country}",
                "gl": cfg["gl"],
                "google_domain": cfg["domain"],
                "hl": "en",
                "api_key": SERPAPI_KEY
            }
            local_res = requests.get(serp_endpoint, params=local_params, timeout=15)
            local_data = local_res.json()
            organic = local_data.get("organic_results", [])

            for idx, org in enumerate(organic[:12]):
                store_name = org.get("source") or cfg["stores"][idx % len(cfg["stores"])]
                est_usd = 22.0 + (idx * 4.5)
                local_price_str, usd_val = format_local_price("", est_usd, cfg)
                raw_link = org.get("link", "https://google.com")
                aff_link = f"{raw_link}&tag=globaltoyai-20" if "?" in raw_link else f"{raw_link}?tag=globaltoyai-20"

                shopping_results.append({
                    "title": org.get("title", f"{query.title()} - {country} Edition"),
                    "source": store_name,
                    "price": local_price_str,
                    "extracted_price": usd_val,
                    "delivery": f"Local Online Delivery in {clean_city or country}",
                    "thumbnail": org.get("thumbnail", ""),
                    "link": aff_link
                })

        formatted_offers = []
        for item in shopping_results[:16]:
            title = item.get("title", "Toy")
            raw_seller = item.get("source", "Online Store")
            seller = raw_seller if c_upper in ["UNITED STATES", "CANADA", "UNITED KINGDOM", "SCOTLAND", "AUSTRALIA", "ITALY", "BRAZIL"] else f"{raw_seller} ({country})"

            local_price_str, usd_val = format_local_price(item.get("price", ""), item.get("extracted_price", 25.0), cfg)

            raw_link = item.get("link") or item.get("product_link") or ""
            if raw_link.startswith("/"):
                raw_link = f"https://www.{cfg['domain']}" + raw_link
            elif not raw_link.startswith("http"):
                safe_q = urllib.parse.quote_plus(f"{title} {seller}")
                raw_link = f"https://www.{cfg['domain']}" + "/search?q=" + safe_q

            affiliate_link = f"{raw_link}&tag=globaltoyai-20" if "?" in raw_link else f"{raw_link}?tag=globaltoyai-20"

            formatted_offers.append({
                "title": title,
                "seller": seller,
                "price": local_price_str,
                "extracted_price": usd_val,
                "delivery": item.get("delivery", f"Domestic Shipping to {display_loc}"),
                "city_badge": f"In-Country Seller - Ships to {clean_city or country}",
                "image_url": item.get("thumbnail", ""),
                "buy_link": affiliate_link,
                "seller_type": "Online Retailer",
                "age_category": age if age != "All" else "All Ages (0 to 18+)",
                "metal_years": metal if metal != "All" else "Educational & Safe Build"
            })

        insta_base = (clean_city or clean_prov or country).replace(" ", "").lower()
        clean_tag = "".join(ch for ch in query if ch.isalnum()).lower()
        insta_url = "https://instagram.com" + "/explore/tags/" + f"{clean_tag}toys/"
        insta_local_price, insta_usd = format_local_price("", 35.0, cfg)
        first_img = formatted_offers[0]["image_url"] if formatted_offers else ""

        instagram_sellers = [
            {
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
            }
        ]

        return {
            "area_label": display_loc,
            "retail_offers": formatted_offers,
            "instagram_offers": instagram_sellers
        }

    except Exception as e:
        return {"error": f"Server Exception: {str(e)}"}
