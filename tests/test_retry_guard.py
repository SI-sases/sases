import uuid
from core.services.incident_service import allow_retry


def test_retry_guard_only_once_per_child():
    child = "guard-" + uuid.uuid4().hex
    assert allow_retry(child, max_retries=1) is True
    assert allow_retry(child, max_retries=1) is False
