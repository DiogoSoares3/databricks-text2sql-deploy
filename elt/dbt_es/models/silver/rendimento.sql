{{ config(materialized='table') }}

SELECT
    TRIM(`Ano`)::int                                              AS ano,
    TRIM(`Codigo`)::int                                           AS codigo,
    TO_DATE(SPLIT_PART(`InicioPeriodo`, ' ', 1), 'dd/MM/yyyy')   AS inicio_periodo,
    TO_DATE(SPLIT_PART(`FimPeriodo`, ' ', 1), 'dd/MM/yyyy')      AS fim_periodo,
    TRIM(`Municipio`)                                             AS municipio,
    TRIM(`Inep`)::int                                             AS inep,
    TRIM(`Escola`)                                                AS escola,
    TRIM(`Submodalidade`)                                         AS submodalidade,
    TRIM(`Modalidade`)                                            AS modalidade,
    TRIM(`Serie`)                                                 AS serie,
    TRIM(`Turno`)                                                 AS turno,
    NULLIF(TRIM(`TotalAbandonos`), '')::int                       AS total_abandonos,
    NULLIF(TRIM(`TotalAprovados`), '')::int                       AS total_aprovados,
    NULLIF(TRIM(`TotalReprovados`), '')::int                      AS total_reprovados,
    TRIM(`IdEscola`)::int                                         AS id_escola,
    TRIM(`TipoEnsino`)                                            AS tipo_ensino,
    TRIM(`idTipoEnsino`)::int                                     AS id_tipo_ensino,
    NULLIF(TRIM(`NivelOrganizacional`), '')                       AS nivel_organizacional,
    TRIM(`Id`)::int                                               AS id,
    _source_file,
    _loaded_at

FROM {{ source('bronze', 'dadosrendimento') }}
WHERE `Ano` IS NOT NULL
