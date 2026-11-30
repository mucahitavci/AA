import os
import re
import time
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urljoin, quote_plus

TZ = ZoneInfo("Europe/Istanbul")

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

BASE_SOURCES = [
    "https://scckonya.com/Etkinlik/Takvim",
    "https://www.kultursanatkonya.com/etkinlik-takvimi",
    "https://konyayikesfet.com/tr/etkinlikler",
]

DISTRICTS = ["Selçuklu", "Karatay", "Meram"]

# Bilinen mekânların ilçeleri.
VENUES = {
    "selçuklu kongre merkezi": "Selçuklu",
    "anadolu sahne": "Selçuklu",
    "konya sahne": "Selçuklu",
    "selçuklu sahne": "Selçuklu",
    "selçuklu kültür merkezi": "Selçuklu",
    "taş bina kültür sanat merkezi": "Karatay",
    "mevlana meydanı": "Karatay",
    "mevlana kültür merkezi": "Karatay",
    "ali gav medresesi": "Karatay",
    "karatay kültür merkezi": "Karatay",
    "depo. no.4": "Karatay",
    "depo no.4": "Karatay",
    "konya şehir tiyatrosu": "Karatay",
    "meram kültür merkezi": "Meram",
    "meram belediyesi": "Meram",
}

# Merkez dışındaki ilçeleri yanlışlıkla almamak için.
OUTSIDE_DISTRICTS = [
    "ereğli", "akşehir", "çumra", "karapınar",
    "ılgın", "beyşehir", "cihanbeyli", "kadınhanı",
    "kulu", "seydişehir", "bozkır", "yunak",
    "hadim", "taşkent", "doğanhisar", "hüyük",
    "altınekin", "derbent", "derebucak", "emirgazi",
    "güneysınır", "halkaapınar", "tuzlukçu", "yukarı"
]

MONTHS = {
    "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4,
    "mayıs": 5, "haziran": 6, "temmuz": 7,
    "ağustos": 8, "eylül": 9, "ekim": 10,
    "kasım": 11, "aralık": 12
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
    )
}

session = requests.Session()
session.headers.update(HEADERS)

DATE_PATTERN = re.compile(
    r"(\d{1,2})\s+"
    r"(Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|"
    r"Ağustos|Eylül|Ekim|Kasım|Aralık)\s+"
    r"(20\d{2})",
    re.IGNORECASE
)

TIME_PATTERN = re.compile(r"(?<!\d)([01]?\d|2[0-3])[:.]([0-5]\d)(?!\d)")


