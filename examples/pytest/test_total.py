from total import total


def test_applies_discount():
    assert total(10, 1) == 9


def test_unchanged_when_no_discount():
    assert total(10, 0) == 10
