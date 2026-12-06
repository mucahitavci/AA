import os
import re
import json
import time
import html
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urljoin, urldefrag, urlparse, quote
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup

# ==========================================================
# AYARLAR
# ==========================================================

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

TR = ZoneInfo("Europe/Istanbul")
TODAY = datetime.now(TR).date()
END_DATE = TODAY + timedelta(days=6)  # bugün dahil 7 gün

TIMEOUT = 20
MAX_DETAIL_PAGES = 250
MAX_SEARCH_PAGES = 50

session = requests.Session()
session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9",
})

# ==========================================================
# KAYNAKLAR (etkinlikleri BULMAK için)
# (ad, liste sayfası, detay link kalıbı, resmi kaynak mı?, varsayılan mekân)
# ==========================================================

WM = "https://www.whatsmood.com/etkinlikler/konya/"
WM_PATTERN = r"/etkinlik/[^/?#]+-\d+/?$"

SOURCES = [
    # --- Resmi kaynaklar (önce taranır, link olarak bunlar kullanılır) ---
    ("Selçuklu Kongre Merkezi", "https://scckonya.com/Etkinlik/Takvim",
     r"/Etkinlik/[^/?#]+/\d+", True, "Selçuklu Kongre Merkezi"),
    ("Konya Devlet Tiyatrosu",
     "https://devtiyatro.gov.tr/bolgeler/konya-devlet-tiyatrosu",
     r"/(oyun|oyunlar|repertuvar|etkinlik|etkinlikler|program)[^?#]*/[^/?#]+",
     True, "Konya Devlet Tiyatrosu"),
    ("Kültür Sanat Konya", "https://www.kultursanatkonya.com/etkinlik-takvimi",
     r"/etkinlikler/[^/?#]+/\d+", True, ""),
    ("Konya Bilim Merkezi", "https://www.konyabilimmerkezi.com/",
     r"/(etkinlik|etkinlikler|duyuru|haber)[^?#]*/[^/?#]+", True,
     "Konya Bilim Merkezi"),
    ("M1 Konya AVM", "https://www.m1konya.com.tr/tr/ana/etkinlikler",
     r"/tr/ana/etkinlik[^/?#]*/[^/?#]+", True, "M1 Konya AVM"),
    ("KuleSite AVM", "https://www.kulesite.com/Events",
     r"/Events?/[^?#]+", True, "KuleSite AVM"),
    ("Kent Plaza AVM", "http://www.konyakentplaza.com.tr/",
     r"etkinlik[^?#]*", True, "Kent Plaza AVM"),
    ("Novaland AVM", "https://novaland.com.tr/tr/etkinlik",
     r"/tr/etkinlik/[^/?#]+", True, "Novaland AVM"),
    ("Enntepe AVM", "https://enntepe.com/",
     r"etkinlik[^?#]*", True, "Enntepe AVM"),
    ("Inferno Club", "https://www.infernoclub.net/konya/anasayfa",
     r"/konya/[^?#]*(etkinlik|event)[^?#]*", True, "Inferno Club"),
    # --- Derleme siteler (sadece etkinliği bulmak için, link olarak kullanılmaz) ---
    ("Konya'yı Keşfet", "https://konyayikesfet.com/tr/etkinlikler",
     r"/tr/etkinlik/\d+", False, ""),
    ("Konya Cebinde", "https://konyacebinde.com/tr/events?when=week",
     r"/tr/events/[a-z0-9]{15,}", False, ""),
    ("WhatsMood", WM + "bu-hafta", WM_PATTERN, False, ""),
    ("WhatsMood", WM + "hafta-sonu", WM_PATTERN, False, ""),
    ("WhatsMood", WM + "tiyatro", WM_PATTERN, False, ""),
    ("WhatsMood", WM + "sergi", WM_PATTERN, False, ""),
    ("WhatsMood", WM + "cocuk", WM_PATTERN, False, ""),
    ("WhatsMood", WM + "konser", WM_PATTERN, False, ""),
    ("WhatsMood", WM + "spor", WM_PATTERN, False, ""),
    ("WhatsMood", WM + "stand-up", WM_PATTERN, False, ""),
]

