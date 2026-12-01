"""Independent in-memory replay of the source contract, using Python integers."""

from collections import defaultdict


def expected(batches):
    def newest(table, key):
        result = {}
        for batch in sorted(batches, key=lambda item: item["id"], reverse=True):
            for row in batch[table]:
                identity = tuple(row[field] for field in key)
                if identity not in result or row["version"] >= result[identity][0]["version"]:
                    result[identity] = row, batch["id"]
        return result

    changes = newest("customers", ("customer_id", "effective_on"))
    history = defaultdict(list)
    for (customer, start), (row, batch) in sorted(changes.items()):
        history[customer].append((start, row["segment"], row["version"], batch))
    dimension = []
    for customer, intervals in history.items():
        for index, (start, segment, version, batch) in enumerate(intervals):
            end = intervals[index + 1][0] if index + 1 < len(intervals) else None
            dimension.append((customer, start, end, segment, version, batch))

    orders = {}
    daily = defaultdict(lambda: [0] * 7)
    for (line,), (row, batch) in newest("orders", ("line_id",)).items():
        day = row["sold_on"]
        customer = row["customer_id"]
        gross = row["quantity"] * row["unit_cents"]
        discount, tax = row["discount_cents"], row["tax_cents"]
        start, segment, _, _ = max(change for change in history[customer] if change[0] <= day)
        orders[line] = (line, row["version"], customer, day, row["quantity"], row["unit_cents"],
                        gross, discount, tax, gross - discount, start, segment, batch)
        totals = daily[day]
        totals[0] += gross
        totals[1] += discount
        totals[2] += tax
        totals[5] += 1

    returns = []
    for (return_id,), (row, batch) in newest("returns", ("return_id",)).items():
        day = row["returned_on"]
        order = orders[row["line_id"]]
        refund, tax = row["refund_cents"], row["tax_refund_cents"]
        returns.append((return_id, row["version"], row["line_id"], day, row["quantity"],
                        refund, tax, order[2], order[10], order[11], batch))
        totals = daily[day]
        totals[3] += refund
        totals[4] += tax
        totals[6] += 1
    return {
        "dim_customers": sorted(dimension),
        "fact_orders": sorted(orders.values()),
        "fact_returns": sorted(returns),
        "daily_revenue": sorted((day, *totals, totals[0] - totals[1] - totals[3])
                                for day, totals in daily.items()),
    }
