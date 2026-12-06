"""Verify the live fence gate: HZ writes, peer/10 reject with 409."""
from __future__ import annotations
import os
import httpx

BASE = os.environ.get("SASES_BASE_URL", "https://vessel-goal-diamonds-blowing.trycloudflare.com")
PEERS = os.environ.get("SASES_FENCE_PEERS", "http://127.0.0.1:8001,http://127.0.0.1:8001").split(",")
USER = os.environ.get("SASES_TEST_USER", "qwe666666")
PASSWORD = os.environ.get("SASES_TEST_PASSWORD", "a123456.")


def login(base: str) -> int:
    return httpx.post(base.rstrip("/") + "/auth/login", json={"username": USER, "password": PASSWORD},
                      trust_env=False, timeout=15).status_code


if __name__ == "__main__":
    assert login(BASE) == 200, "HZ login must be 200"
    for peer in PEERS:
        code = login(peer.strip())
        assert code == 409, (peer, code)
    print("fence gate smoke ok")
