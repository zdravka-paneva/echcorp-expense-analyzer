import { z } from "zod";
import { ALLOWED_MIME, MAX_CFO_MESSAGE, MAX_COMMENT } from "./contract";

const name = z
  .string()
  .trim()
  .min(2, "Името е твърде кратко")
  .max(60, "Името е твърде дълго")
  .regex(/^[\p{L}][\p{L}\s'.-]*$/u, "Името съдържа невалидни символи");

export const employeeSchema = z.object({
  firstName: name,
  lastName: name,
  employeeId: z
    .string()
    .trim()
    .min(1, "Въведете служебен номер")
    .max(40, "Служебният номер е твърде дълъг")
    .regex(/^[\p{L}\p{N}_\-./]+$/u, "Служебният номер съдържа невалидни символи"),
});

export const expenseFieldsSchema = employeeSchema.extend({
  comment: z.string().trim().max(MAX_COMMENT, `Коментарът е до ${MAX_COMMENT} символа`).default(""),
});

export type AllowedMime = (typeof ALLOWED_MIME)[number];

/** Detect the real image type from magic bytes; never trust the file extension or the browser MIME. */
export function sniffImageMime(buf: Uint8Array): AllowedMime | null {
  const b = buf;
  if (b.length < 12) return null;
  if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return "image/jpeg";
  if (b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return "image/png";
  if (b[0] === 0x47 && b[1] === 0x49 && b[2] === 0x46 && b[3] === 0x38) return "image/gif";
  if (
    b[0] === 0x52 && b[1] === 0x49 && b[2] === 0x46 && b[3] === 0x46 &&
    b[8] === 0x57 && b[9] === 0x45 && b[10] === 0x42 && b[11] === 0x50
  )
    return "image/webp";
  return null;
}

export const cfoChatSchema = employeeSchema.extend({
  message: z.string().trim().min(1, "Напишете въпрос").max(MAX_CFO_MESSAGE, `Въпросът е до ${MAX_CFO_MESSAGE} символа`),
  sessionId: z.string().regex(/^[A-Za-z0-9-]{8,64}$/, "Невалидна сесия"),
});
