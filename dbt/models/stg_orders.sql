select *, quantity * unit_cents as gross_cents
from {{ source('raw', 'orders') }}
qualify row_number() over (partition by line_id order by version desc, batch_id) = 1
