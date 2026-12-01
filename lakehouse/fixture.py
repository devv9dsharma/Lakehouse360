"""Deterministic synthetic batches with explicit business and arrival dates."""

import random
from datetime import date, timedelta

from .serialization import canonical

SEED = 360
DEFAULT_ORDERS = 12_000


def batches(orders=2, seed=SEED):
    if orders < 2:
        raise ValueError("orders must be at least 2")
    initial = {
        "id": "2025-02-01-initial", "arrived_on": "2025-02-01",
        "customers": [
            dict(customer_id="C1", effective_on="2025-01-01", version=1, segment="Standard"),
            dict(customer_id="C2", effective_on="2025-01-01", version=1, segment="Standard"),
        ],
        "orders": [
            dict(line_id="L000001", version=1, customer_id="C1", sold_on="2025-01-10",
                 quantity=3, unit_cents=2000, discount_cents=500, tax_cents=440),
            dict(line_id="L000002", version=1, customer_id="C2", sold_on="2025-01-10",
                 quantity=1, unit_cents=3000, discount_cents=0, tax_cents=240),
        ],
        "returns": [
            dict(return_id="R000001", version=1, line_id="L000001", returned_on="2025-01-15",
                 quantity=1, refund_cents=1800, tax_refund_cents=144),
        ],
    }
    rng = random.Random(seed)
    for index in range(3, orders + 1):
        day = date(2025, 1, 1) + timedelta(days=rng.randrange(31))
        line_id = f"L{index:06}"
        unit = rng.randrange(500, 12_000)
        initial["orders"].append(dict(
            line_id=line_id, version=1, customer_id=f"C{rng.randrange(3, 503):04}",
            sold_on=day.isoformat(), quantity=2, unit_cents=unit,
            discount_cents=100, tax_cents=(2 * unit - 100) * 8 // 100,
        ))
        if index % 7 == 0:
            initial["returns"].append(dict(
                return_id=f"R{index:06}", version=1, line_id=line_id,
                returned_on=(day + timedelta(days=1)).isoformat(), quantity=1,
                refund_cents=unit - 50, tax_refund_cents=(unit - 50) * 8 // 100,
            ))
    if orders > 2:
        initial["customers"].extend(
            dict(customer_id=f"C{index:04}", effective_on="2025-01-01", version=1,
                 segment=rng.choice(("Standard", "Plus")))
            for index in range(3, 503)
        )
    correction = {
        "id": "2025-02-08-correction", "arrived_on": "2025-02-08",
        "customers": [
            dict(customer_id="C1", effective_on="2025-01-08", version=1, segment="Plus"),
        ],
        "orders": [dict(initial["orders"][0], version=2, discount_cents=800, tax_cents=416)],
        "returns": [dict(initial["returns"][0], version=2, refund_cents=1700, tax_refund_cents=136)],
    }
    return initial, correction


def write_fixture(directory, orders, seed):
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for batch in batches(orders, seed):
        path = directory / (batch["id"] + ".json")
        payload = canonical(batch)
        if path.exists() and path.read_bytes() != payload:
            raise ValueError(f"Fixture already exists with different content at {path}")
        path.write_bytes(payload)
        paths.append(path)
    return paths
