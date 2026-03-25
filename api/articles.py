import os
import json
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse
from supabase import create_client

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            sb = create_client(SUPABASE_URL, SUPABASE_KEY)
            params = parse_qs(urlparse(self.path).query)
            limit = int(params.get("limit", ["50"])[0])
            offset = int(params.get("offset", ["0"])[0])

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

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps({
                "data": result.data or [],
                "total": count_result.count or 0,
            }, ensure_ascii=False, default=str).encode("utf-8"))
        except Exception as e:
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
