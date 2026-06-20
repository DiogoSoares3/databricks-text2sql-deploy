-- Override dbt's default schema naming to avoid the "<target>_<schema>" double-prefix.
-- Without this, dbt would create schemas like "grupo1_bronze" instead of "bronze".
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
