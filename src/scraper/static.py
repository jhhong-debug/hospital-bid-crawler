import time
import logging
import requests
import chardet
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse
from bs4 import BeautifulSoup

from src.scraper.base import BaseScraper

logger = logging.getLogger("crawler")


class StaticScraper(BaseScraper):
    def __init__(self, hospital_config, scraping_config, dedup_manager=None):
        super().__init__(hospital_config, scraping_config, dedup_manager)
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        })
        self.timeout = scraping_config.get("timeout_sec", 30)
        self.interval = scraping_config.get("request_interval_sec", 2)
        self.max_retries = scraping_config.get("max_retries", 2)
        self.pages_to_scan = scraping_config.get("pages_to_scan", 3)

    def scrape(self):
        all_articles = []
        base_url = self.hospital["url"]
        pagination = self.hospital.get("pagination", {})

        for page_idx in range(self.pages_to_scan):
            page_url = self._build_page_url(base_url, pagination, page_idx)
            logger.info(f"{self.name} | 크롤링 시작 | page={page_idx + 1}")

            html = self._fetch(page_url)
            if html is None:
                logger.warning(f"{self.name} | page={page_idx + 1} 가져오기 실패, 스킵")
                break

            articles = self._parse(html, base_url)
            if not articles:
                logger.info(f"{self.name} | page={page_idx + 1} 공고 0건, 탐색 중단")
                break

            all_articles.extend(articles)
            logger.info(f"{self.name} | page={page_idx + 1} 공고 {len(articles)}건 추출")

            # F-03: history 기반 early-stop
            if self.dedup and articles:
                all_seen = all(
                    self.dedup.is_seen(
                        a.get("hospital_name", ""),
                        a.get("title", ""),
                        a.get("posted_date", ""),
                    )
                    for a in articles
                )
                if all_seen:
                    logger.info(
                        f"{self.name} | page={page_idx + 1} 전체 공고 기수집, early-stop"
                    )
                    break

            if page_idx < self.pages_to_scan - 1:
                time.sleep(self.interval)

        return all_articles

    def _build_page_url(self, base_url, pagination, page_idx):
        if not pagination or page_idx == 0:
            return base_url

        pag_type = pagination.get("type", "offset")
        if pag_type == "offset":
            param = pagination.get("param", "article.offset")
            limit = pagination.get("limit", 10)
            offset = page_idx * limit

            parsed = urlparse(base_url)
            params = parse_qs(parsed.query)
            params[param] = [str(offset)]

            limit_param = pagination.get("limit_param")
            if limit_param:
                params[limit_param] = [str(limit)]

            new_query = urlencode(params, doseq=True)
            return urlunparse(parsed._replace(query=new_query))

        return base_url

    def _fetch(self, url):
        for attempt in range(1, self.max_retries + 2):
            try:
                response = self.session.get(url, timeout=self.timeout)
                response.raise_for_status()

                encoding = self.hospital.get("encoding", "auto")
                if encoding == "auto":
                    detected = chardet.detect(response.content)
                    response.encoding = detected.get("encoding", "utf-8")
                elif encoding != "auto":
                    response.encoding = encoding

                return response.text
            except requests.RequestException as e:
                if attempt <= self.max_retries:
                    logger.warning(
                        f"{self.name} | 요청 실패 (시도 {attempt}/{self.max_retries + 1}): {e}"
                    )
                    time.sleep(5)
                else:
                    logger.error(
                        f"{self.name} | 요청 최종 실패: {e}"
                    )
                    return None

    def _parse(self, html, base_url):
        soup = BeautifulSoup(html, "html.parser")
        selectors = self.hospital.get("selectors", {})
        list_selector = selectors.get("list", "table tbody tr")
        title_selector = selectors.get("title", "td:nth-child(2) a")
        date_selector = selectors.get("date", "td:nth-child(4)")
        link_selector = selectors.get("link", "td:nth-child(2) a")

        rows = soup.select(list_selector)
        articles = []

        for row in rows:
            try:
                title_el = row.select_one(title_selector)
                date_el = row.select_one(date_selector)
                link_el = row.select_one(link_selector)

                if not title_el:
                    continue

                title = title_el.get_text(strip=True)
                if not title:
                    continue

                posted_date = ""
                if date_el:
                    posted_date = date_el.get_text(strip=True).replace(".", "-")

                article_url = ""
                if link_el:
                    href = link_el.get("href", "")
                    if href:
                        if href.startswith("javascript:"):
                            onclick = link_el.get("onclick", "")
                            article_url = self._extract_url_from_onclick(
                                onclick, base_url
                            )
                        elif href.startswith("http"):
                            article_url = href
                        else:
                            article_url = urljoin(base_url, href)

                articles.append({
                    "hospital_name": self.name,
                    "title": title,
                    "posted_date": posted_date,
                    "deadline": "",
                    "url": article_url,
                })
            except Exception as e:
                logger.debug(f"{self.name} | 행 파싱 오류: {e}")
                continue

        return articles

    def _extract_url_from_onclick(self, onclick, base_url):
        if not onclick:
            return ""
        import re
        match = re.search(r"location\.href\s*=\s*['\"]([^'\"]+)['\"]", onclick)
        if match:
            return urljoin(base_url, match.group(1))
        match = re.search(r"fn_detail\(['\"]?(\d+)['\"]?\)", onclick)
        if match:
            return f"{base_url}?mode=view&articleNo={match.group(1)}"
        return ""