# ==========================================================
# RESMİ SİTELER (link olarak SADECE bunlar kullanılır)
# (adres içinde geçen kelime, mekân adında geçen ifadeler, yedek link)
# Yedek link boşsa ve resmi link bulunamazsa link satırı yazılmaz.
# ==========================================================

OFFICIAL_SITES = [
    ("scckonya", ["selçuklu kongre merkezi", "scc konya"],
     "https://scckonya.com/Etkinlik/Takvim"),
    ("konyabilimmerkezi", ["bilim merkezi"],
     "https://www.konyabilimmerkezi.com/"),
    ("devtiyatro", ["devlet tiyatrosu", "devlet tiyatroları"],
     "https://devtiyatro.gov.tr/bolgeler/konya-devlet-tiyatrosu"),
    ("kultursanatkonya",
     ["mevlana kültür merkezi", "taş bina", "karatay kültür merkezi",
      "meram kültür merkezi", "selçuklu kültür merkezi"],
     "https://www.kultursanatkonya.com/etkinlik-takvimi"),
    ("m1konya", ["m1 konya", "m1 avm"],
     "https://www.m1konya.com.tr/tr/ana/etkinlikler"),
    ("enntepe", ["enntepe"], "https://enntepe.com/"),
    ("kulesite", ["kulesite", "kule site"],
     "https://www.kulesite.com/Events"),
    ("konyakentplaza", ["kent plaza", "kentplaza"],
     "http://www.konyakentplaza.com.tr/"),
    # Novada, Novaland'in eski adı (aynı AVM)
    ("novaland", ["novaland", "novada"],
     "https://novaland.com.tr/tr/etkinlik"),
    ("infernoclub", ["inferno club", "inferno"],
     "https://www.infernoclub.net/konya/anasayfa"),
]

# Resmi sitesi olmayan mekânlar: bunlarda bilet sitesi linki kullanılır
NO_SITE_VENUES = [
    "bergüzar gösteri merkezi", "bergüzar",
    "selçuklu sahne",
    "konya psm", "psm konya",
]

# Kabul edilen bilet siteleri (adres içinde geçen kelime)
TICKET_HOSTS = ["biletix", "biletimgo", "biletinial", "bubilet", "passo"]

# ==========================================================
# İLÇE VE MEKÂNLAR (ilçe yalnızca filtre için kullanılır, mesajda yazmaz)
# ==========================================================

VENUES = {
    "Selçuklu": [
        "selçuklu kongre merkezi", "scc konya", "kulesite", "kule site",
        "m1 konya", "m1 avm", "kent plaza", "kentplaza", "novada",
        "novaland", "enntepe", "konya bilim merkezi", "bilim merkezi",
        "konya fuar merkezi", "selçuklu kültür merkezi",
        "konya devlet tiyatrosu", "selçuk üniversitesi", "inferno club",
    ],
    "Karatay": [
        "mevlana kültür merkezi", "mevlana meydanı",
        "karatay kültür merkezi", "taş bina", "ali gav medresesi",
    ],
    "Meram": [
        "meram kültür merkezi", "meram gençlik merkezi", "meram bağları",
    ],
}

OUTSIDE = [
    "çumra", "ereğli", "karapınar", "akşehir", "beyşehir", "cihanbeyli",
    "ilgin", "kadınhanı", "kulu", "seydişehir", "yunak", "bozkır",
    "hadim", "doğanhisar", "altınekin", "derebucak", "hüyük", "taşkent",
]

BAD_TITLES = {
    "etkinlik", "etkinlikler", "detay", "konya", "ana sayfa", "tümü",
    "bu hafta", "bugün", "yarın", "bu akşam", "bu hafta sonu",
    "konserler", "spor", "whatsmood", "anasayfa", "duyurular", "haberler",
}

