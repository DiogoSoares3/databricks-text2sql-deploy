

{{ config(materialized='table') }}

SELECT
    TRIM("Ano")::integer                                            AS ano,
    TRIM("Codigo")::integer                                         AS codigo,
    TO_DATE(SPLIT_PART("InicioPeriodo", ' ', 1), 'DD/MM/YYYY')     AS inicio_periodo,
    TO_DATE(SPLIT_PART("FimPeriodo", ' ', 1), 'DD/MM/YYYY')        AS fim_periodo,
    TRIM("Municipio")                                               AS municipio,
    TRIM("Inep")::integer                                           AS inep,
    TRIM("Escola")                                                  AS escola,
    TRIM("Submodalidade")                                           AS submodalidade,
    TRIM("Modalidade")                                              AS modalidade,
    TRIM("Serie")                                                   AS serie,
    TRIM("Turno")                                                   AS turno,
    NULLIF(TRIM("TotalAbandonos"), '')::integer                     AS total_abandonos,
    NULLIF(TRIM("TotalAprovados"), '')::integer                     AS total_aprovados,
    NULLIF(TRIM("TotalReprovados"), '')::integer                    AS total_reprovados,
    TRIM("IdEscola")::integer                                       AS id_escola,
    TRIM("TipoEnsino")                                              AS tipo_ensino,
    TRIM("idTipoEnsino")::integer                                   AS id_tipo_ensino,
    NULLIF(TRIM("NivelOrganizacional"), '')                         AS nivel_organizacional,
    TRIM("Id")::integer                                             AS id,
    _source_file,
    _loaded_at

FROM {{ source('bronze', 'dadosrendimento') }}
WHERE "Ano" IS NOT NULL