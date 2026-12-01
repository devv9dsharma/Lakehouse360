select o.line_id
from {{ ref('fact_orders') }} o
left join {{ ref('dim_customers') }} c
    on o.customer_id = c.customer_id
    and o.customer_valid_from = c.valid_from
    and o.sold_on >= c.valid_from
    and (o.sold_on < c.valid_to or c.valid_to is null)
    and o.segment = c.segment
group by o.line_id
having count(c.customer_id) <> 1
