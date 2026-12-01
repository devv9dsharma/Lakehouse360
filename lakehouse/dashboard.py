"""Local read-only dashboard and JSON lineage API."""

from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import duckdb

from .ingest import iso_date
from .serialization import canonical
from .warehouse import DB_NAME, connect


def rows(cursor):
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def daily(connection):
    return rows(connection.execute("select * from mart.daily_revenue order by day"))


def trace(connection, day, limit=25, offset=0):
    kpi = rows(connection.execute("select * from mart.daily_revenue where day = ?", [day]))
    if not kpi:
        return None
    orders = rows(connection.execute("""
        select o.*, l.sha256 as source_sha256, c.batch_id as customer_batch_id,
               c.version as customer_version
        from mart.fact_orders o
        join raw.batch_ledger l using (batch_id)
        join mart.dim_customers c on o.customer_id=c.customer_id and o.customer_valid_from=c.valid_from
        where o.sold_on = ? order by o.line_id limit ? offset ?
    """, [day, limit, offset]))
    returns = rows(connection.execute("""
        select r.*, l.sha256 as source_sha256, o.batch_id as order_batch_id,
               o.version as order_version, c.batch_id as customer_batch_id, c.version as customer_version
        from mart.fact_returns r
        join raw.batch_ledger l using (batch_id)
        join mart.fact_orders o using (line_id)
        join mart.dim_customers c on r.customer_id=c.customer_id and r.customer_valid_from=c.valid_from
        where r.returned_on = ? order by r.return_id limit ? offset ?
    """, [day, limit, offset]))
    return {"kpi": kpi[0], "orders": orders, "returns": returns, "limit": limit, "offset": offset}


def money(cents):
    dollars, remainder = divmod(abs(cents), 100)
    return f"{'−' if cents < 0 else ''}${dollars:,}.{remainder:02}"


def event_count(count, singular):
    return f"{count:,} {singular}{'' if count == 1 else 's'}"


def render(days, detail, batch_ids, offset=0):
    net = sum(row["net_cents"] for row in days)
    sales = sum(row["gross_cents"] - row["discount_cents"] for row in days)
    refunds = sum(row["refund_cents"] for row in days)
    kpi = detail["kpi"]
    selected = kpi["day"]
    maximum = max(1, *(abs(row["net_cents"]) for row in days))
    mixed = any(row["net_cents"] < 0 for row in days)
    chart_class = "chart mixed" if mixed else "chart"
    bars = []
    for row in days:
        day = row["day"]
        value = row["net_cents"]
        label = f"{day:%b %d} · {money(value)}"
        classes = "bar" + (" active" if day == selected else "") + (" negative" if value < 0 else "")
        bars.append(f'<a href="/?day={day}#activity" aria-label="{label}" title="{label}" class="{classes}">'
                    f'<i style="--height:{max(1, abs(value) / maximum * (34 if mixed else 80)):.2f}%"></i>'
                    f'<span>{day.day:02}</span></a>')
    source_rows = []
    for event, items in (("Sale", detail["orders"]), ("Return", detail["returns"])):
        for item in items:
            is_sale = event == "Sale"
            key = item["line_id"] if is_sale else item["return_id"]
            amount = item["sale_cents"] if is_sale else -item["refund_cents"]
            batch = escape(item["batch_id"])
            source_rows.append(
                f'<tr><td>{event}</td><td><code>{escape(key)}</code></td><td>v{item["version"]}</td>'
                f'<td>{escape(item["segment"])}</td><td><code>{batch}</code></td><td>{money(amount)}</td></tr>'
            )
    next_page = ""
    previous_page = ""
    if offset:
        previous_page = f'<a href="/?day={selected}&offset={max(0, offset-25)}#activity">Previous</a>'
    if offset + 25 < max(kpi["order_lines"], kpi["return_events"]):
        next_page = f'<a href="/?day={selected}&offset={offset+25}#activity">Next</a>'
    batches = ", ".join(escape(batch_id) for batch_id in batch_ids)
    lines = event_count(sum(row["order_lines"] for row in days), "order line")
    return_events = event_count(sum(row["return_events"] for row in days), "return")
    day_lines = event_count(kpi["order_lines"], "sale")
    day_returns = event_count(kpi["return_events"], "return")
    return f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lakehouse360 | Retail revenue</title><link rel="stylesheet" href="/style.css"></head>
