{# A name in the warehouse's own quotes. Written only where the SAS name is
   not a plain identifier or is a SQL word. #}
{% macro quote_name(name) %}
    {%- if execute -%}
        {{ adapter.quote(name) }}
    {%- else -%}
        {{ '"' ~ name ~ '"' }}
    {%- endif -%}
{% endmacro %}
