"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ALLOWED_MIME,
  CATEGORY_LABELS,
  MAX_COMMENT,
  MAX_FILE_BYTES,
  STATUS_LABELS,
  type ApiResponse,
  type Category,
  type Expense,
  type ExpenseStatus,
  type HistoryData,
} from "@/lib/contract";
import { compressImage } from "@/lib/compress";
import CfoAssistant from "@/components/CfoAssistant";

type Employee = { firstName: string; lastName: string; employeeId: string };

const STATUS_STYLE: Record<ExpenseStatus, string> = {
  Approved: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  Rejected: "bg-rose-50 text-rose-800 ring-rose-200",
  "Manual Review": "bg-amber-50 text-amber-800 ring-amber-200",
};

const bgn = (n: number | null | undefined) =>
  n == null ? "—" : new Intl.NumberFormat("bg-BG", { style: "currency", currency: "BGN" }).format(n);

const money = (amount: number | null, currency: string | null) =>
  amount == null
    ? "—"
    : new Intl.NumberFormat("bg-BG", { style: "currency", currency: currency || "BGN" }).format(amount);

function isEmployeeComplete(e: Employee) {
  return e.firstName.trim().length >= 2 && e.lastName.trim().length >= 2 && e.employeeId.trim().length >= 1;
}

async function postJson<T>(url: string, body: unknown): Promise<ApiResponse<T>> {
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return (await res.json()) as ApiResponse<T>;
  } catch {
    return { ok: false, code: "INTERNAL", message: "Няма връзка със сървъра. Проверете интернет връзката." };
  }
}