def normalize(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def get_date(text):
    match = DATE_PATTERN.search(text)

    if not match:
        return None

    day = int(match.group(1))
    month = MONTHS[match.group(2).lower()]
    year = int(match.group(3))

    try:
        return datetime(year, month, day, tzinfo=TZ)
    except ValueError:
        return None


def get_time(text):
    match = TIME_PATTERN.search(text)

    if not match:
        return "Saat açıklanmamış"

    return f"{int(match.group(1)):02d}:{match.group(2)}"


def get_district(text):
    low = normalize(text).lower()

    # Önce açık ilçe isimlerini kontrol et.
    for district in DISTRICTS:
        if district.lower() in low:
            return district

    # Sonra bilinen mekânları kontrol et.
    for venue, district in VENUES.items():
        if venue in low:
            return district

    return None


def get_venue(text):
    low = normalize(text).lower()

    for venue, district in VENUES.items():
        if venue in low:
            return venue.title()

    # Metinde ilçe adı varsa mekân bilgisi olarak göster.
    for district in DISTRICTS:
        if district.lower() in low:
            return district

    return "Mekân bilgisi bulunamadı"


def get_price(text):
    low = normalize(text).lower()

    if "ücretsiz" in low or "free" in low:
        return "Ücretsiz"

    # Örnek: 300 TL, 1.250 TL'den, 450₺
    match = re.search(
        r"(\d[\d.,]*)\s*(?:tl|₺)",
        low
    )

    if match:
        return match.group(0)

    if "ücretli" in low or "biletli" in low:
        return "Ücretli – fiyat açıklanmamış"

    return "Fiyat açıklanmamış"

def get_title(text, date_match):
    """
    Etkinlik başlığını mümkün olduğunca temiz çıkarır.
    Tarih, saat, mekân, fiyat ve gereksiz ayraçları başlıktan ayırır.
    """

    before = text[:date_match.start()]
    after = text[date_match.end():]

    # Tarihten önceki bölüm genellikle kart başlığıdır.
    candidate = before if len(before.strip()) >= 3 else after

    # Tarih ve saatleri temizle
    candidate = DATE_PATTERN.sub(" ", candidate)
    candidate = TIME_PATTERN.sub(" ", candidate)

    # Fiyatları temizle
    candidate = re.sub(
        r"\d[\d.,]*\s*(?:TL|₺)(?:'den)?",
        " ",
        candidate,
        flags=re.IGNORECASE
    )

    # Gereksiz kelimeler
    remove_words = [
        "ücretsiz",
        "ücretli",
        "biletli",
        "bilet al",
        "detay",
        "konser",
        "tiyatro",
        "etkinlik",
        "gösteri",
    ]

    for word in remove_words:
        candidate = re.sub(
            rf"\b{re.escape(word)}\b",
            " ",
            candidate,
            flags=re.IGNORECASE
        )

    # Mekân adlarını başlıktan çıkar
    for venue in sorted(VENUES.keys(), key=len, reverse=True):
        candidate = re.sub(
            re.escape(venue),
            " ",
            candidate,
            flags=re.IGNORECASE
        )

    # Sık görülen ek ifadeler
    extra_phrases = [
        "güzel sanatlar lisesi",
        "konya şehir",
        "şehir tiyatrosu",
        "konya",
    ]

    for phrase in extra_phrases:
        candidate = re.sub(
            re.escape(phrase),
            " ",
            candidate,
            flags=re.IGNORECASE
        )

    # HTML/ayraç kalıntılarını temizle
    candidate = re.sub(r"[·•|🎭🎵🎟️📅📌💰]", " ", candidate)
    candidate = re.sub(r"[-–—]+", " ", candidate)

    candidate = normalize(candidate)

    # Başta/sonda gereksiz noktalama
    candidate = candidate.strip(" .,:;|–—-")

    # Çok kısa veya anlamsızsa ikinci bölümü dene
    if len(candidate) < 3:
        candidate = after

        candidate = DATE_PATTERN.sub(" ", candidate)
        candidate = TIME_PATTERN.sub(" ", candidate)

        candidate = re.sub(
            r"\d[\d.,]*\s*(?:TL|₺)(?:'den)?",
            " ",
            candidate,
            flags=re.IGNORECASE
        )

        candidate = normalize(candidate)
        candidate = candidate.strip(" .,:;|–—-")

    if not candidate:
        return "Etkinlik adı kontrol edilmeli"

    return candidate



def extract_cards(soup, base_url):
    """Etkinlik kartlarını ve bağlantılarını bulur."""
    cards = []
    seen = set()

    for tag in soup.find_all(["article", "li", "div", "a"]):
        text = normalize(tag.get_text(" ", strip=True))

        if len(text) < 20 or len(text) > 1500:
            continue

        if not DATE_PATTERN.search(text):
            continue

        if not TIME_PATTERN.search(text):
            continue

        link = tag if tag.name == "a" else tag.find("a", href=True)

        if link and link.get("href"):
            url = urljoin(base_url, link["href"])
        else:
            url = base_url

        key = (text[:250], url)

        if key in seen:
            continue

        seen.add(key)
        cards.append((text, url))

    return cards


def parse_card(text, url):
    date_match = DATE_PATTERN.search(text)

    if not date_match:
        return None

    event_date = get_date(text)

    if not event_date:
        return None

    now = datetime.now(TZ)
    end = now + timedelta(days=7)

    if event_date.date() < now.date():
        return None

    if event_date.date() > end.date():
        return None

    low = text.lower()

    # Merkez dışındaki ilçeleri ele.
    if any(district in low for district in OUTSIDE_DISTRICTS):
        return None

    district = get_district(text)

    # İlçesi doğrulanamayan etkinliği eklemiyoruz.
    if not district:
        return None

    title = get_title(text, date_match)

    if title == "Etkinlik adı kontrol edilmeli":
        return None

    return {
        "title": title,
        "date": event_date,
        "time": get_time(text),
        "district": district,
        "venue": get_venue(text),
        "price": get_price(text),
        "url": url,
        "raw": text[:500],
    }


def scrape_source(url):
    print("Kaynak taranıyor:", url)

    try:
        response = session.get(url, timeout=30)
        print("HTTP:", response.status_code, url)
        response.raise_for_status()

        soup = BeautifulSoup(response.content, "html.parser")
        cards = extract_cards(soup, url)

        print("Bulunan aday kart:", len(cards))

        results = []

        for text, link in cards:
            event = parse_card(text, link)

            if event:
                results.append(event)

        print("Doğrulanan etkinlik:", len(results))
        return results

    except Exception as error:
        print("Kaynak hatası:", url, repr(error))
        return []


def bing_search(query):
    """Bilet platformları için hedefli Bing RSS araması."""
    results = []

    try:
        url = (
            "https://www.bing.com/search?format=rss&q="
            + quote_plus(query)
        )

        response = session.get(url, timeout=30)
        response.raise_for_status()

        soup = BeautifulSoup(response.content, "xml")

        for item in soup.find_all("item"):
            link = item.find("link")
            title = item.find("title")
            description = item.find("description")

            if not link or not link.text:
                continue

            target = link.text.strip()

            if not target.startswith("http"):
                continue

            text = normalize(
                (title.get_text(" ", strip=True) if title else "")
                + " "
                + (description.get_text(" ", strip=True)
                   if description else "")
            )

            results.append((text, target))

    except Exception as error:
        print("Bing hatası:", repr(error))

    return results


def collect_events():
    events = []

    # Öncelikli etkinlik takvimleri.
    for source in BASE_SOURCES:
        events.extend(scrape_source(source))
        time.sleep(1)

    # Bilet platformlarında hedefli aramalar.
    searches = [
        'site:bubilet.com.tr/konya Konya etkinlik konser tiyatro',
        'site:biletinial.com Konya etkinlik tiyatro konser',
        'site:biletix.com Konya konser tiyatro',
        'site:passo.com.tr Konya etkinlik konser',
    ]

    for query in searches:
        print("Bilet araması:", query)

        for text, url in bing_search(query):
            # Arama sonucu metninde tarih yoksa etkinlik diye kabul etme.
            if not DATE_PATTERN.search(text):
                continue

            event = parse_card(text, url)

            if event:
                events.append(event)

        time.sleep(1)

    # Tekrarlanan etkinlikleri birleştir.
    unique = {}

    for event in events:
        key = (
            re.sub(r"\W+", "", event["title"].lower()),
            event["date"].strftime("%Y%m%d"),
            event["time"],
            event["district"]
        )

        if key not in unique:
            unique[key] = event

        elif unique[key]["price"] == "Fiyat açıklanmamış":
            if event["price"] != "Fiyat açıklanmamış":
                unique[key] = event

    return sorted(
        unique.values(),
        key=lambda item: (item["date"], item["time"])
    )


def send_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message,
            "disable_web_page_preview": True
        },
        timeout=30
    )

    response.raise_for_status()


