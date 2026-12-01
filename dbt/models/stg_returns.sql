select *
from {{ source('raw', 'returns') }}
qualify row_number() over (partition by return_id order by version desc, batch_id) = 1
