select record_hash, accident_at, hour as hour_of_day, time_block, severity,
       severity_ordinal, severity_weight, crash_count, address, latitude, longitude,
       geocode_confidence, geocode_failure_reason
from public.cleaned_crashes
