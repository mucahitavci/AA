
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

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
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}


def get_page(url):
    last_error = None

    for attempt in range(3):
        try:
            response = requests.get(
                url,
                headers=HEADERS,
                timeout=30,
            )
            response.raise_for_status()
            return response
        except requests.RequestException as error:
            last_error = error
            print(f"Erişim denemesi {attempt + 1}/3 başarısız: {error}")
            if attempt < 2:
                time.sleep(3 * (attempt + 1))

    raise last_error


def get_articles():
    response = get_page(PAGE_URL)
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

    print("AA HTTP durumu:", response.status_code)
    print("Bulunan infografik sayısı:", len(articles))

    if not articles:
        raise RuntimeError("İnfografik bağlantıları bulunamadı.")

    return articles


def get_image_url(article_url):
    response = get_page(article_url)
    soup = BeautifulSoup(response.text, "html.parser")

    # Önce sayfanın paylaşıma açık ana görselini ara.
    for selector in [
        ("meta", {"property": "og:image"}),
        ("meta", {"name": "twitter:image"}),
        ("meta", {"property": "twitter:image"}),
    ]:
        tag = soup.find(*selector)
        if tag and tag.get("content"):
            image_url = urljoin(article_url, tag["content"].strip())
            if urlparse(image_url).scheme in ("http", "https"):
                return image_url

    # Meta etiketi yoksa sayfadaki uygun görselleri kontrol et.
    candidates = []

    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src")
        if not src:
            continue

        image_url = urljoin(article_url, src.strip())
        text = (
            (img.get("alt") or "")
            + " "
            + (img.get("class") or [""]).__str__()
            + " "
            + image_url
        ).lower()

        if urlparse(image_url).scheme not in ("http", "https"):
            continue

        if any(word in text for word in [
            "logo", "icon", "avatar", "banner", "advert"
        ]):
            continue

        candidates.append(image_url)

    if candidates:
        return candidates[0]

    raise RuntimeError("Detay sayfasında kullanılabilir görsel bulunamadı.")


def send_photo(article):
    image_url = get_image_url(article["url"])

    response = get_page(image_url)
    content_type = response.headers.get("Content-Type", "").lower()

    if not content_type.startswith("image/"):
        raise RuntimeError(
            f"İndirilen içerik görsel değil: {content_type}"
        )

    if len(response.content) > 10 * 1024 * 1024:
        raise RuntimeError("Görsel Telegram için 10 MB sınırını aşıyor.")

    extension = {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }.get(content_type.split(";")[0], ".jpg")

    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"

    caption = article["title"]
    if len(caption) > 900:
        caption = caption[:897] + "..."

    telegram_response = requests.post(
        api_url,
        data={
            "chat_id": CHAT_ID,
            "caption": caption,
        },
        files={
            "photo": (
                "aa_infografik" + extension,
                response.content,
                content_type,
            )
        },
        timeout=60,
    )
    telegram_response.raise_for_status()

    result = telegram_response.json()
    if not result.get("ok"):
        raise RuntimeError(f"Telegram fotoğraf hatası: {result}")

    print("Fotoğraf gönderildi:", article["title"])


def main():
    articles = get_articles()

    if not STATE_FILE.exists():
        STATE_FILE.write_text(
            json.dumps(sorted(articles.keys()), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print("Başlangıç kaydı oluşturuldu; mevcut içerikler gönderilmedi.")
        return

    old_urls = set(
        json.loads(STATE_FILE.read_text(encoding="utf-8"))
    )
    saved_urls = set(old_urls)

    for url, article in articles.items():
        if url in old_urls:
            continue

        try:
            send_photo(article)
            # Yalnızca gönderim başarılıysa kaydet.
            saved_urls.add(url)
        except Exception as error:
            print(f"İnfografik gönderilemedi: {article['title']}")
            print(f"Hata: {error}")
            # Kaydetme; sonraki taramada yeniden denensin.

    STATE_FILE.write_text(
        json.dumps(sorted(saved_urls), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    articles = get_articles()

    test_article = next(iter(articles.values()))

    print("Test edilecek infografik:", test_article["title"])

    send_photo(test_article)
