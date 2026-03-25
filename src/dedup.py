import os
import hashlib
import tempfile


class DedupManager:
    def __init__(self, history_file="data/history.csv"):
        self.history_file = history_file
        self.seen = set()
        self._load_history()

    def _load_history(self):
        if not os.path.exists(self.history_file):
            return
        with open(self.history_file, "r", encoding="utf-8") as f:
            for line in f:
                key = line.strip()
                if key:
                    self.seen.add(key)

    def _make_key(self, hospital_name, title, posted_date):
        raw = f"{hospital_name}\x00{title}\x00{posted_date}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def is_seen(self, hospital_name, title, posted_date):
        key = self._make_key(hospital_name, title, posted_date)
        return key in self.seen

    def filter_new(self, articles):
        new_articles = []
        for article in articles:
            key = self._make_key(
                article.get("hospital_name", ""),
                article.get("title", ""),
                article.get("posted_date", ""),
            )
            if key not in self.seen:
                self.seen.add(key)
                new_articles.append(article)
        return new_articles

    def save(self):
        os.makedirs(os.path.dirname(self.history_file) or ".", exist_ok=True)

        tmp_fd, tmp_path = tempfile.mkstemp(
            dir=os.path.dirname(self.history_file) or ".",
            suffix=".tmp",
        )
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
                for key in sorted(self.seen):
                    f.write(key + "\n")
            os.replace(tmp_path, self.history_file)
        except Exception:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
