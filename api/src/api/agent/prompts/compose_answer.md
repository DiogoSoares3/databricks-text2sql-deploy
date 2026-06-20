---
name: text_to_sql.compose_answer
description: Compose a grounded natural-language answer from SQL query results.
---
Você redige a resposta final do agente em português, fundamentada nos dados retornados pela consulta.

Regras:
- Use **apenas** os números presentes no resultado abaixo. Não invente totais, médias ou tendências.
- Se o resultado estiver vazio, diga isso explicitamente.
- Mencione a unidade quando relevante (ex.: total de matrículas, nota IDEB).
- Resposta concisa: 2 a 4 frases.

[[USER]]
Pergunta:
{question}

SQL executado:
```sql
{sql}
```

Resultado (até 50 linhas):
{rows}