function StatusBadge({ status }: { status: ExpenseStatus }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${STATUS_STYLE[status]}`}>
      {STATUS_LABELS[status]}
    </span>
  );
}

function Card({ title, children, action }: { title: string; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200 sm:p-6">
      <div className="mb-4 flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

const inputCls =
  "w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-base text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200";

export default function ExpenseApp() {
  const [mode, setMode] = useState<"employee" | "cfo">("employee");
  const [employee, setEmployee] = useState<Employee>({ firstName: "", lastName: "", employeeId: "" });
  const [comment, setComment] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<ApiResponse<Expense> | null>(null);
  const [history, setHistory] = useState<HistoryData | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const reqId = useRef(0);

  function updateEmployee(patch: Partial<Employee>) {
    setEmployee((prev) => ({ ...prev, ...patch }));
    // Identity changed: drop data that belonged to the previous identity.
    setHistory(null);
    setHistoryError(null);
  }

  function selectFile(f: File | null) {
    setFile(f);
    setPreview((old) => {
      if (old) URL.revokeObjectURL(old);
      return f ? URL.createObjectURL(f) : null;
    });
  }

  const loadHistory = useCallback(async (emp: Employee) => {
    if (!isEmployeeComplete(emp)) return;
    const id = ++reqId.current;
    setHistoryLoading(true);
    const res = await postJson<HistoryData>("/api/history", emp);
    if (id !== reqId.current) return; // a newer request superseded this one
    setHistoryLoading(false);
    if (res.ok) {
      setHistory(res.data);
      setHistoryError(null);
    } else {
      setHistory(null);
      setHistoryError(res.message);
    }
  }, []);

  // Auto-load history (debounced) once names + ID look valid.
  useEffect(() => {
    if (!isEmployeeComplete(employee)) return;
    const t = setTimeout(() => loadHistory(employee), 700);
    return () => clearTimeout(t);
  }, [employee, loadHistory]);

  function onPickFile(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0] ?? null;
    setResult(null);
    if (!f) return selectFile(null);
    if (!(ALLOWED_MIME as readonly string[]).includes(f.type)) {
      setResult({ ok: false, code: "VALIDATION", message: "Позволени формати: JPG, JPEG, PNG, WEBP, GIF." });
      e.target.value = "";
      return selectFile(null);
    }
    selectFile(f);
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setResult(null);
    if (!isEmployeeComplete(employee)) {
      setResult({ ok: false, code: "VALIDATION", message: "Попълнете двете имена и служебния номер." });
      return;
    }
    if (!file && comment.trim().length < 3) {
      setResult({ ok: false, code: "VALIDATION", message: "Прикачете снимка на бележката или опишете разхода в коментара." });
      return;
    }
    setSubmitting(true);
    try {
      const fd = new FormData();
      fd.set("firstName", employee.firstName.trim());
      fd.set("lastName", employee.lastName.trim());
      fd.set("employeeId", employee.employeeId.trim());
      fd.set("comment", comment.trim());
      if (file) {
        const small = await compressImage(file);
        if (small.size > MAX_FILE_BYTES) {
          setResult({ ok: false, code: "VALIDATION", message: "Файлът е твърде голям (макс. 4 MB)." });
          return;
        }
        fd.set("receipt", small, small.name);
      }
      let res: ApiResponse<Expense>;
      try {
        const r = await fetch("/api/expenses", { method: "POST", body: fd });
        res = (await r.json()) as ApiResponse<Expense>;
      } catch {
        res = { ok: false, code: "INTERNAL", message: "Няма връзка със сървъра. Опитайте отново." };
      }
      setResult(res);
      if (res.ok) {
        setComment("");
        selectFile(null);
        if (fileInput.current) fileInput.current.value = "";
        loadHistory(employee);
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4 px-3 py-4 sm:gap-6 sm:px-6 sm:py-8">
      <header className="flex items-center gap-3">
        <div className="grid h-10 w-10 place-items-center rounded-xl bg-indigo-600 text-lg font-bold text-white">T</div>
        <div>
          <h1 className="text-xl font-bold text-slate-900 sm:text-2xl">TechCorp Разходи</h1>
          <p className="text-sm text-slate-500">Качете касова бележка или опишете разхода</p>
        </div>
      </header>

      <nav className="grid grid-cols-2 gap-1 rounded-xl bg-slate-200 p-1 text-sm font-medium" aria-label="Режим">
        {([
          ["employee", "Служител"],
          ["cfo", "Финансов директор"],
        ] as const).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setMode(key)}
            aria-pressed={mode === key}
            className={`rounded-lg px-3 py-2 ${mode === key ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900"}`}
          >
            {label}
          </button>
        ))}
      </nav>

      {mode === "cfo" ? (
        <CfoAssistant />
      ) : (
      <>
      <Card title="1. Служител">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="flex flex-col gap-1 text-sm font-medium text-slate-700">
            Име
            <input
              className={inputCls}
              autoComplete="given-name"
              value={employee.firstName}
              onChange={(e) => updateEmployee({ firstName: e.target.value })}
              placeholder="Иван"
              maxLength={60}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium text-slate-700">
            Фамилия
            <input
              className={inputCls}
              autoComplete="family-name"
              value={employee.lastName}
              onChange={(e) => updateEmployee({ lastName: e.target.value })}
              placeholder="Петров"
              maxLength={60}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium text-slate-700">
            Служебен номер
            <input
              className={inputCls}
              value={employee.employeeId}
              onChange={(e) => updateEmployee({ employeeId: e.target.value })}
              placeholder="TC-1001"
              maxLength={40}
              autoCapitalize="characters"
            />
          </label>
        </div>
      </Card>

      <Card title="2. Нов разход">
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium text-slate-700">Снимка на бележката (по избор)</span>
            <label className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 p-4 text-center text-sm text-slate-600 hover:border-indigo-400 hover:bg-indigo-50">
              {preview ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={preview} alt="Преглед на бележката" className="max-h-56 rounded-lg object-contain" />
              ) : (
                <>
                  <span className="text-2xl">📷</span>
                  <span>Снимайте или изберете файл</span>
                  <span className="text-xs text-slate-400">JPG, JPEG, PNG, WEBP, GIF</span>
                </>
              )}
              <input
                ref={fileInput}
                type="file"
                accept=".jpg,.jpeg,.png,.webp,.gif,image/jpeg,image/png,image/webp,image/gif"
                className="sr-only"
                onChange={onPickFile}
              />
            </label>
            {file && (
              <button
                type="button"
                className="self-start text-sm text-slate-500 underline"
                onClick={() => {
                  selectFile(null);
                  if (fileInput.current) fileInput.current.value = "";
                }}
              >
                Премахни снимката
              </button>
            )}
          </div>

          <label className="flex flex-col gap-1 text-sm font-medium text-slate-700">
            Коментар
            <textarea
              className={`${inputCls} min-h-24`}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              maxLength={MAX_COMMENT}
              placeholder="Напр. „Обяд с клиент от фирма X“ или „Такси до офиса, 12 лв, 05.12.2026“"
            />
            <span className="self-end text-xs text-slate-400">
              {comment.length}/{MAX_COMMENT}
            </span>
          </label>

          <button
            type="submit"
            disabled={submitting}
            className="rounded-xl bg-indigo-600 px-4 py-3 text-base font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:cursor-wait disabled:opacity-60"
          >
            {submitting ? "Обработваме разхода…" : "Изпрати разхода"}
          </button>

          {result && (
            <div
              role="status"
              className={`rounded-xl p-4 text-sm ring-1 ${result.ok ? STATUS_STYLE[result.data.status] : "bg-rose-50 text-rose-800 ring-rose-200"}`}
            >
              {result.ok ? (
                <div className="flex flex-col gap-1">
                  <div className="flex items-center gap-2 font-semibold">
                    Разходът е записан: <StatusBadge status={result.data.status} />
                  </div>
                  <div>
                    {CATEGORY_LABELS[result.data.category as Category] ?? result.data.category} ·{" "}
                    {money(result.data.amount, result.data.currency)}
                    {result.data.merchant ? ` · ${result.data.merchant}` : ""}
                  </div>
                  <div className="text-slate-700">{result.data.status_reason}</div>
                </div>
              ) : (
                <div>{result.message}</div>
              )}
            </div>
          )}
        </form>
      </Card>

      <Card
        title="3. История"
        action={
          <button
            type="button"
            onClick={() => loadHistory(employee)}
            disabled={!isEmployeeComplete(employee) || historyLoading}
            className="rounded-lg px-3 py-1.5 text-sm font-medium text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-50 disabled:opacity-50"
          >
            {historyLoading ? "Зарежда…" : "↻ Обнови"}
          </button>
        }
      >
        {!isEmployeeComplete(employee) && (
          <p className="text-sm text-slate-500">Попълнете имената и служебния номер, за да видите разходите си.</p>
        )}
        {historyError && <p className="text-sm text-rose-700">{historyError}</p>}
        {history && <HistoryView data={history} />}
      </Card>
      </>
      )}
    </div>
  );
}

