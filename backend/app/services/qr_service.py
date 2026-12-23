"""QRCodeService — generator QR PNG on-the-fly di memori (BytesIO, zero disk bloat)."""

from __future__ import annotations

import io
import re

import qrcode
from qrcode.constants import ERROR_CORRECT_M

from app.core.config import settings


class QRCodeService:
    """Merender QR code label 30x20/40x30mm & tracking publik tanpa file temp di disk."""

    def __init__(self, public_tracking_base_url: str | None = None) -> None:
        self.base_url = (public_tracking_base_url or settings.PUBLIC_TRACKING_BASE_URL).rstrip("/")

    def build_public_tracking_url(self, public_qr_token: str) -> str:
        return f"{self.base_url}/{public_qr_token}"

    @staticmethod
    def generate_png_bytes(data: str, *, box_size: int = 8, border: int = 2) -> bytes:
        qr = qrcode.QRCode(
            version=None,
            error_correction=ERROR_CORRECT_M,
            box_size=box_size,
            border=border,
        )
        qr.add_data(data)
        qr.make(fit=True)
        image = qr.make_image(fill_color="black", back_color="white")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()

    @staticmethod
    def mask_phone(phone: str) -> str:
        """Menyamarkan nomor telepon pelanggan untuk halaman publik /track/{token}."""
        digits = re.sub(r"\s+", "", phone.strip())
        if len(digits) <= 4:
            return "*" * len(digits)
        if len(digits) <= 7:
            return f"{digits[:2]}***{digits[-2:]}"
        return f"{digits[:4]}****{digits[-4:]}"
