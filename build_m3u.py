import re
import time
from urllib.parse import quote
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

BASE = "https://akwam.ss"
WORKER_BASE = "https://ak.gergesa06.workers.dev/?url="

SECTION_IDS = {"عربي": 29, "اجنبي": 30, "هندي": 31, "تركي": 32, "اسيوي": 33}
MOVIE_SECTIONS = ["عربي", "اجنبي", "هندي", "تركي", "اسيوي"]
SERIES_SECTIONS = ["عربي", "اجنبي", "هندي", "تركي", "اسيوي"]
YEARS = list(range(2028, 1924, -1))
MAX_PAGES = 1


def clean_text(t):
    return " ".join(t.split()).strip() if t else ""


def get_h1(page):
    try:
        return clean_text(page.locator("h1").first.inner_text(timeout=5000))
    except Exception:
        return ""


def extract_links(page, pattern):
    links = page.eval_on_selector_all(
        "a[href]",
        "els => els.map(e => ({href: e.href, text: (e.innerText || '').trim()}))"
    )
    out, seen = [], set()
    for item in links:
        href = item["href"]
        if re.search(pattern, href) and href not in seen:
            seen.add(href)
            out.append((clean_text(item["text"]), href))
    return out


def get_catalog_links(page, section_ar, year, kind):
    sid = SECTION_IDS.get(section_ar)
    if not sid:
        return []

    url = f"{BASE}/{kind}?section={sid}&category=0&rating=0&year={year}"
    pattern = r"/watch/\d+/\d+" if kind == "movies" else r"/series/\d+"
    all_links = []

    for p in range(1, MAX_PAGES + 1):
        page_url = f"{url}&page={p}" if p > 1 else url
        try:
            resp = page.goto(page_url, wait_until="networkidle", timeout=40000)
            status = resp.status if resp else "N/A"
            print(f"   🔎 {page_url} -> HTTP {status}")
            time.sleep(1)
        except Exception as e:
            print(f"   ⚠️ فشل فتح {page_url}: {e}")
            continue

        links = extract_links(page, pattern)
        print(f"      روابط مستخرجة: {len(links)}")
        if not links:
            # طباعة جزء من الصفحة للتشخيص
            try:
                content_len = len(page.content())
                print(f"      طول الصفحة: {content_len} حرف")
                title = page.title()
                print(f"      عنوان الصفحة: {title}")
            except Exception:
                pass
            break
        all_links.extend(links)
        time.sleep(0.3)

    return all_links


def scrape_movie(page, movie_url, fallback_title):
    try:
        page.goto(movie_url, wait_until="domcontentloaded", timeout=30000)
        time.sleep(0.5)
        title = get_h1(page) or fallback_title or "فيلم"
    except Exception:
        title = fallback_title or "فيلم"
    return clean_text(title)


def scrape_series_episodes(page, series_url):
    try:
        page.goto(series_url, wait_until="networkidle", timeout=40000)
        time.sleep(1)
    except Exception as e:
        print(f"   ⚠️ فشل فتح المسلسل {series_url}: {e}")
        return "", []

    main_title = get_h1(page)
    episodes, seen_eps = [], set()

    for ep_title, ep_url in extract_links(page, r"/episode/\d+"):
        if ep_url not in seen_eps:
            seen_eps.add(ep_url)
            episodes.append((ep_title, ep_url))

    # أجزاء/مواسم أخرى
    all_hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
    parts = [h for h in all_hrefs
             if re.search(r"/series/\d+", h) and h.rstrip("/") != series_url.rstrip("/")]
    parts = list(dict.fromkeys(parts))[:5]

    for part_url in parts:
        try:
            page.goto(part_url, wait_until="networkidle", timeout=30000)
            time.sleep(1)
            p_title = get_h1(page) or ""
            for ep_title, ep_url in extract_links(page, r"/episode/\d+"):
                if ep_url not in seen_eps:
                    seen_eps.add(ep_url)
                    episodes.append((f"{p_title} - {ep_title}".strip(" -"), ep_url))
        except Exception:
            continue

    return main_title, episodes


def build_m3u(items, filename="akwam.m3u"):
    lines = ["#EXTM3U"]
    for title, group, watch_url in items:
        stream = WORKER_BASE + quote(watch_url, safe="")
        lines.append(f'#EXTINF:-1 tvg-name="{title}" group-title="{group}",{title}')
        lines.append(stream)
    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"✅ تم إنشاء {filename} بعدد {len(items)} عنصر")


def main():
    items, seen_urls = [], set()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        # الأفلام
        for section in MOVIE_SECTIONS:
            for year in YEARS:
                group = f"أفلام {section} {year}"
                print(f"🎬 جلب {group} ...")
                links = get_catalog_links(page, section, year, "movies")
                print(f"   لقينا {len(links)} فيلم")
                for fallback_title, movie_url in links:
                    if movie_url in seen_urls:
                        continue
                    seen_urls.add(movie_url)
                    title = scrape_movie(page, movie_url, fallback_title)
                    items.append((title, group, movie_url))
                    time.sleep(0.2)

        # المسلسلات
        for section in SERIES_SECTIONS:
            for year in YEARS:
                group = f"مسلسلات {section} {year}"
                print(f"📺 جلب {group} ...")
                links = get_catalog_links(page, section, year, "series")
                print(f"   لقينا {len(links)} مسلسل")
                for fallback_title, series_url in links:
                    series_title, episodes = scrape_series_episodes(page, series_url)
                    if not series_title:
                        series_title = fallback_title or "مسلسل"
                    print(f"   - {series_title}: {len(episodes)} حلقة")
                    for ep_title, ep_url in episodes:
                        if ep_url in seen_urls:
                            continue
                        seen_urls.add(ep_url)
                        ep_h1 = ""
                        try:
                            page.goto(ep_url, wait_until="domcontentloaded", timeout=20000)
                            time.sleep(0.3)
                            ep_h1 = get_h1(page)
                        except Exception:
                            pass
                        full_title = (ep_h1 if ep_h1 and series_title in ep_h1
                                      else f"{series_title} - {ep_h1 or ep_title or 'حلقة'}")
                        items.append((clean_text(full_title), group, ep_url))
                        time.sleep(0.2)
                    time.sleep(0.3)

        browser.close()

    build_m3u(items)


if __name__ == "__main__":
    main()
