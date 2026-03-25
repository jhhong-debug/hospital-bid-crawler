"""Render Cron Job 진입점 — 스케줄에 의해 실행됨"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from app import run_crawl


def main():
    print("=" * 50)
    print("  [CRON] 병원 입찰공고 자동 크롤링 시작")
    print("=" * 50)

    result = run_crawl(trigger="cron")

    print(f"  대상 병원: {result['hospitals']}곳")
    print(f"  성공: {result['success_count']}곳")
    print(f"  실패: {result['fail_count']}곳")
    print(f"  전체 추출: {result['total_scraped']}건")
    print(f"  키워드 매칭: {result['keyword_matched']}건")
    print(f"  신규 저장: {result['new_count']}건")
    print(f"  소요 시간: {result['elapsed_sec']}초")

    if result["errors"]:
        print(f"  오류: {', '.join(result['errors'])}")

    print("=" * 50)
    print("  [CRON] 완료")
    print("=" * 50)


if __name__ == "__main__":
    main()
