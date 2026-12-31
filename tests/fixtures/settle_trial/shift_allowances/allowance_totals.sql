select driver_id, sum(amount) as allowance_total
from {{ ref('shift_allowances') }}
group by driver_id
