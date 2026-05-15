import asyncio
import aiohttp
import base64
import re
import os
import random
import urllib.parse
import json
from bs4 import BeautifulSoup
import pandas as pd
from playwright.async_api import async_playwright
try:
    from playwright_stealth import stealth_async
except Exception:
    async def stealth_async(page):
        # fallback no-op if playwright_stealth isn't available or has different API
        return None
try:
    from ddgs import DDGS
except Exception:
    try:
        from duckduckgo_search import DDGS  # backward-compat name
    except Exception:
        DDGS = None
import logging
from urllib.parse import urlparse, urljoin

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0"
]

SPAM_SUBSTRINGS = ['blog', 'news', 'article', 'top10', 'top25', 'top15', 'list', 'review', 'guide', 'wiki', 'reddit', 'quora', 'youtube', 'medium', 'pinterest', 'amazon', 'flipkart', 'wix', 'wordpress', 'bing.com', 'duckduckgo.com', 'google.com', 'yahoo.com']
DIRECTORY_DOMAINS = ['clutch.co', 'goodfirms.co', 'sortlist.com', 'designrush.com', 'indiamart.com', 'justdial.com', 'sulekha.com', 'tradeindia.com']
BAD_PATHS = ["/blog/", "/article/", "/news/", "/resources/", "/guide/", "/learn/", "/post/", "/wiki/"]

VALID_KEYWORDS = [
    # Core Marketing
    "marketing",
    "advertising",
    "branding",
    "promotion",
    "campaign",
    "media",
    "communications",
    "creative",
    "digital marketing",
    "performance marketing",
    "growth marketing",
    "content marketing",
    "social media marketing",
    "seo",
    "sem",
    "ppc",
    "lead generation",
    "email marketing",
    "mobile marketing",
    "influencer marketing",
]

# Massive query expansion based on tier-1/tier-2/tier-3 cities to discover thousands of unique agencies
CITIES = ["Mumbai", "Delhi", "Bangalore", "Hyderabad", "Ahmedabad", "Chennai", "Kolkata", "Surat", "Pune", "Jaipur", "Lucknow", "Kanpur", "Nagpur", "Indore", "Thane", "Bhopal", "Visakhapatnam", "Patna", "Vadodara", "Ghaziabad", "Ludhiana", "Agra", "Nashik", "Faridabad", "Meerut", "Rajkot", "Varanasi", "Srinagar", "Aurangabad", "Dhanbad", "Amritsar", "Allahabad", "Ranchi", "Gwalior", "Jabalpur", "Coimbatore", "Vijayawada", "Jodhpur", "Madurai", "Raipur", "Kota", "Guwahati", "Chandigarh", "Solapur", "Hubli-Dharwad", "Mysore", "Tiruchirappalli", "Bareilly", "Aligarh", "Tiruppur", "Moradabad", "Jalandhar", "Bhubaneswar", "Salem", "Warangal", "Guntur", "Bhiwandi", "Saharanpur", "Gorakhpur", "Bikaner", "Amravati", "Noida", "Jamshedpur", "Bhilai", "Cuttack", "Firozabad", "Kochi", "Bhavnagar", "Dehradun", "Durgapur", "Asansol", "Nanded", "Kolhapur", "Ajmer", "Gulbarga"]
AGENCY_TYPES = [ # 
    "marketing agency",
    "advertising agency",
    "branding agency",
    "creative agency",
    "digital marketing agency",
    "media agency",
    "PR agency",
    "communications agency",
    "activation agency",
    "BTL agency",
    "TTL agency",
    "field marketing agency",
    "trade marketing agency",
    "retail branding agency",
    "shopper marketing agency",
    "hyperlocal marketing agency",
    "experiential marketing agency",
    "event marketing agency",
    "corporate event agency",
    "event management company",
    "promotion company",
    "brand activation agency",
    "consumer engagement agency",
    "market research agency",
    "merchandising agency",
    "OOH advertising agency",
    "outdoor advertising company",
    "rural marketing agency",
    "rural activation agency",
    "vernacular advertising agency",

   
    "rural outreach",
    "rural engagement",
    "rural promotion",
    "village activation",
    "grassroot marketing",
    "semi urban marketing",
    "vernacular marketing",
    "last-mile activation",
    "on-ground marketing",
    "below the line marketing",
    "below the line advertising",
    "door to door promotion",
    "dealer activation",
    "distributor activation",
    "retailer activation",
    "van campaign",
    "roadshow promotion",
    "mall activation",
    "haat activation",
    "mandi activation",
    "wall painting advertising",

   
    "FMCG promotion",
    "FMCG branding",
    "retail marketing",
    "retail activation",
    "retail merchandising",
    "shop branding",
    "point of sale branding",
    "in-store branding",
    "visual merchandising",
    "trade promotions",
    "sampling campaign",

  
    "outreach",
    "field sales",
    "sales promotion",
    "customer acquisition",
    "direct marketing",
    "offline marketing",
    "contact center marketing",
    "telemarketing",

    
    "marketing firm",
    "branding firm",
    "advertising company",
    "creative studio",
    "media house",
    "agency services",
    "startup marketing agency",
    "local marketing company",
    "regional advertising company",

    "automobile marketing agency",
    "real estate marketing agency",
    "education marketing agency",
    "healthcare marketing agency",
    "agriculture marketing agency",
    "telecom marketing agency",
    "pharma marketing agency",
    "fashion marketing agency",
    "ecommerce marketing agency",

    "top marketing companies",
    "best advertising agencies",
    "branding consultants",
    "marketing consultants",
    "creative consultants",
    "digital solutions company",
    "advertising services",
    "media planning agency",
    "brand consulting",
    "consumer activation",
    "youth marketing agency",
    "campus activation agency",]

