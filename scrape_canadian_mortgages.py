#!/usr/bin/env python3
"""
Canadian Mortgage Rate Scraper (All 4 Tabs: Big 7 Official + Ratehub + 11 Regional Challengers + Forum Floor)
Outputs rates_snapshot.json directly importable or hostable as a recurring HTTPS JSON Feed
for automatic refresh across Tab 1 (Big 7), Tab 2 (RBC Regional), Tab 3 (Roll-On Spread), and Tab 4 (Forum Floor).
Requires: pip install requests beautifulsoup4
Optional (recommended for location-gated Ratehub pages like Desjardins in Montreal, QC):
  pip install playwright && playwright install chromium
Schedule via cron or GitHub Actions.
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
        "fixed1": find(r"\b1[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed2": find(r"\b2[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed3": find(r"\b3[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed4": find(r"\b4[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed5Unins": find(r"\b5[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed5Ins": find(r"\b5[\s-]*(?:year|yr)[^.%]{0,45}(?:high[\s-]*ratio|insured)[^.%]{0,30}(\d\.\d{2,3})\s*%"),
        "fixed7": find(r"\b7[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "fixed10": find(r"\b10[\s-]*(?:year|yr)[^.%]{0,45}fixed[^.%]{0,35}(\d\.\d{2,3})\s*%"),
        "var5": find(r"\b5[\s-]*(?:year|yr)[^.%]{0,45}variable[^.%]{0,45}(\d\.\d{2,3})\s*%"),
        "var5Ins": find(r"\b5[\s-]*(?:year|yr)[^.%]{0,45}variable[^.%]{0,35}(?:high[\s-]*ratio|insured)[^.%]{0,35}(\d\.\d{2,3})\s*%"),
    }

def parse_ratehub_bank_rates(html, location_hint=None):
    # Strip sponsored "Canadian Lender / Ratehub.ca Exclusive" ad cards so bank rows are never misattributed
    text = " ".join(BeautifulSoup(html, "html.parser").get_text(" ").split())
    text = re.sub(r"(?:Featured\s+)?Canadian\s+Lender\s+Ratehub\.ca\s+Exclusive.{0,120}?inquire", " ", text, flags=re.I)
    m_tbl = re.search(r"Rates\s+updated\s*:", text, re.I)
    scope = text[m_tbl.start():] if m_tbl else text
    if re.search(r"Choose\s+location\s+No\s+Results", scope, re.I):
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

FORUM_LENDERS = [
    ("RBC", r"\b(?:rbc|royal\s*bank)\b|皇家银行"),
    ("TD", r"\b(?:td|td\s*bank|toronto\s*dominion)\b|道明"),
    ("CIBC", r"\bcibc\b|帝国"),
    ("BMO", r"\b(?:bmo|bank\s*of\s*montreal)\b|满银"),
    ("Scotiabank", r"\b(?:scotia|scotiabank)\b|丰业"),
    ("Desjardins", r"\bdesjardins\b"),
    ("National Bank", r"\b(?:national\s*bank|nbc)\b|国家银行"),
    ("Meridian Credit Union", r"\bmeridian\b"),
    ("First National", r"\bfirst\s*national\b"),
    ("nesto", r"\bnesto\b"),
    ("Butler Mortgage", r"\bbutler\b"),
    ("True North Mortgage", r"\btrue\s*north\b|\btnm\b"),
    ("Pine Financial", r"\bpine\b"),
    ("Marathon Mortgage", r"\bmarathon\b"),
    ("MCAP", r"\bmcap\b"),
    ("Tangerine", r"\btangerine\b"),
    ("EQ Bank", r"\beq\s*bank\b"),
    ("ATB Financial", r"\batb\b"),
]

def extract_forum_sightings(text, source, url, reported_date):
    sightings = []
    if not text:
        return sightings
    chunks = [c.strip() for c in re.split(r"[\n\r]+", text) if len(c.strip()) >= 6]
    for i, line in enumerate(chunks):
        lender = "Community / Broker"
        for name, pat in FORUM_LENDERS:
            if re.search(pat, line, re.I):
                lender = name
                break
        insured = bool(re.search(r"insured|high[\s-]*ratio|cmhc|<\s*20%|有保险", line, re.I))
        note = (line[:87] + "...") if len(line) > 90 else line

        def add(term_key, val):
            if 2.2 <= val <= 9.5:
                sightings.append({
                    "id": f"{source}-{i}-{term_key}-{round(val*100)}",
                    "termKey": term_key,
                    "rate": round(val, 2),
                    "lender": lender,
                    "source": source,
                    "reportedDate": reported_date,
                    "note": note,
                    "url": url,
                })

        pm = re.search(r"prime\s*[-−]\s*(\d\.\d{1,2})", line, re.I)
        if pm:
            base_prime = 5.10 if lender == "TD" else 4.95
            add("var5Ins" if insured else "var5Unins", base_prime - float(pm.group(1)))

        patterns = [
            ("fixed1", r"(?:\b1[\s-]*(?:yr|year|y)\b|1年)[^%]{0,25}?(?:fixed|fix|固定)?[^%]{0,18}?(\d\.\d{2,3})\s*%"),
            ("fixed2", r"(?:\b2[\s-]*(?:yr|year|y)\b|2年)[^%]{0,25}?(?:fixed|fix|固定)?[^%]{0,18}?(\d\.\d{2,3})\s*%"),
            ("fixed3", r"(?:\b3[\s-]*(?:yr|year|y)\b|3年)[^%]{0,25}?(?:fixed|fix|固定)?[^%]{0,18}?(\d\.\d{2,3})\s*%"),
            ("fixed4", r"(?:\b4[\s-]*(?:yr|year|y)\b|4年)[^%]{0,25}?(?:fixed|fix|固定)?[^%]{0,18}?(\d\.\d{2,3})\s*%"),
            ("fixed5Ins" if insured else "fixed5Unins", r"(?:\b5[\s-]*(?:yr|year|y)\b|5年)[^%]{0,25}?(?:fixed|fix|固定)[^%]{0,18}?(\d\.\d{2,3})\s*%"),
            ("fixed7", r"(?:\b7[\s-]*(?:yr|year|y)\b|7年)[^%]{0,25}?(?:fixed|fix|固定)?[^%]{0,18}?(\d\.\d{2,3})\s*%"),
            ("fixed10", r"(?:\b10[\s-]*(?:yr|year|y)\b|10年)[^%]{0,25}?(?:fixed|fix|固定)?[^%]{0,18}?(\d\.\d{2,3})\s*%"),
            ("var5Ins" if insured else "var5Unins", r"(?:(?:\b5[\s-]*(?:yr|year|y)\b|5年)[^%]{0,20})?(?:variable|var\b|浮动)[^%]{0,25}?(\d\.\d{2,3})\s*%"),
        ]
        for tk, pat in patterns:
            m = re.search(pat, line, re.I)
            if m:
                add(tk, float(m.group(1)))
    return sightings

def scrape_forums():
    found = []
    today = datetime.datetime.now().strftime("%b %d, %Y")
    reddit_headers = {"User-Agent": "Mozilla/5.0 (compatible; CanadianMortgageTracker/1.0)"}

    for r_url in (
        "https://www.reddit.com/r/MortgagesCanada/new.json?limit=35",
        "https://www.reddit.com/r/PersonalFinanceCanada/search.json?q=mortgage+rate&restrict_sr=1&sort=new&limit=25",
    ):
        try:
            r = requests.get(r_url, headers=reddit_headers, timeout=15)
            if r.ok:
                posts = r.json().get("data", {}).get("children", [])
                for p in posts:
                    d = p.get("data", {})
                    txt = f"{d.get('title', '')}\n{d.get('selftext', '')}"
                    dt = datetime.datetime.fromtimestamp(d["created_utc"]).strftime("%b %d, %Y") if d.get("created_utc") else today
                    link = "https://www.reddit.com" + d.get("permalink", "")
                    found.extend(extract_forum_sightings(txt, "reddit", link, dt))
        except Exception as e:
            print(f"[WARN] reddit {r_url}: {e}")

    rfd_url = "https://forums.redflagdeals.com/official-mortgage-rates-thread-351105/"
    try:
        r = requests.get(rfd_url, headers=HEADERS, timeout=15)
        if r.ok:
            txt = BeautifulSoup(r.text, "html.parser").get_text("\n")
            found.extend(extract_forum_sightings(txt, "rfd", rfd_url, today))
    except Exception as e:
        print(f"[WARN] redflagdeals: {e}")

    return found[:120]

OSFI_M4_RESOURCE_ID = "d0f6040e-671c-4301-a235-e9e7ba164604"
OSFI_BIG6_MAP = [
    ("RBC", "Royal Bank of Canada"),
    ("TD", "Toronto-Dominion Bank"),
    ("Scotiabank", "Bank of Nova Scotia"),
    ("CIBC", "Canadian Imperial Bank of Commerce"),
    ("BMO", "Bank of Montreal"),
    ("National Bank", "National Bank of Canada"),
]

def _format_osfi_month(iso_date):
    try:
        dt = datetime.datetime.strptime(str(iso_date)[:10], "%Y-%m-%d")
        return dt.strftime("%b %Y")
    except Exception:
        return str(iso_date)

def _norm_osfi_billions(raw_val):
    try:
        v = float(str(raw_val).replace(",", "").strip())
    except Exception:
        return None
    if v <= 0:
        return None
    if v > 10_000_000:
        return round(v / 1_000_000.0, 1)  # $000s -> $B
    if v > 10_000:
        return round(v / 1_000.0, 1)      # $M -> $B
    return round(v, 1)

def parse_osfi_m4_records(records):
    by_month = {}
    for rec in records:
        month = str(rec.get("Calendar Month/Mois civil") or "").strip()
        fi = str(rec.get("Total All Banks/Total Industry Groups/FIs") or "").strip()
        val_b = _norm_osfi_billions(rec.get("Measure Value/Valeur de mesure"))
        if not month or not fi or val_b is None:
            continue
        fi_low = fi.lower()
        for short_name, full_match in OSFI_BIG6_MAP:
            if full_match.lower() in fi_low:
                by_month.setdefault(month, {})[short_name] = val_b
                break
    valid_months = sorted([m for m, d in by_month.items() if len(d) >= 5], reverse=True)
    if not valid_months:
        return None
    latest = valid_months[0]
    peers = [{"name": k, "balB": by_month[latest][k]} for k, _ in OSFI_BIG6_MAP if k in by_month[latest]]
    peers.sort(key=lambda x: x["balB"], reverse=True)
    return {
        "as_of": _format_osfi_month(latest),
        "as_of_iso": latest,
        "source": "OSFI M4 Open Government API (DPA 7770)",
        "big6": peers,
    }

def scrape_osfi_m4():
    cur_year = datetime.datetime.now().year
    url = "https://open.canada.ca/data/en/api/3/action/datastore_search"
    for yr in [str(cur_year), str(cur_year - 1)]:
        try:
            params = {
                "resource_id": OSFI_M4_RESOURCE_ID,
                "filters": json.dumps({
                    "Calendar Year/Annee civile": yr,
                    "Data Point Address/Adresse de point de donnee": "7770",
                }),
                "limit": 2000,
            }
            r = requests.get(url, params=params, headers=HEADERS, timeout=25)
            if r.ok:
                recs = (r.json().get("result") or {}).get("records") or []
                parsed = parse_osfi_m4_records(recs)
                if parsed:
                    return parsed
        except Exception as e:
            print(f"[WARN] osfi_m4 ({yr}): {e}")
    return None

def parse_boc_valet_json(payload):
    obs = payload.get("observations") or []
    if not obs:
        return None
    boc = None
    prime = None
    as_of = None
    for row in reversed(obs):
        if boc is None and row.get("V39079", {}).get("v") not in (None, ""):
            try:
                boc = round(float(row["V39079"]["v"]), 2)
                as_of = as_of or row.get("d")
            except Exception:
                pass
        if prime is None and row.get("V80691311", {}).get("v") not in (None, ""):
            try:
                prime = round(float(row["V80691311"]["v"]), 2)
                as_of = as_of or row.get("d")
            except Exception:
                pass
        if boc is not None and prime is not None:
            break
    if boc is None and prime is None:
        return None
    # V80691311 (Prime) is weekly (Wednesdays) and lags BoC decision days; align to BoC + 2.20% when stale
    if boc is not None:
        implied_prime = round(boc + 2.20, 2)
        if prime is None or abs(prime - implied_prime) >= 0.10:
            prime = implied_prime
    td_prime = round(prime + 0.15, 2) if prime is not None else None
    return {
        "boc_overnight": boc,
        "prime": prime,
        "td_mortgage_prime": td_prime,
        "as_of": as_of or datetime.date.today().isoformat(),
        "source": "Bank of Canada Valet API",
    }

def scrape_boc_benchmarks():
    try:
        r = requests.get(
            "https://www.bankofcanada.ca/valet/observations/V39079/json?recent=5",
            headers=HEADERS,
            timeout=15,
        )
        if r.ok:
            return parse_boc_valet_json(r.json())
    except Exception as e:
        print(f"[WARN] boc_valet: {e}")
    return None

def main():
    out = {"scraped_at": datetime.datetime.now().isoformat(), "benchmarks": None, "updates": [], "regional": [], "forum_sightings": [], "osfi": None}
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

    out["benchmarks"] = scrape_boc_benchmarks()
    out["forum_sightings"] = scrape_forums()
    out["osfi"] = scrape_osfi_m4()

    with open("rates_snapshot.json", "w") as f:
        json.dump(out, f, indent=2)
    osfi_tag = out["osfi"]["as_of"] if out.get("osfi") else "fallback"
    print(f"Saved rates_snapshot.json ({len(out['updates'])} Big 7, {len(out['regional'])} Regional, {len(out['forum_sightings'])} Forum sightings, OSFI: {osfi_tag}).")

if __name__ == "__main__":
    main()
