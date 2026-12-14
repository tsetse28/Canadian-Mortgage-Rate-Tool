#!/usr/bin/env python3
"""
Canadian Mortgage Rate Scraper (All 3 Tabs: Big 7 Official + Ratehub + 11 Regional Challengers)
Outputs rates_snapshot.json directly importable or hostable as a recurring HTTPS JSON Feed
for automatic refresh across Tab 1 (Big 7), Tab 2 (RBC Regional), and Tab 3 (Roll-On Spread).
Requires: pip install requests beautifulsoup4
Optional (recommended for location-gated Ratehub pages like Desjardins in Montreal, QC):
  pip install playwright && playwright install chromium
Schedule via cron (e.g. 0 9 * * 1-5 python3 scrape_canadian_mortgages.py) or GitHub Actions.
"""
import json, re, datetime, requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

BIG7_TARGETS = [
    {"id": "rbc", "official": "https://www.rbcroyalbank.com/mortgages/mortgage-rates.html", "ratehub": "https://www.ratehub.ca/banks/rbc-royal-bank-mortgage-rates"},
    {"id": "td", "official": "https://www.td.com/ca/en/personal-banking/products/mortgages/mortgage-rates", "ratehub": "https://www.ratehub.ca/banks/td-bank-mortgage-rates"},
    {"id": "cibc", "official": "https://www.cibc.com/en/interest-rates/mortgage-rates.html", "ratehub": "https://www.ratehub.ca/banks/cibc-mortgage-rates"},
    {"id": "bmo", "official": "https://www.bmo.com/en-ca/main/personal/mortgages/mortgage-rates/", "ratehub": "https://www.ratehub.ca/banks/bank-of-montreal-mortgage-rates"},
    {"id": "scotia", "official": "https://www.scotiabank.com/ca/en/personal/mortgages/variable-rate.html", "ratehub": "https://www.ratehub.ca/banks/scotiabank-mortgage-rates"},
    {"id": "desjardins", "official": "https://www.desjardins.com/en/mortgage/mortgage-rates.html", "ratehub": "https://www.ratehub.ca/banks/desjardins-mortgage-rates", "ratehub_location": "Montreal, QC"},
    {"id": "nbc", "official": "https://www.nbc.ca/personal/mortgages/rates.html", "ratehub": "https://www.ratehub.ca/banks/national-bank-mortgage-rates"},
]

REGIONAL_TARGETS = [
    {"region": "ontario", "name": "Meridian Credit Union", "url": "https://www.meridiancu.ca/personal/rates-and-fees/mortgage-and-borrowing-rates"},
    {"region": "ontario", "name": "Alterna Savings", "url": "https://www.alterna.ca/en/rates/mortgages"},
    {"region": "ontario", "name": "First National", "url": "https://www.firstnational.ca/residential/mortgage-rates"},
    {"region": "bc", "name": "Coast Capital Savings", "url": "https://www.coastcapitalsavings.com/rates/mortgages"},
    {"region": "bc", "name": "Vancity", "url": "https://www.vancity.com/rates/mortgages"},
    {"region": "alberta", "name": "ATB Financial (Rate First)", "url": "https://www.atb.com/resources/rates/mortgage-rates/"},
    {"region": "alberta", "name": "ATB Financial (Residential)", "url": "https://www.atb.com/personal/mortgages/mortgage-offers/"},
    {"region": "prairies", "name": "Access Credit Union", "url": "https://www.accesscu.ca/en/rates"},
    {"region": "quebec", "name": "nesto (Digital Lender)", "url": "https://www.nesto.ca/mortgage-rates/fixed/5-year/"},
    {"region": "quebec", "name": "Tangerine", "url": "https://www.tangerine.ca/en/rates/mortgage-rates"},
    {"region": "atlantic", "name": "UNI Financial Cooperation", "url": "https://www.uni.ca/en/"},
    {"region": "atlantic", "name": "East Coast Credit Union", "url": "https://www.eastcoastcu.ca/Rates"},
]