SEARCH_QUERIES = []
for city in CITIES:
    for agency in AGENCY_TYPES:
        SEARCH_QUERIES.append(f'"{agency}" "{city}" contact')
        SEARCH_QUERIES.append(f'{agency} {city} india')

# Add generic queries
SEARCH_QUERIES.extend([
    '"marketing agency" india contact',
    '"brand activation" india',
    '"hyperlocal marketing" india',
    '"rural marketing agency" india',
    '"BTL agency" india contact'
])
# Shuffle to ensure maximum diversity
random.shuffle(SEARCH_QUERIES)

EMAIL_REGEX = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
PHONE_REGEX = r'(?:\+91[\-\s]?)?[6-9]\d{9}|(?:0\d{2,4}[\-\s]?)?\d{6,8}'
WHATSAPP_REGEX = r'wa\.me/(\+?\d+)|api\.whatsapp\.com/send\?phone=(\+?\d+)'

OUTPUT_EXCEL = "rural_semiurban_companies.xlsx"
OUTPUT_CSV = "rural_semiurban_companies.csv"

# Parallelism knobs — tuned for free-tier ratelimits, not CPU
SEARCH_CONCURRENCY = 5      # ddgs + Bing per query; >5 trips ratelimits fast
DIRECTORY_CONCURRENCY = 4   # Justdial/Sulekha block aggressively above this
CRAWL_CONCURRENCY = 15      # already used in main(); deep-crawl is I/O-bound

def decode_bing_url(url):
    try:
        if "bing.com/ck/a" in url:
            parsed = urllib.parse.urlparse(url)
            params = urllib.parse.parse_qs(parsed.query)
            if "u" in params:
                u_val = params["u"][0]
                if u_val.startswith("a1"):
                    b64_str = u_val[2:]
                    b64_str += "=" * ((4 - len(b64_str) % 4) % 4)
                    return base64.urlsafe_b64decode(b64_str).decode("utf-8")
    except:
        pass
    return url

def get_base_domain(url):
    try:
        netloc = urllib.parse.urlparse(url).netloc
        return netloc.replace("www.", "").lower()
    except:
        return url

def normalize_url(url):
    try:
        parsed = urllib.parse.urlparse(url)
        path = parsed.path
        if path.endswith('/'):
            path = path[:-1]
        if path.endswith('/index.html') or path.endswith('/index.php'):
            path = path.rsplit('/', 1)[0]
        return f"{parsed.scheme}://{parsed.netloc}{path}"
    except:
        return url

def is_spam_domain(domain):
    domain_lower = domain.lower()
    for spam in SPAM_SUBSTRINGS:
        if spam in domain_lower:
            return True
    return False

def clean_phone(phone):
    cleaned = re.sub(r'[^\d+]', '', phone)
    if len(cleaned) < 8 or len(cleaned) > 15:
        return None
    return cleaned

async def check_domain_validity(session, domain_url):
    try:
        async with session.get(domain_url, timeout=10, headers={"User-Agent": random.choice(USER_AGENTS)}, allow_redirects=True) as response:
            if response.status >= 400:
                return False
    except Exception:
        return False
    return True

