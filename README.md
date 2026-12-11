# TechCorp Expense Analyzer

**Живо приложение:** https://echcorp-expense-analyzer.vercel.app

## Какво прави
Служителите на TechCorp губят касови бележки и попълват грешно таблици с разходи. В това PoC уеб приложение (оптимизирано за смартфон) служителят се идентифицира с име и служебен номер, снима бележката и/или описва разхода с текст. Системата с AI извлича търговец, дата, сума, валута и категория, проверява фирмената политика (8 правила) и записва разхода като **Approved / Rejected / Manual Review** с причина. Секция „История“ показва разходите му, общата сума и разбивка по категория и статус. Бонус: финансовият директор пита AI асистент за разходите на естествен език.

## Архитектура
```
Браузър (Next.js, Vercel fra1)
  → /api/expenses · /api/history · /api/cfo-chat   (server-side proxy: zod, magic bytes, X-Webhook-Secret)
    → n8n webhooks (Header Auth)
      → Gemini 3.8 Flash (vision, temperature 0) · gemini-embedding-2
      → Supabase (Postgres + pgvector + приватен Storage bucket, Frankfurt)
```
- **AI извлича, кодът решава:** моделът само чете и категоризира; статусът се определя от детерминистичен Code node „Policy engine“ ([правилата](docs/business-rules.md)).
- **Браузърът не вижда нито един сикрет**, нито URL-а на n8n. RLS е включен на всички таблици, достъп има само n8n (service_role).
- Схемата е създадена изцяло с Claude Code през **Supabase MCP**, без ръчно писан SQL ([миграциите](supabase/migrations/)).
- Подробно: [architecture](docs/architecture.md) · [security](docs/security.md) · [testing](docs/testing.md) · [ADR](docs/adr/)

## n8n потоци
| Поток | Тригер | Какво прави |
|---|---|---|
| WF-1 Expense Intake | Webhook `POST /webhook/expense` (Header Auth) | Валидира входа, проверява служителя в `users` (иначе 403), филтрира коментара за jailbreak (regex + LLM → `jailbreak_attempts`), качва снимката в Storage, Gemini извлича JSON (Structured Output Parser), Policy engine решава статуса, записва в `expenses`. Грешки (черна снимка, AI, Supabase) → `error_logs` + съобщение към фронтенда |
| WF-2 Expense History | Webhook `POST /webhook/history` (Header Auth) | Проверява служителя и връща разходите му + общо, по категория и по статус |
| WF-3 CFO Assistant (бонус) | Webhook `POST /webhook/cfo-chat` (Header Auth) | Проверява роля `cfo` при всяко съобщение; AI Agent с read-only инструменти: SQL функции за точни суми/списъци и векторно търсене |
| WF-4 Sync Vector Store (бонус) | Schedule, на всеки 5 мин | Векторизира новите разходи в `expense_documents` (pgvector, gemini-embedding-2) |
| WF-9 Error Handler | Error Trigger | Отделен Error Workflow: записва всяко неочаквано срутване на WF-1…WF-3 в `error_logs` |

JSON файловете са в [`n8n/workflows/`](n8n/workflows/) и не съдържат ключове (проверка: `grep -nE "sk-|AIza|Bearer |eyJ|-----BEGIN" n8n/workflows/*.json` не намира нищо). Генерират се от [`scripts/build-n8n-workflows.py`](scripts/build-n8n-workflows.py) и [`prompts/`](prompts/).

## Променливи и credentials
**Vercel / `.env.local`** (виж [`.env.example`](.env.example)), само на сървъра, без `NEXT_PUBLIC_`:
- `N8N_BASE_URL`
- `N8N_WEBHOOK_SECRET`

**n8n credentials** (ключовете живеят само тук, криптирани):
- `Supabase API`: Host + Service Role Secret
- `Google Gemini (PaLM) API`: API ключ (с billing и бюджетна аларма)
- `Header Auth`: име `X-Webhook-Secret`, стойност = `N8N_WEBHOOK_SECRET`

## Стартиране локално
```bash
npm install
cp .env.example .env.local      # попълни двете стойности
npm run dev                     # http://localhost:3000
node scripts/test-policy.mjs    # 23 теста на policy engine
pip install pre-commit && pre-commit install   # gitleaks hook срещу сикрети в commit-и
```
n8n: импортирай `n8n/workflows/*.json` и свържи credentials по [docs/n8n-setup.md](docs/n8n-setup.md).

## Деплой
- **Frontend:** Vercel (Hobby, регион `fra1`), автоматичен деплой при push в `main`; env променливите се въвеждат в Vercel → Settings → Environment Variables.
- **Database:** Supabase, регион Frankfurt; промени в схемата само през MCP `apply_migration`.
- **n8n:** собствен инстанс с HTTPS; workflow-ите трябва да са **Published**.

## Ограничения и следващи стъпки
- Имена + служебен номер не са истинска автентикация (изискване на PoC). Следващ етап: вход със SSO / magic link.
- Ръчното одобряване на „Manual Review“ разходи става в Supabase; CFO асистентът е само за четене.
- Обработката отнема 10–20 s (две AI заявки). Безплатният Gemini ключ удря лимит след ~10 разхода, затова е включен billing.
- Лимитите са в лева, бележките в евро → фиксиран курс 1.95583 ([ADR 0001](docs/adr/0001-eur-bgn.md)).
- Vercel Hobby е само за некомерсиална употреба; за реален клиент: Vercel Pro или собствен сървър.
- Препоръки: Vercel Firewall rate limit за `/api/expenses`, ограничение на Gemini ключа по IP на n8n сървъра.
