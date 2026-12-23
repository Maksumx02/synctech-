"""Daemon Scheduler WIB (Asia/Jakarta): Pengingat H-3, Tutup Buku 21:00, Backup 13:00/21:30/22:00."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import session_scope
from app.services.scheduler_service import SchedulerService

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def run_named_job(job_name: str) -> None:
    with session_scope() as db:
        svc = SchedulerService(db)
        if job_name == "reminders":
            names = svc.run_recurring_expense_reminder_job()
            logging.info("Pengingat H-3 selesai: %s", names)
        elif job_name == "closing":
            log = svc.run_daily_closing_job()
            logging.info("Tutup Buku Harian selesai: %s (net=%s)", log.closing_date, log.net_profit)
        elif job_name == "backup-local":
            ok, out = svc.run_local_snapshot_job()
            logging.info("Snapshot lokal ok=%s out=%s", ok, out)
        elif job_name == "backup-offsite":
            ok, out = svc.run_offsite_backup_job()
            logging.info("Backup off-site AES-256 ok=%s out=%s", ok, out)
        else:
            raise ValueError(f"Job tidak dikenal: {job_name}")


def run_daemon() -> None:
    tz = ZoneInfo(settings.TIMEZONE)
    local_times = set(settings.backup_local_time_list)  # default {"13:00", "21:30"}
    closing_time = f"{settings.DAILY_CLOSING_HOUR:02d}:00"  # default "21:00"
    offsite_time = settings.BACKUP_OFFSITE_TIME.strip()  # default "22:00"
    executed_keys: set[str] = set()

    logging.info(
        "SynchTech Scheduler aktif (%s): reminders=08:00, closing=%s, local=%s, offsite=%s",
        settings.TIMEZONE,
        closing_time,
        sorted(local_times),
        offsite_time,
    )

    while True:
        now = datetime.now(tz)
        date_str = now.strftime("%Y-%m-%d")
        hhmm = now.strftime("%H:%M")

        schedule_map: list[tuple[str, str]] = [
            ("08:00", "reminders"),
            (closing_time, "closing"),
            (offsite_time, "backup-offsite"),
        ]
        for t_str in local_times:
            schedule_map.append((t_str, "backup-local"))

        for target_hhmm, job_name in schedule_map:
            key = f"{date_str}:{target_hhmm}:{job_name}"
            if hhmm == target_hhmm and key not in executed_keys:
                executed_keys.add(key)
                try:
                    run_named_job(job_name)
                except Exception as exc:
                    logging.error("Job %s gagal: %s", job_name, exc)

        # Jaga ukuran set memori tetap kecil
        if len(executed_keys) > 64:
            executed_keys = {k for k in executed_keys if k.startswith(date_str)}

        time.sleep(20)


def main() -> None:
    parser = argparse.ArgumentParser(description="Scheduler operasional & backup SynchTech.")
    parser.add_argument(
        "--run-now",
        choices=["reminders", "closing", "backup-local", "backup-offsite"],
        default=None,
        help="Eksekusi satu job segera lalu keluar.",
    )
    args = parser.parse_args()
    if args.run_now:
        run_named_job(args.run_now)
    else:
        run_daemon()


if __name__ == "__main__":
    main()
