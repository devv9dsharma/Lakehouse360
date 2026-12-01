{{ config(materialized='incremental', unique_key='line_id', incremental_strategy='delete+insert') }}

select
    o.line_id, o.version, o.customer_id, o.sold_on, o.quantity, o.unit_cents,
    o.gross_cents, o.discount_cents, o.tax_cents,
    o.gross_cents - o.discount_cents as sale_cents,
    c.valid_from as customer_valid_from, c.segment, o.batch_id
from {{ ref('stg_orders') }} o
{% if is_incremental() %}
semi join {{ ref('changed_orders') }} change using (line_id)
{% else %}
-- depends_on: {{ ref('changed_orders') }}
{% endif %}
left join {{ ref('dim_customers') }} c
    on o.customer_id = c.customer_id
    and o.sold_on >= c.valid_from
    and (o.sold_on < c.valid_to or c.valid_to is null)
