{# `put(value, format.)` for a format the program does not define itself:
   the label of the row of a table in the layout `proc format cntlout=`
   exports, whose START and END hold the value. `source` is the table of a
   `cntlin=`, with `columns`, the names it is known to have ('' for not
   known); with none, the seed `sas_formats`. The query renames the table's
   columns first, so a column of the model's own is never read as one of
   them. Ends are in unless SEXCL or EEXCL says Y; HLO has L for no lower
   end, H for no upper end and O for the label of every other value. A
   number that has no row is written as it is; a missing number is held
   by a row whose START is '.' or by the `other` row, and by no other. #}
{% macro sas_format_column(have, name, default) -%}
    {%- if have is none or name in have -%}
        {{ adapter.quote(name) }}
    {%- else -%}
        {{ default }}
    {%- endif -%}
{%- endmacro %}

{% macro sas_format_trimmed(char, text) -%}
    coalesce({{ 'rtrim' if char else 'trim' }}(cast({{ text }} as {{ dbt.type_string() }})), '')
{%- endmacro %}

{% macro sas_format_lookup(value, name, kind, source=none, columns="''") %}
    {%- set table = source if source else ref('sas_formats') -%}
    {%- if execute -%}
        {%- set char = kind == "'C'" -%}
        {%- set listed = columns[1:-1] -%}
        {%- set have = listed.split(',') if listed else none -%}
        {%- for needed in ['fmtname', 'start', 'label'] -%}
            {%- if have is not none and needed not in have -%}
                {{ exceptions.raise_compiler_error(
                    'sas_format_lookup: the table of formats has no column '
                    ~ needed
                ) }}
            {%- endif -%}
        {%- endfor -%}
        {%- set derived -%}
            (
                select
                    upper({{ sas_format_column(have, 'fmtname', "''") }}) as sas_fmt_name,
                    {{ sas_format_trimmed(char, sas_format_column(have, 'start', "''")) }} as sas_fmt_start,
                    {{ sas_format_trimmed(char, sas_format_column(have, 'end', sas_format_column(have, 'start', "''"))) }}
                        as sas_fmt_end,
                    {{ sas_format_column(have, 'label', 'null') }} as sas_fmt_label,
                    coalesce({{ sas_format_column(have, 'sexcl', 'null') }}, 'N')
                        as sas_fmt_sexcl,
                    coalesce({{ sas_format_column(have, 'eexcl', 'null') }}, 'N')
                        as sas_fmt_eexcl,
                    coalesce({{ sas_format_column(have, 'hlo', 'null') }}, '') as sas_fmt_hlo
                from {{ table }} as sas_fmt_src
                where upper({{ sas_format_column(have, 'fmtname', "''") }}) = {{ name }}
                    and coalesce({{ sas_format_column(have, 'type', 'null') }}, 'N') = {{ kind }}
            ) as sas_fmt
        {%- endset -%}
        {%- if char -%}
            {%- set v = "coalesce(" ~ value ~ ", '')" -%}
            {%- set s = 'sas_fmt.sas_fmt_start' -%}
            {%- set e = 'sas_fmt.sas_fmt_end' -%}
            {%- set present = 'true' -%}
        {%- else -%}
            {%- set v = '(' ~ value ~ ')' -%}
            {%- set s = dbt.safe_cast('sas_fmt.sas_fmt_start', dbt.type_float()) -%}
            {%- set e = dbt.safe_cast('sas_fmt.sas_fmt_end', dbt.type_float()) -%}
            {%- set present = v ~ ' is not null' -%}
        {%- endif -%}
        {%- set inside -%}
            sas_fmt.sas_fmt_hlo not like '%O%'
            and (
                {{ present }}
                and (
                    sas_fmt.sas_fmt_hlo like '%L%'
                    or (sas_fmt.sas_fmt_sexcl = 'Y' and {{ v }} > {{ s }})
                    or (sas_fmt.sas_fmt_sexcl <> 'Y' and {{ v }} >= {{ s }})
                )
                and (
                    sas_fmt.sas_fmt_hlo like '%H%'
                    or (sas_fmt.sas_fmt_eexcl = 'Y' and {{ v }} < {{ e }})
                    or (sas_fmt.sas_fmt_eexcl <> 'Y' and {{ v }} <= {{ e }})
                )
                {%- if not char %}
                or ({{ v }} is null and sas_fmt.sas_fmt_start = '.')
                {%- endif %}
            )
        {%- endset -%}
        {%- set others = "sas_fmt.sas_fmt_hlo like '%O%'" -%}
        {%- set text = dbt.type_string() -%}
        {%- set own = value if char else
            'case when ' ~ value ~ ' = floor(' ~ value ~ ') and abs('
            ~ value ~ ') < 1000000000000 then cast(cast(' ~ value ~ ' as '
            ~ dbt.type_bigint() ~ ') as ' ~ text ~ ') else cast(' ~ value
            ~ ' as ' ~ text ~ ') end' -%}
        case
            when exists (select 1 from {{ derived }} where {{ inside }})
                then (select sas_fmt.sas_fmt_label from {{ derived }} where {{ inside }})
            when exists (select 1 from {{ derived }} where {{ others }})
                then (select sas_fmt.sas_fmt_label from {{ derived }} where {{ others }})
            else {{ own }}
        end
    {%- else -%}
        {{ value }}
    {%- endif -%}
{% endmacro %}

{# The test of the seed `sas_formats`: it fails, naming them, for every
   format the project looks up that the seed has no row for. `used` holds
   `$NAME` for a text format and `NAME` for a number one. #}
{% test sas_formats_known(model, used) %}
    {%- if execute -%}
        {%- set rows = run_query(
            "select upper(fmtname), coalesce(type, 'N') from " ~ model
        ) -%}
        {%- set have = [] -%}
        {%- for row in rows.rows -%}
            {%- do have.append(('$' if row[1] == 'C' else '') ~ row[0]) -%}
        {%- endfor -%}
        {%- set missing = used | reject('in', have) | list -%}
        {%- if missing -%}
            {{ exceptions.raise_compiler_error(
                'sas_formats has no row for the formats the project uses: '
                ~ missing | join(', ')
            ) }}
        {%- endif -%}
    {%- endif -%}
    select 1 as unused where false
{% endtest %}

{# Fails, naming them, for every format of the seed with two rows that
   hold one value, or two `other` rows: the lookup would then give one
   value several labels. Two ranges hold a common value when each starts
   at or before the other ends, an end being out where SEXCL or EEXCL is Y. #}
{% macro sas_formats_le(x, y, kind) -%}
    {%- set start = dbt.safe_cast(x ~ '.s', dbt.type_float()) if kind == 'N' else x ~ '.s' -%}
    {%- set end = dbt.safe_cast(y ~ '.e', dbt.type_float()) if kind == 'N' else y ~ '.e' -%}
    ({{ x }}.h like '%L%' or {{ y }}.h like '%H%' or {{ start }} < {{ end }}
        or ({{ start }} = {{ end }} and {{ x }}.sx <> 'Y' and {{ y }}.ex <> 'Y'))
{%- endmacro %}

{% test sas_formats_no_overlap(model) %}
    {%- if execute -%}
        {%- set found = [] -%}
        {%- for kind in ['N', 'C'] -%}
            {%- set rows = run_query(
                "with r as (select upper(" ~ adapter.quote('fmtname') ~ ") as n, "
                ~ "coalesce(trim(" ~ adapter.quote('start') ~ "), '') as s, "
                ~ "coalesce(trim(" ~ adapter.quote('end') ~ "), coalesce(trim(" ~ adapter.quote('start') ~ "), '')) as e, "
                ~ "coalesce(" ~ adapter.quote('sexcl') ~ ", 'N') as sx, "
                ~ "coalesce(" ~ adapter.quote('eexcl') ~ ", 'N') as ex, "
                ~ "coalesce(" ~ adapter.quote('hlo') ~ ", '') as h, "
                ~ "row_number() over (order by " ~ adapter.quote('fmtname') ~ ", "
                ~ adapter.quote('start') ~ ", " ~ adapter.quote('end') ~ ", "
                ~ adapter.quote('label') ~ ") as rn from " ~ model
                ~ " where coalesce(" ~ adapter.quote('type') ~ ", 'N') = '" ~ kind ~ "') "
                ~ "select a.n from r as a inner join r as b on a.n = b.n and a.rn < b.rn "
                ~ "where a.h not like '%O%' and b.h not like '%O%' and "
                ~ sas_formats_le('a', 'b', kind) ~ " and " ~ sas_formats_le('b', 'a', kind)
                ~ " union all select n from r where h like '%O%' group by n having count(*) > 1"
            ) -%}
            {%- for row in rows.rows -%}
                {%- do found.append(('$' if kind == 'C' else '') ~ row[0]) -%}
            {%- endfor -%}
        {%- endfor -%}
        {%- if found -%}
            {{ exceptions.raise_compiler_error(
                'sas_formats gives one value several labels in: '
                ~ found | unique | sort | join(', ')
            ) }}
        {%- endif -%}
    {%- endif -%}
    select 1 as unused where false
{% endtest %}
