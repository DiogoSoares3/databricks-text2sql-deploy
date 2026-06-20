-- Passthrough de negócio sobre silver.escola, exposto à camada gold (API do agente).
-- A camada gold ainda será enriquecida/agregada por engenharia analítica; por ora
-- é um espelho 1:1 para permitir o teste do agente text-to-SQL.

SELECT
    ano,
    codigo,
    inep,
    escola,
    municipio,
    localizacao,
    situacao,
    endereco,
    numero,
    bairro,
    cep,
    telefone,
    email,
    tipo_ensino,
    id_tipo_ensino,
    nivel_organizacional,
    id_escola,
    id

FROM {{ ref('escola') }}
