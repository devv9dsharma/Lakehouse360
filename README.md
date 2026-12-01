# Lakehouse360

Lakehouse360 is a local retail warehouse for daily revenue and returns. It ingests versioned batches, applies late corrections to affected historical dates, and traces each KPI contribution to an immutable source batch. Python generates and validates the data, DuckDB stores it, and dbt builds and checks the dimensional marts.

![Lakehouse360 dashboard tracing a corrected partial return to source version 2](docs/screenshots/correction-returns.png)

## Architecture

```mermaid
flowchart LR
    A[Versioned source batches] --> B[Immutable raw JSON]
    B --> C[Typed DuckDB raw tables and batch ledger]
    C --> D[dbt latest-version staging]
    C --> E[Pending batch keys]
    D --> F[Customer SCD2]
    D --> G[Order and return facts]
    F -->|As of sale date| G
    E -->|Affected keys| G
    G --> H[Daily revenue]
    H --> I[Read-only dashboard and API]
    G --> I
    C --> I
```

A writer builds in a private database copy and publishes it by atomic rename after dbt checks pass. Order lines and return events use independent grains. A late customer update can change historical attribution even when no order version changes. The recovery and correction paths are shown in the [architecture guide](docs/architecture.md).

## Quick start

The tested environment was macOS 26.4.1 (25E253) on arm64 with Python 3.11.15. Install Python 3.11 with `brew install python@3.11` if needed. PyPI access is required for setup. All subsequent project commands run locally.

```sh
make setup
make test
make reproduce
make demo
```

`make test` runs pytest and executes dbt checks through the warehouse entry points. `make reproduce` runs a 12,000-order evaluation and writes `.work/run-manifest.json`. `make demo` prints the paths of two isolated two-order warehouses, named `before` and `after`, along with the daily rows and replay status.

For a smaller benchmark or an alternate output directory:

```sh
make reproduce WORK=.work/small ORDERS=2 SEED=360 TRIALS=1
```

## Demo walkthrough

1. Run `make demo`. Note the printed `before` and `after` paths. The original warehouse has $85.00 of pre-tax sales on January 10 and a −$18.00 partial refund on January 15. The February 8 batch revises those days to $82.00 and −$17.00, respectively. The two-day net falls from $67.00 to $65.00.
2. Start the dashboard with `make serve WORK=/path/from/demo/after PORT=8765`. Open the loopback URL it prints and select January 15. The row for `R000001` shows version 2, the corrected refund and the customer's **Plus** segment as of the original sale. Open **Source JSON** for the source SHA-256, batch IDs and versions of the order, return and effective customer row.
3. Start another instance on port 8766 using the printed `before` path to compare the version 1 rows. Use the [before screenshot](docs/screenshots/before-sales.png), [corrected sale screenshot](docs/screenshots/correction-sales.png) and [corrected refund screenshot](docs/screenshots/correction-returns.png) for a static walkthrough.

From another terminal while the dashboard is running:

```sh
curl -fsS http://127.0.0.1:8765/api/daily
curl -fsS 'http://127.0.0.1:8765/api/trace?day=2025-01-15&limit=25&offset=0'
```

The trace endpoint pages sales and returns independently with the same offset. The activity counts in the returned KPI give the total rows in each series. Output amounts use integer cents.

### Manual ingestion and replay

Use a fresh work path for the walkthrough. Generated raw JSON, databases and logs live under `.work/` by default.

```sh
.venv/bin/python -m lakehouse fixture --orders 2 --out .work/manual/input
.venv/bin/python -m lakehouse build --work .work/manual/mart .work/manual/input/*initial.json
.venv/bin/python -m lakehouse build --work .work/manual/mart .work/manual/input/*correction.json
.venv/bin/python -m lakehouse build --work .work/manual/mart .work/manual/input/*.json
.venv/bin/python -m lakehouse snapshot --work .work/manual/mart
.venv/bin/python -m lakehouse build --full-refresh --work .work/manual/full .work/manual/input/*.json
```

The third build reports `replay`. The independent full-refresh database has the same sorted mart rows. The build command also accepts `--full-refresh` without new batch paths when a published warehouse already exists.

## Revenue and source contract

- **Sales** are recorded on the sale date. Gross is quantity × unit price. Pre-tax sales subtract the line's total discount. Sales tax is stored separately.
- **Returns** deduct the actual pre-tax refund on the return date. Refunded tax is stored separately. A line can have multiple return events. Their combined quantity, pre-tax refunds and refunded tax must fit the current order, and no return can precede its sale.
- **Daily net revenue** is gross sales less discounts and refunds. Activity days with returns alone can have negative net revenue. Days without activity are absent.
- **Customer history** uses inclusive effective starts and exclusive ends. Returns inherit the original sale's customer attribution. Changes and facts use calendar dates, with no intraday order or timezone.
- The data is entirely synthetic. Seed 360 drives the generated January 1–31 sales, with possible returns through February 1. The initial and correction batches are dated February 1 and February 8, 2025. Customer effective dates, fields, primary keys and conflict rules are documented in the [input contract](docs/data-contract.md). Exact source counts and file SHA-256s are in the [recorded run manifest](docs/run-manifest.json).

## Evaluation and limitations

All 14,250 final mart rows matched an independent Python oracle in exact cents, including 12,000 order lines, 1,715 return events, 503 customer history rows and 32 activity days. The correction targeted one order line, one return and two dates. A clean repeat and a full refresh from an empty warehouse produced identical results. [Recorded run manifest](docs/run-manifest.json)

Across three paired trials starting from the same initial warehouse, median correction time was 2.1455 seconds incremental and 2.1369 seconds with a full refresh. The incremental path showed no wall-time improvement at this scale. [Evaluation report](docs/evaluation.md)

The design has one local writer. Each publication copies the DuckDB file, rebuilds the customer dimension, scans versioned rows in staging and runs cross-mart tests. Late customer changes revisit all order lines for affected customers. Date/key moves and deletions require a different change contract. Timings describe the synthetic workload on one laptop, with OS caches left intact.

## Further reading

- [Architecture and recovery](docs/architecture.md)
- [Input schema and consistency rules](docs/data-contract.md)
- [Evaluation and run artifacts](docs/evaluation.md)
- [Design decisions](DESIGN_DECISIONS.md)

## Licensing

Project source and documentation are published for inspection. No open-source license is granted. The fixture data is synthetic, and the dashboard screenshots were generated from those fixtures. Third-party dependencies are installed separately from the lockfile under their respective licenses.
