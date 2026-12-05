import os
import re
import json
import time
import html
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urljoin, urldefrag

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
MAX_DETAIL_PAGES = 150

session = requests.Session()
session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9",
})

# (kaynak adı, liste sayfası, etkinlik detay linki kalıbı)
SOURCES = [
    ("Konya'yı Keşfet",
     "https://konyayikesfet.com/tr/etkinlikler",
     r"/tr/etkinlik/\d+"),
    ("Konya Cebinde",
     "https://konyacebinde.com/tr/events?when=week",
     r"/tr/events/[a-z0-9]{15,}"),
    ("WhatsMood",
     "https://www.whatsmood.com/etkinlikler/konya/bu-hafta",
     r"/etkinlik/[^/?#]+-\d+/?$"),
    ("Kültür Sanat Konya",
     "https://www.kultursanatkonya.com/etkinlik-takvimi",
     r"/etkinlikler/[^/?#]+/\d+"),
    ("Selçuklu Kongre Merkezi",
     "https://scckonya.com/Etkinlik/Takvim",
     r"/Etkinlik/[^/?#]+/\d+"),
]

VENUES = {
    "Selçuklu": [
        "selçuklu kongre merkezi", "scc konya", "kulesite", "kule site",
        "m1 konya", "m1 avm", "kent plaza", "kentplaza", "novada",
        "novaland", "enntepe", "konya bilim merkezi", "bilim merkezi",
        "konya fuar merkezi", "selçuklu kültür merkezi",
        "konya devlet tiyatrosu", "selçuk üniversitesi",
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
    "konserler", "spor", "whatsmood",
}

CINEMA = [
    "sinema", "vizyon", "film seans", "film gösterim", "fragman",
    "imdb", "altyazılı", "dublajlı",
]

MONTHS = {
    "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5,
    "haziran": 6, "temmuz": 7, "ağustos": 8, "eylül": 9,
    "ekim": 10, "kasım": 11, "aralık": 12,
}

# ==========================================================
# YARDIMCI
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


def get(url):
    try:
        r = session.get(url, timeout=TIMEOUT, allow_redirects=True)
        if r.status_code == 200:
            return r
        print("HTTP", r.status_code, url)
    except Exception as e:
        print("Erişim hatası:", url, str(e)[:100])
    return None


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
        t = dt.strftime("%H:%M") if has_time and dt.strftime("%H:%M") != "00:00" else None
        return dt.date(), t
    except ValueError:
        pass
    return parse_text_date(value), parse_text_time(value)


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


def build_event(title, date, time_, venue, address, price, desc, url, source):
    title = clean(title)
    if len(title) < 4 or len(title) > 160:
        return None
    if norm(title) in {norm(x) for x in BAD_TITLES}:
        return None
    if not date or not (TODAY <= date <= END_DATE):
        return None
    if has_any(f"{title} {venue} {desc[:400]}", CINEMA):
        return None
    loc = f"{venue} {address}"
    if has_any(loc, OUTSIDE):
        return None
    district = find_district(loc)
    if not district:
        return None
    return {
        "title": title,
        "date": date,
        "time": time_ or "Saat belirtilmemiş",
        "venue": clean(venue) or find_venue(loc) or "Mekân belirtilmemiş",
        "price": price or "Fiyat açıklanmamış",
        "url": url,
        "source": source,
        "district": district,
    }


def parse_detail(url, source):
    r = get(url)
    if not r:
        return []
    final_url = r.url
    soup = BeautifulSoup(r.text, "lxml")
    events = []

    for obj in jsonld_events(soup):
        date, time_ = parse_iso(obj.get("startDate", ""))
        loc = obj.get("location", {})
        if isinstance(loc, list) and loc:
            loc = loc[0]
        venue, address = "", ""
        if isinstance(loc, dict):
            venue = clean(loc.get("name", ""))
            addr = loc.get("address", "")
            if isinstance(addr, dict):
                address = " ".join(clean(addr.get(k, "")) for k in
                                   ("streetAddress", "addressLocality", "addressRegion"))
            else:
                address = clean(addr)
        elif isinstance(loc, str):
            venue = clean(loc)

        ev = build_event(
            obj.get("name", ""), date, time_, venue, address,
            price_from_offers(obj.get("offers")),
            clean(obj.get("description", "")), final_url, source,
        )
        if ev:
            events.append(ev)

    if events:
        return events

    # JSON-LD yoksa: yalnızca sayfanın ana başlığı (h1) çevresinden oku
    h1 = soup.find("h1")
    if not h1:
        return []
    title = clean(h1.get_text(" ", strip=True))
    box, text = h1, ""
    for _ in range(4):
        box = box.parent or box
        text = clean(box.get_text(" ", strip=True))
        if parse_text_date(text) and find_venue(text):
            break
    if len(text) > 2500:
        return []
    ev = build_event(
        title, parse_text_date(text), parse_text_time(text),
        find_venue(text) or "", "", None, text, final_url, source,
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
    links = []
    for a in soup.find_all("a", href=True):
        href = urldefrag(urljoin(r.url, a["href"]))[0]
        if href.startswith("http") and rx.search(href):
            links.append(href)
    links = list(dict.fromkeys(links))
    print(f"{name}: {len(links)} detay linki")
    return links


def dedupe(events):
    result = {}
    for e in events:
        key = (norm(e["title"]), e["date"], e["time"])
        old = result.get(key)
        if not old:
            result[key] = e
        elif old["price"] == "Fiyat açıklanmamış" and e["price"] != "Fiyat açıklanmamış":
            old["price"] = e["price"]
    return list(result.values())


def collect_events():
    todo = []
    for name, url, pattern in SOURCES:
        for link in collect_links(name, url, pattern):
            todo.append((link, name))
        time.sleep(0.3)

    seen, queue = set(), []
    for link, name in todo:
        if link not in seen:
            seen.add(link)
            queue.append((link, name))
    queue = queue[:MAX_DETAIL_PAGES]
    print("Taranacak detay sayfası:", len(queue))

    events = []
    for i, (link, name) in enumerate(queue, 1):
        found = parse_detail(link, name)
        print(f"[{i}/{len(queue)}] {len(found)} kayıt - {link}")
        events.extend(found)
        time.sleep(0.25)

    events = dedupe(events)
    events.sort(key=lambda e: (
        e["date"],
        e["time"] if e["time"] != "Saat belirtilmemiş" else "99:99",
        e["title"],
    ))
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


DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def build_report(events):
    lines = [
        "📅 KONYA ETKİNLİKLERİ",
        f"{TODAY:%d.%m.%Y} – {END_DATE:%d.%m.%Y}  |  Toplam: {len(events)}",
    ]
    for district in ["Selçuklu", "Karatay", "Meram"]:
        items = [e for e in events if e["district"] == district]
        lines += ["", f"📍 {district.upper()} ({len(items)})"]
        if not items:
            lines.append("Kayıt bulunamadı.")
            continue
        current = None
        for e in items:
            if e["date"] != current:
                current = e["date"]
                lines += ["", f"📆 {current:%d.%m.%Y} {DAYS[current.weekday()]}"]
            lines.append(f"🎟️ {e['title']}")
            lines.append(f"🕒 {e['time']} • 📌 {e['venue']} • 💰 {e['price']}")
            lines.append(f"🔗 {e['url']}")
            lines.append("")
    lines.append("ℹ️ Sinema hariç. Fiyatı yazmayan etkinliklerde tahmin yapılmaz.")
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
