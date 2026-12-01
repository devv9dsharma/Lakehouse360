{{ config(materialized='incremental', unique_key='day', incremental_strategy='delete+insert') }}

-- depends_on: {{ ref('changed_orders') }}
-- depends_on: {{ ref('changed_returns') }}
with affected_days as (
    select sold_on as day from {{ ref('fact_orders') }}
    {% if is_incremental() %}
    semi join {{ ref('changed_orders') }} using (line_id)
    {% endif %}
    union
    select returned_on from {{ ref('fact_returns') }}
    {% if is_incremental() %}
    semi join {{ ref('changed_returns') }} using (return_id)
    {% endif %}
), sales as (
    select sold_on as day, sum(gross_cents) as gross_cents, sum(discount_cents) as discount_cents,
           sum(tax_cents) as tax_cents, count(*) as order_lines
    from {{ ref('fact_orders') }}
    where sold_on in (select day from affected_days)
    group by sold_on
), refunds as (
    select returned_on as day, sum(refund_cents) as refund_cents,
           sum(tax_refund_cents) as tax_refund_cents, count(*) as return_events
    from {{ ref('fact_returns') }}
    where returned_on in (select day from affected_days)
    group by returned_on
)
select
    day,
    coalesce(gross_cents, 0) as gross_cents,
    coalesce(discount_cents, 0) as discount_cents,
    coalesce(tax_cents, 0) as tax_cents,
    coalesce(refund_cents, 0) as refund_cents,
    coalesce(tax_refund_cents, 0) as tax_refund_cents,
    coalesce(order_lines, 0) as order_lines,
    coalesce(return_events, 0) as return_events,
    coalesce(gross_cents, 0) - coalesce(discount_cents, 0) - coalesce(refund_cents, 0) as net_cents
from affected_days
left join sales using (day)
left join refunds using (day)
