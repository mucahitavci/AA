
import os
import re
import json
import time
import html
import hashlib
import requests

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urljoin, quote
from bs4 import BeautifulSoup
from xml.etree import ElementTree as ET
from difflib import SequenceMatcher


# ==========================================================
# 1. GENEL AYARLAR
# ==========================================================

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
    )
}

TIMEOUT = 18

TODAY = datetime.now(ZoneInfo("Europe/Istanbul")).date()
END_DATE = TODAY + timedelta(days=7)

session = requests.Session()
session.headers.update(HEADERS)


# ==========================================================
# 2. TARİH BİLGİLERİ
# ==========================================================

MONTHS = {
    "ocak": 1,
    "subat": 2,
    "şubat": 2,
    "mart": 3,
    "nisan": 4,
    "mayis": 5,
    "mayıs": 5,
    "haziran": 6,
    "temmuz": 7,
    "agustos": 8,
    "ağustos": 8,
    "eylul": 9,
    "eylül": 9,
    "ekim": 10,
    "kasim": 11,
    "kasım": 11,
    "aralik": 12,
    "aralık": 12,
}

MONTH_NAMES = [
    "ocak", "şubat", "mart", "nisan",
    "mayıs", "haziran", "temmuz", "ağustos",
    "eylül", "ekim", "kasım", "aralık"
]


# ==========================================================
# 3. İLÇE VE MEKÂN EŞLEŞTİRMELERİ
# ==========================================================

# Yalnızca etkinlik mekânı olarak kullanıldığında ilçe belirler.
# Kaynak kurumun adı tek başına ilçe belirlemek için kullanılmaz.

VENUES = {
    "Selçuklu": [
        "selçuklu kongre merkezi",
        "scc konya",
        "kulesite",
        "kule site",
        "m1 konya",
        "m1 avm",
        "kent plaza",
        "kentplaza",
        "novada",
        "novaland",
        "enntepe",
        "konya bilim merkezi",
        "bilim merkezi",
        "konya fuar merkezi",
        "selçuklu kültür merkezi",
        "selcuklu kultur merkezi",
        "konya devlet tiyatrosu",
        "selçuk üniversitesi",
        "selcuk universitesi",
    ],

    "Karatay": [
        "mevlana kültür merkezi",
        "mevlana kultur merkezi",
        "mevlana meydanı",
        "mevlana meydani",
        "karatay kültür merkezi",
        "karatay kultur merkezi",
        "taş bina",
        "tas bina",
        "ali gav medresesi",
    ],

    "Meram": [
        "meram kültür merkezi",
        "meram kultur merkezi",
        "meram gençlik merkezi",
        "meram genclik merkezi",
        "meram bağları",
        "meram baglari",
    ],
}

OUTSIDE_DISTRICTS = [
    "çumra", "cumra",
    "ereğli", "eregli",
    "karapınar", "karapinar",
    "akşehir", "aksehir",
    "beyşehir", "beysehir",
    "cihanbeyli",
    "ilgin",
    "kadınhanı", "kadinhani",
    "kulu",
    "seydişehir", "seydisehir",
    "yunak",
    "bozkır",
    "hadim",
    "doğanhisar", "doganhisar",
    "altınekin", "altinekin",
    "derebucak",
    "hüyük", "huyuk",
    "taşkent", "taskent",
]


# ==========================================================
# 4. KAYNAKLAR
# ==========================================================

# Belediye ana sayfaları özellikle çıkarıldı.
# Hizmet bağlantılarının etkinlik olarak algılanmasını önler.

SOURCES = [
    (
        "Konya'yı Keşfet",
        "https://konyayikesfet.com/tr/etkinlikler"
    ),
    (
        "Konya Cebinde",
        "https://konyacebinde.com/tr/events?when=week"
    ),
    (
        "WhatsMood",
        "https://www.whatsmood.com/etkinlikler/konya/bu-hafta"
    ),
    (
        "Kültür Sanat Konya",
        "https://www.kultursanatkonya.com/etkinlik-takvimi"
    ),
    (
        "Selçuklu Kongre Merkezi",
        "https://scckonya.com/Etkinlik/Takvim"
    ),
    (
        "Selçuklu Kongre Merkezi Liste",
        "https://scckonya.com/Etkinlik/EtkinlikListesi"
    ),
    (
        "Konya Bilim Merkezi",
        "https://www.konyabilimmerkezi.com/"
    ),
]


