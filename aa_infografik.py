
import json
import os
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

PAGE_URL = "https://www.aa.com.tr/tr/info/infographic"
STATE_FILE = Path("aa_state.json")

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]


def get_articles():
    headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "Connection": "close",
}

session = requests.Session()

for attempt in range(3):
    try:
        response = session.get(
            PAGE_URL,
            headers=headers,
            timeout=30,
        )
        response.raise_for_status()
        break
    except requests.RequestException:
        if attempt == 2:
            raise
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    articles = {}

    for link in soup.find_all("a", href=True):
        href = link["href"].split("?")[0].split("#")[0]

        # Türkçe ve İngilizce detay URL'lerini kabul et.
        if not re.search(
            r"/tr/info/(?:infografik|infographic)/\d+/?$",
            href,
            re.IGNORECASE,
        ):
            continue

        title = " ".join(link.get_text(" ", strip=True).split())
        if not title:
            continue

        url = urljoin(PAGE_URL, href)
        articles[url] = {"title": title, "url": url}

    if not articles:
        print("Sayfa başlığı:", soup.title.get_text(strip=True) if soup.title else "Yok")
        print("Sayfada bulunan bağlantı sayısı:", len(soup.find_all("a", href=True)))
        raise RuntimeError(
            "Detay bağlantıları bulunamadı. "
            "GitHub Actions günlüklerinden bağlantı yapısını incelemek gerekiyor."
        )

    return articles


def send_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    response = requests.post(
        url,
        json={
            "chat_id": CHAT_ID,
            "text": message,
            "disable_web_page_preview": False,
        },
        timeout=20,
    )
    response.raise_for_status()

    if not response.json().get("ok"):
        raise RuntimeError("Telegram mesajı gönderilemedi.")


def main():
    articles = get_articles()

    if STATE_FILE.exists():
        old_urls = set(json.loads(STATE_FILE.read_text("utf-8")))
        new_urls = set(articles) - old_urls
    else:
        old_urls = set()
        new_urls = set()

    if not STATE_FILE.exists():
        print(f"Başlangıç kaydı: {len(articles)} infografik.")
    else:
        for url, article in articles.items():
            if url in new_urls:
                send_telegram(
                    "🆕 Anadolu Ajansı – Yeni İnfografik\n\n"
                    f"{article['title']}\n\n{url}"
                )
                print("Bildirim gönderildi:", article["title"])

        if not new_urls:
            print("Yeni infografik bulunmadı.")

    STATE_FILE.write_text(
        json.dumps(sorted(set(articles) | old_urls), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
