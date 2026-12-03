select md5(upper(trim(address))) as intersection_id, upper(trim(address)) as address,
       avg(latitude) as latitude, avg(longitude) as longitude,
       min(geocode_confidence) as confidence
from {{ ref('int_crashes') }} where address is not null group by upper(trim(address))