def parse_rates(html):
    text = " ".join(BeautifulSoup(html, "html.parser").get_text(" ").split())
    def find(pat):
        m = re.search(pat, text, re.I)
        return float(m.group(1)) if m else None
    return {
        "fixed1": find(r"1[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed2": find(r"2[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed3": find(r"3[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed4": find(r"4[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed5Unins": find(r"5[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed5Ins": find(r"5[\s-]*(?:year|yr)[^.%]{0,45}(?:high[\s-]*ratio|insured)[^.%]{0,30}(\d\.\d{2,3})\s*%"),
        "fixed7": find(r"7[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed10": find(r"10[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "var5": find(r"5[\s-]*(?:year|yr)[^.%]{0,45}variable[^.%]{0,45}(\d\.\d{2,3})\s*%"),
        "var5Ins": find(r"5[\s-]*(?:year|yr)[^.%]{0,45}variable[^.%]{0,35}(?:high[\s-]*ratio|insured)[^.%]{0,35}(\d\.\d{2,3})\s*%"),
    }

def parse_ratehub_bank_rates(html, location_hint=None):
    # Strip sponsored "Canadian Lender / Ratehub.ca Exclusive" ad cards so bank rows are never misattributed
    text = " ".join(BeautifulSoup(html, "html.parser").get_text(" ").split())
    text = re.sub(r"(?:Featureds+)?Canadians+Lenders+Ratehub.cas+Exclusive.{0,120}?inquire", " ", text, flags=re.I)
    m_tbl = re.search(r"Ratess+updateds*:", text, re.I)
    scope = text[m_tbl.start():] if m_tbl else text
    if re.search(r"Chooses+locations+Nos+Results", scope, re.I):
        print(f"[WARN] Ratehub table returned No Results (set location={location_hint or 'Montreal, QC'} with Playwright).")
        return {}
    return parse_rates(scope)

def fetch_ratehub_with_location(url, location):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(f"[INFO] Install playwright to auto-select location '{location}' on {url}; falling back to requests.")
        r = requests.get(url, headers=HEADERS, timeout=15)
        return r.text if r.ok else ""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(url, wait_until="networkidle", timeout=30000)
        # Select Montreal, QC in Ratehub location picker so Desjardins rows render
        loc_input = page.locator("input[placeholder*='location' i], input[aria-label*='location' i]").first
        if loc_input.count():
            loc_input.click()
            loc_input.fill(location)
            page.wait_for_timeout(1200)
            page.keyboard.press("ArrowDown")
            page.keyboard.press("Enter")
            page.wait_for_timeout(2000)
        content = page.content()
        browser.close()
        return content

def main():
    out = {"scraped_at": datetime.datetime.now().isoformat(), "updates": [], "regional": []}
    for t in BIG7_TARGETS:
        rec = {"id": t["id"], "official": {}, "ratehub": {}}
        try:
            r = requests.get(t["official"], headers=HEADERS, timeout=15)
            if r.ok:
                rec["official"] = parse_rates(r.text)
        except Exception as e:
            print(f"[WARN] {t['id']} official: {e}")

        try:
            loc = t.get("ratehub_location")
            rh_html = fetch_ratehub_with_location(t["ratehub"], loc) if loc else requests.get(t["ratehub"], headers=HEADERS, timeout=15).text
            if rh_html:
                rec["ratehub"] = parse_ratehub_bank_rates(rh_html, loc)
        except Exception as e:
            print(f"[WARN] {t['id']} ratehub: {e}")
        out["updates"].append(rec)

    for reg in REGIONAL_TARGETS:
        try:
            r = requests.get(reg["url"], headers=HEADERS, timeout=15)
            if r.ok:
                out["regional"].append({"region": reg["region"], "name": reg["name"], "rates": parse_rates(r.text)})
        except Exception as e:
            print(f"[WARN] regional {reg['name']}: {e}")

    with open("rates_snapshot.json", "w") as f:
        json.dump(out, f, indent=2)
    print("Saved rates_snapshot.json — import in Scraper Studio or host over HTTPS for auto-refresh across all 3 tabs.")

if __name__ == "__main__":
    main()