async def extract_contacts_and_structured_data(html, url):
    location = ""
    company_name = ""
    description = ""
    valid_emails = set()
    phones = set()
    whatsapp_numbers = set()
    
    soup = BeautifulSoup(html, 'html.parser')
    
    # 1. Structured Data parsing BEFORE decomposing tags
    for script in soup.find_all('script', type='application/ld+json'):
        try:
            data = json.loads(script.string)
            if isinstance(data, list):
                items = data
            else:
                items = [data]
            
            for item in items:
                type_ = item.get('@type', '')
                if type_ in ['Organization', 'LocalBusiness', 'ProfessionalService']:
                    if item.get('name') and not company_name:
                        company_name = str(item.get('name'))
                    if item.get('description') and not description:
                        description = str(item.get('description'))
                    if item.get('telephone'):
                        cp = clean_phone(str(item.get('telephone')))
                        if cp: phones.add(cp)
                    if item.get('email'):
                        em = str(item.get('email'))
                        if '@' in em: valid_emails.add(em)
                    
                    address = item.get('address')
                    if isinstance(address, dict):
                        parts = [str(address.get(k, '')) for k in ['streetAddress', 'addressLocality', 'addressRegion', 'postalCode'] if address.get(k)]
                        if parts: location = ", ".join(parts)
                    elif isinstance(address, str):
                        location = address
                        
                elif type_ == 'ContactPoint':
                    if item.get('telephone'):
                        cp = clean_phone(str(item.get('telephone')))
                        if cp: phones.add(cp)
        except Exception:
            pass

    # Meta description fallback
    if not description:
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        if meta_desc and meta_desc.get('content'):
            description = meta_desc.get('content').strip()

    # 2. STRIP CSS/JS to prevent random numbers matching phone regex
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
        
    text_content = soup.get_text(separator=' ', strip=True)
    text_lower = text_content.lower()
    
    # 3. Validation Keywords Check on VISIBLE text
    is_relevant = any(kw in text_lower for kw in VALID_KEYWORDS)
    
    # 4. Extract from visible TEXT only
    emails = set(re.findall(EMAIL_REGEX, text_content))
    valid_emails.update({e for e in emails if not any(x in e.lower() for x in ['.png', '.jpg', '.gif', 'noreply', 'no-reply', 'test', 'example.com'])})
    
    raw_phones = set(re.findall(PHONE_REGEX, text_content))
    for rp in raw_phones:
        cp = clean_phone(rp)
        if cp: phones.add(cp)
        
    wa_matches = re.findall(WHATSAPP_REGEX, text_content)
    for m in wa_matches:
        num = m[0] if m[0] else m[1]
        cp = clean_phone(num)
        if cp: whatsapp_numbers.add(cp)

    # Fallback to Regex for location if missing
    if not location:
        loc_match = re.search(r'(?i)(?:Address|Location|Headquarters|Office)[:\s\n]+([^\n<]{10,150})', text_content)
        if loc_match:
            location = loc_match.group(1).strip()
            
    return valid_emails, phones, whatsapp_numbers, location, company_name, description, is_relevant, html

async def fetch_page_aiohttp(session, url, timeout=15):
    try:
        async with session.get(url, timeout=timeout, headers={"User-Agent": random.choice(USER_AGENTS)}, allow_redirects=True) as response:
            if response.status == 200:
                text = await response.text()
                return text, str(response.url)
            return None, None
    except Exception as e:
        return None, None

async def deep_crawl_company(company_name, source_url, website_url, session, context):
    domain = get_base_domain(website_url)
    
    is_alive = await check_domain_validity(session, website_url)
    if not is_alive:
        logging.info(f"Skipping {domain}: Dead or unreachable")
        return None
        
    data = {
        "company_name": company_name or domain.split('.')[0].title(),
        "company_website": normalize_url(website_url),
        "company_domain": domain,
        "company_url": website_url,
        "email": "",
        "phone_number": "",
        "whatsapp_number": "",
        "full_location": "",
        "company_description": "",
        "source_url": source_url
    }
    
    all_emails = set()
    all_phones = set()
    all_wa = set()
    pages_to_crawl = [website_url]
    
    html_content, final_url = await fetch_page_aiohttp(session, website_url)
    
    needs_playwright = False
    is_relevant = False
    
    if not html_content or len(html_content) < 500 or any(x in html_content.lower() for x in ['window.__nuxt', 'react-root', '<div id="root">', 'cloudflare', 'captcha', 'security check']):
        needs_playwright = True
    else:
        em, ph, wa, loc, c_name, desc, is_rel, html = await extract_contacts_and_structured_data(html_content, website_url)
        all_emails.update(em)
        all_phones.update(ph)
        all_wa.update(wa)
        if loc and not data["full_location"]: data["full_location"] = loc
        if c_name and data["company_name"] == domain.split('.')[0].title(): data["company_name"] = c_name
        if desc and not data["company_description"]: data["company_description"] = desc
        is_relevant = is_rel
        html_content = html

    if needs_playwright:
        logging.info(f"Using Playwright fallback for: {website_url}")
        page = await context.new_page()
        await stealth_async(page)
        try:
            await page.goto(website_url, wait_until="domcontentloaded", timeout=30000)
            html_content = await page.content()
            em, ph, wa, loc, c_name, desc, is_rel, html = await extract_contacts_and_structured_data(html_content, website_url)
            all_emails.update(em)
            all_phones.update(ph)
            all_wa.update(wa)
            if loc and not data["full_location"]: data["full_location"] = loc
            if c_name and data["company_name"] == domain.split('.')[0].title(): data["company_name"] = c_name
            if desc and not data["company_description"]: data["company_description"] = desc
            is_relevant = is_rel
        except Exception as e:
            pass
        finally:
            await page.close()
            
    if not is_relevant:
        logging.info(f"Skipping {domain}: Irrelevant content")
        return None

    if html_content:
        soup = BeautifulSoup(html_content, 'html.parser')
        for link in soup.find_all('a'):
            href = link.get('href')
            if href:
                href_lower = href.lower()
                if any(x in href_lower for x in ['contact', 'about', 'company', 'reach', 'location']):
                    if href.startswith("http"):
                        if get_base_domain(href) == domain:
                            pages_to_crawl.append(normalize_url(href))
                    else:
                        full_link = normalize_url(urllib.parse.urljoin(website_url, href))
                        pages_to_crawl.append(full_link)

    pages_to_crawl = list(set(pages_to_crawl))
    if normalize_url(website_url) in pages_to_crawl: pages_to_crawl.remove(normalize_url(website_url))
    pages_to_crawl = pages_to_crawl[:5]
    
    for p_url in pages_to_crawl:
        try:
            text, _ = await fetch_page_aiohttp(session, p_url)
            if text:
                em, ph, wa, loc, c_name, desc, is_rel, _ = await extract_contacts_and_structured_data(text, p_url)
                all_emails.update(em)
                all_phones.update(ph)
                all_wa.update(wa)
                if loc and not data["full_location"]:
                    data["full_location"] = loc
        except Exception:
            pass

    data["email"] = ", ".join(list(all_emails))
    data["phone_number"] = ", ".join(list(all_phones))
    data["whatsapp_number"] = ", ".join(list(all_wa))
    
    return data

