select r.line_id
from {{ ref('fact_returns') }} r
join {{ ref('fact_orders') }} o using (line_id)
group by r.line_id, o.quantity, o.sale_cents, o.tax_cents, o.sold_on
having sum(r.quantity) > o.quantity or sum(r.refund_cents) > o.sale_cents
    or sum(r.tax_refund_cents) > o.tax_cents or min(r.returned_on) < o.sold_on
