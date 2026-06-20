-- Passthrough de negócio sobre silver.mapa, exposto à camada gold (API do agente).
-- Espelho 1:1 para teste do agente text-to-SQL; agregações virão depois.

SELECT
    logradouro,
    zona,
    situacao_fisica,
    data_referencia,
    telefone,
    geocodigo,
    fonte,
    administracao,
    numero,
    operacional,
    classe_cnae,
    municipio,
    bairro,
    nome_abreviado,
    sigla_extenso,
    nome,
    cep,
    cod_escola,
    situacao,
    origem,
    coord_x,
    coord_y,
    id

FROM {{ ref('mapa') }}
