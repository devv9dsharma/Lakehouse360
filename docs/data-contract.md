# Input schema and consistency rules

The fixture uses Python 3.11's seeded pseudorandom generator to produce invented orders, customers, prices and returns. It uses no external dataset or personal records. The two-order fixture uses fixed values. When the workload grows, the fixed rows stay in place and the generator appends orders across January 1–31, with a return on the next calendar day for every seventh generated line. The February 8 batch revises one sale and one partial return and inserts one backdated customer interval. The evaluation supplies the correction twice and later replays both inputs. The manifest fingerprints exact JSON bytes.

A batch envelope contains `id`, `arrived_on`, and the arrays `customers`, `orders` and `returns`. At least one array must contain rows. IDs and segments are case-sensitive ASCII tokens of up to 80 characters, beginning with a letter or digit and optionally containing underscores or hyphens. Dates use `YYYY-MM-DD`. Integer fields accept values from 0 to 1,000,000,000, with strictly positive versions and quantities.

| Array | Logical key | Remaining fields |
|---|---|---|
| `customers` | `customer_id`, `effective_on` | `version`, `segment` |
| `orders` | `line_id` | `version`, `customer_id`, `sold_on`, `quantity`, `unit_cents`, `discount_cents`, `tax_cents` |
| `returns` | `return_id` | `version`, `line_id`, `returned_on`, `quantity`, `refund_cents`, `tax_refund_cents` |

Repeated JSON keys and repeated versions within a batch are invalid. The same batch ID must always have the same bytes. Across batches the same source key and version may repeat with identical values. A conflicting payload for the same version is an error. The line's customer and sale date are immutable, as are the return's parent line and return date. Economic values such as quantity or discount can be corrected. Events and customer effective starts cannot follow their own batch arrival dates.

The highest version wins for each logical key. Arrival time is provenance and source version determines precedence. For the same version and payload across accepted batches, the lexically earliest ID provides canonical lineage. Facts must resolve against reference data in the candidate. Multiple dependent batches can be submitted together. No delete operations are modeled.

The mart reports its best currently known historical state. A query of what the business knew on a previous arrival date would require replaying a subset of accepted batches or storing an additional system-time history.
