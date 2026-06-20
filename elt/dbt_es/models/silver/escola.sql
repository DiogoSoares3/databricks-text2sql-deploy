
{{ config(materialized='table') }}

SELECT
    TRIM("Ano")::integer                                         AS ano,
    TRIM("Codigo")::integer                                     AS codigo,
    TRIM("Inep")::integer                                       AS inep,
    TRIM("Escola")                                              AS escola,
    TRIM("Municipio")                                           AS municipio,
    TRIM("Localizacao")                                         AS localizacao,
    TRIM("Situacao")                                            AS situacao,
    TRIM("Endereco")                                            AS endereco,
    NULLIF(TRIM("Numero"), '')                                  AS numero,
    TRIM("Bairro")                                              AS bairro,
    REGEXP_REPLACE(TRIM("Cep"), '[^0-9]', '', 'g')             AS cep,
    NULLIF(REGEXP_REPLACE("Telefone", '[^0-9]', '', 'g'), '')  AS telefone,
    LOWER(TRIM("Email"))                                        AS email,
    TRIM("TipoEnsino")                                          AS tipo_ensino,
    TRIM("idTipoEnsino")::integer                               AS id_tipo_ensino,
    TRIM("NivelOrganizacional")                                 AS nivel_organizacional,
    TRIM("IdEscola")::integer                                   AS id_escola,
    TRIM("Id")::integer                                         AS id,
    _source_file,
    _loaded_at

FROM {{ source('bronze', 'dadosescola') }}
WHERE "Ano" IS NOT NULL