# Sinema / film seansı tespiti
CINEMA = [
    "sinema", "cinema", "cinemaximum", "cinemarine", "cinetime",
    "avşar", "vizyon", "film seans", "film gösterim", "fragman",
    "imdb", "altyazılı", "dublajlı",
]

# Motor sporları / otomobil etkinlikleri
MOTOR_WORDS = [
    "drag", "drift", "ralli", "pist yarışı", "yarış", "yarışı",
    "otomobil festivali", "modifiye", "klasik araba", "klasik otomobil",
    "klasik araç", "motosiklet", "motoshow", "motor festivali",
    "oto show", "araba sergisi", "araç sergisi", "otomobil sergisi",
    "motor sporları", "off road", "offroad", "karting", "tosfed",
    "komosk",
]

MONTHS = {
    "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5,
    "haziran": 6, "temmuz": 7, "ağustos": 8, "eylül": 9,
    "ekim": 10, "kasım": 11, "aralık": 12,
}
MONTH_NAMES = list(MONTHS.keys())

DAYS_FULL = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma",
             "Cumartesi", "Pazar"]

SKIP_HOSTS = ["facebook.", "instagram.", "youtube.", "youtu.be", "twitter.",
              "x.com", "tiktok.", "pinterest.", "wikipedia."]

# ==========================================================
# YARDIMCI FONKSİYONLAR
# ==========================================================

