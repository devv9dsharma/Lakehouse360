with intervals as (
    select *, lead(valid_from) over (partition by customer_id order by valid_from) as next_start
    from {{ ref('dim_customers') }}
)
select * from intervals
where valid_to is distinct from next_start or valid_to <= valid_from
