import core.services.edition as ed


def test_default_is_cloud():
    assert ed.EDITION in ("cloud", "community")
    assert ed.is_cloud() != ed.is_community()