VENUE_SEARCHES = [
    "Enntepe Konya etkinlik programı",
    "Novada Konya etkinlik programı",
    "Novaland Konya etkinlik programı",
    "Kent Plaza Konya etkinlik programı",
    "KuleSite Konya etkinlik programı",
    "M1 Konya AVM etkinlik programı",
    "Konya Bilim Merkezi etkinlik atölye",
    "Konya Devlet Tiyatrosu program",
    "Selçuklu Kongre Merkezi etkinlik",
    "Mevlana Kültür Merkezi etkinlik",
    "Meram kültür merkezi Konya etkinlik",
    "Karatay kültür merkezi Konya etkinlik",
    "Konya PSM etkinlik",
    "Pentagon PSM Konya etkinlik",
    "Konya fuar merkezi etkinlik",
]


SPECIAL_SEARCHES = [
    "Konya drag yarışı",
    "Konya drift gösterisi",
    "Konya otomobil festivali",
    "Konya modifiye araç etkinliği",
    "Konya motosiklet etkinliği",
    "Konya motor sporları yarış",
    "KOMOSK Konya yarış",
    "TOSFED Konya yarış",
    "Konya ralli",
    "Konya pist yarışı",
    "Konya fuar takvimi",
    "Konya sergi açılışı",
    "Konya festival programı",
    "Konya çocuk atölyesi",
    "Konya söyleşi konferans",
    "Konya üniversite etkinlikleri",
]


DOMAINS = [
    "konyayikesfet.com",
    "konyacebinde.com",
    "whatsmood.com",
    "kultursanatkonya.com",
    "scckonya.com",
    "konyabilimmerkezi.com",
    "tosfed.org.tr",
    "konya.bel.tr",
    "selcuklu.bel.tr",
    "karatay.bel.tr",
    "meram.bel.tr",
]


# ==========================================================
# 5. ETKİNLİK OLMAYAN SAYFALAR
# ==========================================================

EXCLUDED_TERMS = [
    "e belediye",
    "e-belediye",
    "hizli odeme",
    "hızlı ödeme",
    "vergi borcu",
    "vergi odeme",
    "vergi ödeme",
    "nikah islemleri",
    "nikâh işlemleri",
    "evlilik islemleri",
    "evlilik işlemleri",
    "gerekli belgeler",
    "ihaleler",
    "ihale sartnamesi",
    "ihale şartnamesi",
    "istek sikayet",
    "istek şikayet",
    "whatsapp ihbar",
    "uyelik",
    "üyelik",
    "borclarim",
    "borçlarım",
    "hizmetler",
    "hizmet başvurusu",
    "hizmet basvurusu",
    "online basvuru",
    "online başvuru",
    "iletisim",
    "iletişim",
    "kvkk",
    "gizlilik",
    "cerez politikasi",
    "çerez politikası",
    "dunden bugune meram",
    "dünden bugüne meram",
]

EVENT_WORDS = [
    "konser",
    "tiyatro",
    "gösteri",
    "gosteri",
    "stand up",
    "stand-up",
    "festival",
    "fuar",
    "sergi",
    "atölye",
    "atolye",
    "söyleşi",
    "soylesi",
    "konferans",
    "seminer",
    "etkinlik",
    "yarış",
    "yaris",
    "drag",
    "drift",
    "ralli",
    "turnuva",
    "şampiyona",
    "sampiyona",
    "müzikal",
    "muzikal",
    "çocuk",
    "cocuk",
    "dinleti",
    "opera",
    "bale",
    "film gösterimi",
    "film gosterimi",
    "bilim şenliği",
    "bilim senligi",
    "workshop",
    "açılış",
    "acilis",
]


# ==========================================================
# 6. YARDIMCI FONKSİYONLAR
# ==========================================================

