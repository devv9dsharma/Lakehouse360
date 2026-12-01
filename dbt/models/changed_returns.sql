select return_id from {{ source('raw', 'returns') }}
semi join {{ source('raw', 'pending_batches') }} using (batch_id)
union
select return_id from {{ ref('stg_returns') }}
semi join {{ ref('changed_orders') }} using (line_id)
