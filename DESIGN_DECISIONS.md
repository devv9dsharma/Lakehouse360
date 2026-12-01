# Design decisions

## Revisit facts when customer history changes

Customer intervals use inclusive starts and exclusive ends. The February 8 batch adds a January 8 effective start for customer C1 and closes the preceding interval at that boundary. The January 10 sale then joins to the new interval even when its own source version is unchanged. The return inherits the original sale's attribution. A filter on incoming fact rows alone would miss the dimension-only correction. The build instead derives changed customer IDs from accepted batches and revisits their order lines and associated returns.

## Keep sales and returns at separate grains

One order line can have several return events. A direct join would repeat the sale amount for each matching return. The KPI aggregates sales and refunds separately before joining by activity date. A partial return subtracts the actual pre-tax refund on the return date and has its own source version. Sales tax and refunded tax are kept in separate columns.

## Validate a candidate before publication

dbt defines the SQL transformation graph and runs data checks. A separate Python oracle independently replays source records and compares the full output. The build works on a database copy until checks pass, then publishes it through a local atomic rename. This keeps readers on a consistent version if a model or check fails. Copying the entire database adds work to each build. Larger installations could prepare versioned datasets and swap a catalog pointer, or use a warehouse with transactional staging and partition replacement.

## Diagnose a correction from the KPI down to the source

Compare the new snapshot with the Python oracle to find the first mismatched relation. Query `/api/trace` for the affected day, compare the contributing versions, and verify the original raw bytes against the ledger's SHA-256. For a failed build, use `last-dbt.log` to identify the failed assertion. The excessive-return test verifies that a rejection leaves the previous publication intact.

## Recompute both dates before supporting event moves

The current contract keeps source identity and activity dates fixed and does not model deletes. Supporting an edited activity date would require capturing both the old and new date, recomputing both aggregates and handling dates that lose their last contribution. It would also require reevaluating the sale-time customer interval and checking whether a return still follows its sale.

## Profile before changing the incremental strategy

The build copies the database, scans version history in staging and preflight checks, rebuilds the customer dimension, and revisits all order lines for affected customers. At larger scale, profile the file copy, scans, affected-key generation, and validation separately. Persisted current-source tables, narrower validity-range invalidation, or versioned partitions could address different bottlenecks. The default benchmark includes startup and correctness checks and showed no incremental wall-time improvement. [Evaluation report](docs/evaluation.md)
