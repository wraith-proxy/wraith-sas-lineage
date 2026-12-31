{# The SAS run clock as a dbt variable: `run_date` (a date) or
   `run_datetime`, both default to now. `ops` are intnx steps as
   [interval, count, align]; `fmt` is a strftime pattern, empty for SAS's own
   day count (or seconds for a datetime and a time). Outside dbt (SQLFluff's
   templater has no `modules`) it prints a name no table has, so a query
   that ran it would fail loudly. #}
{% macro run_date(kind, ops, fmt, upper) %}
    {%- if modules is not defined -%}
        run_date_needs_dbt_modules
    {%- else -%}
        {%- set name = 'run_date' if kind == 'date' else 'run_datetime' -%}
        {%- set text = var(name, modules.datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')) | string -%}
        {%- set text = text ~ ' 00:00:00' if text | length == 10 else text -%}
        {%- set now = modules.datetime.datetime.strptime(text[:19], '%Y-%m-%d %H:%M:%S') -%}
        {%- set epoch = modules.datetime.datetime(1960, 1, 1) -%}
        {%- if kind == 'datetime' -%}
            {{ ((now - epoch).total_seconds()) | int }}
        {%- elif kind == 'time' -%}
            {{ now.hour * 3600 + now.minute * 60 + now.second }}
        {%- else -%}
            {%- set ns = namespace(day=now.date()) -%}
            {%- for op in ops -%}
                {%- set interval = op[0] -%}
                {%- set count = op[1] -%}
                {%- set align = op[2] -%}
                {%- if interval == 'day' -%}
                    {%- set ns.day = ns.day + modules.datetime.timedelta(days=count) -%}
                {%- else -%}
                    {%- if interval == 'year' and align != 's' -%}
                        {%- set start = modules.datetime.date(ns.day.year + count, 1, 1) -%}
                        {%- set stop = modules.datetime.date(ns.day.year + count + 1, 1, 1) -%}
                    {%- else -%}
                        {%- set months = count * 12 if interval == 'year' else count -%}
                        {%- set total = ns.day.year * 12 + ns.day.month - 1 + months -%}
                        {%- set start = modules.datetime.date(total // 12, total % 12 + 1, 1) -%}
                        {%- set after = total + 1 -%}
                        {%- set stop = modules.datetime.date(after // 12, after % 12 + 1, 1) -%}
                    {%- endif -%}
                    {%- if align == 'e' -%}
                        {%- set ns.day = stop - modules.datetime.timedelta(days=1) -%}
                    {%- elif align == 's' -%}
                        {%- set last = (stop - start).days -%}
                        {%- set ns.day = start + modules.datetime.timedelta(days=([ns.day.day, last] | min) - 1) -%}
                    {%- else -%}
                        {%- set ns.day = start -%}
                    {%- endif -%}
                {%- endif -%}
            {%- endfor -%}
            {%- if fmt == '' -%}
                {{ (ns.day - epoch.date()).days }}
            {%- elif upper -%}
                {{ ns.day.strftime(fmt) | upper }}
            {%- else -%}
                {{ ns.day.strftime(fmt) }}
            {%- endif -%}
        {%- endif -%}
    {%- endif -%}
{% endmacro %}
