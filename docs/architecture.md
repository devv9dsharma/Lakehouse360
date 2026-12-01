# Architecture and recovery

## Storage and grains

| Relation | Grain | Update strategy |
|---|---|---|
| Raw files and ledger | Batch ID, with original bytes and SHA-256 | Immutable landing and append-only acceptance |
| Typed raw tables | Batch ID × logical source key × version | Append records only for newly accepted batches |
| Staging views | Latest version per source key | Highest source version, then smallest batch ID for exact ties |
| `dim_customers` | Customer ID × effective start | Rebuild and close intervals at the next effective date |
| `fact_orders` | Order line ID | Replace affected lines and join the SCD2 interval containing the sale date |
| `fact_returns` | Return event ID | Replace affected returns and inherit the original sale's customer attribution |
| `daily_revenue` | Sale or return activity date | Reaggregate every contribution to each affected date |

## Correction flow

```mermaid
sequenceDiagram
    participant W as Build CLI
    participant R as Raw landing
    participant C as Candidate DuckDB
    participant P as Published DuckDB
    W->>P: Copy prior database when one exists
    W->>R: Validate and land exact bytes
    W->>C: Append typed rows and mark pending batch IDs
    W->>C: Refresh SCD2 and affected fact keys
    W->>C: Reaggregate affected activity dates
    W->>C: Run warehouse integrity checks
    alt Checks pass
        W->>C: Clear pending markers and checkpoint
        W->>P: Atomically replace database file
    else Check fails
        W->>W: Discard candidate and retain diagnostic log
    end
```

The correction key set unions newly supplied order IDs with every current order for affected customers. Returns are affected by their own source changes or a changed parent order. The KPI selects dates from both key sets and resums all published facts for those dates. Immutable activity dates ensure there is no old date to remove when a version changes. Older versions can arrive last without taking precedence. An identical version in a new batch can still change canonical lineage when its batch ID sorts earlier.

The single-writer advisory lock prevents overlapping candidate builds. Serving opens a read-only connection per HTTP request and sees a published database version. A build error keeps the old database and logs dbt output in `last-dbt.log`. Files that landed before a semantic failure retain their original bytes. Correct the source under a new batch ID or retry the original ID with the exact bytes after providing missing dependencies. Only explicitly supplied inputs enter a build. A process killed without cleanup may leave an unused `candidate-*` directory. Re-running uses a fresh candidate. This design relies on local filesystem rename semantics and does not provide backups for storage failures.

Rebuild from retained accepted raw files in a fresh directory when independent reconstruction is needed. After changing model SQL, do a full refresh to apply the new rules uniformly across historical rows.