def get(url):
    try:
        response = session.get(
            url,
            timeout=TIMEOUT,
            allow_redirects=True
        )

        if response.status_code == 200:
            return response

    except Exception as e:
        print("Erişim hatası:", url, str(e)[:120])

    return None


def clean(text):
    if not text:
        return ""

    text = html.unescape(str(text))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def norm(text):
    text = clean(text).lower()

    replacements = {
        "ç": "c",
        "ğ": "g",
        "ı": "i",
        "ö": "o",
        "ş": "s",
        "ü": "u",
        "â": "a",
        "î": "i",
        "û": "u",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    text = re.sub(r"[^a-z0-9]+", " ", text)

    return re.sub(r"\s+", " ", text).strip()


def contains_term(text, terms):
    text = norm(text)

    return any(
        norm(term) in text
        for term in terms
    )


def is_excluded(title, url=""):
    combined = norm(title + " " + url)

    return any(
        norm(term) in combined
        for term in EXCLUDED_TERMS
    )


def has_event_word(text):
    return contains_term(text, EVENT_WORDS)


# ==========================================================
# 7. TARİH VE SAAT OKUMA
# ==========================================================

def parse_date(text):
    text = clean(text)

    # ISO tarih: 2026-11-30 veya 2026-11-30T19:00
    m = re.search(
        r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b",
        text
    )

    if m:
        try:
            return datetime(
                int(m.group(1)),
                int(m.group(2)),
                int(m.group(3))
            ).date()
        except ValueError:
            pass

    # 30.11.2026 / 30-11-2026 / 30/11/2026
    m = re.search(
        r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b",
        text
    )

    if m:
        try:
            return datetime(
                int(m.group(3)),
                int(m.group(2)),
                int(m.group(1))
            ).date()
        except ValueError:
            pass

    month_pattern = "|".join(
        sorted(MONTHS.keys(), key=len, reverse=True)
    )

    # 30 Kasım 2026
    m = re.search(
        rf"\b(\d{{1,2}})\s+({month_pattern})\s+(20\d{{2}})\b",
        text,
        re.I
    )

    if m:
        month = MONTHS.get(m.group(2).lower())

        if month:
            try:
                return datetime(
                    int(m.group(3)),
                    month,
                    int(m.group(1))
                ).date()
            except ValueError:
                pass

    # 30 Kasım
    m = re.search(
        rf"\b(\d{{1,2}})\s+({month_pattern})\b",
        text,
        re.I
    )

    if m:
        month = MONTHS.get(m.group(2).lower())

        if month:
            year = TODAY.year

            if month < TODAY.month - 6:
                year += 1

            try:
                return datetime(
                    year,
                    month,
                    int(m.group(1))
                ).date()
            except ValueError:
                pass

    return None


def parse_time(text):
    text = clean(text)

    m = re.search(
        r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b",
        text
    )

    if not m:
        return None

    return f"{int(m.group(1)):02d}:{m.group(2)}"


def in_date_range(date):
    return bool(
        date and TODAY <= date <= END_DATE
    )


# ==========================================================
# 8. FİYAT OKUMA
# ==========================================================

def parse_price(text):
    t = norm(text)

    if not t:
        return None

    if contains_term(
        t,
        ["ücretsiz", "ucretsiz", "bedava", "free entry"]
    ):
        return "Ücretsiz"

    matches = re.findall(
        r"(?<!\d)(\d{1,3}(?:[.,]\d{3})+|\d+)\s*(?:tl|₺)",
        clean(text),
        re.I
    )

    values = []

    for value in matches:
        try:
            values.append(
                int(value.replace(".", "").replace(",", ""))
            )
        except ValueError:
            pass

    if values:
        return (
            f"{min(values):,}".replace(",", ".")
            + " TL'den"
        )

    return None


# ==========================================================
# 9. İLÇE TESPİTİ
# ==========================================================

def find_district(text):
    t = norm(text)

    # Önce açık adres/ilçe bilgisi
    for district in ["Selçuklu", "Karatay", "Meram"]:
        if norm(district) in t:
            return district

    # Ardından bilinen etkinlik mekânı
    for district, venues in VENUES.items():
        for venue in venues:
            if norm(venue) in t:
                return district

    return None


def outside_district(text):
    t = norm(text)

    return any(
        norm(x) in t
        for x in OUTSIDE_DISTRICTS
    )


def find_venue(text):
    t = norm(text)

    all_venues = []

    for district, venues in VENUES.items():
        for venue in venues:
            all_venues.append(venue)

    all_venues.sort(
        key=len,
        reverse=True
    )

    for venue in all_venues:
        if norm(venue) in t:
            return venue.title()

    return None


# ==========================================================
# 10. BAŞLIK DOĞRULAMA
# ==========================================================

def valid_event_title(title, url=""):
    title = clean(title)

    if len(title) < 5 or len(title) > 180:
        return False

    if is_excluded(title, url):
        return False

    forbidden_titles = [
        "etkinlikler",
        "konya etkinlikleri",
        "etkinlik takvimi",
        "etkinlik",
        "konya",
        "ana sayfa",
        "duyurular",
        "haberler",
        "hizmetler",
        "iletişim",
    ]

    if norm(title) in [norm(x) for x in forbidden_titles]:
        return False

    if not has_event_word(title):
        # Etkinlik başlığı bazen konser/tiyatro kelimesi içermez.
        # Bu durumda başlıkta en az iki anlamlı kelime aranır.
        words = norm(title).split()

        if len(words) < 2:
            return False

    return True


# ==========================================================
# 11. ETKİNLİK OLUŞTURMA
# ==========================================================

def create_event(
    title,
    date,
    time_,
    venue,
    price,
    url,
    source,
    location_text=""
):
    title = clean(title)
    venue = clean(venue)

    if not valid_event_title(title, url):
        return None

    if not in_date_range(date):
        return None

    # İlçe tespiti yalnızca etkinlik mekânı/adresinden yapılır.
    # Kaynak adı veya sayfanın tamamı kullanılmaz.
    location_info = " ".join([
        venue or "",
        location_text or ""
    ])

    if outside_district(location_info):
        return None

    district = find_district(location_info)

    if not district:
        return None

    return {
        "title": title,
        "date": date,
        "time": time_ or "Saat belirtilmemiş",
        "venue": venue or "Mekân belirtilmemiş",
        "price": price or "Fiyat açıklanmamış",
        "url": url or "",
        "source": source,
        "district": district,
    }


# ==========================================================
# 12. JSON-LD ETKİNLİK OKUMA
# ==========================================================

def parse_jsonld(soup, source, page_url):
    found = []

    for script in soup.find_all(
        "script",
        type="application/ld+json"
    ):
        try:
            data = json.loads(
                script.string or script.get_text()
            )
        except Exception:
            continue

        objects = data if isinstance(data, list) else [data]

        expanded = []

        for obj in objects:
            if isinstance(obj, dict):
                expanded.append(obj)

                graph = obj.get("@graph")

                if isinstance(graph, list):
                    expanded.extend(graph)

        for obj in expanded:
            if not isinstance(obj, dict):
                continue

            typ = obj.get("@type", "")

            if isinstance(typ, list):
                typ = " ".join(typ)

            if "event" not in str(typ).lower():
                continue

            title = obj.get("name", "")
            start = str(obj.get("startDate", ""))

            date = parse_date(start)
            time_ = parse_time(start)

            location = obj.get("location", {})
            venue = ""
            address_text = ""

            if isinstance(location, dict):
                venue = str(location.get("name", ""))

                address = location.get("address", "")

                if isinstance(address, dict):
                    address_text = " ".join([
                        str(address.get("streetAddress", "")),
                        str(address.get("addressLocality", "")),
                        str(address.get("addressRegion", "")),
                    ])
                else:
                    address_text = str(address)

            elif isinstance(location, str):
                venue = location

            offers = obj.get("offers")
            price = None

            if isinstance(offers, dict):
                p = offers.get("price")

                if p is not None:
                    price = f"{p} TL"

            elif isinstance(offers, list):
                prices = []

                for offer in offers:
                    if isinstance(offer, dict):
                        p = offer.get("price")

                        if p is not None:
                            try:
                                prices.append(float(p))
                            except Exception:
                                pass

                if prices:
                    price = f"{min(prices):g} TL"

            event = create_event(
                title,
                date,
                time_,
                venue,
                price,
                page_url,
                source,
                address_text
            )

            if event:
                found.append(event)

    return found


# ==========================================================
# 13. SAYFA KARTLARINI OKUMA
# ==========================================================

def parse_page(url, source):
    response = get(url)

    if not response:
        return []

    soup = BeautifulSoup(
        response.text,
        "lxml"
    )

    found = parse_jsonld(
        soup,
        source,
        url
    )

    seen = set()

    for link in soup.find_all("a", href=True):
        href = urljoin(
            url,
            link.get("href", "")
        )

        if not href.startswith("http"):
            continue

        if is_excluded(
            link.get_text(" ", strip=True),
            href
        ):
            continue

        # Linkin yakınındaki sınırlı kapsayıcıyı kontrol et.
        block = link
        card_text = ""

        for _ in range(4):
            card_text = clean(
                block.get_text(" ", strip=True)
            )

            if parse_date(card_text):
                break

            if not block.parent:
                break

            block = block.parent

        if len(card_text) < 10 or len(card_text) > 1800:
            continue

        date = parse_date(card_text)

        if not in_date_range(date):
            continue

        # Hizmet sayfaları, tarih içerse bile kabul edilmez.
        if is_excluded(card_text, href):
            continue

        title = ""

        # Önce kart içindeki başlık
        for tag in ["h1", "h2", "h3", "h4"]:
            heading = block.find(tag)

            if heading:
                candidate = clean(
                    heading.get_text(" ", strip=True)
                )

                if valid_event_title(candidate, href):
                    title = candidate
                    break

        # Sonra bağlantı metni
        if not title:
            candidate = clean(
                link.get_text(" ", strip=True)
            )

            if valid_event_title(candidate, href):
                title = candidate

        if not title:
            continue

        # Başlık ve tarih aynı kartta olmalı.
        # İlçe için yalnızca mekân/adres bilgisi aranır.
        venue = find_venue(card_text)

        if not venue:
            continue

        key = hashlib.md5(
            (
                href
                + norm(title)
                + str(date)
            ).encode("utf-8")
        ).hexdigest()

        if key in seen:
            continue

        seen.add(key)

        event = create_event(
            title,
            date,
            parse_time(card_text),
            venue,
            parse_price(card_text),
            href,
            source,
            venue
        )

        if event:
            found.append(event)

    return found


# ==========================================================
# 14. BING RSS ARAMASI
# ==========================================================

def bing_search(query):
    url = (
        "https://www.bing.com/search?format=rss&q="
        + quote(query)
    )

    response = get(url)

    if not response:
        return []

    results = []

    try:
        root = ET.fromstring(response.text)

        for item in root.findall(".//item"):
            title = clean(
                item.findtext("title", "")
            )

            link = clean(
                item.findtext("link", "")
            )

            description = clean(
                item.findtext("description", "")
            )

            if link:
                results.append({
                    "title": title,
                    "url": link,
                    "description": description,
                })

    except Exception as e:
        print("Arama sonucu okunamadı:", str(e)[:100])

    return results


# ==========================================================
# 15. ARAMA SONUCU DETAY SAYFASI
# ==========================================================

def parse_detail_page(
    url,
    search_title,
    search_description,
    source
):
    if is_excluded(search_title, url):
        return []

    response = get(url)

    if not response:
        return []

    soup = BeautifulSoup(
        response.text,
        "lxml"
    )

    # Önce yapılandırılmış etkinlik verisi
    json_events = parse_jsonld(
        soup,
        source,
        url
    )

    if json_events:
        return json_events

    # Sayfa metninden doğrulama
    page_title = ""

    if soup.title:
        page_title = clean(
            soup.title.get_text(" ", strip=True)
        )

    page_text = clean(
        soup.get_text(" ", strip=True)
    )

    if is_excluded(
        page_title + " " + page_text[:1500],
        url
    ):
        return []

    combined = " ".join([
        search_title,
        search_description,
        page_title,
        page_text[:12000]
    ])

    date = parse_date(combined)

    if not in_date_range(date):
        return []

    # Sayfa gerçek bir etkinlik içeriği taşımalı.
    if not has_event_word(combined):
        return []

    # İlçe yalnızca etkinliğin yer bilgisinden alınır.
    venue = find_venue(combined)

    if not venue:
        return []

    title = clean(search_title)

    # Arama motorunun eklediği site adını ayıkla.
    title = re.sub(
        r"\s*[-|]\s*.*$",
        "",
        title
    ).strip()

    if not valid_event_title(title, url):
        # Arama başlığı uygun değilse sayfa başlığını dene.
        title = re.sub(
            r"\s*[-|]\s*.*$",
            "",
            page_title
        ).strip()

    event = create_event(
        title,
        date,
        parse_time(combined),
        venue,
        parse_price(combined),
        url,
        source,
        venue
    )

    return [event] if event else []


# ==========================================================
# 16. TARİH BAZLI ARAMALAR
# ==========================================================

def date_searches():
    queries = []

    current = TODAY

    while current <= END_DATE:
        date_text = (
            f"{current.day} "
            f"{MONTH_NAMES[current.month - 1]} "
            f"{current.year}"
        )

        queries.extend([
            f'"{date_text}" Konya etkinlik',
            f'"{date_text}" Konya konser tiyatro',
            f'"{date_text}" Konya çocuk atölye',
            f'"{date_text}" Konya sergi festival fuar',
        ])

        current += timedelta(days=1)

    return queries


# ==========================================================
# 17. ETKİNLİKLERİ KEŞFET
# ==========================================================

def discover_events():
    found = []

    queries = []

    queries.extend(VENUE_SEARCHES)
    queries.extend(SPECIAL_SEARCHES)
    queries.extend(date_searches())

    for domain in DOMAINS:
        queries.append(
            f"site:{domain} Konya etkinlik takvimi"
        )

    queries = list(dict.fromkeys(queries))

    print("Toplam arama sorgusu:", len(queries))

    visited_urls = set()

    for index, query in enumerate(queries, 1):
        print(
            f"Arama {index}/{len(queries)}:",
            query
        )

        results = bing_search(query)

        for result in results:
            url = result["url"]

            if url in visited_urls:
                continue

            visited_urls.add(url)

            if is_excluded(
                result["title"],
                url
            ):
                continue

            detail_events = parse_detail_page(
                url,
                result["title"],
                result["description"],
                "Web araması"
            )

            found.extend(detail_events)

        time.sleep(0.25)

    return found


# ==========================================================
# 18. BENZER ETKİNLİKLERİ TEKİLLEŞTİR
# ==========================================================

def same_event(a, b):
    if a["date"] != b["date"]:
        return False

    if a["time"] != b["time"]:
        return False

    if a["district"] != b["district"]:
        return False

    title_a = norm(a["title"])
    title_b = norm(b["title"])

    return (
        title_a == title_b
        or SequenceMatcher(
            None,
            title_a,
            title_b
        ).ratio() >= 0.88
    )


def deduplicate(events):
    result = []

    for event in events:
        duplicate = None

        for old in result:
            if same_event(old, event):
                duplicate = old
                break

        if duplicate is None:
            result.append(event)
            continue

        if (
            duplicate["price"] == "Fiyat açıklanmamış"
            and event["price"] != "Fiyat açıklanmamış"
        ):
            duplicate["price"] = event["price"]

        if (
            duplicate["venue"] == "Mekân belirtilmemiş"
            and event["venue"] != "Mekân belirtilmemiş"
        ):
            duplicate["venue"] = event["venue"]

        if (
            len(event["title"]) > len(duplicate["title"])
            and len(event["title"]) < 150
        ):
            duplicate["title"] = event["title"]

        if (
            event["url"]
            and "konyayikesfet.com" in event["url"]
        ):
            duplicate["url"] = event["url"]

    return result


# ==========================================================
# 19. TÜM KAYNAKLARI TARA
# ==========================================================

def collect_events():
    events = []

    print("\n========== DOĞRUDAN KAYNAKLAR ==========\n")

    for name, url in SOURCES:
        print("Taranıyor:", name)

        result = parse_page(
            url,
            name
        )

        print("Bulunan kayıt:", len(result))

        events.extend(result)

        time.sleep(0.3)

    print("\n========== HEDEFLİ WEB ARAMASI ==========\n")

    search_events = discover_events()

    print(
        "Arama sonuçlarından bulunan:",
        len(search_events)
    )

    events.extend(search_events)

    events = deduplicate(events)

    events.sort(
        key=lambda e: (
            e["date"],
            e["time"] if e["time"] != "Saat belirtilmemiş" else "99:99",
            e["title"]
        )
    )

    print("\n========== SONUÇ ==========")
    print("Toplam etkinlik:", len(events))

    for district in ["Selçuklu", "Karatay", "Meram"]:
        count = sum(
            1 for e in events
            if e["district"] == district
        )

        print(district, ":", count)

    return events


# ==========================================================
# 20. TELEGRAM GÖNDERİMİ
# ==========================================================

def telegram_send(message):
    url = (
        f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    )

    try:
        response = requests.post(
            url,
            json={
                "chat_id": CHAT_ID,
                "text": message,
                "disable_web_page_preview": True,
            },
            timeout=20
        )

        if response.status_code != 200:
            print(
                "Telegram gönderim hatası:",
                response.text
            )

    except Exception as e:
        print("Telegram bağlantı hatası:", e)


def split_message(text, limit=3800):
    parts = []

    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)

        if cut < 1:
            cut = limit

        parts.append(text[:cut])
        text = text[cut:].strip()

    if text:
        parts.append(text)

    return parts


