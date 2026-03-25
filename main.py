import os
import sys
import time
import logging
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

from src.config_loader import load_config
from src.logger import setup_logger
from src.scraper.static import StaticScraper
from src.filter import filter_by_keywords
from src.dedup import DedupManager
from src.output.csv_writer import save_results
from src.output.notifier import send_notification


def create_scraper(hospital_config, scraping_config, dedup_manager=None):
    scraper_type = hospital_config.get("type", "static")
    if scraper_type == "static":
        return StaticScraper(hospital_config, scraping_config, dedup_manager)
    else:
        raise ValueError(f"지원하지 않는 크롤러 타입: {scraper_type}")


def scrape_hospital(hospital_config, scraping_config, logger, dedup_manager=None):
    name = hospital_config["name"]
    if not hospital_config.get("robots_allowed", True):
        logger.info(f"{name} | robots.txt 차단으로 스킵")
        return name, [], None

    try:
        scraper = create_scraper(hospital_config, scraping_config, dedup_manager)
        articles = scraper.scrape()
        return name, articles, None
    except Exception as e:
        logger.error(f"{name} | 크롤링 실패: {e}")
        return name, [], str(e)


def main():
    start_time = time.time()

    # 프로젝트 루트로 작업 디렉토리 변경
    project_root = os.path.dirname(os.path.abspath(__file__))
    os.chdir(project_root)

    logger = setup_logger()
    logger.info("=" * 60)
    logger.info("병원 입찰공고 자동 수집 시스템 시작")
    logger.info("=" * 60)

    try:
        config = load_config()
    except Exception as e:
        logger.error(f"설정 파일 로드 실패: {e}")
        sys.exit(1)

    keywords = config["keywords"]
    scraping_config = config["scraping"]
    hospitals = config["hospitals"]
    output_dir = config.get("output", {}).get("directory", "./output")
    history_file = config.get("output", {}).get("history_file", "./data/history.csv")

    logger.info(f"대상 병원: {len(hospitals)}곳")
    logger.info(f"검색 키워드: {', '.join(keywords)}")

    # 중복 관리자 초기화
    dedup = DedupManager(history_file)
    logger.info(f"수집 이력 로드: {len(dedup.seen)}건")

    # 크롤링 실행
    all_articles = []
    success_count = 0
    fail_count = 0
    failed_hospitals = []

    max_concurrent = scraping_config.get("max_concurrent", 3)

    with ThreadPoolExecutor(max_workers=max_concurrent) as executor:
        futures = {}
        for hospital in hospitals:
            future = executor.submit(
                scrape_hospital, hospital, scraping_config, logger, dedup
            )
            futures[future] = hospital["name"]

        for future in as_completed(futures):
            name, articles, error = future.result()
            if error:
                fail_count += 1
                failed_hospitals.append(name)
            else:
                success_count += 1
                all_articles.extend(articles)

    total_scraped = len(all_articles)
    logger.info(f"전체 크롤링 완료: {total_scraped}건 추출")

    # 키워드 필터링
    matched_articles = filter_by_keywords(all_articles, keywords)
    logger.info(f"키워드 매칭: {len(matched_articles)}건")

    # 중복 제거
    new_articles = dedup.filter_new(matched_articles)
    logger.info(f"신규 공고: {len(new_articles)}건")

    # CSV 저장
    if new_articles:
        filepath = save_results(new_articles, output_dir)
        logger.info(f"결과 저장: {filepath}")

    # 알림 발송 (F-14~F-17)
    notification_config = config.get("notification", {})
    if new_articles:
        send_notification(new_articles, notification_config, failed_hospitals, logger)

    # history 저장 (atomic write)
    dedup.save()

    # 실행 요약
    elapsed = time.time() - start_time
    logger.info("=" * 60)
    logger.info("실행 요약")
    logger.info(f"  대상 병원: {len(hospitals)}곳")
    logger.info(f"  성공: {success_count}곳")
    logger.info(f"  실패: {fail_count}곳")
    if failed_hospitals:
        logger.info(f"  실패 목록: {', '.join(failed_hospitals)}")
    logger.info(f"  전체 추출: {total_scraped}건")
    logger.info(f"  키워드 매칭: {len(matched_articles)}건")
    logger.info(f"  신규 공고: {len(new_articles)}건")
    logger.info(f"  소요 시간: {elapsed:.1f}초")
    logger.info("=" * 60)

    return new_articles


if __name__ == "__main__":
    main()
