
import os
import re
import json
import time
import html
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import quote_plus, urlparse, parse_qs, unquote

TZ = ZoneInfo("Europe/Istanbul")
BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

DISTRICTS = ["Selçuklu", "Karatay", "Meram"]

CATEGORIES = [
    "konser müzik",
    "tiyatro müzikal stand up",
    "sergi fuar festival",
    "söyleşi konferans seminer",
    "otomobil modifiye motor sporları yarış",
    "çocuk etkinlikleri gösteri",
    "spor turnuva organizasyon",
    "belediye kültür sanat etkinlikleri",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
}

session = requests.Session()
session.headers.update(HEADERS)



def search_web(query):
    """DuckDuckGo arama sonuçlarındaki gerçek site bağlantılarını çıkarır."""
    urls = []
    try:
        address = "https://html.duckduckgo.com/html/?q=" + quote_plus(query)
        response = session.get(address, timeout=25)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        for link in soup.select("a.result__a"):
            raw_url = link.get("href", "")
            if not raw_url:
                continue

            parsed = urlparse(raw_url)

            # DuckDuckGo yönlendirme bağlantısından gerçek adresi çıkar.
            if "duckduckgo.com" in parsed.netloc:
                real_url = parse_qs(parsed.query).get("uddg", [""])[0]
                real_url = unquote(real_url)
            else:
                real_url = raw_url

            if real_url.startswith("https://") or real_url.startswith("http://"):
                if "duckduckgo.com" not in urlparse(real_url).netloc:
                    urls.append(real_url)

        urls = list(dict.fromkeys(urls))
        print(f"Arama sonucu bağlantı sayısı: {len(urls)}")

    except Exception as error:
        print("Arama hatası:", error)

    return urls[:8]



def flatten_jsonld(data):
    """JSON-LD içindeki Event kayıtlarını bulur."""
    found = []

    if isinstance(data, list):
        for item in data:
            found.extend(flatten_jsonld(item))

    elif isinstance(data, dict):
        types = data.get("@type", [])
        if isinstance(types, str):
            types = [types]

        if any("Event" in str(item) for item in types):
            found.append(data)

        if "@graph" in data:
            found.extend(flatten_jsonld(data["@graph"]))

    return found


def get_text(value):
    if isinstance(value, dict):
        return str(value.get("name", "") or value.get("description", ""))
    if isinstance(value, list):
        return ", ".join(get_text(x) for x in value)
    return str(value or "")


def extract_price(event):
    offers = event.get("offers", {})
    if isinstance(offers, list):
        offers = offers[0] if offers else {}

    if not isinstance(offers, dict):
        return "Fiyat açıklanmamış"

    price = offers.get("price")
    currency = offers.get("priceCurrency", "TRY")

    if price is None:
        return "Fiyat açıklanmamış"

    try:
        amount = float(str(price).replace(",", "."))
        if amount == 0:
            return "Ücretsiz"
        symbol = "₺" if currency == "TRY" else currency
        return f"{amount:g} {symbol}"
    except (ValueError, TypeError):
        return "Fiyat açıklanmamış"


def parse_date(value):
    if not value:
        return None

    try:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if result.tzinfo is None:
            result = result.replace(tzinfo=TZ)
        return result.astimezone(TZ)
    except Exception:
        return None


