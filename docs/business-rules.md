# Фирмена политика за разходите (policy engine)

Решението се взима от детерминистичния Code node **„Policy engine“** в `WF-1 Expense Intake`. AI моделът само извлича данните и **предлага** статус (`proposed_status` се пази в `ai_extraction` за справка, но не се ползва).

- Лимитите са в **лева**, включителни („до 50“ = ≤ 50).
- От 01.01.2026 бележките в България са в евро → превръщане по фиксирания курс **1 EUR = 1.95583 BGN** (виж `docs/adr/0001-eur-bgn.md`). Резултатът се записва в `expenses.amount_bgn`.
- Друга валута или липсваща сума при категория с лимит → **Manual Review**.

| Ред | Категория | Политика | До лимита | Над лимита / специално |
|---|---|---|---|---|
| 1 | `tobacco` или `has_tobacco` | 3 | Rejected | Rejected |
| 2 | `food` + алкохол | 1 | Rejected | Rejected |
| 3 | категория с лимит без сума в BGN/EUR | — | Manual Review | Manual Review |
| 4 | `food` (50 лв.) | 1 | Approved | Manual Review |
| 5 | `business_meal` (400 лв.) | 2 | Approved (алкохолът е позволен) | Manual Review |
| 6 | `local_transport` (30 лв.) | 4 | Approved | Rejected |
| 7 | `travel` | 5 | Manual Review | Manual Review |
| 8 | `it_equipment` (600 лв.) | 6 | Approved | Rejected |
| 9 | `training` | 7 | Approved, ако е свързано с длъжността | иначе Manual Review |
| 10 | всичко останало (`other`) | 8 | Manual Review | Manual Review |

**Safety overrides** (след правилата): `Approved` става `Manual Review`, ако е открит jailbreak в коментара или инжекция в снимката, или ако `confidence < 0.6`.

**Сива зона:** храна и цигари на една бележка → отказ на цялата бележка (правило 1 е преди правило 4).

Версия на политиката: `policy_version` във всеки запис (`v1.0-2026-12-08`).