async def process_directory_page(context, url):
    company_urls = set()
    page = await context.new_page()
    await stealth_async(page)
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        links = await page.query_selector_all("a")
        for link in links:
            href = await link.get_attribute("href")
            if href and href.startswith("http"):
                domain = get_base_domain(href)
                if not is_spam_domain(domain) and domain not in DIRECTORY_DOMAINS and 'google' not in domain:
                    company_urls.add(href)
    except Exception as e:
        pass
    finally:
        await page.close()
    return company_urls


# Direct category URLs on Indian directories. {city_slug} is lowercased dash-joined; {city} preserves case.
DIRECTORY_SEED_PATTERNS = [
    "https://www.sulekha.com/advertising-agencies/{city_slug}",
    "https://www.sulekha.com/marketing-companies/{city_slug}",
    "https://www.sulekha.com/event-management/{city_slug}",
    "https://www.justdial.com/{city}/Advertising-Agencies",
    "https://www.justdial.com/{city}/Marketing-Agencies",
    "https://www.justdial.com/{city}/Event-Management-Companies",
    "https://www.justdial.com/{city}/Pr-Agencies",
    "https://www.justdial.com/{city}/Digital-Marketing-Agencies",
    "https://dir.indiamart.com/search.mp?ss=advertising+agency+{city_slug}",
    "https://dir.indiamart.com/search.mp?ss=marketing+agency+{city_slug}",
    "https://dir.indiamart.com/search.mp?ss=event+management+{city_slug}",
    "https://www.sortlist.com/i/in/{city_slug}",
]

def build_directory_seeds():
    seeds = []
    for city in CITIES:
        city_slug = city.lower().replace(' ', '-')
        city_path = city.replace(' ', '-')
        for pat in DIRECTORY_SEED_PATTERNS:
            seeds.append(pat.format(city=city_path, city_slug=city_slug))
            # add page-2/3 pagination for the directories that support it via query string
            if 'justdial.com' in pat or 'sulekha.com' in pat:
                for pg in (2, 3):
                    seeds.append(f"{pat.format(city=city_path, city_slug=city_slug)}/page-{pg}")
    return seeds


