"""Community no-op ledger facade. Real ledger is private (sases-cloud)."""
from __future__ import annotations

FREE_BALANCE = 10**9


def ensure_user_account_cur(cur, *args, **kwargs):
    return None


def ensure_group_account_cur(cur, *args, **kwargs):
    return None


def balance_cur(cur, *args, **kwargs):
    return FREE_BALANCE


def hold_cur(cur, *args, **kwargs):
    return True


def post_transfer_cur(cur, *args, **kwargs):
    return True


def refund_cur(cur, *args, **kwargs):
    return True


def settle_cur(cur, *args, **kwargs):
    return True


def sync_user_projection_cur(cur, *args, **kwargs):
    return None


def sync_group_projection_cur(cur, *args, **kwargs):
    return None
