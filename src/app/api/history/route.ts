import { callN8n, apiError, statusFor } from "@/lib/n8n";
import { employeeSchema } from "@/lib/validation";
import type { ApiResponse, HistoryData } from "@/lib/contract";

function reply<T>(body: ApiResponse<T>) {
  return Response.json(body, { status: body.ok ? 200 : statusFor(body.code) });
}

export const maxDuration = 30;

// POST (not GET) so names and IDs never end up in URLs or access logs.
export async function POST(request: Request) {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return reply(apiError("VALIDATION"));
  }
  const b = (body && typeof body === "object" ? body : {}) as Record<string, unknown>;
  const parsed = employeeSchema.safeParse({
    firstName: b.firstName ?? "",
    lastName: b.lastName ?? "",
    employeeId: b.employeeId ?? "",
  });
  if (!parsed.success) {
    return reply(apiError("VALIDATION", parsed.error.issues[0]?.message));
  }
  const result = await callN8n<HistoryData>("history", parsed.data);
  return reply(result);
}
