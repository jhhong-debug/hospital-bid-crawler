import os
import time
import hashlib
import json
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed

import yaml
import requests as req_lib
import chardet
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse
from flask import Flask, jsonify, request, send_from_directory
from supabase import create_client

app = Flask(__name__, static_folder="public")

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")


def get_supabase():
    return create_client(SUPABASE_URL, SUPABASE_KEY)


def load_config():
    config_path = os.path.join(os.path.dirname(__file__), "config.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def make_dedup_key(hospital_name, title, posted_date):
    raw = f"{hospital_name}\x00{title}\x00{posted_date}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def fetch_page(session, url, timeout_sec, encoding_setting):
    response = session.get(url, timeout=timeout_sec)
    response.raise_for_status()
    if encoding_setting == "auto":
        detected = chardet.detect(response.content)
        response.encoding = detected.get("encoding", "utf-8")
    else:
        response.encoding = encoding_setting
    return response.text


def parse_articles(html, hospital_name, selectors, base_url):
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.select(selectors.get("list", "table tbody tr"))
    articles = []
    for row in rows:
        title_el = row.select_one(selectors.get("title", "td:nth-child(2) a"))
        date_el = row.select_one(selectors.get("date", "td:nth-child(4)"))
        link_el = row.select_one(selectors.get("link", "td:nth-child(2) a"))
        if not title_el:
            continue
        title = title_el.get_text(strip=True)
        if not title:
            continue
        posted_date = date_el.get_text(strip=True).replace(".", "-") if date_el else ""
        article_url = ""
        if link_el:
            href = link_el.get("href", "")
            if href and not href.startswith("javascript:"):
                article_url = href if href.startswith("http") else urljoin(base_url, href)
        articles.append({
            "hospital_name": hospital_name,
            "title": title,
            "posted_date": posted_date,
            "url": article_url,
        })
    return articles


def build_page_url(base_url, pagination, page_idx):
    if not pagination or page_idx == 0:
        return base_url
    param = pagination.get("param", "article.offset")
    limit = pagination.get("limit", 10)
    offset = page_idx * limit
    parsed = urlparse(base_url)
    params = parse_qs(parsed.query)
    params[param] = [str(offset)]
    limit_param = pagination.get("limit_param")
    if limit_param:
        params[limit_param] = [str(limit)]
    return urlunparse(parsed._replace(query=urlencode(params, doseq=True)))


def scrape_hospital(hospital, scraping_config, existing_keys):
    name = hospital["name"]
    if not hospital.get("robots_allowed", True):
        return name, [], None

    session = req_lib.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    })
    timeout_sec = scraping_config.get("timeout_sec", 30)
    interval = scraping_config.get("request_interval_sec", 2)
    pages = scraping_config.get("pages_to_scan", 3)
    encoding = hospital.get("encoding", "auto")
    selectors = hospital.get("selectors", {})
    pagination = hospital.get("pagination", {})
    base_url = hospital["url"]
    all_articles = []

    try:
        for page_idx in range(pages):
            url = build_page_url(base_url, pagination, page_idx)
            html = fetch_page(session, url, timeout_sec, encoding)
            articles = parse_articles(html, name, selectors, base_url)
            if not articles:
                break
            all_articles.extend(articles)
            all_seen = all(
                make_dedup_key(a["hospital_name"], a["title"], a["posted_date"]) in existing_keys
                for a in articles
            )
            if all_seen:
                break
            if page_idx < pages - 1:
                time.sleep(interval)
        return name, all_articles, None
    except Exception as e:
        return name, [], str(e)


def run_crawl(trigger="manual"):
    start = time.time()
    config = load_config()
    keywords = config["keywords"]
    hospitals = config["hospitals"]
    scraping_config = config["scraping"]

    sb = get_supabase()

    result = sb.table("articles").select("dedup_key").execute()
    existing_keys = {row["dedup_key"] for row in (result.data or [])}

    all_articles = []
    success_count = 0
    fail_count = 0
    errors = []

    max_concurrent = scraping_config.get("max_concurrent", 3)
    with ThreadPoolExecutor(max_workers=max_concurrent) as executor:
        futures = {
            executor.submit(scrape_hospital, h, scraping_config, existing_keys): h["name"]
            for h in hospitals
        }
        for future in as_completed(futures):
            name, articles, error = future.result()
            if error:
                fail_count += 1
                errors.append(f"{name}: {error}")
            else:
                success_count += 1
                all_articles.extend(articles)

    matched = []
    for article in all_articles:
        for kw in keywords:
            if kw in article["title"]:
                article["matched_keyword"] = kw
                matched.append(article)
                break

    new_count = 0
    for article in matched:
        dedup_key = make_dedup_key(
            article["hospital_name"], article["title"], article["posted_date"]
        )
        if dedup_key not in existing_keys:
            try:
                sb.table("articles").insert({
                    "hospital_name": article["hospital_name"],
                    "title": article["title"],
                    "url": article.get("url", ""),
                    "posted_date": article.get("posted_date", ""),
                    "deadline": article.get("deadline", ""),
                    "matched_keyword": article.get("matched_keyword", ""),
                    "dedup_key": dedup_key,
                }).execute()
                new_count += 1
                existing_keys.add(dedup_key)
            except Exception:
                pass

    elapsed = round(time.time() - start, 1)

    sb.table("crawl_logs").insert({
        "trigger": trigger,
        "success_count": success_count,
        "fail_count": fail_count,
        "total_scraped": len(all_articles),
        "new_count": new_count,
        "elapsed_sec": elapsed,
        "error_detail": "; ".join(errors) if errors else None,
    }).execute()

    return {
        "success": True,
        "hospitals": len(hospitals),
        "success_count": success_count,
        "fail_count": fail_count,
        "total_scraped": len(all_articles),
        "keyword_matched": len(matched),
        "new_count": new_count,
        "elapsed_sec": elapsed,
        "errors": errors,
    }


# ─── Routes ───

@app.route("/")
def index():
    return send_from_directory("public", "index.html")


@app.route("/api/crawl", methods=["GET", "POST"])
def api_crawl():
    try:
        trigger = "cron" if request.method == "GET" else "manual"
        result = run_crawl(trigger)
        return jsonify(result)
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/articles")
def api_articles():
    try:
        sb = get_supabase()
        limit = request.args.get("limit", 50, type=int)
        offset = request.args.get("offset", 0, type=int)

        result = (
            sb.table("articles")
            .select("*")
            .order("collected_at", desc=True)
            .range(offset, offset + limit - 1)
            .execute()
        )
        count_result = (
            sb.table("articles")
            .select("*", count="exact")
            .execute()
        )
        return jsonify({
            "data": result.data or [],
            "total": count_result.count or 0,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/stats")
def api_stats():
    try:
        sb = get_supabase()

        articles_count = (
            sb.table("articles")
            .select("*", count="exact")
            .execute()
        )
        last_log = (
            sb.table("crawl_logs")
            .select("*")
            .order("ran_at", desc=True)
            .limit(1)
            .execute()
        )
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        today_articles = (
            sb.table("articles")
            .select("*", count="exact")
            .gte("collected_at", f"{today}T00:00:00Z")
            .execute()
        )

        config = load_config()

        return jsonify({
            "total_articles": articles_count.count or 0,
            "today_new": today_articles.count or 0,
            "hospitals": len(config.get("hospitals", [])),
            "last_run": last_log.data[0] if last_log.data else None,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    print("=" * 50)
    print("  병원 입찰공고 수집 시스템 (Render)")
    print("  http://localhost:5000")
    print("=" * 50)
    app.run(host="0.0.0.0", port=5000, debug=False)
