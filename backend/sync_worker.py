"""Daemon Sinkronisasi 2-Arah PC Server <-> Mini Gateway (Blueprint Final v2.0 Sec 7.2).

Berjalan kontinu setiap 15 detik selama PC Utama online, dilengkapi error handling
agar daemon tidak mati, serta menerapkan urutan sinkronisasi parent-before-child idempoten.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


class HybridSyncManager:
    def __init__(
        self,
        pc_api_url: str,
        gw_api_url: str,
        sync_secret: str,
        *,
        interval_seconds: int = 15,
    ):
        self.pc_url = pc_api_url.rstrip("/")  # http://192.168.1.10:8000
        self.gw_url = gw_api_url.rstrip("/")  # http://127.0.0.1:8000
        self.headers = {"X-Sync-Token": sync_secret}
        self.interval_seconds = interval_seconds
        self.pc_online = False

    async def cek_kesehatan_pc_utama(self, client: httpx.AsyncClient) -> bool:
        try:
            res = await client.get(f"{self.pc_url}/api/health", timeout=2.5)
            return res.status_code == 200
        except Exception:
            return False

    async def sinkronisasi_dua_arah(self, client: httpx.AsyncClient) -> dict[str, int]:
        stats = {"pushed": 0, "marked": 0, "pulled": 0}
        try:
            # 1. Ambil seluruh mutasi pending di Mini Gateway (parent-before-child)
            pending_res = await client.get(
                f"{self.gw_url}/api/internal/sync/pending",
                headers=self.headers,
            )
            pending_res.raise_for_status()
            pending_data = pending_res.json()

            if pending_data.get("records"):
                push_res = await client.post(
                    f"{self.pc_url}/api/internal/sync/apply",
                    json=pending_data,
                    headers=self.headers,
                )
                push_res.raise_for_status()
                stats["pushed"] = int(push_res.json().get("applied", 0))

                mark_res = await client.post(
                    f"{self.gw_url}/api/internal/sync/mark-synced",
                    json={"ids": pending_data.get("record_ids", [])},
                    headers=self.headers,
                )
                mark_res.raise_for_status()
                stats["marked"] = int(mark_res.json().get("marked", 0))

            # 2. Ambil delta terbaru dari PC Utama -> terapkan ke Mini Gateway
            ts_res = await client.get(
                f"{self.gw_url}/api/internal/sync/last-timestamp",
                headers=self.headers,
            )
            ts_res.raise_for_status()
            last_ts = ts_res.json().get("timestamp")

            delta_res = await client.get(
                f"{self.pc_url}/api/internal/sync/delta",
                params={"since": last_ts} if last_ts else {},
                headers=self.headers,
            )
            delta_res.raise_for_status()
            delta_data = delta_res.json()

            if delta_data.get("records"):
                apply_res = await client.post(
                    f"{self.gw_url}/api/internal/sync/apply",
                    json=delta_data,
                    headers=self.headers,
                )
                apply_res.raise_for_status()
                stats["pulled"] = int(apply_res.json().get("applied", 0))
        except Exception as exc:
            logging.error("Siklus sinkronisasi gagal (akan dicoba ulang): %s", exc)
        return stats

    async def jalankan_loop(self) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            while True:
                status_sekarang = await self.cek_kesehatan_pc_utama(client)
                if status_sekarang:
                    if not self.pc_online:
                        logging.info("PC Utama ONLINE: Memulai pemulihan & sinkronisasi kontinu...")
                        self.pc_online = True
                    await self.sinkronisasi_dua_arah(client)
                else:
                    if self.pc_online:
                        logging.warning("PC Utama OFFLINE: Gateway mengambil alih sebagai server aktif.")
                        self.pc_online = False
                await asyncio.sleep(self.interval_seconds)


async def _run_once(manager: HybridSyncManager) -> None:
    async with httpx.AsyncClient(timeout=10.0) as client:
        if await manager.cek_kesehatan_pc_utama(client):
            stats = await manager.sinkronisasi_dua_arah(client)
            logging.info("Sinkronisasi tunggal selesai: %s", stats)
        else:
            logging.warning("PC Utama tidak terjangkau; sinkronisasi dilewati.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Daemon sinkronisasi 2-arah SynchTech.")
    parser.add_argument("--once", action="store_true", help="Jalankan satu siklus lalu berhenti.")
    args = parser.parse_args()

    manager = HybridSyncManager(
        pc_api_url=settings.PC_API_URL,
        gw_api_url=settings.GW_API_URL,
        sync_secret=settings.SYNC_SHARED_SECRET,
        interval_seconds=settings.SYNC_INTERVAL_SECONDS,
    )
    if args.once:
        asyncio.run(_run_once(manager))
    else:
        asyncio.run(manager.jalankan_loop())


if __name__ == "__main__":
    main()
