import os
import yaml
from dotenv import load_dotenv


def load_config(config_path="config.yaml"):
    load_dotenv()

    if not os.path.exists(config_path):
        raise FileNotFoundError(f"설정 파일을 찾을 수 없습니다: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    if not config:
        raise ValueError(f"설정 파일이 비어 있습니다: {config_path}")

    required_keys = ["keywords", "scraping", "hospitals"]
    for key in required_keys:
        if key not in config:
            raise ValueError(f"설정 파일에 필수 항목이 없습니다: {key}")

    if not config["hospitals"]:
        raise ValueError("hospitals 목록이 비어 있습니다")

    if not config["keywords"]:
        raise ValueError("keywords 목록이 비어 있습니다")

    # 환경 변수 치환
    notification = config.get("notification", {})
    if notification.get("slack_webhook_url", "").startswith("${"):
        env_var = notification["slack_webhook_url"].strip("${}")
        notification["slack_webhook_url"] = os.getenv(env_var, "")

    return config
