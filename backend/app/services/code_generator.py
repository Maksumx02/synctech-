"""DocumentCodeGenerator — nomor dokumen ber-prefix Node (PC/GW) dan kode QR unik."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from app.core.config import settings


class DocumentCodeGenerator:
    """Menghasilkan kode unik bebas tabrakan antar PC Server & Mini Gateway."""

    def __init__(self, node_prefix: str | None = None) -> None:
        self.prefix = (node_prefix or settings.NODE_PREFIX).upper()

    def _stamp(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y%m%d")

    def _rand(self, length: int = 6) -> str:
        return secrets.token_hex((length + 1) // 2).upper()[:length]

    def ticket_number(self) -> str:
        return f"{self.prefix}-SRV-{self._stamp()}-{self._rand(6)}"

    def po_number(self) -> str:
        return f"{self.prefix}-PO-{self._stamp()}-{self._rand(6)}"

    def purchase_invoice_number(self) -> str:
        return f"{self.prefix}-PB-{self._stamp()}-{self._rand(6)}"

    def dp_number(self) -> str:
        return f"{self.prefix}-DP-{self._stamp()}-{self._rand(6)}"

    def sales_invoice_number(self) -> str:
        return f"{self.prefix}-INV-{self._stamp()}-{self._rand(6)}"

    def journal_number(self) -> str:
        return f"{self.prefix}-JRN-{self._stamp()}-{self._rand(6)}"

    def opname_number(self) -> str:
        return f"{self.prefix}-OPN-{self._stamp()}-{self._rand(6)}"

    def customer_code(self) -> str:
        return f"CUST-{self.prefix}-{self._rand(6)}"

    def supplier_code(self) -> str:
        return f"SUP-{self.prefix}-{self._rand(6)}"

    def item_sku(self, prefix: str = "BRG") -> str:
        return f"{prefix}-{self.prefix}-{self._rand(6)}"

    def user_card_code(self) -> str:
        return f"USR-{self.prefix}-{self._rand(8)}"

    def device_code(self) -> str:
        return f"DEV-{self.prefix}-{self._rand(6)}"

    def unit_qr_code(self) -> str:
        return f"UNIT-{self.prefix}-{self._rand(8)}"

    def receipt_qr_code(self) -> str:
        return f"RCPT-{self.prefix}-{self._rand(8)}"

    def part_qr_code(self) -> str:
        return f"PART-{self.prefix}-{self._rand(8)}"

    def warranty_qr_code(self) -> str:
        return f"WAR-{self.prefix}-{self._rand(8)}"
