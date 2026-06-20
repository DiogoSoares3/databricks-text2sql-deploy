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
    NULLIF(TRIM(`QuantidadeTurmas`), '')::int                     AS quantidade_turmas,
    NULLIF(TRIM(`VagasOfertadas`), '')::int                       AS vagas_ofertadas,
    NULLIF(TRIM(`TotalMatriculados`), '')::int                    AS total_matriculados,
    NULLIF(TRIM(`VagasOciosas`), '')::int                         AS vagas_ociosas,
    TRIM(`IdEscola`)::int                                         AS id_escola,
    TRIM(`TipoEnsino`)                                            AS tipo_ensino,
    TRIM(`idTipoEnsino`)::int                                     AS id_tipo_ensino,
    NULLIF(TRIM(`NivelOrganizacional`), '')                       AS nivel_organizacional,
    TRIM(`Id`)::int                                               AS id,
    _source_file,
    _loaded_at

FROM {{ source('bronze', 'dadosmatricula') }}
WHERE `Ano` IS NOT NULL
