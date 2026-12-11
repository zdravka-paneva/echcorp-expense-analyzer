# Сигурност

## Карта на сикретите
| Сикрет | Къде живее | Никога в |
|---|---|---|
| Supabase service_role ключ | n8n Credentials („Supabase TechCorp“) | репо, Vercel, браузър |
| Gemini API ключ | n8n Credentials | репо, Vercel |
| `N8N_WEBHOOK_SECRET` | Vercel env (sensitive) + n8n Header Auth | `NEXT_PUBLIC_*`, репо |
| `N8N_BASE_URL` | Vercel env | клиентски код |
| Supabase DB парола | password manager | навсякъде другаде |
| Supabase MCP достъп | OAuth сесия в Claude Code | `.mcp.json` (само URL, без токен) |

## Jailbreak защита (5 слоя)
1. **Лимит на входа:** коментар ≤ 1000 символа (Next.js + n8n).
2. **Детекция:** regex (BG + EN шаблони) + LLM класификатор „Jailbreak check“ (Structured Output).
3. **Отделяне и логване:** инжектираната част се записва в `jailbreak_attempts`, към модела отива само `clean_comment`.
4. **Prompt hardening:** коментарът е в `<employee_comment>`, секция SECURITY с най-висок приоритет, поле `suspicious_instructions_found` за текст в снимката.
5. **Ограничен ефект:** моделът няма tools и достъп до базата, решението е в код, а при съмнение `Approved` става `Manual Review`.

## STRIDE накратко
| Заплаха | Мярка |
|---|---|
| Spoofing (чужд служител) | имена + ID се проверяват в n8n при всяка заявка; еднакъв отговор за грешно име или ID |
| Tampering (подправен файл) | magic bytes проверка, MIME allowlist, 4 MB лимит, безопасно име на файла |
| Repudiation | `execution_id` във всеки запис, `error_logs`, `jailbreak_attempts` |
| Information disclosure | сикретите само на сървъра; приватен bucket; RLS; общи съобщения за грешки без вътрешни детайли |
| DoS | лимити на размера; препоръка: Vercel Firewall rate limit 10/мин на IP за `/api/expenses` |
| Elevation of privilege | jailbreak не може да промени статуса (решава кодът) |

## Известни ограничения (PoC)
- Имена + служебен номер не са истинска автентикация. За продукция: SSO / magic link.
- Инжекция, открита само в снимката (`suspicious_instructions_found`), води до Manual Review, но не се записва в `jailbreak_attempts`.
- `image_url` сочи към приватния обект в Storage. Отваря се само със service ключ или signed URL.

## Сканиране за сикрети
1. **Лаптоп:** gitleaks pre-commit hook (`.pre-commit-config.yaml`; `pre-commit install`). `gitleaks git -v` по цялата история: няма находки (единственото фалшиво попадение, празен placeholder в първата версия на `.env.example`, е в `.gitleaksignore`).
2. **GitHub:** Secret scanning + Push protection (Settings → Code security).
3. **n8n експорти:** `grep -nE "sk-|AIza|Bearer |eyJ|-----BEGIN" n8n/workflows/*.json` не намира нищо.
4. **Claude Code:** deny правила в `.claude/settings.json` за `.env*`, `secrets/**`, `service-account*.json`, `.vercel/**`.
