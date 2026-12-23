"""Daemon Bot Telegram Interaktif (Long-Polling ringan berbasis httpx untuk Mini Gateway)."""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import session_scope
from app.services.telegram_service import TelegramService

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


class TelegramBotWorker:
    """Polling ringan getUpdates tanpa beban RAM tinggi (ramah Mini Gateway 4 GB)."""

    def __init__(self, bot_token: str) -> None:
        self.bot_token = bot_token.strip()
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}"
        self.offset = 0

    def run_forever(self) -> None:
        if not self.bot_token:
            logging.error("TELEGRAM_BOT_TOKEN kosong. Bot tidak dijalankan.")
            return

        logging.info("SynchTech Telegram Bot aktif (long-polling)...")
        with httpx.Client(timeout=35.0) as client:
            while True:
                try:
                    res = client.get(
                        f"{self.base_url}/getUpdates",
                        params={"offset": self.offset, "timeout": 25},
                    )
                    res.raise_for_status()
                    updates = res.json().get("result", [])
                    for upd in updates:
                        self.offset = int(upd["update_id"]) + 1
                        message = upd.get("message") or {}
                        chat_id = str((message.get("chat") or {}).get("id", ""))
                        text = str(message.get("text") or "")
                        if not chat_id or not text:
                            continue
                        with session_scope() as db:
                            svc = TelegramService(db, http_client=client)
                            reply = svc.handle_command(chat_id, text)
                            svc.send_message(chat_id, reply)
                except Exception as exc:
                    logging.error("Telegram polling error (retry 5s): %s", exc)
                    time.sleep(5)


if __name__ == "__main__":
    TelegramBotWorker(settings.TELEGRAM_BOT_TOKEN).run_forever()
