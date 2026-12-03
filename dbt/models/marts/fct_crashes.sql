select record_hash as crash_id, accident_at, hour_of_day, severity, severity_ordinal,
       severity_weight, crash_count, address, time_block, latitude, longitude,
       geocode_confidence, geocode_failure_reason
from {{ ref('int_crashes') }}
