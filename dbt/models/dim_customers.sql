{{ config(materialized='table') }}

select
    customer_id,
    effective_on as valid_from,
    lead(effective_on) over (partition by customer_id order by effective_on) as valid_to,
    segment,
    version,
    batch_id
from {{ ref('stg_customers') }}