<body><header class="top"><div class="brand"><span class="mark">L</span> Lakehouse360</div>
<nav><a href="/">Overview</a><a href="/api/daily">Daily JSON ↗</a></nav></header>
<main>
<section class="intro"><div><h1>Retail revenue</h1>
<p>Daily pre-tax sales and refunds from synthetic retail batches.</p></div>
<div class="range">{days[0]["day"]:%b %d} – {days[-1]["day"]:%b %d, %Y}</div></section>
<section class="cards" aria-label="Revenue totals">
<article class="hero"><span>Net revenue</span><strong>{money(net)}</strong>
<small>{lines} · {return_events}</small></article>
<article><span>Sales after discounts</span><strong>{money(sales)}</strong><small>Before sales tax</small></article>
<article><span>Refunds issued</span><strong>{money(refunds)}</strong><small>Before refunded tax</small></article>
</section>
<section class="panel"><div class="heading"><div><h2>Daily net revenue</h2>
<p>Select an activity date to inspect its contributing rows.</p></div><div class="legend"><b></b> Net revenue</div></div>
<div class="{chart_class}" aria-label="Daily net revenue by day">{''.join(bars)}</div></section>
<section class="panel activity" id="activity"><div class="heading"><div><h2>{selected:%B %d} activity</h2>
<p>{day_lines} · {day_returns} · {money(kpi["net_cents"])} net</p></div>
<a class="action" href="/api/trace?day={selected}&offset={offset}">Source JSON ↗</a></div>
<div class="scroll"><table><thead><tr><th>Event</th><th>Source key</th><th>Version</th><th>Segment at sale</th><th>Batch</th><th>Pre-tax amount</th></tr></thead>
<tbody>{''.join(source_rows) or '<tr><td colspan="6">No rows on this page</td></tr>'}</tbody></table></div>
<div class="pagination">{previous_page}{next_page}</div></section>
<footer><span>Published batches</span> {batches}</footer>
</main></body></html>"""


def serve(work, port):
    database = work / DB_NAME
    if not database.is_file():
        raise ValueError(f"Build the warehouse before serving {database}")
    style = Path(__file__).with_name("dashboard.css").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def send(self, body, content_type, status=200):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path)
            if path.path == "/style.css":
                self.send(style, "text/css; charset=utf-8")
                return
            if path.path not in ("/", "/api/daily", "/api/trace"):
                self.send(canonical({"error": "Unknown route"}), "application/json", 404)
                return
            try:
                with connect(database, read_only=True) as connection:
                    self.show(connection, path.path, parse_qs(path.query, keep_blank_values=True))
            except ValueError as exc:
                self.send(canonical({"error": str(exc)}), "application/json", 400)
            except duckdb.Error:
                self.send(canonical({"error": "Warehouse temporarily unavailable"}), "application/json", 503)

        def show(self, connection, path, query):
            if path == "/api/daily":
                self.send(canonical(daily(connection)), "application/json")
                return
            if path == "/api/trace" and "day" not in query:
                raise ValueError("day is required")
            days = daily(connection) if path == "/" else []
            if path == "/" and not days and "day" not in query:
                self.send(b'<!doctype html><html lang="en"><title>Lakehouse360</title>'
                          b'<h1>Retail revenue</h1><p>No sales or returns have been published.</p></html>',
                          "text/html; charset=utf-8")
                return
            fallback = str(days[-1]["day"]) if days else ""
            day = iso_date(query.get("day", [fallback])[0])
            limit = int(query.get("limit", ["25"])[0]) if path == "/api/trace" else 25
            offset = int(query.get("offset", ["0"])[0])
            if not 1 <= limit <= 500 or not 0 <= offset <= 1_000_000:
                raise ValueError("Use limit 1–500 and offset 0–1000000")
            detail = trace(connection, day, limit, offset)
            if detail is None:
                self.send(canonical({"error": "Activity day not found"}), "application/json", 404)
            elif path == "/api/trace":
                self.send(canonical(detail), "application/json")
            else:
                batches = connection.execute("select batch_id from raw.batch_ledger order by batch_id").fetchall()
                page = render(days, detail, [row[0] for row in batches], offset)
                self.send(page.encode(), "text/html; charset=utf-8")

    with HTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
