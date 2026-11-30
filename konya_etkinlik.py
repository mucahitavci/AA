
import os
import re
import json
import time
import html
import requests
import hashlib
from datetime import datetime, timedelta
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
TODAY = datetime.now().date()
END_DATE = TODAY + timedelta(days=7)

MONTHS = {
    "ocak": 1,
    "şubat": 2, "subat": 2,
    "mart": 3,
    "nisan": 4,
    "mayıs": 5, "mayis": 5,
    "haziran": 6,
    "temmuz": 7,
    "ağustos": 8, "agustos": 8,
    "eylül": 9, "eylul": 9,
    "ekim": 10,
    "kasım": 11, "kasim": 11,
    "aralık": 12, "aralik": 12,
}

MONTH_NAMES = [
    "ocak", "şubat", "mart", "nisan",
    "mayıs", "haziran", "temmuz", "ağustos",
    "eylül", "ekim", "kasım", "aralık"
]

session = requests.Session()
session.headers.update(HEADERS)


# ==========================================================
# 2. MEKÂN VE İLÇE EŞLEŞTİRMELERİ
# ==========================================================

# Bu liste yalnızca bilinen mekânların ilçesini belirlemek içindir.
# Bir mekânın ilçesi belli değilse tahmin yapılmaz.

VENUES = {
    "Selçuklu": [
        "selçuklu kongre merkezi",
        "selcuklu kongre merkezi",
        "anadolu sahne",
        "konya sahne",
        "selçuklu sahne",
        "selcuklu sahne",
        "selçuklu kültür merkezi",
        "selcuklu kultur merkezi",
        "selçuklu belediyesi",
        "selcuklu belediyesi",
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
        "konya psm",
        "pentagon psm",
        "bergüzar",
        "berguzar",
        "yache coffee",
        "konya devlet tiyatrosu",
        "selçuk üniversitesi",
        "selcuk universitesi",
        "necmettin erbakan üniversitesi",
        "necmettin erbakan universitesi",
        "kto karatay üniversitesi",
        "kto karatay universitesi",
    ],

    "Karatay": [
        "mevlana kültür merkezi",
        "mevlana kultur merkezi",
        "mevlana meydanı",
        "mevlana meydani",
        "karatay kültür merkezi",
        "karatay kultur merkezi",
        "karatay belediyesi",
        "karatay gençlik merkezi",
        "karatay genclik merkezi",
        "taş bina",
        "tas bina",
        "ali gav medresesi",
    ],

    "Meram": [
        "meram kültür merkezi",
        "meram kultur merkezi",
        "meram belediyesi",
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
# 3. TARAMA KAYNAKLARI
# ==========================================================

SOURCES = [
    ("Konya'yı Keşfet",
     "https://konyayikesfet.com/tr/etkinlikler"),

    ("Konya Cebinde",
     "https://konyacebinde.com/tr/events?when=week"),

    ("WhatsMood",
     "https://www.whatsmood.com/etkinlikler/konya/bu-hafta"),

    ("Kültür Sanat Konya",
     "https://www.kultursanatkonya.com/etkinlik-takvimi"),

    ("Selçuklu Kongre Merkezi",
     "https://scckonya.com/Etkinlik/Takvim"),

    ("Selçuklu Kongre Merkezi Liste",
     "https://scckonya.com/Etkinlik/EtkinlikListesi"),

    ("Konya Büyükşehir Belediyesi",
     "https://www.konya.bel.tr/"),

    ("Selçuklu Belediyesi",
     "https://www.selcuklu.bel.tr/"),

    ("Karatay Belediyesi",
     "https://www.karatay.bel.tr/"),

    ("Meram Belediyesi",
     "https://www.meram.bel.tr/"),

    ("Konya Bilim Merkezi",
     "https://www.konyabilimmerkezi.com/"),
]


# AVM'ler ve özel mekânlar tek tek aranır.
VENUE_SEARCHES = [
    "Enntepe Konya etkinlik",
    "Novada Konya etkinlik",
    "Novaland Konya etkinlik",
    "Kent Plaza Konya etkinlik",
    "KuleSite Konya etkinlik",
    "M1 Konya AVM etkinlik",
    "Konya Bilim Merkezi etkinlik",
    "Konya Bilim Merkezi atölye",
    "Konya Bilim Merkezi çocuk etkinliği",
    "Konya Devlet Tiyatrosu program",
    "Mevlana Kültür Merkezi Konya etkinlik",
    "Taş Bina Konya etkinlik",
    "Konya PSM etkinlik",
    "Pentagon PSM Konya etkinlik",
    "Bergüzar Konya etkinlik",
    "Düşişleri Sahne Konya etkinlik",
]


SPECIAL_SEARCHES = [
    "Konya drag yarışı",
    "Konya drag yarışları",
    "Konya drift gösterisi",
    "Konya otomobil gösterisi",
    "Konya modifiye araç etkinliği",
    "Konya otomobil festivali",
    "Konya motosiklet etkinliği",
    "Konya motor sporları",
    "KOMOSK Konya yarış",
    "TOSFED Konya yarış",
    "Konya ralli",
    "Konya pist yarışı",
    "Konya Fuar Merkezi fuar",
    "Konya fuar takvimi",
    "Konya sergi açılışı",
    "Konya festival programı",
    "Konya çocuk atölyesi",
    "Konya söyleşi konferans",
    "Konya üniversite etkinlikleri",
]


# ==========================================================
# 4. METİN VE HTTP YARDIMCILARI
# ==========================================================

def get(url):
    try:
        r = session.get(url, timeout=TIMEOUT)
        if r.status_code == 200:
            return r
    except Exception as e:
        print("Erişim hatası:", url, str(e)[:100])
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
        "ç": "c", "ğ": "g", "ı": "i",
        "ö": "o", "ş": "s", "ü": "u",
        "â": "a", "î": "i", "û": "u",
    }

    for a, b in replacements.items():
        text = text.replace(a, b)

    text = re.sub(r"[^a-z0-9]+", " ", text)

    return re.sub(r"\s+", " ", text).strip()


def make_hash(text):
    return hashlib.md5(
        text.encode("utf-8")
    ).hexdigest()


# ==========================================================
# 5. TARİH VE SAAT OKUMA
# ==========================================================

def parse_date(text):
    text = clean(text)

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

    # 30 Kasım 2026
    month_pattern = "|".join(MONTHS.keys())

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
# 6. FİYAT OKUMA
# ==========================================================

def parse_price(text):
    t = clean(text).lower()

    if not t:
        return None

    if re.search(
        r"\b(ücretsiz|ucretsiz|bedava|free entry)\b",
        t
    ):
        return "Ücretsiz"

    # 1.250 TL / 1250 TL / 1,250 TL / 1250₺
    matches = re.findall(
        r"(?<!\d)(\d{1,3}(?:[.,]\d{3})+|\d+)\s*(?:tl|₺)",
        t,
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
# 7. İLÇE VE MEKÂN TESPİTİ
# ==========================================================

def find_district(text):
    t = norm(text)

    # Önce açıkça yazılmış ilçe bilgisi
    for district in ["Selçuklu", "Karatay", "Meram"]:
        if norm(district) in t:
            return district

    # Sonra bilinen mekân eşleştirmesi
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

    # Uzun eşleşmeler önce kontrol edilir.
    all_venues = []

    for district, venues in VENUES.items():
        for venue in venues:
            all_venues.append(venue)

    all_venues.sort(key=len, reverse=True)

    for venue in all_venues:
        if norm(venue) in t:
            return venue.title()

    return None


# ==========================================================
# 8. ETKİNLİK NESNESİ
# ==========================================================

def create_event(
    title,
    date,
    time_,
    venue,
    price,
    url,
    source,
    raw=""
):
    title = clean(title)

    if not title or len(title) < 3:
        return None

    if not in_date_range(date):
        return None

    combined = " ".join([
        title,
        venue or "",
        raw or "",
    ])

    if outside_district(combined):
        return None

    district = find_district(combined)

    # İlçe doğrulanmadıysa yanlış ilçeye yazma.
    if not district:
        return None

    # Sayfa başlığı veya kategori gibi anlamsız kayıtları ele.
    if norm(title) in [
        "etkinlikler",
        "konya etkinlikleri",
        "etkinlik takvimi",
        "etkinlik",
        "konya",
    ]:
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
# 9. JSON-LD ETKİNLİK OKUMA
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

            start = str(
                obj.get("startDate", "")
            )

            date = parse_date(start)
            time_ = parse_time(start)

            location = obj.get("location", {})
            venue = ""

            if isinstance(location, dict):
                venue = location.get("name", "")

                address = location.get("address", "")

                if isinstance(address, dict):
                    venue += " " + str(
                        address.get("streetAddress", "")
                    )
                    venue += " " + str(
                        address.get("addressLocality", "")
                    )
                else:
                    venue += " " + str(address)

            elif isinstance(location, str):
                venue = location

            price = None
            offers = obj.get("offers")

            if isinstance(offers, dict):
                price = offers.get("price")

                if price is not None:
                    price = f"{price} TL"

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
                soup.get_text(" ", strip=True)[:3000]
            )

            if event:
                found.append(event)

    return found


# ==========================================================
# 10. SAYFA KARTLARINI OKUMA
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

    # Her linkin yakınındaki kartı kontrol et.
    for link in soup.find_all("a", href=True):

        href = urljoin(
            url,
            link.get("href", "")
        )

        if not href.startswith("http"):
            continue

        block = link

        # Tarih içeren en yakın kapsayıcıyı bul.
        for _ in range(5):
            if not block.parent:
                break

            text = clean(
                block.get_text(" ", strip=True)
            )

            if parse_date(text):
                break

            block = block.parent

        text = clean(
            block.get_text(" ", strip=True)
        )

        if len(text) < 10 or len(text) > 2500:
            continue

        date = parse_date(text)

        if not in_date_range(date):
            continue

        key = hashlib.md5(
            (href + text[:300]).encode("utf-8")
        ).hexdigest()

        if key in seen:
            continue

        seen.add(key)

        title = clean(
            link.get_text(" ", strip=True)
        )

        # Link metni çok kısa ise başlık etiketlerine bak.
        if len(title) < 4:
            for tag in ["h1", "h2", "h3", "h4"]:
                heading = block.find(tag)

                if heading:
                    title = clean(
                        heading.get_text(" ", strip=True)
                    )
                    break

        # Başlık bulunamazsa karttaki ilk anlamlı satır.
        if len(title) < 4:
            for line in block.stripped_strings:
                line = clean(line)

                if (
                    len(line) >= 5
                    and len(line) <= 150
                    and not parse_date(line)
                    and not parse_time(line)
                ):
                    title = line
                    break

        time_ = parse_time(text)
        price = parse_price(text)
        venue = find_venue(text)

        event = create_event(
            title,
            date,
            time_,
            venue,
            price,
            href,
            source,
            text
        )

        if event:
            found.append(event)

    return found


# ==========================================================
# 11. BING RSS ARAMASI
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
# 12. ARAMA SONUCU DETAY SAYFASINI OKUMA
# ==========================================================

def parse_detail_page(url, search_title, search_description, source):
    response = get(url)

    page_text = ""
    page_title = ""

    if response:
        soup = BeautifulSoup(
            response.text,
            "lxml"
        )

        page_title = ""

        if soup.title:
            page_title = clean(
                soup.title.get_text(" ", strip=True)
            )

        page_text = clean(
            soup.get_text(" ", strip=True)
        )

        # Önce JSON-LD
        json_events = parse_jsonld(
            soup,
            source,
            url
        )

        if json_events:
            return json_events

    combined = " ".join([
        search_title,
        search_description,
        page_title,
        page_text[:10000],
    ])

    date = parse_date(combined)

    if not in_date_range(date):
        return []

    time_ = parse_time(combined)
    price = parse_price(combined)
    venue = find_venue(combined)

    title = clean(search_title)

    # Sayfa başlığı daha anlamlıysa onu kullan.
    if page_title and len(page_title) > len(title):
        title = page_title

    # Arama sonucu başlığındaki site adını temizle.
    title = re.sub(
        r"\s*[-|]\s*(Konya|Etkinlik|Etkinlikler).*$",
        "",
        title,
        flags=re.I
    )

    event = create_event(
        title,
        date,
        time_,
        venue,
        price,
        url,
        source,
        combined
    )

    return [event] if event else []


# ==========================================================
# 13. TARİH BAZLI ARAMA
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


def discover_events():
    found = []

    queries = []

    # Her AVM / mekân için ayrı arama.
    queries.extend(VENUE_SEARCHES)

    # Motor sporları, fuar ve diğer özel etkinlikler.
    queries.extend(SPECIAL_SEARCHES)

    # Gün bazlı genel aramalar.
    queries.extend(date_searches())

    # Kaynak alan adlarına özel aramalar.
    domains = [
        "konyayikesfet.com",
        "konyacebinde.com",
        "whatsmood.com",
        "kultursanatkonya.com",
        "scckonya.com",
        "konya.bel.tr",
        "selcuklu.bel.tr",
        "karatay.bel.tr",
        "meram.bel.tr",
        "konyabilimmerkezi.com",
        "tosfed.org.tr",
    ]

    for domain in domains:
        queries.append(
            f"site:{domain} Konya etkinlik takvimi"
        )

    # Aynı sorguyu iki kez çalıştırma.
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

            # Arama sonucu metni tek başına yeterli olmayabilir.
            # Detay sayfasını da aç.
            detail_events = parse_detail_page(
                url,
                result["title"],
                result["description"],
                "Web araması"
            )

            found.extend(detail_events)

        # Arama motorunu gereksiz zorlamamak için kısa bekleme.
        time.sleep(0.25)

    return found


# ==========================================================
# 14. BENZER ETKİNLİKLERİ TEKİLLEŞTİR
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

        # Daha dolu kaydın bilgilerini koru.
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
            and duplicate["url"]
            and "konyayikesfet.com" in event["url"]
        ):
            duplicate["url"] = event["url"]

    return result


# ==========================================================
# 15. TÜM KAYNAKLARI TARA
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
# 16. TELEGRAM MESAJI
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
            print("Telegram gönderim hatası:", response.text)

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
# 17. RAPOR OLUŞTUR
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
            lines.append("Bu hafta doğrulanmış kayıt bulunamadı.")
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
                lines.append(f"🔗 {event['url']}")

    lines.extend([
        "",
        "ℹ️ Fiyatı bulunmayan etkinliklerde tahmin yapılmamıştır.",
        "ℹ️ İlçesi doğrulanamayan kayıtlar listeye alınmamıştır.",
        "ℹ️ Kaynaklarda yayınlanmayan etkinliklerin bulunması garanti edilemez.",
    ])

    return "\n".join(lines)


# ==========================================================
# 18. PROGRAMI ÇALIŞTIR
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
