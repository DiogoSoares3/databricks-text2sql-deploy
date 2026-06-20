{{ config(materialized='table') }}

SELECT
    TRIM(`LOGRADOURO`)                                       AS logradouro,
    TRIM(`ZONA`)                                             AS zona,
    NULLIF(TRIM(`SITUACFISI`), '')                           AS situacao_fisica,
    TRIM(`DATA`)                                             AS data_referencia,
    NULLIF(REGEXP_REPLACE(`TELEFONE`, '[^0-9]', ''), '')    AS telefone,
    TRIM(`GEOCODIGO`)                                        AS geocodigo,
    TRIM(`FONTE`)                                            AS fonte,
    TRIM(`ADMINISTRA`)                                       AS administracao,
    NULLIF(TRIM(`NUMERO`), '')                               AS numero,
    TRIM(`OPERACION`)                                        AS operacional,
    TRIM(`CLASSECNAE`)                                       AS classe_cnae,
    TRIM(`MUNICIPIO`)                                        AS municipio,
    TRIM(`BAIRRO`)                                           AS bairro,
    TRIM(`NOMEABREV`)                                        AS nome_abreviado,
    TRIM(`SIGLAEXTEN`)                                       AS sigla_extenso,
    TRIM(`NOME`)                                             AS nome,
    REGEXP_REPLACE(TRIM(`CEP`), '[^0-9]', '')              AS cep,
    TRIM(`CODESCOLA`)                                        AS cod_escola,
    TRIM(`SITUACAO`)                                         AS situacao,
    NULLIF(TRIM(`ORIGEM`), '')                               AS origem,
    REPLACE(TRIM(`COORDX`), ',', '.')::double                AS coord_x,
    REPLACE(TRIM(`COORDY`), ',', '.')::double                AS coord_y,
    TRIM(`Id`)::int                                          AS id,
    _source_file,
    _loaded_at

FROM {{ source('bronze', 'mapaeducacao') }}
-- `id` is the primary key. A handful of source rows carry a non-integer Id which
-- Databricks casts to NULL (Postgres would have errored); drop them so the PK
-- contract (not_null + unique) holds.
WHERE `NOME` IS NOT NULL
  AND TRIM(`Id`) RLIKE '^[0-9]+$'