async def harvest_directory_listings(context, seed_url):
    """
    Visit a directory category page and extract structured listings:
    company name, phone (if visible), external website (if shown), and source URL.
    Returns a list of dicts. Best-effort — directories aggressively rate-limit.
    """
    records = []
    page = await context.new_page()
    await stealth_async(page)
    try:
        await page.goto(seed_url, wait_until="domcontentloaded", timeout=30000)
        # let JS render lists
        for _ in range(3):
            try:
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(random.uniform(1.0, 2.0))
            except Exception:
                pass

        html = await page.content()
        soup = BeautifulSoup(html, 'html.parser')

        SOCIAL = ('facebook', 'instagram', 'linkedin', 'twitter', 'youtube', 'wa.me', 'whatsapp', 'pinterest', 't.me')

        def is_company_url(href):
            if not href or not href.startswith('http'):
                return False
            domain = get_base_domain(href)
            if is_spam_domain(domain):
                return False
            if domain in DIRECTORY_DOMAINS:
                return False
            if any(s in domain for s in SOCIAL):
                return False
            if 'google' in domain or 'bing' in domain:
                return False
            return True

        def nearby_name(node):
            """Walk up to nearest container and pull a likely company name."""
            container = node.find_parent(['li', 'article', 'div', 'section'])
            for _ in range(3):
                if container is None:
                    break
                for tag in container.find_all(['h2', 'h3', 'h4', 'a', 'strong', 'span']):
                    t = tag.get_text(strip=True)
                    if t and 3 < len(t) < 120 and not re.fullmatch(r'[\d\s\+\-()]+', t):
                        return t
                container = container.find_parent(['li', 'article', 'div', 'section'])
            return ''

        # 1. Page-level: every tel: link is a near-certain phone-bearing listing
        for a in soup.find_all('a', href=re.compile(r'^tel:', re.I)):
            raw = a['href'].split(':', 1)[1]
            phone = clean_phone(raw)
            if not phone:
                continue
            name = a.get_text(strip=True)
            if not name or re.fullmatch(r'[\d\s\+\-()]+', name):
                name = nearby_name(a)
            records.append({
                "name": name or "",
                "phone": phone,
                "website": None,
                "source": seed_url,
            })

        # 2. Page-level: every external company URL is a crawl target
        seen_company_urls = set()
        for a in soup.find_all('a', href=True):
            href = a['href']
            if not is_company_url(href):
                continue
            if href in seen_company_urls:
                continue
            seen_company_urls.add(href)
            name = a.get_text(strip=True)
            if not name or len(name) < 3:
                name = nearby_name(a)
            records.append({
                "name": name or "",
                "phone": None,
                "website": href,
                "source": seed_url,
            })

        # 3. Card-level fallback: catch listings whose phones aren't tel:-linked
        card_selectors = [
            '.resultbox', '.cntanchor', '.lng_cont_name', '.store-details',
            '[data-listing]', '.business-card', '.listing-card',
            '.cmpny_listing', '.cmp', '[itemtype*="LocalBusiness"]',
            '.company-info', '.listing-result', '.search-result-item',
            # Sulekha
            '.businessName', '.busListing', '.listingService',
            # Generic
            '[class*="listing"]', '[class*="business"]', '[class*="result"]',
        ]
        seen_phones = {r["phone"] for r in records if r.get("phone")}
        for sel in card_selectors:
            for card in soup.select(sel):
                text = card.get_text(' ', strip=True)
                if not text:
                    continue
                ph_match = re.search(PHONE_REGEX, text)
                phone = clean_phone(ph_match.group(0)) if ph_match else None
                if not phone or phone in seen_phones:
                    continue
                seen_phones.add(phone)
                name = ''
                for tag in card.find_all(['h2', 'h3', 'h4', 'a'], limit=5):
                    t = tag.get_text(strip=True)
                    if t and 3 < len(t) < 120 and not re.fullmatch(r'[\d\s\+\-()]+', t):
                        name = t
                        break
                records.append({
                    "name": name,
                    "phone": phone,
                    "website": None,
                    "source": seed_url,
                })

        # Diagnostic: counts so we can see why a seed is or isn't producing rows
        phones_n = sum(1 for r in records if r.get("phone"))
        webs_n = sum(1 for r in records if r.get("website"))
        if records:
            logging.debug(f"  {seed_url} parsed -> {phones_n} phones, {webs_n} websites")

    except Exception as e:
        logging.debug(f"Directory harvest failed for {seed_url}: {e}")
    finally:
        await page.close()
    return records


async def seed_from_directories(context, max_seeds=None, on_direct_record=None):
    """Parallel directory seeding bounded by DIRECTORY_CONCURRENCY.
    If `on_direct_record` is supplied, it is invoked synchronously with each
    direct (phone-only) record as it is discovered — used for live checkpointing.
    Returns (web_targets dict, direct_records list).
    """
    web_targets = {}
    direct_records = []
    seeds = build_directory_seeds()
    if max_seeds:
        seeds = seeds[:max_seeds]
    logging.info(f"Directory seeding: {len(seeds)} category pages queued ({DIRECTORY_CONCURRENCY}-way parallel)")

    sem = asyncio.Semaphore(DIRECTORY_CONCURRENCY)
    progress = {"done": 0}
    lock = asyncio.Lock()  # serialize callback + shared dict updates

    async def run_one_seed(seed):
        async with sem:
            await asyncio.sleep(random.uniform(0.3, 1.2))
            try:
                recs = await harvest_directory_listings(context, seed)
            except Exception as e:
                logging.debug(f"Seed error {seed}: {e}")
                recs = []
            async with lock:
                progress["done"] += 1
                if recs:
                    logging.info(f"[{progress['done']}/{len(seeds)}] {seed} -> {len(recs)} listings")
                for r in recs:
                    if r.get("website"):
                        domain = get_base_domain(r["website"])
                        parsed = urllib.parse.urlparse(r["website"])
                        root = f"{parsed.scheme}://{parsed.netloc}"
                        if not is_spam_domain(domain) and domain not in web_targets:
                            web_targets[domain] = {
                                "url": root,
                                "source": r["source"],
                                "title": r.get("name", ""),
                            }
                    elif r.get("phone") and r.get("name"):
                        record = {
                            "company_name": r["name"],
                            "company_website": "",
                            "company_domain": "",
                            "company_url": "",
                            "email": "",
                            "phone_number": r["phone"],
                            "whatsapp_number": "",
                            "full_location": "",
                            "company_description": "",
                            "source_url": r["source"],
                        }
                        direct_records.append(record)
                        if on_direct_record is not None:
                            try:
                                on_direct_record(record)
                            except Exception as e:
                                logging.warning(f"on_direct_record callback failed: {e}")

    await asyncio.gather(*(run_one_seed(s) for s in seeds), return_exceptions=True)

    logging.info(f"Directory seed complete: {len(web_targets)} websites, {len(direct_records)} direct phone records")
    return web_targets, direct_records

