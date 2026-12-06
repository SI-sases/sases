"""Community no-op credits facade.

The real ledger and billing implementation is private (sases-cloud).
Community builds keep call sites importable and never move real credits.
"""
from __future__ import annotations


def get_balance(user_id, *args, **kwargs):
    return 0.0


def add_credit(*args, **kwargs):
    return False


def get_today_passive_points(*args, **kwargs):
    return 0


def get_history(*args, **kwargs):
    return []
