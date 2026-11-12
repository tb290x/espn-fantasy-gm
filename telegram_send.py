"""Secure Telegram delivery for Fantasy GM reports.

Only reads credentials from GitHub Actions Secrets environment variables.
Never prints bot token, chat ID or Telegram response bodies.
"""
import argparse
import os
from pathlib import Path
import sys

import requests


def send_message(text, token, chat_id):
    if not token or not chat_id:
        raise ValueError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID")
    if not text or len(text)>4096:
        raise ValueError("Telegram message must contain 1 to 4096 characters")
    url=f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        resp=requests.post(
            url,
            json={"chat_id":chat_id,"text":text,"disable_web_page_preview":True},
            timeout=20,
        )
    except requests.RequestException:
        raise RuntimeError("Telegram network request failed") from None
    if not resp.ok:
        # Never echo the API response: it may contain account metadata.
        raise RuntimeError(f"Telegram API rejected message (HTTP {resp.status_code}); "
                           "verify your bot is started and both GitHub secrets are correct.")
    try:
        if resp.json().get("ok") is not True:
            raise RuntimeError("Telegram API did not confirm delivery")
    except ValueError:
        raise RuntimeError("Telegram returned an unexpected response") from None
    return True


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--test",action="store_true")
    p.add_argument("--file",default="output/telegram_report.txt")
    args=p.parse_args()
    if args.test:
        text="✅ Fantasy GM Telegram connection confirmed. Daily ESPN reports are configured for 7 AM, 12 PM and 5 PM Central."
    else:
        path=Path(args.file)
        if not path.is_file():
            raise SystemExit("Report missing; no Telegram message sent.")
        text=path.read_text(encoding="utf-8")
    try:
        send_message(text,os.getenv("TELEGRAM_BOT_TOKEN"),os.getenv("TELEGRAM_CHAT_ID"))
    except (ValueError,RuntimeError) as exc:
        print(f"Telegram delivery failed: {exc}",file=sys.stderr)
        return 1
    print(f"Telegram {'connection test' if args.test else 'report'} delivered successfully.")
    return 0


if __name__=="__main__":
    sys.exit(main())
