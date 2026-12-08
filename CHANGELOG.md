# Changelog

## 0.1.0 (2026-12-08)
- Supabase схема през MCP: `users`, `expenses`, `jailbreak_attempts`, `error_logs`, приватен bucket `receipts`, RLS навсякъде.
- Next.js UI (mobile-first): служител, нов разход със снимка/коментар, история с обобщения.
- Server-side proxy `/api/expenses` и `/api/history` със zod и magic bytes проверка.
- n8n WF-1 (прием, jailbreak филтър, Gemini vision, policy engine), WF-2 (история), WF-9 (Error Handler).
- Policy engine тестове и e2e скрипт.
