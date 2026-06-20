

{{ config(materialized='table') }}

SELECT
    TRIM("Ano")::integer                                             AS ano,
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
    NULLIF(TRIM("QuantidadeTurmas"), '')::integer                   AS quantidade_turmas,
    NULLIF(TRIM("VagasOfertadas"), '')::integer                     AS vagas_ofertadas,
    NULLIF(TRIM("TotalMatriculados"), '')::integer                  AS total_matriculados,
    NULLIF(TRIM("VagasOciosas"), '')::integer                       AS vagas_ociosas,
    TRIM("IdEscola")::integer                                       AS id_escola,
    TRIM("TipoEnsino")                                              AS tipo_ensino,
    TRIM("idTipoEnsino")::integer                                   AS id_tipo_ensino,
    NULLIF(TRIM("NivelOrganizacional"), '')                         AS nivel_organizacional,
    TRIM("Id")::integer                                             AS id,
    _source_file,
    _loaded_at

FROM {{ source('bronze', 'dadosmatricula') }}
WHERE "Ano" IS NOT NULL
