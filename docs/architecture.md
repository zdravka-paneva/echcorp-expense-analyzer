# Архитектура

```mermaid
flowchart LR
  B[Браузър<br/>Next.js UI] -->|POST /api/expenses<br/>POST /api/history| P[Next.js route handlers<br/>Vercel fra1]
  P -->|X-Webhook-Secret| W1[n8n WF-1<br/>Expense Intake]
  P -->|X-Webhook-Secret| W2[n8n WF-2<br/>Expense History]
  W1 --> G[Gemini 3.8 Flash<br/>vision, temp 0]
  W1 --> S[(Supabase<br/>Frankfurt)]
  W2 --> S
  W1 -. грешка .-> W9[n8n WF-9<br/>Error Handler]
  W2 -. грешка .-> W9
  W9 --> S
```

## WF-1 Expense Intake (`POST /webhook/expense`)
1. **Webhook** (Header Auth, Respond: Using „Respond to Webhook“ node).
2. **Normalize input**: валидира отново имена, ID, коментар ≤ 1000, MIME на файла.
3. **Find employee** + **Verify employee**: имена + ID трябва да са на един ред в `users`. Иначе **403 UNKNOWN_EMPLOYEE** и нищо не се записва.
4. **Jailbreak check** (LLM класификатор) + regex в **Guardrails result**. При открит jailbreak → ред в `jailbreak_attempts`, продължава се с изчистения коментар.
5. **Upload receipt to Storage** (приватен bucket `receipts`).
6. **Extract & classify** (Basic LLM Chain + Structured Output Parser, image или text-only вариант).
7. **Policy engine** (Code node) → **Readable?** → **Save expense** → **Respond 200**.
8. Грешки (нечетима бележка, AI, Storage, DB) → **Build error** → `error_logs` → **Respond 422/500** с човешко съобщение.

## WF-2 Expense History (`POST /webhook/history`)
Валидира служителя по същия начин, чете `expenses` по `user_id`, агрегира общо, одобрено, по категория и по статус.

## WF-3 CFO Assistant (`POST /webhook/cfo-chat`) — бонус
Проверява имена + ID **и роля `cfo`** при всяко съобщение (иначе 403). AI Agent (Gemini Flash, Simple Memory по `user_id:session_id`) с три read-only инструмента: `expense_summary` и `list_expenses` (SQL функции за точни числа) и `search_expenses` (векторно търсене). Виж `docs/adr/0004-cfo-assistant-rpc-tools.md`.

## WF-4 Sync Expenses to Vector Store — бонус
На всеки 5 минути чете `expenses_to_embed`, прави по един текстов документ на разход и го записва в `expense_documents` с `gemini-embedding-2` (3072 измерения).

## WF-9 Error Handler
Error Trigger → Format error → `error_logs` (source = `error_workflow`). Задава се като Error Workflow на WF-1 и WF-2. Задейства се **само при production изпълнения**.

## База данни
| Таблица | Предназначение |
|---|---|
| `users` | служители (`first_name`, `last_name`, `employee_id` unique, `role` employee/cfo) |
| `expenses` | разходи: снимка (URL), търговец, дата, сума, валута, `amount_bgn`, категория, статус + причина, `ai_extraction` jsonb, `policy_version` |
| `jailbreak_attempts` | отделените инжектирани инструкции |
| `error_logs` | очаквани и неочаквани грешки |
| `expense_documents` | векторна база (pgvector, 3072 dims) за CFO асистента |

RLS е включен на всички таблици без policies, а правата на `anon`/`authenticated` са отнети. Достъп има само `service_role` (n8n).