async def search_duckduckgo(session, query):
    """Use the `ddgs` library (free, no API key) instead of brittle HTML scraping."""
    urls = []
    if DDGS is None:
        return urls
    loop = asyncio.get_event_loop()

    def _run():
        out = []
        try:
            with DDGS() as ddgs:
                for r in ddgs.text(query, region='in-en', safesearch='off', max_results=30):
                    href = r.get('href') or r.get('url') or r.get('link')
                    title = r.get('title', '')
                    if href and href.startswith('http'):
                        out.append((href, f"ddgs:{query}", title))
        except Exception as e:
            logging.warning(f"DDGS error for '{query}': {e}")
        return out

    try:
        urls = await loop.run_in_executor(None, _run)
    except Exception as e:
        logging.warning(f"DDGS executor error: {e}")
    # polite throttle so DDG doesn't hard-ratelimit
    await asyncio.sleep(random.uniform(2.0, 4.0))
    return urls

async def search_bing_playwright(context, query):
    urls = []
    page = await context.new_page()
    await stealth_async(page)
    try:
        search_url = f"https://www.bing.com/search?q={urllib.parse.quote(query)}"
        await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
        
        # Fixed scrolling issue
        for _ in range(5):
            try:
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(random.uniform(1, 2))
            except Exception:
                pass # ignore navigation context destroyed errors
            
        links = await page.query_selector_all(
            "li.b_algo h2 a, ol#b_results li h2 a, .b_algo a[href^='http']"
        )
        for link in links:
            raw_url = await link.get_attribute("href")
            title = await link.inner_text()
            if raw_url and raw_url.startswith("http"):
                actual_url = decode_bing_url(raw_url)
                if not any(x in actual_url for x in ["bing.com", "microsoft.com"]):
                    urls.append((actual_url, search_url, title))
    except Exception as e:
        pass
    finally:
        await page.close()
    return urls

async def gather_urls_from_search(context, session, target_count=1503, on_new_target=None):
    """Parallelize search queries with a bounded semaphore. Each task runs
    one DDG + one Bing call, then merges into the shared `discovered` dict.
    If `on_new_target(domain, info)` is supplied, it fires synchronously the
    moment a new unique domain is added — used for streaming-pipeline crawl."""
    discovered = {}
    sem = asyncio.Semaphore(SEARCH_CONCURRENCY)
    stop_flag = {"hit": False}

    async def run_one_query(query):
        if stop_flag["hit"]:
            return
        async with sem:
            if stop_flag["hit"]:
                return
            logging.info(f"Searching: {query}")
            try:
                ddg_task = search_duckduckgo(session, query)
                bing_task = search_bing_playwright(context, query)
                ddg_results, bing_results = await asyncio.gather(
                    ddg_task, bing_task, return_exceptions=True
                )
            except Exception as e:
                logging.warning(f"Query '{query}' failed: {e}")
                return

            if isinstance(ddg_results, Exception): ddg_results = []
            if isinstance(bing_results, Exception): bing_results = []
            all_results = list(ddg_results) + list(bing_results)

            for raw_url, source_url, title in all_results:
                if any(bp in raw_url.lower() for bp in BAD_PATHS):
                    continue
                domain = get_base_domain(raw_url)
                parsed = urllib.parse.urlparse(raw_url)
                root_url = f"{parsed.scheme}://{parsed.netloc}"

                if any(d in domain for d in DIRECTORY_DOMAINS):
                    # Run directory expansion inline; cheap because we hold the sem already
                    dir_urls = await process_directory_page(context, raw_url)
                    for d_url in dir_urls:
                        if any(bp in d_url.lower() for bp in BAD_PATHS):
                            continue
                        d_domain = get_base_domain(d_url)
                        d_parsed = urllib.parse.urlparse(d_url)
                        d_root_url = f"{d_parsed.scheme}://{d_parsed.netloc}"
                        if not is_spam_domain(d_domain) and d_domain not in discovered:
                            info = {"url": d_root_url, "source": raw_url, "title": ""}
                            discovered[d_domain] = info
                            if on_new_target is not None:
                                try: on_new_target(d_domain, info)
                                except Exception as e: logging.warning(f"on_new_target failed: {e}")
                else:
                    if not is_spam_domain(domain) and domain not in discovered:
                        info = {"url": root_url, "source": source_url, "title": title}
                        discovered[domain] = info
                        if on_new_target is not None:
                            try: on_new_target(domain, info)
                            except Exception as e: logging.warning(f"on_new_target failed: {e}")

            if len(discovered) >= target_count:
                stop_flag["hit"] = True

    tasks = [asyncio.create_task(run_one_query(q)) for q in SEARCH_QUERIES]
    # progress logger
    last_logged = 0
    while tasks:
        _, pending = await asyncio.wait(tasks, timeout=10, return_when=asyncio.FIRST_COMPLETED)
        tasks = list(pending)
        if len(discovered) - last_logged >= 50 or not tasks:
            logging.info(f"Discovered pool: {len(discovered)} (queries remaining: {len(tasks)})")
            last_logged = len(discovered)
        if stop_flag["hit"]:
            for t in tasks:
                t.cancel()
            break
    return discovered

