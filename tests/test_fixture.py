from lakehouse.fixture import batches
from lakehouse.oracle import expected


def test_smoke_oracle():
    initial, correction = batches()
    before = expected([initial])
    after = expected([initial, correction, correction])
    assert before["daily_revenue"] == [
        ("2025-01-10", 9000, 500, 680, 0, 0, 2, 0, 8500),
        ("2025-01-15", 0, 0, 0, 1800, 144, 0, 1, -1800),
    ]
    assert after["daily_revenue"] == [
        ("2025-01-10", 9000, 800, 656, 0, 0, 2, 0, 8200),
        ("2025-01-15", 0, 0, 0, 1700, 136, 0, 1, -1700),
    ]
    assert before["fact_orders"][0][11] == "Standard"
    assert after["fact_orders"][0][11] == after["fact_returns"][0][9] == "Plus"
    assert after == expected([correction, initial])
