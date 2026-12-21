import re
import time
from urllib.parse import quote
from playwright.sync_api import sync_playwright

BASE = "https://akwam.ss"
WORKER_BASE = "https://ak.gergesa06.workers.dev/?url="

SECTION_IDS = {"عربي": 29, "اجنبي": 30, "هندي": 31, "تركي": 32, "اسيوي": 33}
MOVIE_SECTIONS = ["عربي", "اجنبي", "هندي", "تركي", "اسيوي"]
SERIES_SECTIONS = ["عربي", "اجنبي", "هندي", "تركي", "اسيوي"]
YEARS = list(range(2026, 2025, -1))
MAX_PAGES = 1

def clean_text(t):
    return " ".join(t.split()).strip() if t else ""

def get_h1(page):
    try:
        return clean_text(page.locator("h1").first.inner_text(timeout=5000))
    except Exception:
        return ""

def wait_for_content(page, kind):
    """يستنى ظهور عناصر المحتوى بعد تحميل الجافاسكريبت"""
    selector = "div.entry-box" if kind == "movies" else "div.bg-primary2"
    try:
        page.wait_for_selector(selector, timeout=15000)
        time.sleep(1)
        return True
    except Exception:
        print(f"   ⚠️ لم تظهر عناصر {selector} خلال 15 ثانية")
        return False

def extract_links(page, patterns):
    """يستخرج الروابط بأكتر من نمط ممكن"""
    links = page.eval_on_selector_all(
        "a[href]",
        "els => els.map(e => ({href: e.href, text: (e.innerText || '').trim()}))"
    )
    out, seen = [], set()
    for item in links:
        href = item["href"]
        if any(re.search(p, href) for p in patterns) and href not in seen:
            seen.add(href)
            out.append((clean_text(item["text"]), href))
    return out

def get_catalog_links(page, section_ar, year, kind):
    sid = SECTION_IDS.get(section_ar)
    if not sid:
        return []

    url = f"{BASE}/{kind}?section={sid}&category=0&rating=0&year={year}"
    patterns = [r"/watch/\d+(?:/\d+)?", r"/movie/\d+"] if kind == "movies" else [r"/series/\d+"]
    all_links = []

    for p in range(1, MAX_PAGES + 1):
        page_url = f"{url}&page={p}" if p > 1 else url
        try:
            resp = page.goto(page_url, wait_until="domcontentloaded", timeout=40000)
            print(f"   🔎 {page_url} -> HTTP {resp.status if resp else 'N/A'}")
        except Exception as e:
            print(f"   ⚠️ فشل فتح {page_url}: {e}")
            continue

        if not wait_for_content(page, kind):
            continue

        links = extract_links(page, patterns)
        print(f"      روابط مستخرجة: {len(links)}")
        if not links:
            # طباعة أول 200 حرف من الـ HTML للتشخيص
            html_snippet = page.content()[:200]
            print(f"      HTML: {html_snippet}")
            break
        all_links.extend(links)

    return all_links
