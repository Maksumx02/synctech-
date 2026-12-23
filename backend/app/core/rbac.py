"""Matriks Hak Akses (RBAC) resmi SynchTech Solution Accounting (Blueprint Final v2.0 Sec 3)."""

from __future__ import annotations

from app.models.enums import UserRole

ALL_ROLES: frozenset[UserRole] = frozenset(UserRole)
SPV_UP: frozenset[UserRole] = frozenset({UserRole.SPV, UserRole.MANAGER, UserRole.OWNER})
MANAGER_UP: frozenset[UserRole] = frozenset({UserRole.MANAGER, UserRole.OWNER})
OWNER_ONLY: frozenset[UserRole] = frozenset({UserRole.OWNER})
KASIR_UP: frozenset[UserRole] = frozenset(
    {UserRole.ADMIN_KASIR, UserRole.SPV, UserRole.MANAGER, UserRole.OWNER}
)
TEKNISI_OR_SPV_UP: frozenset[UserRole] = frozenset(
    {UserRole.TEKNISI, UserRole.SPV, UserRole.MANAGER, UserRole.OWNER}
)

# MODE AUDIT PRA-PELUNCURAN (AUDIT_PRELAUNCH=true di .env): Admin/Kasir setara SPV agar seluruh
# fungsi (tambah jasa/kategori/merk, ACC part, void, opname, dll) dapat diuji. Manager/Owner-only
# (gaji, laporan laba-rugi, user, CoA) TETAP dikunci.
from app.core.config import settings as _settings  # noqa: E402

if _settings.AUDIT_PRELAUNCH:
    SPV_UP = KASIR_UP
    TEKNISI_OR_SPV_UP = ALL_ROLES


class RBACPolicy:
    """Kebijakan otorisasi deterministik terpusat untuk seluruh modul backend."""

    @staticmethod
    def can_view_hpp(role: UserRole) -> bool:
        """Teknisi dilarang melihat HPP/harga modal."""
        return role in KASIR_UP

    @staticmethod
    def can_view_gross_margin(role: UserRole) -> bool:
        """Margin kotor & analitik operasional: Manager ke atas."""
        return role in MANAGER_UP

    @staticmethod
    def can_view_net_profit(role: UserRole) -> bool:
        """Laba-Rugi bersih, Arus Kas, Neraca: hanya Owner."""
        return role in OWNER_ONLY

    @staticmethod
    def can_create_invoice(role: UserRole) -> bool:
        """Teknisi dilarang membuat faktur."""
        return role in KASIR_UP

    @staticmethod
    def can_manage_master_taxonomy(role: UserRole) -> bool:
        """Tambah/ubah Master Merk & Kategori terkunci: SPV ke atas."""
        return role in SPV_UP

    @staticmethod
    def can_approve_part_request(role: UserRole) -> bool:
        """ACC final Request Part (memicu Auto-PO & QR Barang): SPV ke atas."""
        return role in SPV_UP

    @staticmethod
    def can_void_document(role: UserRole) -> bool:
        """Void / Retur faktur dengan alasan wajib: SPV ke atas."""
        return role in SPV_UP

    @staticmethod
    def can_view_audit_log(role: UserRole) -> bool:
        """Inspeksi Immutable Audit Log: SPV ke atas (tidak ada yang boleh menghapus)."""
        return role in SPV_UP

    @staticmethod
    def can_approve_stock_opname(role: UserRole) -> bool:
        """Persetujuan penyesuaian stok opname & jadwal rutin: Manager ke atas."""
        return role in MANAGER_UP

    @staticmethod
    def can_manage_recurring_expenses(role: UserRole) -> bool:
        """Kelola jadwal beban operasional rutin bulanan: Manager ke atas."""
        return role in MANAGER_UP

    @staticmethod
    def can_manage_coa_or_users(role: UserRole) -> bool:
        """Pengaturan struktur akun (CoA) & manajemen user: dikunci untuk Owner."""
        return role in OWNER_ONLY

    @staticmethod
    def can_claim_ticket(role: UserRole) -> bool:
        """Self-assign bursa tiket: Teknisi (dan SPV+ bila intervensi)."""
        return role in TEKNISI_OR_SPV_UP

    @staticmethod
    def can_unreserve_part(role: UserRole) -> bool:
        """Batal pasang part sebelum Faktur Jual terbit: Teknisi atau SPV+."""
        return role in TEKNISI_OR_SPV_UP
