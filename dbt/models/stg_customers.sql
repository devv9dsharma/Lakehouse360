select *
from {{ source('raw', 'customers') }}
qualify row_number() over (
    partition by customer_id, effective_on order by version desc, batch_id
) = 1