SAVE_EVERY_N_ROWS = 50  # checkpoint cadence

def save_results(results):
    """Write CSV + XLSX atomically. Tolerates locked-XLSX (e.g., file open in Excel)."""
    if not results:
        return
    df = pd.DataFrame(results)
    try:
        df.to_csv(OUTPUT_CSV, index=False)
    except Exception as e:
        logging.warning(f"CSV save failed: {e}")
    try:
        df.to_excel(OUTPUT_EXCEL, index=False)
    except Exception as e:
        logging.warning(f"XLSX save failed (file open in Excel?): {e}")

async def main():
    logging.info("Starting Massively Concurrent Scraper v4")

    results = []
    processed_domains = set()
    last_saved_count = 0

    if os.path.exists(OUTPUT_CSV):
        df_existing = pd.read_csv(OUTPUT_CSV)
        results = df_existing.to_dict('records')
        processed_domains = set(df_existing['company_domain'].tolist())
        last_saved_count = len(results)
        logging.info(f"Resumed with {len(results)} existing records.")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=random.choice(USER_AGENTS)
        )
        
        async with aiohttp.ClientSession() as session:
            seen_keys = {(r.get("company_name", "").lower(), r.get("phone_number", "")) for r in results}
            state = {"last_saved": last_saved_count}

            def absorb_record(rec):
                key = (rec["company_name"].lower(), rec["phone_number"])
                if not rec["phone_number"] or key in seen_keys:
                    return
                results.append(rec)
                seen_keys.add(key)
                if len(results) - state["last_saved"] >= SAVE_EVERY_N_ROWS:
                    save_results(results)
                    state["last_saved"] = len(results)
                    logging.info(f"Checkpoint (directory direct): saved {len(results)} rows")

            sem = asyncio.Semaphore(CRAWL_CONCURRENCY)

            async def process_domain(domain, info):
                async with sem:
                    if domain in processed_domains:
                        return None
                    try:
                        data = await deep_crawl_company(
                            company_name=info['title'],
                            source_url=info['source'],
                            website_url=info['url'],
                            session=session,
                            context=context,
                        )
                        return domain, data
                    except Exception:
                        return domain, None

            async def crawl_targets(targets, phase_label):
                nonlocal last_saved_count
                items = list(targets.items())
                if not items:
                    logging.info(f"[{phase_label}] no targets to crawl")
                    return
                batch_size = 50
                total_batches = (len(items) + batch_size - 1) // batch_size
                for i in range(0, len(items), batch_size):
                    batch = items[i:i+batch_size]
                    tasks = [process_domain(domain, info) for domain, info in batch]
                    logging.info(f"[{phase_label}] batch {i//batch_size + 1}/{total_batches} ({len(batch)} sites)")
                    completed_batch = await asyncio.gather(*tasks)
                    for res in completed_batch:
                        if not res: continue
                        domain, data = res
                        if data and (data.get("phone_number") or data.get("email")):
                            results.append(data)
                            processed_domains.add(domain)
                            logging.info(f"Success: {data['company_name']} | Phones: {data.get('phone_number','')} | Emails: {data.get('email','')}")
                            if len(results) - last_saved_count >= SAVE_EVERY_N_ROWS:
                                save_results(results)
                                last_saved_count = len(results)
                                state["last_saved"] = last_saved_count
                                logging.info(f"Checkpoint ({phase_label}): saved {len(results)} rows")
                        else:
                            processed_domains.add(domain)
                    await asyncio.sleep(1)

            # ============================================================
            # PHASE 1: Streaming pipeline — crawl websites as they're discovered
            # ============================================================
            logging.info("PHASE 1: Streaming search+crawl pipeline (ddgs + Bing -> deep-crawl)")
            target_queue: asyncio.Queue = asyncio.Queue()
            queued_domains = set()
            search_done = asyncio.Event()

            def enqueue_target(domain, info):
                if domain in processed_domains or domain in queued_domains:
                    return
                queued_domains.add(domain)
                target_queue.put_nowait((domain, info))

            async def crawl_worker(worker_id):
                while True:
                    try:
                        domain, info = await asyncio.wait_for(target_queue.get(), timeout=2.0)
                    except asyncio.TimeoutError:
                        # idle: if search finished and queue is empty, exit
                        if search_done.is_set() and target_queue.empty():
                            return
                        continue
                    try:
                        res = await process_domain(domain, info)
                        if res is None:
                            continue
                        _, data = res
                        if data and (data.get("phone_number") or data.get("email")):
                            results.append(data)
                            processed_domains.add(domain)
                            logging.info(f"Success: {data['company_name']} | Phones: {data.get('phone_number','')} | Emails: {data.get('email','')}")
                            nonlocal_save_check()
                        else:
                            processed_domains.add(domain)
                    except Exception as e:
                        logging.debug(f"Worker {worker_id} error on {domain}: {e}")
                    finally:
                        target_queue.task_done()

            def nonlocal_save_check():
                nonlocal last_saved_count
                if len(results) - last_saved_count >= SAVE_EVERY_N_ROWS:
                    save_results(results)
                    last_saved_count = len(results)
                    state["last_saved"] = last_saved_count
                    logging.info(f"Checkpoint (pipeline): saved {len(results)} rows")

            # Spawn N crawl workers BEFORE search starts so they consume as it produces
            workers = [asyncio.create_task(crawl_worker(i)) for i in range(CRAWL_CONCURRENCY)]

            # Run search; targets stream into the queue as they're discovered
            search_targets = await gather_urls_from_search(
                context, session, target_count=1500, on_new_target=enqueue_target
            )
            logging.info(f"PHASE 1 search done: {len(search_targets)} candidates discovered; queue draining...")
            search_done.set()

            # Wait for queue to fully drain + workers to exit
            await target_queue.join()
            for w in workers:
                w.cancel()
            await asyncio.gather(*workers, return_exceptions=True)

            if len(results) > last_saved_count:
                save_results(results)
                last_saved_count = len(results)
                logging.info(f"PHASE 1 done: {len(results)} total rows saved")

            # ============================================================
            # PHASE 2: Directory fallback (Sulekha / Justdial / IndiaMART / Sortlist)
            # ============================================================
            logging.info("PHASE 2: Directory seeding fallback (Sulekha/Justdial/IndiaMART/Sortlist)")
            dir_targets, _ = await seed_from_directories(context, on_direct_record=absorb_record)
            last_saved_count = state["last_saved"]
            if len(results) > last_saved_count:
                save_results(results)
                last_saved_count = len(results)
            logging.info(f"PHASE 2 seeding done: {len(dir_targets)} extra websites discovered for crawl")

            # Skip websites we already crawled in phase 1
            new_dir_targets = {d: info for d, info in dir_targets.items() if d not in processed_domains}
            logging.info(f"PHASE 2: {len(new_dir_targets)} new websites to crawl (after dedup)")
            await crawl_targets(new_dir_targets, "directory-crawl")

            # Final flush
            if len(results) > last_saved_count:
                save_results(results)
                last_saved_count = len(results)
                logging.info(f"Final save: {len(results)} total rows")

        await browser.close()

    logging.info(f"Scraping completed. Total valid companies found: {len(results)}")