def get_events_from_page(url):
    """Bir etkinlik sayfasındaki yapılandırılmış Event verisini okur."""
    events = []

    try:
        response = session.get(url, timeout=25)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or script.get_text())
                events.extend(flatten_jsonld(data))
            except Exception:
                continue

        results = []

        for event in events:
            title = get_text(event.get("name")).strip()
            start = parse_date(event.get("startDate"))

            if not title or not start:
                continue

            end = parse_date(event.get("endDate"))
            location = get_text(event.get("location"))
            description = get_text(event.get("description"))
            organizer = get_text(event.get("organizer"))

            address_text = ""
            loc = event.get("location", {})
            if isinstance(loc, dict):
                address = loc.get("address", {})
                if isinstance(address, dict):
                    address_text = " ".join(str(v) for v in address.values())
                else:
                    address_text = str(address or "")

            all_text = " ".join([
                title, location, address_text, description,
                organizer, url
            ]).lower()

            district = next(
                (d for d in DISTRICTS if d.lower() in all_text),
                None
            )

            # İlçe bilgisi doğrulanamayan kayıtları eklemiyoruz.
            if not district:
                continue

            now = datetime.now(TZ)
            if start < now or start > now + timedelta(days=7):
                continue

            results.append({
                "title": title,
                "date": start,
                "end": end,
                "district": district,
                "location": location or address_text or "Mekân belirtilmemiş",
                "price": extract_price(event),
                "url": event.get("url") or url,
                "description": description[:250],
                "source": urlparse(url).netloc,
            })

        return results

    except Exception as error:
        print("Sayfa okunamadı:", url, error)
        return []


def collect_events():
    today = datetime.now(TZ).date()
    last_day = today + timedelta(days=7)
    collected_urls = set()
    all_events = []

    for district in DISTRICTS:
        for category in CATEGORIES:
            query = (
                f'Konya "{district}" {category} '
                f'{today.strftime("%d.%m.%Y")} '
                f'{last_day.strftime("%d.%m.%Y")}'
            )

            print("Aranıyor:", query)

            for url in search_web(query):
                if url in collected_urls:
                    continue

                collected_urls.add(url)
                all_events.extend(get_events_from_page(url))
                time.sleep(1)

    # Aynı etkinliği farklı kaynaklardan gelen kayıtlarla birleştir.
    unique = {}
    for event in all_events:
        key = (
            re.sub(r"\W+", "", event["title"].lower()),
            event["date"].strftime("%Y%m%d"),
            event["district"]
        )
        if key not in unique:
            unique[key] = event
        elif unique[key]["price"] == "Fiyat açıklanmamış":
            if event["price"] != "Fiyat açıklanmamış":
                unique[key] = event

    return sorted(unique.values(), key=lambda x: x["date"])


def send_telegram(message):
    address = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    response = requests.post(
        address,
        data={
            "chat_id": CHAT_ID,
            "text": message,
            "disable_web_page_preview": True
        },
        timeout=30
    )
    response.raise_for_status()


def main():
    print("Konya etkinlik taraması başladı.")
    events = collect_events()

    today = datetime.now(TZ).date()
    last_day = today + timedelta(days=7)

    lines = [
        "📅 KONYA ETKİNLİK RAPORU",
        f"{today.strftime('%d.%m.%Y')} – {last_day.strftime('%d.%m.%Y')}",
        "Selçuklu • Karatay • Meram",
        ""
    ]

    if not events:
        lines.append(
            "Bu taramada doğrulanabilir etkinlik kaydı bulunamadı."
        )
    else:
        for district in DISTRICTS:
            district_events = [
                e for e in events if e["district"] == district
            ]

            if not district_events:
                continue

            lines.append(f"\n📍 {district.upper()}")

            for event in district_events:
                date_text = event["date"].strftime("%d.%m.%Y %H:%M")
                lines.extend([
                    "",
                    f"🎟️ {event['title']}",
                    f"📅 {date_text}",
                    f"📌 {event['location']}",
                    f"💰 {event['price']}",
                    f"🔗 {event['url']}",
                ])

    lines.extend([
        "",
        "ℹ️ Fiyatı açıklanmayan etkinliklerde tahmin yapılmamıştır.",
        "ℹ️ Bu rapor taranabilen çevrimiçi kaynaklarla sınırlıdır."
    ])

    message = "\n".join(lines)

    # Telegram mesaj sınırına takılmamak için parçalara ayır.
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

    print(f"Tamamlandı. Bulunan etkinlik: {len(events)}")


if __name__ == "__main__":
    main()
