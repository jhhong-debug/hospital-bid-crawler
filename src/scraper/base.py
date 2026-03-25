from abc import ABC, abstractmethod


class BaseScraper(ABC):
    def __init__(self, hospital_config, scraping_config, dedup_manager=None):
        self.hospital = hospital_config
        self.config = scraping_config
        self.name = hospital_config["name"]
        self.dedup = dedup_manager

    @abstractmethod
    def scrape(self):
        """공고 목록을 크롤링하여 리스트로 반환"""
        pass