if __name__ == "__main__":
    import sys

    async def diagnose_run(limit_queries: int = 5, target_count: int = 1500):
        logging.info("Running in DIAGNOSE mode: limited discovery only")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(user_agent=random.choice(USER_AGENTS))
            async with aiohttp.ClientSession() as session:
                # Sample a handful of directory seeds first
                logging.info("[DIAGNOSE] Sampling directory seeds...")
                dir_targets, direct_records = await seed_from_directories(context, max_seeds=6)
                logging.info(f"[DIAGNOSE] Directory seeds yielded {len(dir_targets)} websites + {len(direct_records)} direct phone records")
                for d in list(dir_targets.items())[:10]:
                    logging.info(f"[DIAGNOSE] DIR-WEB {d[0]} -> {d[1]['url']} (from {d[1]['source']})")
                for r in direct_records[:10]:
                    logging.info(f"[DIAGNOSE] DIR-DIRECT {r['company_name']} | {r['phone_number']}")

                # Then sample search queries
                sample_queries = SEARCH_QUERIES[:limit_queries]
                discovered = {}
                for q in sample_queries:
                    logging.info(f"[DIAGNOSE] Searching: {q}")
                    ddg = await search_duckduckgo(session, q)
                    bing = await search_bing_playwright(context, q)
                    combined = ddg + bing
                    logging.info(f"[DIAGNOSE] Found {len(combined)} results for query")
                    for raw_url, source, title in combined:
                        domain = get_base_domain(raw_url)
                        discovered.setdefault(domain, []).append((raw_url, source, title))
                logging.info(f"[DIAGNOSE] Total unique domains via search: {len(discovered)}")
                sample = list(discovered.items())[:20]
                for dom, urls in sample:
                    logging.info(f"[DIAGNOSE] SEARCH {dom} -> {len(urls)} hits. Example: {urls[0][0]}")
            await browser.close()

    if '--diagnose' in sys.argv:
        asyncio.run(diagnose_run(limit_queries=5, target_count=50))
    else:
        asyncio.run(main())
