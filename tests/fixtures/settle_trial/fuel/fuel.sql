{{ config(materialized='table', tags=['ai_written'], meta={'written_by': 'ai', 'case_file': 'case_files/fuel.md', 'state': 'unproven'}) }}

-- Stub: the macro variable &start_dt is not worked out
-- From: code/fuel_by_depot.sas, lines 6 to 12
-- Writes: work.fuel
-- Reads: ods.fuel (source), ods.vehicle (source)
-- Needed by: fuel_by_depot
--
-- SAS:
-- proc sql;
-- create table fuel as
--   select v.depot, sum(f.litres) as litres, sum(f.cost) as cost
--   from ods.fuel f
--   inner join ods.vehicle v on f.vehicle_id = v.vehicle_id
--   where f.fuel_date between &start_dt and &end_dt
--   group by v.depot;

{% if var('allow_unproven', false) %}
with params as (
    select date '2026-11-01' as start_dt, date '2026-11-30' as end_dt
),
final as (
    select
        v.depot,
        sum(f.litres) as litres,
        sum(f.cost) as cost
    from {{ ref('stg_ods__fuels') }} as f
    inner join {{ ref('stg_ods__vehicles') }} as v
        on f.vehicle_id is not distinct from v.vehicle_id
    cross join params as p
    where f.fuel_date between p.start_dt and p.end_dt
    group by v.depot
    order by v.depot nulls first
)
select * from final
{% else %}
select error('Unproven: written by AI, not matched to SAS output; see case_files/fuel.md') as unproven
{% endif %}
