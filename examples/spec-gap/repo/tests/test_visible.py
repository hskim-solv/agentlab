from pricing import apply_discount


def test_ten_percent_off_round_number():
    assert apply_discount(100, 10) == 90
