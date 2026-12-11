import { callN8n, apiError, statusFor } from "@/lib/n8n";
import { expenseFieldsSchema, sniffImageMime } from "@/lib/validation";
import { MAX_FILE_BYTES, type ApiResponse, type Expense } from "@/lib/contract";

const EXT: Record<string, string> = {
  "image/jpeg": "jpg",
  "image/png": "png",
  "image/webp": "webp",
  "image/gif": "gif",
};

function reply<T>(body: ApiResponse<T>) {
  return Response.json(body, { status: body.ok ? 200 : statusFor(body.code) });
}

// n8n + Gemini can take a while on large photos.
export const maxDuration = 120;

// POST /api/expenses (multipart/form-data): firstName, lastName, employeeId, comment?, receipt?
export async function POST(request: Request) {
  const len = Number(request.headers.get("content-length") ?? 0);
  if (len > MAX_FILE_BYTES + 64 * 1024) {
    return reply(apiError("VALIDATION", "Файлът е твърде голям (макс. 4 MB)."));
  }

  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return reply(apiError("VALIDATION"));
  }

  const parsed = expenseFieldsSchema.safeParse({
    firstName: form.get("firstName") ?? "",
    lastName: form.get("lastName") ?? "",
    employeeId: form.get("employeeId") ?? "",
    comment: form.get("comment") ?? "",
  });
  if (!parsed.success) {
    return reply(apiError("VALIDATION", parsed.error.issues[0]?.message));
  }

  const file = form.get("receipt");
  const hasFile = file instanceof File && file.size > 0;

  if (!hasFile && parsed.data.comment.length < 3) {
    return reply(apiError("VALIDATION", "Прикачете снимка на бележката или опишете разхода в коментара."));
  }

  const out = new FormData();
  out.set("firstName", parsed.data.firstName);
  out.set("lastName", parsed.data.lastName);
  out.set("employeeId", parsed.data.employeeId);
  out.set("comment", parsed.data.comment);

  if (hasFile) {
    if (file.size > MAX_FILE_BYTES) {
      return reply(apiError("VALIDATION", "Файлът е твърде голям (макс. 4 MB)."));
    }
    const bytes = new Uint8Array(await file.arrayBuffer());
    const mime = sniffImageMime(bytes);
    if (!mime) {
      return reply(apiError("VALIDATION", "Позволени формати: JPG, JPEG, PNG, WEBP, GIF."));
    }
    // Re-wrap with the sniffed MIME and a safe server-side file name.
    out.set("receipt", new Blob([bytes], { type: mime }), `receipt.${EXT[mime]}`);
  }

  const result = await callN8n<Expense>("expense", out);
  return reply(result);
}