# ==========================================================
# 21. RAPOR OLUŞTUR
# ==========================================================

def build_report(events):
    lines = [
        "📅 KONYA ETKİNLİK RAPORU",
        f"{TODAY.strftime('%d.%m.%Y')} – {END_DATE.strftime('%d.%m.%Y')}",
        "Selçuklu • Karatay • Meram",
        "",
        f"🎯 TOPLAM ETKİNLİK: {len(events)}",
        "",
        "Kapsam: AVM • konser • tiyatro • çocuk etkinliği",
        "sergi • atölye • söyleşi • festival • fuar",
        "bilim • spor • drag • drift • otomobil • motosiklet",
    ]

    for district in [
        "Selçuklu",
        "Karatay",
        "Meram"
    ]:
        district_events = [
            e for e in events
            if e["district"] == district
        ]

        lines.extend([
            "",
            "━━━━━━━━━━━━━━━━━━",
            f"📍 {district.upper()}",
            "━━━━━━━━━━━━━━━━━━",
        ])

        if not district_events:
            lines.append(
                "Bu hafta doğrulanmış kayıt bulunamadı."
            )
            continue

        current_date = None

        for event in district_events:
            if event["date"] != current_date:
                current_date = event["date"]

                lines.extend([
                    "",
                    f"📆 {current_date.strftime('%d.%m.%Y')}",
                ])

            lines.extend([
                "",
                f"🎟️ {event['title']}",
                f"🕒 {event['time']}",
                f"📌 {event['venue']}",
                f"💰 {event['price']}",
            ])

            if event["url"]:
                lines.append(
                    f"🔗 {event['url']}"
                )

    lines.extend([
        "",
        "ℹ️ Fiyatı bulunmayan etkinliklerde tahmin yapılmamıştır.",
        "ℹ️ İlçesi ve tarihi doğrulanamayan kayıtlar listeye alınmamıştır.",
        "ℹ️ Kaynaklarda yayınlanmayan etkinliklerin bulunması garanti edilemez.",
    ])

    return "\n".join(lines)


# ==========================================================
# 22. PROGRAMI ÇALIŞTIR
# ==========================================================

def main():
    print("\nKONYA ETKİNLİK TARAMASI BAŞLADI")
    print("Tarih:", TODAY, "-", END_DATE)

    events = collect_events()

    report = build_report(events)

    print("\n========== TELEGRAM RAPORU ==========\n")
    print(report)

    for part in split_message(report):
        telegram_send(part)
        time.sleep(1)

    print("\nİŞLEM TAMAMLANDI")


if __name__ == "__main__":
    main()
