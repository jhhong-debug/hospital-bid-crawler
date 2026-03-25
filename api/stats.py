import os
import json
from http.server import BaseHTTPRequestHandler
from supabase import create_client

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            sb = create_client(SUPABASE_URL, SUPABASE_KEY)

            # 전체 공고 수
            articles_count = (
                sb.table("articles")
                .select("*", count="exact")
                .execute()
            )

            # 최근 크롤링 로그
            last_log = (
                sb.table("crawl_logs")
                .select("*")
                .order("ran_at", desc=True)
                .limit(1)
                .execute()
            )

            # 오늘 신규
            from datetime import datetime, timezone
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            today_articles = (
                sb.table("articles")
                .select("*", count="exact")
                .gte("collected_at", f"{today}T00:00:00Z")
                .execute()
            )

            last_run = last_log.data[0] if last_log.data else None

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps({
                "total_articles": articles_count.count or 0,
                "today_new": today_articles.count or 0,
                "hospitals": 2,
                "last_run": last_run,
            }, ensure_ascii=False, default=str).encode("utf-8"))
        except Exception as e:
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
