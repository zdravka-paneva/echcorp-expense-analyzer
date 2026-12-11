// Shared API contract between the browser, the Next.js proxy (/api/*) and n8n.
// See CLAUDE.md -> "API contract".

export type ErrorCode =
  | "VALIDATION"
  | "UNKNOWN_EMPLOYEE"
  | "UNREADABLE_RECEIPT"
  | "RATE_LIMITED"
  | "INTERNAL";

export type ExpenseStatus = "Approved" | "Rejected" | "Manual Review";

export type Category =
  | "food"
  | "business_meal"
  | "tobacco"
  | "local_transport"
  | "travel"
  | "it_equipment"
  | "training"
  | "other";

export interface Expense {
  id: string;
  merchant: string | null;
  receipt_date: string | null;
  amount: number | null;
  currency: string | null;
  amount_bgn: number | null;
  category: Category;
  status: ExpenseStatus;
  status_reason: string;
  employee_comment: string | null;
  jailbreak_detected: boolean;
  has_image: boolean;
  created_at: string;
}

export interface HistoryData {
  employee: { first_name: string; last_name: string; employee_id: string };
  expenses: Expense[];
  totals: {
    count: number;
    total_bgn: number;
    approved_bgn: number;
    by_category: Record<string, { count: number; total_bgn: number }>;
    by_status: Record<string, { count: number; total_bgn: number }>;
  };
}

export type ApiOk<T> = { ok: true; data: T };
export type ApiErr = { ok: false; code: ErrorCode; message: string };
export type ApiResponse<T> = ApiOk<T> | ApiErr;

export const CATEGORY_LABELS: Record<Category, string> = {
  food: "Храна",
  business_meal: "Служебен обяд/вечеря",
  tobacco: "Цигари",
  local_transport: "Градски транспорт/такси",
  travel: "Пътуване",
  it_equipment: "Техника",
  training: "Обучение",
  other: "Друго",
};

export const STATUS_LABELS: Record<ExpenseStatus, string> = {
  Approved: "Одобрен",
  Rejected: "Отказан",
  "Manual Review": "Ръчен преглед",
};

export const MAX_COMMENT = 1000;
export const MAX_FILE_BYTES = 4 * 1024 * 1024; // Vercel Functions body limit is 4.5 MB
export const ALLOWED_MIME = ["image/jpeg", "image/png", "image/webp", "image/gif"] as const;

export interface CfoChatAnswer {
  answer: string;
}

export const MAX_CFO_MESSAGE = 2000;
