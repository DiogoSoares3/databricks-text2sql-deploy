-- Passthrough de negócio sobre silver.matricula, exposto à camada gold (API do agente).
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
    quantidade_turmas,
    vagas_ofertadas,
    total_matriculados,
    vagas_ociosas,
    id_escola,
    tipo_ensino,
    id_tipo_ensino,
    nivel_organizacional,
    id

FROM {{ ref('matricula') }}
