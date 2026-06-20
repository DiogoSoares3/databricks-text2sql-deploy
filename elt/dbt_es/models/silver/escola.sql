{{ config(materialized='table') }}

SELECT
    TRIM(`Ano`)::int                                          AS ano,
    TRIM(`Codigo`)::int                                       AS codigo,
    TRIM(`Inep`)::int                                         AS inep,
    TRIM(`Escola`)                                            AS escola,
    TRIM(`Municipio`)                                         AS municipio,
    TRIM(`Localizacao`)                                       AS localizacao,
    TRIM(`Situacao`)                                          AS situacao,
    TRIM(`Endereco`)                                          AS endereco,
    NULLIF(TRIM(`Numero`), '')                                AS numero,
    TRIM(`Bairro`)                                            AS bairro,
    REGEXP_REPLACE(TRIM(`Cep`), '[^0-9]', '')                AS cep,
    NULLIF(REGEXP_REPLACE(`Telefone`, '[^0-9]', ''), '')     AS telefone,
    LOWER(TRIM(`Email`))                                      AS email,
    TRIM(`TipoEnsino`)                                        AS tipo_ensino,
    TRIM(`idTipoEnsino`)::int                                 AS id_tipo_ensino,
    TRIM(`NivelOrganizacional`)                               AS nivel_organizacional,
    TRIM(`IdEscola`)::int                                     AS id_escola,
    TRIM(`Id`)::int                                           AS id,
    _source_file,
    _loaded_at

FROM {{ source('bronze', 'dadosescola') }}
WHERE `Ano` IS NOT NULL
