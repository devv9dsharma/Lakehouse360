# Lakehouse360

Deliver an incremental analytical warehouse for retail revenue and returns.

## Input and provenance

Generate versioned order lines, customer updates and returns as dated source batches. Include late corrections, repeated batches and a customer attribute change.

## Architecture and implementation contract

Land immutable raw batches, normalize typed staging tables and build a DuckDB dimensional mart with dbt. Define order-line and return grains, SCD2 customer intervals and as-of joins. Publish daily net revenue with documented tax, discount and return conventions.

## Evaluation protocol

Reconcile source amounts to marts in integer cents. Compare incremental and full-refresh outputs after late corrections, including changes affecting historical partitions.

## Acceptance scenarios and demonstration

Test unique grain, referential integrity, nonoverlapping SCD intervals and a partial return. Demo ingesting a correction and tracing the revised KPI to input rows.

## Dependencies and compute

Use Python 3.11 and DuckDB, dbt-core, dbt-duckdb. Use pytest for verification. Lock compatible versions during implementation. Design the default fixture for a laptop CPU, one worker, at most 2 GB working memory and 1 GB of generated files. These are design budgets. Measure actual usage and disclose deviations. Provide a tiny smoke fixture plus a configurable larger workload.

## Interview focus

How do late dimension changes affect historical joins?
