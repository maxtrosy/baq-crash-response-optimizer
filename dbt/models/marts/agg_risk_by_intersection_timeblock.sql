select md5(upper(trim(address))) as intersection_id, time_block, severity,
       sum(crash_count * severity_weight) as severity_weighted_crashes
from {{ ref('int_crashes') }} where address is not null
group by upper(trim(address)), time_block, severity
