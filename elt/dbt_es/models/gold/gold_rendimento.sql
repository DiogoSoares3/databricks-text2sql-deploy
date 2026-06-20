-- Passthrough de negócio sobre silver.rendimento, exposto à camada gold (API do agente).
-- Espelho 1:1 para teste do agente text-to-SQL; agregações virão depois.

SELECT
    ano,
    codigo,
    inicio_periodo,
    fim_periodo,
    municipio,
    inep,
    escola,
    submodalidade,
    modalidade,
    serie,
    turno,
    total_abandonos,
    total_aprovados,
    total_reprovados,
    id_escola,
    tipo_ensino,
    id_tipo_ensino,
    nivel_organizacional,
    id

FROM {{ ref('rendimento') }}
