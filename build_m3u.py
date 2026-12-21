import os
import re
import time
from urllib.parse import quote
from bs4 import BeautifulSoup
from curl_cffi import requests as creq

# ================== الإعدادات (تم التوسيع ليشمل كل الأقسام والسنوات) ==================
BASE = "https://akwam.ss"
WORKER_BASE = "https://ak.gergesa06.workers.dev/?url="

# كل الأقسام الرئيسية
MOVIE_SECTIONS = ["عربي", "اجنبي", "هندي", "تركي", "اسيوي"]
SERIES_SECTIONS = ["عربي", "اجنبي", "هندي", "تركي", "اسيوي"]

# كل السنوات من 2028 لحد 1925
YEARS = list(range(2028, 1924, -1))

# عدد الصفحات لكل قسم/سنة (خليها 1 عشان الوقت، وزودها لو عايز محتوى أعمق)
MAX_PAGES = 1
# ====================================================================================
SECTION_SLUG = {
    "عربي": "arabic",
    "اجنبي": "foreign",
    "هندي": "indian",
    "تركي": "turkish",
    "اسيوي": "asian",
    "انمي": "anime",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "ar,en;q=0.9",
}


def fetch(url):
    try:
        r = creq.get(url, impersonate="chrome", headers=HEADERS, timeout=30)
        if r.status_code == 200:
            return r.text
        print(f"   ⚠️ كود {r.status_code}: {url}")
    except Exception as e:
        print(f"   ❌ فشل جلب {url}: {e}")
    return ""


def clean_text(t):
    return " ".join(t.split()).strip() if t else ""


def get_h1(html):
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    return clean_text(h1.get_text(" ", strip=True)) if h1 else ""


def extract_links(html, pattern):
    soup = BeautifulSoup(html, "html.parser")
    out = []
    seen = set()
    for a in soup.select("a[href]"):
        href = a["href"]
        if re.search(pattern, href):
            full = href if href.startswith("http") else BASE + href
            if full not in seen:
                seen.add(full)
                out.append((clean_text(a.get_text()), full))
    return out


def get_catalog_links(section_ar, year, kind):
    """kind: 'movies' or 'series'"""
    slug = SECTION_SLUG.get(section_ar, section_ar)
    pattern = r"/watch/\d+/\d+" if kind == "movies" else r"/series/\d+"
    all_links = []

    for page in range(1, MAX_PAGES + 1):
        urls_to_try = [
            f"{BASE}/{kind}?section={slug}&year={year}&page={page}",
            f"{BASE}/{kind}?category={slug}&year={year}&page={page}",
            f"{BASE}/{kind}?section={quote(section_ar)}&year={year}&page={page}",
        ]
        html = ""
        for u in urls_to_try:
            html = fetch(u)
            if html and re.search(pattern, html):
                break
        if not html:
            break

        links = extract_links(html, pattern)
        if not links:
            break

        all_links.extend(links)
        time.sleep(0.3)

    return all_links


def scrape_movie(movie_url, fallback_title):
    html = fetch(movie_url)
    title = get_h1(html) or fallback_title or "فيلم"
    return clean_text(title)


def scrape_series_episodes(series_url):
    """يرجع: (اسم المسلسل من h1, [(اسم الحلقة, رابطها), ...])"""
    html = fetch(series_url)
    if not html:
        return "", []

    main_title = get_h1(html)
    soup = BeautifulSoup(html, "html.parser")

    episodes = []
    seen_eps = set()

    # 1) حلقات الصفحة نفسها
    for a in soup.select("a[href]"):
        href = a["href"]
        if re.search(r"/episode/\d+", href):
            full = href if href.startswith("http") else BASE + href
            if full not in seen_eps:
                seen_eps.add(full)
                episodes.append((clean_text(a.get_text()), full))

    # 2) لو فيه أجزاء/مواسم تانية (روابط /series/ مختلفة)
    parts = []
    for a in soup.select("a[href]"):
        href = a["href"]
        if re.search(r"/series/\d+", href):
            full = href if href.startswith("http") else BASE + href
            if full.rstrip("/") != series_url.rstrip("/") and full not in parts:
                txt = clean_text(a.get_text())
                if "الموسم" in txt or "الجزء" in txt or "موسم" in txt:
                    parts.append(full)

    for part_url in parts[:5]:
        p_html = fetch(part_url)
        if not p_html:
            continue
        p_title = get_h1(p_html) or ""
        p_soup = BeautifulSoup(p_html, "html.parser")
        for a in p_soup.select("a[href]"):
            href = a["href"]
            if re.search(r"/episode/\d+", href):
                full = href if href.startswith("http") else BASE + href
                if full not in seen_eps:
                    seen_eps.add(full)
                    episodes.append((f"{p_title} - {clean_text(a.get_text())}", full))

    return main_title, episodes


def build_m3u(items, filename="akwam.m3u"):
    lines = ["#EXTM3U"]
    for title, group, watch_url in items:
        stream_url = WORKER_BASE + quote(watch_url, safe="")
        lines.append(f'#EXTINF:-1 tvg-name="{title}" group-title="{group}",{title}')
        lines.append(stream_url)
    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"✅ تم إنشاء {filename} بعدد {len(items)} عنصر")


def main():
    items = []
    seen_urls = set()

    # ---------- الأفلام ----------
    for section in MOVIE_SECTIONS:
        for year in YEARS:
            group = f"أفلام {section} {year}"
            print(f"🎬 جلب {group} ...")
            links = get_catalog_links(section, year, "movies")
            print(f"   لقينا {len(links)} فيلم")
            for fallback_title, movie_url in links:
                if movie_url in seen_urls:
                    continue
                seen_urls.add(movie_url)
                title = scrape_movie(movie_url, fallback_title)
                items.append((title, group, movie_url))
                time.sleep(0.2)

    # ---------- المسلسلات ----------
    for section in SERIES_SECTIONS:
        for year in YEARS:
            group = f"مسلسلات {section} {year}"
            print(f"📺 جلب {group} ...")
            links = get_catalog_links(section, year, "series")
            print(f"   لقينا {len(links)} مسلسل")
            for fallback_title, series_url in links:
                series_title, episodes = scrape_series_episodes(series_url)
                if not series_title:
                    series_title = fallback_title or "مسلسل"
                print(f"   - {series_title}: {len(episodes)} حلقة")
                for ep_title, ep_url in episodes:
                    if ep_url in seen_urls:
                        continue
                    seen_urls.add(ep_url)
                    # نجيب اسم الحلقة من h1 بتاع صفحة الحلقة
                    ep_html = fetch(ep_url)
                    ep_h1 = get_h1(ep_html)
                    if ep_h1:
                        full_title = ep_h1 if series_title in ep_h1 else f"{series_title} - {ep_h1}"
                    else:
                        full_title = f"{series_title} - {ep_title or 'حلقة'}"
                    items.append((clean_text(full_title), group, ep_url))
                    time.sleep(0.2)
                time.sleep(0.3)

    build_m3u(items)


if __name__ == "__main__":
    main()
