# Evaluation

## Correctness

The recorded default run used seed 360, 12,000 order lines, 1,715 return events, and 502 initial customer records. The correction added one customer history row and superseded one order line and one return event. All four final relations matched the independent Python oracle exactly across 14,250 rows.

| Mart | Before | After | Comparison |
|---|---:|---:|---|
| Customer history | 502 | 503 | Complete ordered rows, including interval boundaries and source versions |
| Order facts | 12,000 | 12,000 | Complete ordered rows, including integer cents and customer attribution |
| Return facts | 1,715 | 1,715 | Complete ordered rows, including integer cents and customer attribution |
| Daily revenue | 32 | 32 | Complete ordered rows and integer cents |

The default run changed two activity days, January 10 and January 15. Net revenue across the 32 days fell by 200 cents, from 139,186,326 to 139,186,126 cents. Three incremental trials, three equivalent full-refresh trials, a second independent initial-and-correction run, and a blank full refresh all produced the same corrected row hashes. Replaying both batch IDs and repeating the correction left the marts unchanged. The manifest includes initial and final hashes for each relation. [Default run manifest](run-manifest.json)

The tiny demo reproduced the same 200-cent net decrease on two order lines and one partial return. Its dashboard traced January 15 to return `R000001` version 2 with an actual refund of 1,700 cents and the sale-time **Plus** customer segment. HTTP coverage also checked the sale version, source hashes, and invalid and absent dates. [Demo evidence](demo-evidence.json)

## Paired timing

Each sample starts from a copy of the same warehouse containing only the initial batch. The copy used to set up each sample happens before timing. Timing includes CLI startup, candidate creation, parsing, warehouse SQL, 12 dbt checks and publication. The modes alternate order to reduce systematic cache effects. OS file caches were left intact.

| Trial | Incremental | Full refresh |
|---|---:|---:|
| 1 | 2.1455 s | 2.1192 s |
| 2 | 2.1459 s | 2.1369 s |
| 3 | 2.1420 s | 2.2447 s |
| **Median** | **2.1455 s** | **2.1369 s** |

The incremental path targeted 1 of 12,000 lines, 1 of 1,715 returns and 2 of 32 activity days. It did not show a wall-time improvement on this fixture. The small delta in median time falls within the spread of these three runs. Both modes pay dbt startup, candidate publication and data-check costs, and the incremental mode also computes affected keys. These measurements do not establish which operation dominates or predict a larger workload's results. [Per-run timings and model timings](run-manifest.json)

## Resource measurements

DuckDB and dbt each used one worker, with a 512 MB DuckDB memory setting. Across the measured builds, the largest sum of CLI peak RSS and its dbt child's peak RSS was 298,876,928 bytes, about 285 MiB. This sum is an upper bound on concurrent RSS for those two processes because their peaks can occur at different times. The evaluator's separately measured peak RSS was 84,672,512 bytes, about 81 MiB. The largest sample of a single warehouse's generated files immediately before publication was 12,011,880 bytes, about 11.5 MiB. The disk sample includes the published and candidate files when both exist and excludes the virtual environment, separate input copies, and benchmark orchestration. These measurements stayed within the default workload's 2 GB memory and 1 GB generated-file design budgets. [Measurement definitions](run-manifest.json)

## Verified environment

A clean temporary copy installed the pinned lock with Python 3.11.15 on macOS 26.4.1, build 25E253, arm64. It passed 9 pytest cases and ran 12 dbt tests on each successful build. The clean copy also ran the default and tiny evaluations, the scripted demo, the manual CLI walkthrough and both loopback dashboard instances. The bundled screenshots were captured with Chrome 158.0.8127.37 at 1440 × 960. [Acceptance evidence](demo-evidence.json)
