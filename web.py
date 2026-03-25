import os
import csv
import glob
import subprocess
import sys
from datetime import datetime
from flask import Flask, render_template_string, jsonify

app = Flask(__name__)

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
LOGS_DIR = os.path.join(PROJECT_ROOT, "logs")
HISTORY_FILE = os.path.join(PROJECT_ROOT, "data", "history.csv")

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>병원 입찰공고 수집 시스템</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Segoe UI', -apple-system, sans-serif; background: #f0f2f5; color: #1a1a2e; }

        .header {
            background: linear-gradient(135deg, #0f3460, #16213e);
            color: white; padding: 24px 40px;
            display: flex; justify-content: space-between; align-items: center;
        }
        .header h1 { font-size: 22px; font-weight: 600; }
        .header .sub { font-size: 13px; opacity: 0.7; margin-top: 4px; }

        .actions { display: flex; gap: 12px; align-items: center; }
        .btn {
            padding: 10px 20px; border: none; border-radius: 8px;
            font-size: 14px; font-weight: 600; cursor: pointer; transition: all 0.2s;
        }
        .btn-primary { background: #e94560; color: white; }
        .btn-primary:hover { background: #c73e54; transform: translateY(-1px); }
        .btn-primary:disabled { background: #888; cursor: not-allowed; transform: none; }
        .btn-secondary { background: rgba(255,255,255,0.15); color: white; }
        .btn-secondary:hover { background: rgba(255,255,255,0.25); }

        .container { max-width: 1200px; margin: 0 auto; padding: 24px; }

        .stats {
            display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px; margin-bottom: 24px;
        }
        .stat-card {
            background: white; border-radius: 12px; padding: 20px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.08);
        }
        .stat-card .label { font-size: 13px; color: #666; margin-bottom: 6px; }
        .stat-card .value { font-size: 28px; font-weight: 700; color: #0f3460; }
        .stat-card .value.accent { color: #e94560; }

        .section {
            background: white; border-radius: 12px; padding: 24px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.08); margin-bottom: 24px;
        }
        .section h2 { font-size: 18px; margin-bottom: 16px; color: #16213e; }

        table { width: 100%; border-collapse: collapse; }
        th { background: #f8f9fa; padding: 12px 16px; text-align: left; font-size: 13px;
             color: #666; font-weight: 600; border-bottom: 2px solid #e9ecef; }
        td { padding: 12px 16px; border-bottom: 1px solid #f0f0f0; font-size: 14px; }
        tr:hover { background: #f8f9ff; }

        .tag {
            display: inline-block; padding: 3px 10px; border-radius: 12px;
            font-size: 12px; font-weight: 600;
        }
        .tag-keyword { background: #fff3e0; color: #e65100; }
        .tag-hospital { background: #e3f2fd; color: #1565c0; }

        a.link { color: #1976d2; text-decoration: none; }
        a.link:hover { text-decoration: underline; }

        .empty { text-align: center; padding: 40px; color: #999; }

        .log-box {
            background: #1a1a2e; color: #a0e7a0; border-radius: 8px;
            padding: 16px; font-family: 'Consolas', monospace; font-size: 13px;
            max-height: 300px; overflow-y: auto; white-space: pre-wrap;
        }

        .spinner { display: none; width: 18px; height: 18px; border: 3px solid rgba(255,255,255,0.3);
            border-top-color: white; border-radius: 50%; animation: spin 0.8s linear infinite; }
        @keyframes spin { to { transform: rotate(360deg); } }

        .toast {
            position: fixed; bottom: 24px; right: 24px; background: #16213e; color: white;
            padding: 14px 24px; border-radius: 10px; font-size: 14px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.2); display: none; z-index: 100;
        }
    </style>
</head>
<body>
    <div class="header">
        <div>
            <h1>병원 입찰공고 수집 시스템</h1>
            <div class="sub">간병 키워드 기반 자동 크롤링 | 주 2회 (화/금 14시)</div>
        </div>
        <div class="actions">
            <button class="btn btn-secondary" onclick="location.reload()">새로고침</button>
            <button class="btn btn-primary" id="crawlBtn" onclick="runCrawl()">
                <span id="crawlText">수동 크롤링 실행</span>
                <span class="spinner" id="crawlSpinner"></span>
            </button>
        </div>
    </div>

    <div class="container">
        <div class="stats">
            <div class="stat-card">
                <div class="label">대상 병원</div>
                <div class="value">{{ stats.hospitals }}곳</div>
            </div>
            <div class="stat-card">
                <div class="label">전체 수집 공고</div>
                <div class="value">{{ stats.total_history }}건</div>
            </div>
            <div class="stat-card">
                <div class="label">오늘 신규</div>
                <div class="value accent">{{ stats.today_new }}건</div>
            </div>
            <div class="stat-card">
                <div class="label">마지막 실행</div>
                <div class="value" style="font-size:16px;">{{ stats.last_run }}</div>
            </div>
        </div>

        <div class="section">
            <h2>최근 수집 결과</h2>
            {% if results %}
            <table>
                <thead>
                    <tr>
                        <th>기관명</th>
                        <th>공고 제목</th>
                        <th>등록일</th>
                        <th>키워드</th>
                        <th>수집일시</th>
                    </tr>
                </thead>
                <tbody>
                {% for r in results %}
                    <tr>
                        <td><span class="tag tag-hospital">{{ r.hospital_name }}</span></td>
                        <td>
                            {% if r.url %}
                            <a class="link" href="{{ r.url }}" target="_blank">{{ r.title }}</a>
                            {% else %}
                            {{ r.title }}
                            {% endif %}
                        </td>
                        <td>{{ r.posted_date }}</td>
                        <td><span class="tag tag-keyword">{{ r.matched_keyword }}</span></td>
                        <td>{{ r.collected_at[:16] if r.collected_at else '' }}</td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
            {% else %}
            <div class="empty">수집된 결과가 없습니다. 크롤링을 실행해주세요.</div>
            {% endif %}
        </div>

        <div class="section">
            <h2>전체 수집 이력</h2>
            {% if history %}
            <table>
                <thead>
                    <tr>
                        <th>기관명</th>
                        <th>공고 제목</th>
                        <th>등록일</th>
                    </tr>
                </thead>
                <tbody>
                {% for h in history[-30:]|reverse %}
                    <tr>
                        <td><span class="tag tag-hospital">{{ h[0] }}</span></td>
                        <td>{{ h[1] }}</td>
                        <td>{{ h[2] }}</td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
            {% if history|length > 30 %}
            <div style="text-align:center; padding:12px; color:#999; font-size:13px;">
                최근 30건만 표시 (전체 {{ history|length }}건)
            </div>
            {% endif %}
            {% else %}
            <div class="empty">수집 이력이 없습니다.</div>
            {% endif %}
        </div>

        <div class="section">
            <h2>최근 로그</h2>
            <div class="log-box" id="logBox">{{ log_content or '로그 파일이 없습니다.' }}</div>
        </div>
    </div>

    <div class="toast" id="toast"></div>

    <script>
        function showToast(msg) {
            const t = document.getElementById('toast');
            t.textContent = msg;
            t.style.display = 'block';
            setTimeout(() => t.style.display = 'none', 3000);
        }

        async function runCrawl() {
            const btn = document.getElementById('crawlBtn');
            const text = document.getElementById('crawlText');
            const spinner = document.getElementById('crawlSpinner');

            btn.disabled = true;
            text.textContent = '크롤링 중...';
            spinner.style.display = 'inline-block';

            try {
                const res = await fetch('/api/crawl', { method: 'POST' });
                const data = await res.json();
                if (data.success) {
                    showToast('크롤링 완료! ' + data.new_count + '건 신규 수집');
                    setTimeout(() => location.reload(), 1500);
                } else {
                    showToast('오류: ' + data.error);
                }
            } catch (e) {
                showToast('요청 실패: ' + e.message);
            } finally {
                btn.disabled = false;
                text.textContent = '수동 크롤링 실행';
                spinner.style.display = 'none';
            }
        }
    </script>
</body>
</html>
"""


def read_csv_results():
    results = []
    csv_files = sorted(glob.glob(os.path.join(OUTPUT_DIR, "results_*.csv")), reverse=True)
    for csv_file in csv_files[:5]:
        try:
            with open(csv_file, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    results.append(row)
        except Exception:
            continue
    return results


def read_history():
    history = []
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                reader = csv.reader(f)
                for row in reader:
                    if len(row) >= 3:
                        history.append(row)
        except Exception:
            pass
    return history


def read_latest_log():
    log_files = sorted(glob.glob(os.path.join(LOGS_DIR, "crawler_*.log")), reverse=True)
    if not log_files:
        return ""
    try:
        with open(log_files[0], "r", encoding="utf-8") as f:
            lines = f.readlines()
            return "".join(lines[-50:])
    except Exception:
        return ""


def get_stats():
    import yaml
    config_path = os.path.join(PROJECT_ROOT, "config.yaml")
    hospital_count = 0
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
            hospital_count = len(config.get("hospitals", []))
    except Exception:
        pass

    history = read_history()
    today = datetime.now().strftime("%Y-%m-%d")
    today_results = read_csv_results()
    today_new = len([r for r in today_results if r.get("collected_at", "").startswith(today)])

    log_files = sorted(glob.glob(os.path.join(LOGS_DIR, "crawler_*.log")), reverse=True)
    last_run = "없음"
    if log_files:
        fname = os.path.basename(log_files[0])
        last_run = fname.replace("crawler_", "").replace(".log", "")

    return {
        "hospitals": hospital_count,
        "total_history": len(history),
        "today_new": today_new,
        "last_run": last_run,
    }


@app.route("/")
def index():
    results = read_csv_results()
    history = read_history()
    log_content = read_latest_log()
    stats = get_stats()
    return render_template_string(
        HTML_TEMPLATE,
        results=results,
        history=history,
        log_content=log_content,
        stats=stats,
    )


@app.route("/api/crawl", methods=["POST"])
def api_crawl():
    try:
        python_exe = sys.executable
        result = subprocess.run(
            [python_exe, os.path.join(PROJECT_ROOT, "main.py")],
            capture_output=True,
            text=True,
            timeout=300,
            cwd=PROJECT_ROOT,
        )
        # 신규 공고 수 파싱
        new_count = 0
        for line in result.stdout.split("\n"):
            if "신규 공고" in line or "신규" in line:
                import re
                match = re.search(r"(\d+)건", line)
                if match:
                    new_count = int(match.group(1))

        return jsonify({"success": True, "new_count": new_count, "output": result.stdout[-500:]})
    except subprocess.TimeoutExpired:
        return jsonify({"success": False, "error": "크롤링 시간 초과 (5분)"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


if __name__ == "__main__":
    print("=" * 50)
    print("  병원 입찰공고 수집 시스템 웹 대시보드")
    print("  http://localhost:5000 에서 확인하세요")
    print("=" * 50)
    app.run(host="0.0.0.0", port=5000, debug=False)
