{% test geocoded_share_above_threshold(model, threshold=0.30) %}
select 1 as failed_row
where (select count(*) from {{ model }}) > 0
  and coalesce((select avg(case when latitude is not null and longitude is not null then 1.0 else 0.0 end) from {{ model }}), 1.0) < {{ threshold }}
{% endtest %}