def main():
    print("=" * 40)
    print("KONYA ETKİNLİK TARAMASI BAŞLADI")
    print("=" * 40)

    today = datetime.now(TZ).date()
    last_day = today + timedelta(days=7)

    events = collect_events()

    print("=" * 40)
    print("TOPLAM ETKİNLİK:", len(events))
    print("=" * 40)

    lines = [
        "📅 KONYA ETKİNLİK RAPORU",
        f"{today.strftime('%d.%m.%Y')} – {last_day.strftime('%d.%m.%Y')}",
        "Selçuklu • Karatay • Meram",
        ""
    ]

    if not events:
        lines.extend([
            "Bu taramada doğrulanabilir etkinlik kaydı bulunamadı.",
            "",
            "Kaynaklar tarandı ancak uygun kayıt çıkarılamadı.",
            "Bu durum etkinlik olmadığı anlamına gelmez."
        ])

    else:
        for district in DISTRICTS:
            district_events = [
                event for event in events
                if event["district"] == district
            ]

            if not district_events:
                continue

            lines.append(f"\n📍 {district.upper()}")

            for event in district_events:
                lines.extend([
                    "",
                    f"🎟️ {event['title']}",
                    f"📅 {event['date'].strftime('%d.%m.%Y')} – {event['time']}",
                    f"📌 {event['venue']}",
                    f"💰 {event['price']}",
                    f"🔗 {event['url']}",
                ])

    lines.extend([
        "",
        "ℹ️ Fiyatı açıklanmayan etkinliklerde tahmin yapılmamıştır.",
        "ℹ️ Kaynakların erişilebilirliği ve yayınladığı bilgilerle sınırlıdır."
    ])

    message = "\n".join(lines)

    # Telegram mesaj boyut sınırına göre böl.
    chunks = []

    while len(message) > 3900:
        split_at = message.rfind("\n\n", 0, 3900)

        if split_at < 100:
            split_at = 3900

        chunks.append(message[:split_at])
        message = message[split_at:].lstrip()

    chunks.append(message)

    for chunk in chunks:
        send_telegram(chunk)
        time.sleep(1)

    print("Telegram gönderimi tamamlandı.")


if __name__ == "__main__":
    main()