TR_MAP = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def clean(text):
    text = html.unescape(str(text or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def norm(text):
    text = clean(text).replace("İ", "i").replace("I", "ı").lower()
    text = text.translate(TR_MAP)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return text.strip()


def has_any(text, terms):
    t = norm(text)
    return any(norm(x) in t for x in terms)


def has_phrase(text, terms):
    """Tam kelime eşleşmesi."""
    t = " " + norm(text) + " "
    return any(" " + norm(x) + " " in t for x in terms)


def is_motor(text):
    return has_phrase(text, MOTOR_WORDS)


def is_cinema(text):
    """Sinema / film seansı mı? ('Avşar +3 salon' gibi kayıtlar dahil)"""
    if has_any(text, CINEMA):
        return True
    return bool(re.search(r"\+\s*\d+\s*salon", clean(text), re.I))


def fix_venue_name(venue):
    """Novada, Novaland'ın eski adı: tek isimde birleştir."""
    return re.sub(r"\bnovada\b", "Novaland", venue, flags=re.I)


def get(url):
    try:
        r = session.get(url, timeout=TIMEOUT, allow_redirects=True)
        if r.status_code == 200:
            return r
        print("HTTP", r.status_code, url)
    except Exception as e:
        print("Erişim hatası:", url, str(e)[:100])
    return None


def parse_text_date(text):
    text = clean(text)
    m = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b", text)
    if m:
        try:
            return datetime(int(m[3]), int(m[2]), int(m[1])).date()
        except ValueError:
            pass
    m = re.search(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", text)
    if m:
        try:
            return datetime(int(m[1]), int(m[2]), int(m[3])).date()
        except ValueError:
            pass
    pattern = "|".join(MONTHS)
    m = re.search(rf"\b(\d{{1,2}})\s+({pattern})(?:\s+(20\d{{2}}))?",
                  text.replace("İ", "i").lower())
    if m:
        year = int(m[3]) if m[3] else TODAY.year
        try:
            d = datetime(year, MONTHS[m[2]], int(m[1])).date()
            if not m[3] and (TODAY - d).days > 180:
                d = d.replace(year=year + 1)
            return d
        except ValueError:
            pass
    return None


def parse_text_time(text):
    m = re.search(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b", clean(text))
    return f"{int(m[1]):02d}:{m[2]}" if m else None


def parse_iso(value):
    """JSON-LD tarihini (date, 'HH:MM' veya None) olarak döndürür."""
    value = clean(value)
    if not value:
        return None, None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo:
            dt = dt.astimezone(TR)
        has_time = "T" in value or " " in value
        hhmm = dt.strftime("%H:%M")
        return dt.date(), (hhmm if has_time and hhmm != "00:00" else None)
    except ValueError:
        pass
    return parse_text_date(value), parse_text_time(value)


def find_district(text):
    t = norm(text)
    for district, venues in VENUES.items():
        for v in venues:
            if norm(v) in t:
                return district
    for district in VENUES:
        if re.search(rf"\b{norm(district)}\b", t):
            return district
    return None


def find_venue(text):
    t = norm(text)
    allv = [v for vs in VENUES.values() for v in vs]
    for v in sorted(allv, key=len, reverse=True):
        if norm(v) in t:
            return v.title()
    return None


def price_from_offers(offers):
    if isinstance(offers, dict):
        offers = [offers]
    if not isinstance(offers, list):
        return None
    prices = []
    for o in offers:
        if not isinstance(o, dict):
            continue
        for key in ("price", "lowPrice"):
            p = o.get(key)
            if p in (None, ""):
                continue
            try:
                prices.append(float(str(p).replace(",", ".")))
            except ValueError:
                pass
    if not prices:
        return None
    low = min(prices)
    if low == 0:
        return "Ücretsiz"
    return f"{low:g} TL'den" if len(prices) > 1 else f"{low:g} TL"


# ==========================================================
# LİNK BULMA (resmi site + bilet sitesi)
# ==========================================================

def pick_official_link(urls, loc_text, self_url, trusted_self):
    """
    Adaylardan yalnızca resmi sitelere ait olanı seçer.
    Bulamazsa mekânın yedek linkine bakar. O da yoksa boş döner.
    """
    best = None
    for u in urls:
        if not u or not u.startswith("http"):
            continue
        u = urldefrag(u)[0]
        parts = urlparse(u)
        host = parts.netloc.lower()
        for key, terms, _fallback in OFFICIAL_SITES:
            if key not in host:
                continue
            is_self = trusted_self and u == self_url
            if is_self or has_phrase(loc_text, terms):
                score = len(parts.path.strip("/"))
                if best is None or score > best[0]:
                    best = (score, u)
    if best:
        return best[1]

    for _key, terms, fallback in OFFICIAL_SITES:
        if fallback and has_phrase(loc_text, terms):
            return fallback
    return ""


def is_ticket_url(url):
    """Bilet sitesine ait ve ana sayfa olmayan (etkinliğe özel) adres mi?"""
    if not url or not url.startswith("http"):
        return False
    parts = urlparse(url)
    host = parts.netloc.lower()
    if not any(k in host for k in TICKET_HOSTS):
        return False
    return bool(parts.path.strip("/"))


def resolve_redirect(url):
    """Yönlendirmenin gittiği son adresi döndürür."""
    try:
        r = session.get(url, timeout=TIMEOUT, allow_redirects=True,
                        stream=True)
        final = r.url
        r.close()
        return urldefrag(final)[0]
    except Exception:
        return ""


def find_ticket_link(obj, soup, base_url):
    """
    Resmi sitesi olmayan mekânlar için bilet sitesi linki arar:
    1) Sayfadaki doğrudan bilet sitesi linkleri
    2) 'Bilet al' gibi yönlendirme linklerinin gittiği son adres
    """
    for u in collect_url_candidates(obj, soup, base_url):
        u = urldefrag(u)[0]
        if is_ticket_url(u):
            return u

    tried = 0
    for a in soup.find_all("a", href=True):
        if tried >= 3:
            break
        href = urljoin(base_url, a["href"].strip())
        label = norm(a.get_text(" ", strip=True))
        if "/go/" in href and ("bilet" in label or "bilet" in href.lower()):
            tried += 1
            final = resolve_redirect(href)
            time.sleep(0.2)
            if is_ticket_url(final):
                return final
    return ""


def collect_url_candidates(obj, soup, base_url):
    urls = []
    if obj:
        for key in ("url", "sameAs"):
            v = obj.get(key)
            if isinstance(v, str):
                urls.append(v)
            elif isinstance(v, list):
                urls.extend(x for x in v if isinstance(x, str))
        for key in ("organizer", "location", "offers"):
            v = obj.get(key)
            for item in (v if isinstance(v, list) else [v]):
                if isinstance(item, dict):
                    for k in ("url", "sameAs"):
                        x = item.get(k)
                        if isinstance(x, str):
                            urls.append(x)
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        urls.append(urljoin(base_url, href))
    return urls


# ==========================================================
# DETAY SAYFASI
# ==========================================================

def jsonld_events(soup):
    out = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or script.get_text())
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        flat = []
        for it in items:
            if isinstance(it, dict):
                flat.append(it)
                if isinstance(it.get("@graph"), list):
                    flat.extend(x for x in it["@graph"] if isinstance(x, dict))
        for obj in flat:
            typ = obj.get("@type", "")
            typ = " ".join(typ) if isinstance(typ, list) else str(typ)
            tl = typ.lower()
            if "event" not in tl or "screening" in tl or "movie" in tl:
                continue
            out.append(obj)
    return out


def build_event(title, date, time_, venue, address, price, desc,
                link, source, searched=False):
    title = clean(title)
    if len(title) < 4 or len(title) > 160:
        return None
    if norm(title) in {norm(x) for x in BAD_TITLES}:
        return None
    if not date or not (TODAY <= date <= END_DATE):
        return None
    if is_cinema(f"{title} {venue} {address[:200]} {desc[:400]}"):
        return None
    loc = f"{venue} {address}"
    if has_phrase(loc, OUTSIDE):
        return None
    district = find_district(loc)
    if not district:
        return None
    return {
        "title": title,
        "date": date,
        "time": time_ or "",
        "venue": fix_venue_name(
            clean(venue) or find_venue(loc) or "Mekân belirtilmemiş"
        ),
        "price": price or "Fiyat açıklanmamış",
        "url": link or "",
        "source": source,
        "district": district,
        "motor": is_motor(f"{title} {desc[:600]}"),
        "searched": searched,
    }


def parse_detail(url, source, trusted, default_venue="",
                 only_motor=False, searched=False):
    r = get(url)
    if not r:
        return []
    final_url = urldefrag(r.url)[0]
    soup = BeautifulSoup(r.text, "lxml")
    events = []

    for obj in jsonld_events(soup):
        title = obj.get("name", "")
        desc = clean(obj.get("description", ""))
        if only_motor and not is_motor(f"{title} {desc[:600]}"):
            continue

        date, time_ = parse_iso(obj.get("startDate", ""))
        loc = obj.get("location", {})
        if isinstance(loc, list) and loc:
            loc = loc[0]
        venue, address = "", ""
        if isinstance(loc, dict):
            venue = clean(loc.get("name", ""))
            addr = loc.get("address", "")
            if isinstance(addr, dict):
                address = " ".join(
                    clean(addr.get(k, "")) for k in
                    ("streetAddress", "addressLocality", "addressRegion")
                )
            else:
                address = clean(addr)
        elif isinstance(loc, str):
            venue = clean(loc)

        if default_venue:
            venue = venue or default_venue
            address = f"{address} {default_venue}"

        loc_text = f"{venue} {address} {title}"
        link = pick_official_link(
            collect_url_candidates(obj, soup, final_url),
            loc_text, final_url, trusted,
        )
        if not link and has_phrase(loc_text, NO_SITE_VENUES):
            link = find_ticket_link(obj, soup, final_url)

        ev = build_event(
            title, date, time_, venue, address,
            price_from_offers(obj.get("offers")),
            desc, link, source, searched,
        )
        if ev:
            events.append(ev)

    if events:
        return events

    # JSON-LD yoksa: yalnızca ana başlık (h1) çevresinden oku
    h1 = soup.find("h1")
    if not h1:
        return []
    title = clean(h1.get_text(" ", strip=True))
    if only_motor and not is_motor(title):
        return []

    box, text = h1, ""
    for _ in range(4):
        box = box.parent or box
        text = clean(box.get_text(" ", strip=True))
        if parse_text_date(text) and (
            find_venue(text) or default_venue or only_motor
        ):
            break
    if len(text) > 2500:
        return []

    venue = find_venue(text) or default_venue or ""
    address = text[:600] if only_motor else default_venue
    loc_text = f"{venue} {title}"
    link = pick_official_link(
        collect_url_candidates(None, soup, final_url),
        loc_text, final_url, trusted,
    )
    if not link and has_phrase(f"{loc_text} {text[:300]}", NO_SITE_VENUES):
        link = find_ticket_link(None, soup, final_url)

    ev = build_event(
        title, parse_text_date(text), parse_text_time(text),
        venue, address, None, text, link, source, searched,
    )
    return [ev] if ev else []


# ==========================================================
# LİSTE SAYFALARINDAN DETAY LİNKLERİ
# ==========================================================

def collect_links(name, list_url, pattern):
    r = get(list_url)
    if not r:
        return []
    soup = BeautifulSoup(r.text, "lxml")
    rx = re.compile(pattern, re.I)
    base = urldefrag(list_url)[0].rstrip("/")
    links = []
    for a in soup.find_all("a", href=True):
        href = urldefrag(urljoin(r.url, a["href"]))[0]
        if not href.startswith("http"):
            continue
        if href.rstrip("/") == base:
            continue
        if rx.search(href):
            links.append(href)
    links = list(dict.fromkeys(links))
    print(f"{name} ({list_url}): {len(links)} detay linki")
    return links


# ==========================================================
# MOTOR SPORLARI / OTOMOBİL İÇİN WEB ARAMASI
# ==========================================================

def bing_search(query):
    url = "https://www.bing.com/search?format=rss&q=" + quote(query)
    r = get(url)
    if not r:
        return []
    results = []
    try:
        root = ET.fromstring(r.content)
        for item in root.findall(".//item"):
            link = clean(item.findtext("link", ""))
            if link:
                results.append(link)
    except Exception as e:
        print("Arama sonucu okunamadı:", str(e)[:100])
    return results


def motor_queries():
    ay = f"{MONTH_NAMES[TODAY.month - 1]} {TODAY.year}"
    base = [
        "Konya drag yarışı",
        "Konya drift gösterisi",
        "Konya modifiye araba sergisi",
        "Konya klasik araba sergisi",
        "Konya otomobil festivali",
        "Konya motosiklet festivali motoshow",
        "Konya ralli yarışı",
        "Konya pist yarışı TOSFED",
        "Konya off-road yarışı",
        "Konya oto show araç sergisi",
    ]
    return [f"{q} {ay}" for q in base]


def discover_motor_events():
    events = []
    visited = set()
    count = 0
    for q in motor_queries():
        print("Arama:", q)
        for url in bing_search(q):
            if count >= MAX_SEARCH_PAGES:
                return events
            host = urlparse(url).netloc.lower()
            if any(s in host for s in SKIP_HOSTS):
                continue
            if url in visited:
                continue
            visited.add(url)
            count += 1
            found = parse_detail(url, "Web araması", False, "",
                                 only_motor=True, searched=True)
            if found:
                print(f"  {len(found)} kayıt - {url}")
            events.extend(found)
            time.sleep(0.25)
        time.sleep(0.3)
    return events


# ==========================================================
# TOPLAMA
# ==========================================================

def dedupe(events):
    result = {}
    for e in events:
        key = (norm(e["title"]), e["date"], e["time"])
        old = result.get(key)
        if not old:
            result[key] = e
            continue
        if old["price"] == "Fiyat açıklanmamış" and e["price"] != "Fiyat açıklanmamış":
            old["price"] = e["price"]
        if not old["url"] and e["url"]:
            old["url"] = e["url"]
        if old["venue"] == "Mekân belirtilmemiş" and e["venue"] != "Mekân belirtilmemiş":
            old["venue"] = e["venue"]
        old["motor"] = old["motor"] or e["motor"]
        old["searched"] = old["searched"] and e["searched"]
    return list(result.values())


def collect_events():
    queue, seen = [], set()
    for name, url, pattern, trusted, default_venue in SOURCES:
        for link in collect_links(name, url, pattern):
            if link not in seen:
                seen.add(link)
                queue.append((link, name, trusted, default_venue))
        time.sleep(0.3)

    queue = queue[:MAX_DETAIL_PAGES]
    print("Taranacak detay sayfası:", len(queue))

    events = []
    for i, (link, name, trusted, default_venue) in enumerate(queue, 1):
        found = parse_detail(link, name, trusted, default_venue)
        print(f"[{i}/{len(queue)}] {len(found)} kayıt - {link}")
        events.extend(found)
        time.sleep(0.25)

    print("\n--- Motor sporları / otomobil taraması ---")
    events.extend(discover_motor_events())

    events = dedupe(events)
    events.sort(key=lambda e: (
        e["date"],
        e["time"] or "99:99",
        e["title"],
    ))
    with_link = sum(1 for e in events if e["url"])
    print(f"Linki olan: {with_link} / {len(events)}")
    return events


# ==========================================================
# TELEGRAM
# ==========================================================

def telegram_send(message):
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": message,
                  "disable_web_page_preview": True},
            timeout=20,
        )
        if r.status_code != 200:
            print("Telegram hatası:", r.text)
    except Exception as e:
        print("Telegram bağlantı hatası:", e)


def split_message(text, limit=3800):
    parts = []
    while len(text) > limit:
        cut = text.rfind("\n\n", 0, limit)
        if cut < 1:
            cut = text.rfind("\n", 0, limit)
        if cut < 1:
            cut = limit
        parts.append(text[:cut])
        text = text[cut:].strip()
    if text:
        parts.append(text)
    return parts


def build_report(events):
    lines = [
        "📅 KONYA ETKİNLİKLERİ",
        f"🗓️ {TODAY:%d.%m.%Y} – {END_DATE:%d.%m.%Y}",
        f"🎯 Toplam: {len(events)} etkinlik",
    ]
    for e in events:
        day_name = DAYS_FULL[e["date"].weekday()]
        time_text = e["time"] or "saat belirtilmemiş"
        lines.append("")
        lines.append(f"{'🏁' if e['motor'] else '🎟️'} {e['title']}")
        lines.append(f"🕒 {e['date']:%d.%m.%Y} {day_name}, {time_text}")
        lines.append(f"📌 {e['venue']}")
        lines.append(f"💰 {e['price']}")
        if e["searched"]:
            lines.append("🔎 Web taramasından bulundu, teyit edin")
        if e["url"]:
            lines.append(f"🔗 {e['url']}")
    lines += ["", "ℹ️ Sinema hariç. Fiyatı yazmayan etkinliklerde tahmin yapılmaz.",
              "ℹ️ Link mekânın resmi sitesindendir; resmi sitesi olmayan "
              "mekânlarda bilet sitesi linki verilir."]
    return "\n".join(lines)


def main():
    print("Tarih aralığı:", TODAY, "-", END_DATE)
    events = collect_events()
    print("Toplam etkinlik:", len(events))

    if not events:
        telegram_send(
            f"📅 Konya etkinlikleri ({TODAY:%d.%m} – {END_DATE:%d.%m})\n"
            "Bu hafta için doğrulanmış etkinlik bulunamadı."
        )
        return

    report = build_report(events)
    print(report)
    for part in split_message(report):
        telegram_send(part)
        time.sleep(1)


if __name__ == "__main__":
    main()
