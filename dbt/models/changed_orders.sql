-- Revisit historical order attribution when a customer's effective history changes.
select line_id from {{ source('raw', 'orders') }}
semi join {{ source('raw', 'pending_batches') }} using (batch_id)
union
select line_id from {{ ref('stg_orders') }}
where customer_id in (
    select customer_id from {{ source('raw', 'customers') }}
    semi join {{ source('raw', 'pending_batches') }} using (batch_id)
)
