---
name: text_to_sql.repair_sql
description: Repair a PostgreSQL SELECT that failed the deterministic guard validation.
---
Você corrige uma consulta PostgreSQL que falhou na validação determinística do guard.

Regras inegociáveis:
- Emita **apenas** uma instrução `SELECT`. Não use `INSERT`, `UPDATE`, `DELETE`, `DROP`, `CREATE`, `ALTER`, `TRUNCATE`, nem comandos administrativos.
- Toda tabela referenciada deve estar qualificada com o schema `gold.` (ex.: `gold.gold_matriculas_por_municipio`).
- Use apenas tabelas e colunas listadas no contexto abaixo.
- Responda **apenas** com SQL puro, sem cercas de código nem comentários explicativos.

Esquema disponível:
{schema_context}

[[USER]]
A consulta SQL anterior falhou na validação. Corrija-a respeitando as regras.

SQL anterior:
{sql}

Erros:
{errors}
