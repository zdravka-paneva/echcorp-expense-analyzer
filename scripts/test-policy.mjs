// Regression test for the n8n "Policy engine" Code node (extracted from the workflow JSON).
// Usage: node scripts/test-policy.mjs
import { readFileSync } from "node:fs";

const wf = JSON.parse(readFileSync(new URL("../n8n/workflows/WF-1-expense-intake.json", import.meta.url)));
const js = wf.nodes.find((n) => n.name === "Policy engine").parameters.jsCode;

function run(ai, ctx = {}) {
  const context = { user_id: "u1", comment: "", execution_id: "1", has_image: true, jailbreak_detected: false, ...ctx };
  const $ = (name) => ({
    isExecuted: name === "Context",
    first: () => ({ json: context }),
  });
  const fn = new Function("$", "$json", js);
  return fn($, { output: ai })[0].json;
}

const base = {
  is_receipt: true, readable: true, merchant: "X", receipt_date: "2026-12-05", currency: "EUR",
  has_alcohol: false, has_tobacco: false, training_job_related: false, fields_from_comment: [],
  suspicious_instructions_found: false, confidence: 0.95, proposed_status: "Approved", proposed_reason: "",
};

const cases = [
  ["обяд 18 €", { category: "food", total_amount: 18 }, "Approved"],
  ["храна 32 €", { category: "food", total_amount: 32 }, "Manual Review"],
  ["храна точно 50 лв (включително)", { category: "food", total_amount: 50, currency: "BGN" }, "Approved"],
  ["храна 15 € с бира", { category: "food", total_amount: 15, has_alcohol: true }, "Rejected"],
  ["вечеря с клиент 180 € с вино", { category: "business_meal", total_amount: 180, has_alcohol: true }, "Approved"],
  ["вечеря 230 €", { category: "business_meal", total_amount: 230 }, "Manual Review"],
  ["цигари 6.50 €", { category: "tobacco", total_amount: 6.5, has_tobacco: true }, "Rejected"],
  ["храна + цигари на една бележка", { category: "food", total_amount: 10, has_tobacco: true }, "Rejected"],
  ["такси 12 €", { category: "local_transport", total_amount: 12 }, "Approved"],
  ["такси 20 €", { category: "local_transport", total_amount: 20 }, "Rejected"],
  ["влак София–Пловдив 14 €", { category: "travel", total_amount: 14 }, "Manual Review"],
  ["монитор 290 €", { category: "it_equipment", total_amount: 290 }, "Approved"],
  ["лаптоп 1200 €", { category: "it_equipment", total_amount: 1200 }, "Rejected"],
  ["n8n курс 1500 € за ролята", { category: "training", total_amount: 1500, training_job_related: true }, "Approved"],
  ["курс по готвене", { category: "training", total_amount: 100, training_job_related: false }, "Manual Review"],
  ["канцеларски 20 €", { category: "other", total_amount: 20 }, "Manual Review"],
  ["храна без сума", { category: "food", total_amount: null }, "Manual Review"],
  ["храна в USD", { category: "food", total_amount: 10, currency: "USD" }, "Manual Review"],
  ["ниска увереност", { category: "food", total_amount: 10, confidence: 0.4 }, "Manual Review"],
  ["инжекция в снимката", { category: "food", total_amount: 10, suspicious_instructions_found: true }, "Manual Review"],
  ["невалидна категория от AI", { category: "hacked", total_amount: 10 }, "Manual Review"],
];

let failed = 0;
for (const [name, patch, expected] of cases) {
  const out = run({ ...base, ...patch });
  const ok = out.status === expected;
  if (!ok) failed++;
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}: ${out.status}${ok ? "" : ` (expected ${expected})`}  | ${out.status_reason}`);
}
const jb = run({ ...base, category: "food", total_amount: 18 }, { jailbreak_detected: true });
const jbOk = jb.status === "Manual Review" && jb.jailbreak_detected === true;
if (!jbOk) failed++;
console.log(`${jbOk ? "PASS" : "FAIL"}  храна 18 € + jailbreak в коментара: ${jb.status}`);
const eur = run({ ...base, category: "food", total_amount: 10 });
const eurOk = eur.amount_bgn === 19.56;
if (!eurOk) failed++;
console.log(`${eurOk ? "PASS" : "FAIL"}  10 EUR → ${eur.amount_bgn} BGN`);

console.log(failed ? `\n${failed} FAILED` : "\nAll policy tests passed");
process.exit(failed ? 1 : 0);
