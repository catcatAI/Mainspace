from runtime.lifecycle import (LifecycleKind, normalize, is_valid, require,
                              can_transfer, VALID_LIFECYCLE, TRANSFER_RULES)


def test_normalize():
    assert normalize("borrowed") == LifecycleKind.BORROWED
    assert normalize("OWNED") == LifecycleKind.OWNED
    assert normalize(LifecycleKind.PINNED) == LifecycleKind.PINNED
    assert normalize("invalid") is None
    assert normalize(None) is None


def test_is_valid():
    assert is_valid("borrowed") is True
    assert is_valid("pinned") is True
    assert is_valid("foo") is False


def test_require():
    k = require("owned")
    assert k == LifecycleKind.OWNED
    try:
        require("bad")
        assert False
    except ValueError:
        pass


def test_valid_lifecycle():
    assert "borrowed" in VALID_LIFECYCLE
    assert "owned" in VALID_LIFECYCLE
    assert "pinned" in VALID_LIFECYCLE
    assert len(VALID_LIFECYCLE) == 3


def test_can_transfer():
    assert can_transfer(LifecycleKind.OWNED, LifecycleKind.BORROWED) is True
    assert can_transfer(LifecycleKind.OWNED, LifecycleKind.OWNED) is True
    assert can_transfer(LifecycleKind.BORROWED, LifecycleKind.OWNED) is False
    assert can_transfer(LifecycleKind.PINNED, LifecycleKind.BORROWED) is False
    assert can_transfer(LifecycleKind.PINNED, LifecycleKind.PINNED) is True


def test_transfer_rules():
    assert LifecycleKind.BORROWED in TRANSFER_RULES[LifecycleKind.OWNED]
    assert len(TRANSFER_RULES[LifecycleKind.PINNED]) == 1


def test_require_context():
    try:
        require("bad", context="test")
        assert False
    except ValueError as e:
        assert "test" in str(e)