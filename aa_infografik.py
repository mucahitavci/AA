
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

PAGE_URL = "https://www.aa.com.tr/tr/info/infographic"
STATE_FILE = Path("aa_state.json")

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}


def get_articles():
    session = requests.Session()
    response = None

    for attempt in range(3):
        try:
            response = session.get(
                PAGE_URL,
                headers=HEADERS,
                timeout=30,
            )
            response.raise_for_status()
            break
        except requests.RequestException as error:
            print(f"Sayfa erişim denemesi {attempt + 1}/3 başarısız: {error}")
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))

    soup = BeautifulSoup(response.text, "html.parser")
    articles = {}

    pattern = re.compile(
        r"/tr/info/(?:infografik|infographic)/\d+/?$",
        re.IGNORECASE,
    )

    for link in soup.find_all("a", href=True):
        href = link["href"].split("?")[0].split("#")[0]

        if not pattern.search(href):
            continue

        title = " ".join(link.get_text(" ", strip=True).split())
        if not title:
            continue

        url = urljoin(PAGE_URL, href)
        articles[url] = {"title": title, "url": url}

    print("HTTP durumu:", response.status_code)
    print("Bulunan infografik sayısı:", len(articles))

    if not articles:
        print("Sayfa başlığı:", soup.title.get_text(strip=True) if soup.title else "Yok")
        raise RuntimeError(
            "İnfografik bağlantıları bulunamadı. "
            "AA sayfasının bağlantı yapısı veya erişimi incelenmeli."
        )

    return articles


def send_telegram(message):
    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    response = requests.post(
        api_url,
        json={
            "chat_id": CHAT_ID,
            "text": message,
            "disable_web_page_preview": False,
        },
        timeout=20,
    )
    response.raise_for_status()

    result = response.json()
    if not result.get("ok"):
        raise RuntimeError("Telegram mesajı gönderilemedi.")

    print("Telegram bildirimi gönderildi.")


def main():
    articles = get_articles()

    if STATE_FILE.exists():
        old_urls = set(json.loads(STATE_FILE.read_text(encoding="utf-8")))
        new_urls = set(articles) - old_urls

        for url, article in articles.items():
            if url in new_urls:
                send_telegram(
                    "🆕 Anadolu Ajansı – Yeni İnfografik\n\n"
                    f"{article['title']}\n\n{url}"
                )

        if not new_urls:
            print("Yeni infografik bulunmadı.")

        saved_urls = old_urls | set(articles)
    else:
        print("İlk başarılı tarama: mevcut infografikler kaydediliyor.")
        print("Bu ilk çalıştırmada bildirim gönderilmeyecek.")
        saved_urls = set(articles)

    STATE_FILE.write_text(
        json.dumps(sorted(saved_urls), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
    send_telegram("✅ AA İnfografik Takibi: Telegram test mesajı başarılı!")
