"use client";

import { useRef, useState } from "react";
import SimpleMarkdown from "@/components/SimpleMarkdown";
import { MAX_CFO_MESSAGE, type ApiResponse, type CfoChatAnswer } from "@/lib/contract";

type Msg = { role: "user" | "assistant" | "error"; text: string };

const inputCls =
  "w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-base text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200";

const SUGGESTIONS = [
  "Колко сме похарчили общо?",
  "Кои разходи чакат ръчен преглед?",
  "Покажи отказаните разходи и причините.",
  "Колко е похарчил Иван Петров?",
];

function newSessionId() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

export default function CfoAssistant() {
  const [cfo, setCfo] = useState({ firstName: "", lastName: "", employeeId: "" });
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const sessionId = useRef<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const ready = cfo.firstName.trim().length >= 2 && cfo.lastName.trim().length >= 2 && cfo.employeeId.trim().length >= 1;

  function updateCfo(patch: Partial<typeof cfo>) {
    setCfo((p) => ({ ...p, ...patch }));
    // New identity → new conversation.
    sessionId.current = null;
    setMessages([]);
  }

  async function ask(text: string) {
    const q = text.trim();
    if (!q || busy || !ready) return;
    if (!sessionId.current) sessionId.current = newSessionId();
    setMessages((m) => [...m, { role: "user", text: q }]);
    setInput("");
    setBusy(true);
    let res: ApiResponse<CfoChatAnswer>;
    try {
      const r = await fetch("/api/cfo-chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...cfo, message: q, sessionId: sessionId.current }),
      });
      res = (await r.json()) as ApiResponse<CfoChatAnswer>;
    } catch {
      res = { ok: false, code: "INTERNAL", message: "Няма връзка със сървъра. Опитайте отново." };
    }
    setMessages((m) => [...m, res.ok ? { role: "assistant", text: res.data.answer } : { role: "error", text: res.message }]);
    setBusy(false);
    setTimeout(() => bottom.current?.scrollIntoView({ behavior: "smooth" }), 50);
  }

  return (
    <div className="flex flex-col gap-4 sm:gap-6">
      <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200 sm:p-6">
        <h2 className="mb-1 text-lg font-semibold text-slate-900">Финансов директор</h2>
        <p className="mb-4 text-sm text-slate-500">Въведете имената и персоналния си номер. Достъпът се проверява при всеки въпрос.</p>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <input className={inputCls} placeholder="Име" value={cfo.firstName} maxLength={60} onChange={(e) => updateCfo({ firstName: e.target.value })} aria-label="Име" />
          <input className={inputCls} placeholder="Фамилия" value={cfo.lastName} maxLength={60} onChange={(e) => updateCfo({ lastName: e.target.value })} aria-label="Фамилия" />
          <input className={inputCls} placeholder="Персонален номер" value={cfo.employeeId} maxLength={40} onChange={(e) => updateCfo({ employeeId: e.target.value })} aria-label="Персонален номер" />
        </div>
      </section>

      <section className="flex flex-col rounded-2xl bg-white shadow-sm ring-1 ring-slate-200">
        <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3 sm:px-6">
          <h2 className="text-lg font-semibold text-slate-900">AI асистент за разходите</h2>
          {messages.length > 0 && (
            <button
              type="button"
              className="text-sm text-slate-500 underline"
              onClick={() => {
                sessionId.current = null;
                setMessages([]);
              }}
            >
              Нов разговор
            </button>
          )}
        </div>

        <div className="flex max-h-[55vh] min-h-56 flex-col gap-3 overflow-y-auto px-4 py-4 sm:px-6">
          {messages.length === 0 && (
            <div className="flex flex-col gap-2">
              <p className="text-sm text-slate-500">Примерни въпроси:</p>
              <div className="flex flex-wrap gap-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    disabled={!ready || busy}
                    onClick={() => ask(s)}
                    className="rounded-full bg-indigo-50 px-3 py-1.5 text-sm text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-100 disabled:opacity-50"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <div
              key={i}
              className={
                m.role === "user"
                  ? "max-w-[85%] self-end rounded-2xl rounded-br-sm bg-indigo-600 px-3 py-2 text-sm text-white"
                  : m.role === "error"
                    ? "max-w-[85%] self-start rounded-2xl rounded-bl-sm bg-rose-50 px-3 py-2 text-sm text-rose-800 ring-1 ring-rose-200"
                    : "max-w-[95%] self-start rounded-2xl rounded-bl-sm bg-slate-100 px-3 py-2 text-sm text-slate-900"
              }
            >
              {m.role === "assistant" ? <SimpleMarkdown text={m.text} /> : m.text}
            </div>
          ))}
          {busy && <div className="self-start rounded-2xl bg-slate-100 px-3 py-2 text-sm text-slate-500">Мисля…</div>}
          <div ref={bottom} />
        </div>

        <form
          className="flex gap-2 border-t border-slate-100 p-3 sm:p-4"
          onSubmit={(e) => {
            e.preventDefault();
            ask(input);
          }}
        >
          <input
            className={inputCls}
            placeholder={ready ? "Задайте въпрос за разходите…" : "Първо въведете имената и номера си"}
            value={input}
            maxLength={MAX_CFO_MESSAGE}
            disabled={!ready}
            onChange={(e) => setInput(e.target.value)}
          />
          <button
            type="submit"
            disabled={!ready || busy || !input.trim()}
            className="shrink-0 rounded-xl bg-indigo-600 px-4 py-2.5 font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            Питай
          </button>
        </form>
      </section>
    </div>
  );
}
