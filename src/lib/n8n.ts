import "server-only";
import type { ApiErr, ApiResponse, ErrorCode } from "./contract";

const KNOWN_CODES: ErrorCode[] = ["VALIDATION", "UNKNOWN_EMPLOYEE", "UNREADABLE_RECEIPT", "RATE_LIMITED", "INTERNAL"];

const FALLBACK_MESSAGES: Record<ErrorCode, string> = {
  VALIDATION: "Невалидни данни. Проверете полетата и опитайте отново.",
  UNKNOWN_EMPLOYEE: "Не намерихме служител с тези имена и служебен номер.",
  UNREADABLE_RECEIPT: "Не успяхме да разчетем бележката. Снимайте я отново на добра светлина или опишете разхода в коментара.",
  RATE_LIMITED: "Твърде много заявки. Опитайте отново след малко.",
  INTERNAL: "Възникна техническа грешка. Опитайте отново по-късно.",
};

export function apiError(code: ErrorCode, message?: string): ApiErr {
  return { ok: false, code, message: message ?? FALLBACK_MESSAGES[code] };
}

export function statusFor(code: ErrorCode): number {
  switch (code) {
    case "VALIDATION":
      return 400;
    case "UNKNOWN_EMPLOYEE":
      return 403;
    case "UNREADABLE_RECEIPT":
      return 422;
    case "RATE_LIMITED":
      return 429;
    default:
      return 500;
  }
}

function config() {
  const base = process.env.N8N_BASE_URL;
  const secret = process.env.N8N_WEBHOOK_SECRET;
  if (!base || !secret) throw new Error("n8n is not configured");
  return { base: base.replace(/\/+$/, ""), secret };
}

/**
 * Calls an n8n production webhook (/webhook/<path>) with the shared secret.
 * Never leaks the n8n URL or raw upstream errors to the caller.
 */
export async function callN8n<T>(path: "expense" | "history" | "cfo-chat", body: FormData | object): Promise<ApiResponse<T>> {
  let base: string, secret: string;
  try {
    ({ base, secret } = config());
  } catch {
    console.error("[n8n] missing N8N_BASE_URL or N8N_WEBHOOK_SECRET");
    return apiError("INTERNAL");
  }

  const isForm = body instanceof FormData;
  let res: Response;
  try {
    res = await fetch(`${base}/webhook/${path}`, {
      method: "POST",
      headers: {
        "X-Webhook-Secret": secret,
        ...(isForm ? {} : { "Content-Type": "application/json" }),
      },
      body: isForm ? body : JSON.stringify(body),
      signal: AbortSignal.timeout(path === "history" ? 25_000 : 110_000),
      cache: "no-store",
    });
  } catch (e) {
    console.error(`[n8n] ${path} request failed:`, (e as Error).name);
    return apiError("INTERNAL");
  }

  let json: unknown = null;
  try {
    json = await res.json();
  } catch {
    console.error(`[n8n] ${path} returned non-JSON, status ${res.status}, content-type ${res.headers.get("content-type") ?? "none"}`);
    return apiError("INTERNAL");
  }

  const obj = (Array.isArray(json) ? json[0] : json) as Record<string, unknown> | null;
  if (obj && obj.ok === true && "data" in obj) return { ok: true, data: obj.data as T };

  const code = obj && KNOWN_CODES.includes(obj.code as ErrorCode) ? (obj.code as ErrorCode) : "INTERNAL";
  const message = obj && typeof obj.message === "string" && code !== "INTERNAL" ? obj.message : undefined;
  if (code === "INTERNAL") {
    // Log the upstream message (server-side only) to make n8n misconfiguration visible in Vercel logs.
    const upstream = obj && typeof obj.message === "string" ? obj.message.slice(0, 200) : "";
    console.error(`[n8n] ${path} failed with status ${res.status}${upstream ? `: ${upstream}` : ""}`);
  }
  return apiError(code, message);
}
