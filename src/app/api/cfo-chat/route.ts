import { callN8n, apiError, statusFor } from "@/lib/n8n";
import { cfoChatSchema } from "@/lib/validation";
import type { ApiResponse, CfoChatAnswer } from "@/lib/contract";

export const maxDuration = 120;

function reply<T>(body: ApiResponse<T>) {
  return Response.json(body, { status: body.ok ? 200 : statusFor(body.code) });
}

// POST /api/cfo-chat JSON { firstName, lastName, employeeId, message, sessionId }
// The CFO role is verified by n8n on every message; nothing from the browser is trusted.
export async function POST(request: Request) {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return reply(apiError("VALIDATION"));
  }
  const b = (body && typeof body === "object" ? body : {}) as Record<string, unknown>;
  const parsed = cfoChatSchema.safeParse({
    firstName: b.firstName ?? "",
    lastName: b.lastName ?? "",
    employeeId: b.employeeId ?? "",
    message: b.message ?? "",
    sessionId: b.sessionId ?? "",
  });
  if (!parsed.success) {
    return reply(apiError("VALIDATION", parsed.error.issues[0]?.message));
  }
  return reply(await callN8n<CfoChatAnswer>("cfo-chat", parsed.data));
}