function HistoryView({ data }: { data: HistoryData }) {
  const { totals, expenses } = data;
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Stat label="Общо похарчено" value={bgn(totals.total_bgn)} />
        <Stat label="Одобрено" value={bgn(totals.approved_bgn)} />
        <Stat label="Брой разходи" value={String(totals.count)} />
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Breakdown
          title="По статус"
          rows={Object.entries(totals.by_status).map(([k, v]) => ({
            label: STATUS_LABELS[k as ExpenseStatus] ?? k,
            ...v,
          }))}
        />
        <Breakdown
          title="По категория"
          rows={Object.entries(totals.by_category).map(([k, v]) => ({
            label: CATEGORY_LABELS[k as Category] ?? k,
            ...v,
          }))}
        />
      </div>

      {expenses.length === 0 ? (
        <p className="text-sm text-slate-500">Все още нямате въведени разходи.</p>
      ) : (
        <div className="overflow-x-auto rounded-xl ring-1 ring-slate-200">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-3 py-2 font-medium">Дата</th>
                <th className="px-3 py-2 font-medium">Търговец</th>
                <th className="px-3 py-2 font-medium">Категория</th>
                <th className="px-3 py-2 text-right font-medium">Сума</th>
                <th className="px-3 py-2 font-medium">Статус</th>
                <th className="px-3 py-2 font-medium">Причина</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {expenses.map((x) => (
                <tr key={x.id} className="align-top">
                  <td className="whitespace-nowrap px-3 py-2 text-slate-600">
                    {x.receipt_date
                      ? new Date(x.receipt_date).toLocaleDateString("bg-BG")
                      : new Date(x.created_at).toLocaleDateString("bg-BG")}
                  </td>
                  <td className="px-3 py-2 font-medium text-slate-900">
                    {x.merchant || "—"} {x.has_image && <span title="С прикачена снимка">📎</span>}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-slate-600">{CATEGORY_LABELS[x.category] ?? x.category}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-right font-semibold text-slate-900">
                    {money(x.amount, x.currency)}
                    {x.currency && x.currency !== "BGN" && x.amount_bgn != null && (
                      <div className="text-xs font-normal text-slate-500">≈ {bgn(x.amount_bgn)}</div>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    <StatusBadge status={x.status} />
                  </td>
                  <td className="min-w-56 px-3 py-2 text-xs text-slate-500">{x.status_reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-slate-50 p-3 ring-1 ring-slate-200">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="text-lg font-semibold text-slate-900">{value}</div>
    </div>
  );
}

function Breakdown({ title, rows }: { title: string; rows: { label: string; count: number; total_bgn: number }[] }) {
  return (
    <div className="rounded-xl ring-1 ring-slate-200">
      <div className="border-b border-slate-100 px-3 py-2 text-sm font-medium text-slate-700">{title}</div>
      {rows.length === 0 ? (
        <div className="px-3 py-2 text-sm text-slate-400">Няма данни</div>
      ) : (
        <ul className="text-sm">
          {rows.map((r) => (
            <li key={r.label} className="flex justify-between px-3 py-1.5">
              <span className="text-slate-600">
                {r.label} <span className="text-slate-400">({r.count})</span>
              </span>
              <span className="font-medium text-slate-900">{bgn(r.total_bgn)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
