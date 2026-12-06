"""Entitlement boundary for open-core builds.

Community builds use NoopEntitlement. A private cloud build can load an
adapter via SASES_ENTITLEMENT_ADAPTER without importing private code here.
"""
from __future__ import annotations
import importlib
import os


class EntitlementPort:
    def check(self, subject, feature):
        raise NotImplementedError

    def balance(self, subject):
        raise NotImplementedError

    def reserve(self, subject, amount, idempotency_key):
        raise NotImplementedError

    def settle(self, reservation_id):
        raise NotImplementedError

    def refund(self, reservation_id):
        raise NotImplementedError

    def history(self, subject):
        raise NotImplementedError


class NoopEntitlement(EntitlementPort):
    def check(self, subject, feature):
        return True

    def balance(self, subject):
        return 0.0

    def reserve(self, subject, amount, idempotency_key):
        return {"ok": True, "reservation_id": "noop:" + str(idempotency_key)}

    def settle(self, reservation_id):
        return {"ok": True}

    def refund(self, reservation_id):
        return {"ok": True}

    def history(self, subject):
        return []


def load_entitlement():
    adapter = os.environ.get("SASES_ENTITLEMENT_ADAPTER", "").strip()
    if adapter:
        module, _, attr = adapter.partition(":")
        cls = getattr(importlib.import_module(module), attr or "Entitlement")
        return cls()
    return NoopEntitlement()
