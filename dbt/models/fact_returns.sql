{{ config(materialized='incremental', unique_key='return_id', incremental_strategy='delete+insert') }}

select
    r.return_id, r.version, r.line_id, r.returned_on, r.quantity,
    r.refund_cents, r.tax_refund_cents,
    o.customer_id, o.customer_valid_from, o.segment, r.batch_id
from {{ ref('stg_returns') }} r
{% if is_incremental() %}
semi join {{ ref('changed_returns') }} change using (return_id)
{% else %}
-- depends_on: {{ ref('changed_returns') }}
{% endif %}
left join {{ ref('fact_orders') }} o using (line_id)
