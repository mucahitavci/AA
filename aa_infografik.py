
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
    response = requests.get(
        PAGE_URL,
        headers={"User-Agent": "Mozilla/5.0 (compatible; AANewInfographicMonitor/1.0)"},
        timeout=30,
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    articles = {}

    for link in soup.find_all("a", href=True):
        href = link["href"].split("?")[0].split("#")[0]

        # Yalnızca infografik detay bağlantılarını al.
        if not re.search(r"/tr/info/infographic/\d+/?$", href):
            continue

        title = " ".join(link.get_text(" ", strip=True).split())
        if not title:
            continue

        url = urljoin(PAGE_URL, href)
        articles[url] = {"title": title, "url": url}

    if not articles:
        raise RuntimeError(
            "İnfografik bağlantıları bulunamadı. "
            "AA sayfasının HTML yapısı değişmiş olabilir."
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
        first_run = False
    else:
        # İlk çalıştırmada eski içerikler için bildirim gönderme.
        old_urls = set()
        new_urls = set()
        first_run = True

    if first_run:
        print(f"Başlangıç kaydı: {len(articles)} infografik.")
    else:
        # Sayfadaki sıralamayı koru.
        for url, article in articles.items():
            if url in new_urls:
                send_telegram(
                    "🆕 Anadolu Ajansı – Yeni İnfografik\n\n"
                    f"{article['title']}\n\n{url}"
                )
                print(f"Bildirim gönderildi: {article['title']}")

        if not new_urls:
            print("Yeni infografik bulunmadı.")

    STATE_FILE.write_text(
        json.dumps(sorted(set(articles) | old_urls), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
