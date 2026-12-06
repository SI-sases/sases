"""Build edition boundary for open-core/community builds."""
import os

EDITION = os.environ.get("SASES_EDITION", "cloud").strip().lower()


def is_community():
    return EDITION == "community"


def is_cloud():
    return not is_community()
