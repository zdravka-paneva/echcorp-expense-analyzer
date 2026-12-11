# Настройка на n8n (ръчни стъпки)

> Ключовете се въвеждат **само в n8n UI**. Не ги поставяй в промпт, в чат или в поле на HTTP Request.

## 1. Credentials
1. **Supabase API** → име `Supabase TechCorp`. Host: `https://gbsyfyivblrvjkblndxy.supabase.co`. Service Role Secret: от Supabase → Project Settings → API Keys → secret ключ.
2. **Google Gemini (PaLM) API** → име `Gemini`. Ключ от [Google AI Studio](https://aistudio.google.com/apikey) (отделен ключ с лимит).
3. **Header Auth** → име `TechCorp Webhook Secret`. Name: `X-Webhook-Secret`. Value: резултатът от `openssl rand -hex 32` (същата стойност отива във Vercel като `N8N_WEBHOOK_SECRET`).

## 2. Импорт
1. Workflows → Import from File → `n8n/workflows/WF-9-error-handler.json`. Избери credential `Supabase TechCorp` в „Log to error_logs“. Запази.
2. Импортирай `WF-1-expense-intake.json` и `WF-2-expense-history.json`.
3. Във всеки node с червен триъгълник избери credential: Webhook → `TechCorp Webhook Secret`; Supabase nodes и „Upload receipt to Storage“ → `Supabase TechCorp`; „Gemini Flash (temp 0)“ → `Gemini`.
4. Workflow Settings → **Error Workflow** → `WF-9 Error Handler` (на WF-1 и WF-2).
5. **Publish** на WF-1 и WF-2 (Save ≠ live).

## 3. Проверка с curl (production URL `/webhook/…`, не `/webhook-test/…`)
```bash
curl -s -X POST "$N8N_BASE_URL/webhook/history" \
  -H "X-Webhook-Secret: $N8N_WEBHOOK_SECRET" -H "Content-Type: application/json" \
  -d '{"firstName":"Иван","lastName":"Петров","employeeId":"TC-1001"}'
```

## 4. Бонус: CFO асистент (WF-3 и WF-4)
1. Импортирай `n8n/workflows/WF-4-sync-vector-store.json`. Избери credentials: „Get new expenses“ и „Insert into vector store“ → `Supabase TechCorp`; „Gemini embeddings (insert)“ → `Gemini`. Натисни **Execute workflow** веднъж (векторизира съществуващите разходи), после **Publish** (работи на всеки 5 минути).
2. Импортирай `n8n/workflows/WF-3-cfo-assistant.json`. Credentials: Webhook → `TechCorp Webhook Secret`; „Find employee“, „Log error“, „expense_summary“, „list_expenses“, „search_expenses“ → `Supabase TechCorp`; „Gemini Flash (CFO)“ и „Gemini embeddings (search)“ → `Gemini`. Settings → Error Workflow = WF-9. **Publish**.
3. В приложението: таб **„Финансов директор“** → Петя Стоянова, `CFO-001`.
