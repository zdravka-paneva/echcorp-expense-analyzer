# TechCorp Expense Analyzer (PoC)

Уеб приложение (оптимизирано за смартфон), в което служител качва снимка на касова бележка и/или описва разхода с текст. n8n извлича данните с AI (Gemini 3.8 Flash vision), проверява фирмената политика и записва разхода в Supabase. Практическа задача от Encorp AI Academy (AI automation).

| Слой | Технология |
|---|---|
| Frontend | Next.js 16 (App Router, TypeScript, Tailwind), изцяло vibecoded с Claude Code, деплой във Vercel (`fra1`) |
| Backend logic | n8n: WF-1 Expense Intake, WF-2 Expense History, WF-9 Error Handler |
| AI | Google Gemini 3.8 Flash, temperature 0, Structured Output Parser |
| Database | Supabase (Frankfurt), схема създадена само през Supabase MCP |

## Как работи
1. Служителят въвежда **име, фамилия и служебен номер**, прикача снимка (JPG, JPEG, PNG, WEBP, GIF) и/или пише коментар.
2. Браузърът компресира снимката до 1600 px и я праща към `/api/expenses` (сървърът проверява полетата и magic bytes на файла).
3. n8n проверява, че служителят съществува в `users`, филтрира коментара за jailbreak, качва снимката в приватен bucket, AI извлича търговец, дата, сума, валута и категория.
4. **Policy engine** (детерминистичен Code node) решава Approved / Rejected / Manual Review с причина и записва в `expenses`.
5. Секция **История** показва разходите на служителя, общата сума и разбивка по категория и статус. Обновява се автоматично и с бутон „Обнови“.

**Бонус:** таб **„Финансов директор“**. Директорът (роля `cfo`) пише въпроси на естествен език („кои разходи чакат одобрение?“), а AI агент в n8n отговаря с точни числа от SQL и семантично търсене във векторната база (pgvector + `gemini-embedding-2`).

Подробно: [docs/architecture.md](docs/architecture.md) · [docs/business-rules.md](docs/business-rules.md) · [docs/security.md](docs/security.md) · [docs/testing.md](docs/testing.md) · [docs/n8n-setup.md](docs/n8n-setup.md)

## Локално стартиране
```bash
npm install
cp .env.example .env.local   # попълни N8N_BASE_URL и N8N_WEBHOOK_SECRET
npm run dev
```

## Деплой (Vercel)
```bash
vercel link
vercel env add N8N_BASE_URL production
vercel env add N8N_WEBHOOK_SECRET production --sensitive
git push   # push в main → Production
```
След промяна на env променлива е нужен нов деплой.

## n8n
Импортирай `n8n/workflows/*.json` и свържи credentials по [docs/n8n-setup.md](docs/n8n-setup.md). JSON файловете се генерират от `scripts/build-n8n-workflows.py` и `prompts/`. Не съдържат ключове (проверка: `grep -riE "sb_secret|eyJhbGci|api[_-]?key|AIza" n8n/`).

## Тестове
```bash
node scripts/test-policy.mjs                      # policy engine, 23 случая
BASE_URL=http://localhost:3000 bash scripts/run-e2e-tests.sh
```

## Структура
```
src/app/api/{expenses,history}/route.ts   server-side proxy към n8n
src/components/ExpenseApp.tsx             UI
src/lib/                                  договор, валидация, n8n клиент, компресия
supabase/migrations/                      миграции, приложени през MCP
n8n/workflows/                            експорти на workflow-ите
prompts/                                  системни промптове
docs/                                     документация и ADR
scripts/                                  генератор и тестове
```
