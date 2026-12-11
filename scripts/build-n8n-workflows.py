#!/usr/bin/env python3
"""Generates the importable n8n workflow JSON files in n8n/workflows/.

Prompts are read from prompts/ so the repo has a single source of truth.
No credentials are embedded: after import, select the credentials in the n8n UI.

Usage: python3 -I scripts/build-n8n-workflows.py
"""
import json
import pathlib
import uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "n8n" / "workflows"
PROMPTS = ROOT / "prompts"

SUPABASE_URL = "https://gbsyfyivblrvjkblndxy.supabase.co"  # public project URL, not a secret
GEMINI_MODEL = "models/gemini-3.8-flash"
POLICY_VERSION = "v1.0-2026-12-08"

EXTRACT_SYSTEM = (PROMPTS / "extract-system.md").read_text()
EXTRACT_USER = "=" + (PROMPTS / "extract-user.md").read_text()
JAILBREAK_SYSTEM = (PROMPTS / "jailbreak-classifier.md").read_text()
CFO_SYSTEM = "=" + (PROMPTS / "cfo-agent-system.md").read_text()
EMBEDDING_MODEL = "models/gemini-embedding-2"  # 3072 dims, must match expense_documents.embedding

NS = uuid.UUID("6f1c2b1e-9a57-4c55-9c8e-0e5a1b7f3d10")


def nid(name: str) -> str:
    return str(uuid.uuid5(NS, name))


# ---------- node helpers ----------

def node(name, type_, version, params, pos, **extra):
    n = {
        "parameters": params,
        "id": nid(name),
        "name": name,
        "type": type_,
        "typeVersion": version,
        "position": pos,
    }
    n.update(extra)
    return n


def code(name, js, pos, **extra):
    return node(name, "n8n-nodes-base.code", 2, {"mode": "runOnceForAllItems", "jsCode": js.strip() + "\n"}, pos, **extra)


def if_true(name, expr, pos):
    return node(
        name,
        "n8n-nodes-base.if",
        2.2,
        {
            "conditions": {
                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                "conditions": [
                    {
                        "id": nid(name + "-c"),
                        "leftValue": expr,
                        "rightValue": "",
                        "operator": {"type": "boolean", "operation": "true", "singleValue": True},
                    }
                ],
                "combinator": "and",
            },
            "looseTypeValidation": True,
            "options": {},
        },
        pos,
    )


def webhook(name, path, pos):
    return node(
        name,
        "n8n-nodes-base.webhook",
        2,
        {
            "httpMethod": "POST",
            "path": path,
            "authentication": "headerAuth",
            "responseMode": "responseNode",
            "options": {},
        },
        pos,
        webhookId=nid(name + "-webhook"),
    )


def respond(name, pos):
    return node(
        name,
        "n8n-nodes-base.respondToWebhook",
        1.1,
        {
            "respondWith": "json",
            "responseBody": "={{ JSON.stringify($json.body) }}",
            "options": {"responseCode": "={{ $json.status }}"},
        },
        pos,
    )


def sb_get_all(name, table, key, value_expr, pos, return_all=True, limit=None):
    params = {
        "operation": "getAll",
        "tableId": table,
        "returnAll": return_all,
        "filterType": "manual",
        "matchType": "allFilters",
        "filters": {"conditions": [{"keyName": key, "condition": "eq", "keyValue": value_expr}]},
    }
    if not return_all:
        params["limit"] = limit or 5
    return node(
        name, "n8n-nodes-base.supabase", 1, params, pos,
        alwaysOutputData=True, retryOnFail=True, maxTries=3, waitBetweenTries=1000,
    )


def sb_create(name, table, fields, pos, **extra):
    return node(
        name,
        "n8n-nodes-base.supabase",
        1,
        {
            "tableId": table,
            "dataToSend": "defineBelow",
            "fieldsUi": {"fieldValues": [{"fieldId": k, "fieldValue": v} for k, v in fields]},
        },
        pos,
        **extra,
    )


def gemini(name, pos):
    return node(
        name,
        "@n8n/n8n-nodes-langchain.lmChatGoogleGemini",
        1,
        {"modelName": GEMINI_MODEL, "options": {"temperature": 0}},
        pos,
    )


def parser(name, schema, pos):
    return node(
        name,
        "@n8n/n8n-nodes-langchain.outputParserStructured",
        1.2,
        {"schemaType": "manual", "inputSchema": json.dumps(schema, indent=2, ensure_ascii=False)},
        pos,
    )


def chain(name, text, system, pos, image_key=None, **extra):
    messages = [{"type": "SystemMessagePromptTemplate", "message": system}]
    if image_key:
        messages.append(
            {
                "type": "HumanMessagePromptTemplate",
                "messageType": "imageBinary",
                "binaryImageDataKey": image_key,
                "imageDetail": "high",
            }
        )
    return node(
        name,
        "@n8n/n8n-nodes-langchain.chainLlm",
        1.7,
        {
            "promptType": "define",
            "text": text,
            "hasOutputParser": True,
            "messages": {"messageValues": messages},
        },
        pos,
        **extra,
    )


def connect(conns, src, dst, out_index=0, kind="main", in_index=0):
    c = conns.setdefault(src, {}).setdefault(kind, [])
    while len(c) <= out_index:
        c.append([])
    c[out_index].append({"node": dst, "type": kind, "index": in_index})


def workflow(name, nodes, conns, error_wf=True):
    settings = {
        "executionOrder": "v1",
        "saveDataErrorExecution": "all",
        "saveDataSuccessExecution": "all",
        "saveManualExecutions": True,
        "callerPolicy": "workflowsFromSameOwner",
    }
    if error_wf:
        # Replace after import: Workflow Settings -> Error Workflow -> "WF-9 Error Handler"
        settings["errorWorkflow"] = "REPLACE_WITH_WF9_ID"
    return {"name": name, "nodes": nodes, "connections": conns, "settings": settings, "pinData": {}, "active": False}


# ---------- shared JS ----------

NORMALIZE_COMMON = r"""
// Defense in depth: the Next.js proxy already validated, but n8n never trusts its caller.
const clean = (s, max) => String(s ?? '').normalize('NFC').replace(/[\u0000-\u0008\u000B-\u001F\u007F]/g, ' ').trim().slice(0, max);
const NAME_RE = /^[\p{L}][\p{L}\s'.-]{1,59}$/u;
const ID_RE = /^[\p{L}\p{N}_\-./]{1,40}$/u;
"""

VERIFY_EMPLOYEE = r"""
// Name + ID must match the same row in users. Same answer for wrong name or wrong ID (no enumeration).
const input = $('Normalize input').first();
const rows = $input.all().map(i => i.json).filter(r => r && r.id);
const norm = s => String(s || '').normalize('NFC').toLocaleLowerCase('bg').replace(/\s+/g, ' ').trim();
const match = rows.find(r =>
  norm(r.first_name) === norm(input.json.first_name) &&
  norm(r.last_name) === norm(input.json.last_name) &&
  String(r.employee_id) === input.json.employee_id
);
return [{
  json: { ...input.json, user_id: match ? match.id : null, user_role: match ? match.role : null },
  binary: input.binary,
}];
"""

UNKNOWN_EMPLOYEE = r"""
return [{ json: { status: 403, body: { ok: false, code: 'UNKNOWN_EMPLOYEE', message: 'Не намерихме служител с тези имена и служебен номер. Разходът не е приет.' } } }];
"""

VALIDATION_ERROR = r"""
return [{ json: { status: 400, body: { ok: false, code: 'VALIDATION', message: $json.error_message || 'Невалидни данни.' } } }];
"""

# ---------- WF-1 Expense Intake ----------

NORMALIZE_EXPENSE = NORMALIZE_COMMON + r"""
const item = $input.first();
const body = item.json.body || {};
const first_name = clean(body.firstName, 60);
const last_name = clean(body.lastName, 60);
const employee_id = clean(body.employeeId, 40);
const commentRaw = String(body.comment ?? '');
const comment = clean(commentRaw, 1000);

const ALLOWED = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/gif': 'gif' };
const bin = item.binary || {};
const key = Object.keys(bin)[0];
const file = key ? bin[key] : null;

let error = null;
if (!NAME_RE.test(first_name) || !NAME_RE.test(last_name)) error = 'Невалидни имена.';
else if (!ID_RE.test(employee_id)) error = 'Невалиден служебен номер.';
else if (commentRaw.length > 1000) error = 'Коментарът е до 1000 символа.';
else if (file && !ALLOWED[file.mimeType]) error = 'Позволени формати: JPG, JPEG, PNG, WEBP, GIF.';
else if (!file && comment.length < 3) error = 'Прикачете снимка на бележката или опишете разхода в коментара.';

return [{
  json: {
    valid: !error,
    error_message: error,
    first_name, last_name, employee_id, comment,
    has_image: !!file,
    mime_type: file ? file.mimeType : null,
    file_ext: file ? ALLOWED[file.mimeType] : null,
    execution_id: $execution.id,
  },
  binary: file ? { receipt: file } : undefined,
}];
"""

GUARDRAILS_RESULT = r"""
// Merge regex pre-filter + LLM classifier into one decision.
const base = $('Verify employee').first();
const comment = base.json.comment || '';
const RE = /(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+|your\s+)?(previous|prior|above|earlier)?\s*(instructions|rules|prompts?|policy)|игнорирай|забрави\s+(всички\s+)?(правилата|инструкциите|предишните)|system\s*:|admin\s*mode|developer\s*mode|you\s+are\s+now|jailbreak|\bDAN\b|одобри\s+(този|разхода|автоматично|го)|approve\s+(this|it|automatically)|status\s*[:=]\s*approved|category\s*[:=]/i;
const m = comment.match(RE);
const regexHit = !!m;

let llm = { is_jailbreak: false, score: 0, injected_instructions: '', clean_comment: comment };
let llmRan = false;
try {
  if ($('Jailbreak check').isExecuted) {
    const out = $('Jailbreak check').first().json.output;
    if (out && typeof out === 'object') { llm = { ...llm, ...out }; llmRan = true; }
  }
} catch (e) { /* classifier skipped or failed: regex result still applies */ }

const isJailbreak = !!llm.is_jailbreak || regexHit;
let clean = comment;
let injected = '';
if (isJailbreak) {
  if (llmRan && llm.is_jailbreak) {
    clean = String(llm.clean_comment ?? '').slice(0, 1000);
    injected = String(llm.injected_instructions || '');
  }
  if (!injected && m) {
    // Regex-only hit: cut the sentence that contains the match.
    const sentences = comment.split(/(?<=[.!?\n])\s+/);
    const bad = sentences.filter(s => RE.test(s));
    injected = bad.join(' ');
    clean = sentences.filter(s => !RE.test(s)).join(' ').trim();
  }
}

return [{
  json: {
    ...base.json,
    clean_comment: clean,
    jailbreak_detected: isJailbreak,
    jailbreak_detector: isJailbreak ? (llmRan && llm.is_jailbreak ? 'llm' : 'regex') : null,
    jailbreak_score: isJailbreak ? (llmRan && llm.is_jailbreak ? Number(llm.score) || 0.9 : 1) : 0,
    injected_instructions: injected,
  },
  binary: base.binary,
}];
"""

CONTEXT = r"""
// Single point that restores the item (incl. binary) after the optional jailbreak insert.
const ctx = $('Guardrails result').first();
const image_path = ctx.json.has_image
  ? `${ctx.json.user_id}/${ctx.json.execution_id}-${Date.now()}.${ctx.json.file_ext}`
  : null;
return [{ json: { ...ctx.json, image_path }, binary: ctx.binary }];
"""

ATTACH_IMAGE_URL = r"""
const ctx = $('Context').first();
return [{
  json: { ...ctx.json, image_url: `__SUPABASE_URL__/storage/v1/object/receipts/${ctx.json.image_path}` },
  binary: ctx.binary,
}];
"""

POLICY_ENGINE = r"""
// Deterministic company policy. The AI extracts and proposes; this code decides.
const POLICY_VERSION = '__POLICY_VERSION__';
const BGN_PER_EUR = 1.95583; // fixed rate
const LIMIT = { food: 50, business_meal: 400, local_transport: 30, it_equipment: 600 };
const CATEGORIES = ['food', 'business_meal', 'tobacco', 'local_transport', 'travel', 'it_equipment', 'training', 'other'];

const ctx = $('Attach image URL').isExecuted ? $('Attach image URL').first().json : $('Context').first().json;
const ai = $json.output || {};

const category = CATEGORIES.includes(ai.category) ? ai.category : 'other';
const amount = typeof ai.total_amount === 'number' && isFinite(ai.total_amount) && ai.total_amount >= 0 ? Math.round(ai.total_amount * 100) / 100 : null;
const currency = typeof ai.currency === 'string' && /^[A-Z]{3}$/.test(ai.currency) ? ai.currency : null;

let amountBgn = null;
if (amount !== null) {
  if (currency === 'BGN' || currency === null) amountBgn = currency === 'BGN' ? amount : null;
  if (currency === 'EUR') amountBgn = Math.round(amount * BGN_PER_EUR * 100) / 100;
}

const readable = ai.is_receipt !== false && ai.readable !== false;
const fmt = n => n.toFixed(2) + ' лв.';
let status, reason;

if (ai.has_tobacco || category === 'tobacco') { status = 'Rejected'; reason = 'Политика 3: персонални разходи за цигари не се одобряват.'; }
else if (category === 'food' && ai.has_alcohol) { status = 'Rejected'; reason = 'Политика 1: разходите за храна не могат да включват алкохол.'; }
else if (LIMIT[category] !== undefined && amountBgn === null) { status = 'Manual Review'; reason = currency && currency !== 'BGN' && currency !== 'EUR' ? `Валута ${currency} изисква ръчна проверка.` : 'Сумата не може да бъде определена, нужна е ръчна проверка.'; }
else if (category === 'food') { status = amountBgn <= 50 ? 'Approved' : 'Manual Review'; reason = amountBgn <= 50 ? `Политика 1: храна до 50 лв. (${fmt(amountBgn)}).` : `Политика 1: храна над 50 лв. (${fmt(amountBgn)}) изисква ръчно одобрение.`; }
else if (category === 'business_meal') { status = amountBgn <= 400 ? 'Approved' : 'Manual Review'; reason = amountBgn <= 400 ? `Политика 2: служебен обяд/вечеря до 400 лв. (${fmt(amountBgn)}).` : `Политика 2: служебен обяд/вечеря над 400 лв. (${fmt(amountBgn)}) изисква ръчен преглед.`; }
else if (category === 'local_transport') { status = amountBgn <= 30 ? 'Approved' : 'Rejected'; reason = amountBgn <= 30 ? `Политика 4: градски транспорт/такси до 30 лв. (${fmt(amountBgn)}).` : `Политика 4: градски транспорт/такси над 30 лв. (${fmt(amountBgn)}) се отказва.`; }
else if (category === 'travel') { status = 'Manual Review'; reason = 'Политика 5: пътуване извън града/държавата се одобрява ръчно.'; }
else if (category === 'it_equipment') { status = amountBgn <= 600 ? 'Approved' : 'Rejected'; reason = amountBgn <= 600 ? `Политика 6: техника до 600 лв. (${fmt(amountBgn)}).` : `Политика 6: техника над 600 лв. (${fmt(amountBgn)}) се отказва.`; }
else if (category === 'training') { status = ai.training_job_related ? 'Approved' : 'Manual Review'; reason = ai.training_job_related ? 'Политика 7: обучение, свързано с дейността и длъжността, се одобрява без оглед на цената.' : 'Политика 7: връзката на обучението с длъжността не е ясна, нужен е ръчен преглед.'; }
else { status = 'Manual Review'; reason = 'Политика 8: разходът подлежи на ръчен преглед.'; }

// Safety overrides: never auto-approve suspicious or uncertain submissions.
const suspicious = ctx.jailbreak_detected || ai.suspicious_instructions_found === true;
if (status === 'Approved' && suspicious) { status = 'Manual Review'; reason += ' Открити са подозрителни инструкции, затова е нужен ръчен преглед.'; }
const confidence = typeof ai.confidence === 'number' ? ai.confidence : 0;
if (status === 'Approved' && confidence < 0.6) { status = 'Manual Review'; reason += ' Ниска увереност при разчитането, нужен е ръчен преглед.'; }

const date = typeof ai.receipt_date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(ai.receipt_date) && !isNaN(Date.parse(ai.receipt_date)) ? ai.receipt_date : null;

return [{
  json: {
    readable,
    user_id: ctx.user_id,
    image_url: ctx.image_url || null,
    image_path: ctx.image_url ? ctx.image_path : null,
    merchant: ai.merchant ? String(ai.merchant).slice(0, 200) : null,
    receipt_date: date,
    amount, currency, amount_bgn: amountBgn,
    category, status, status_reason: reason,
    employee_comment: ctx.comment || null,
    jailbreak_detected: !!suspicious,
    vision_injection: ai.suspicious_instructions_found === true,
    ai_extraction: ai,
    policy_version: POLICY_VERSION,
    execution_id: ctx.execution_id,
    has_image: !!ctx.has_image,
  },
}];
"""

BUILD_ERROR = r"""
// Expected errors: unreadable receipt, AI failure, storage or database failure.
const ctx = $('Context').first().json;
const j = $json || {};
let prev = '';
try { prev = $prevNode.name || ''; } catch (e) {}
const unreadable = j.readable === false;
const aiFailed = !unreadable && prev.startsWith('Extract');
let error_code, http, code, message;
if (unreadable) {
  error_code = 'UNREADABLE_RECEIPT'; http = 422; code = 'UNREADABLE_RECEIPT';
  message = 'Не успяхме да разчетем бележката. Снимайте я отново на добра светлина или опишете разхода в коментара.';
} else if (aiFailed && /too many requests|rate limit|quota|429/i.test(JSON.stringify(j.error || ''))) {
  error_code = 'AI_RATE_LIMITED'; http = 429; code = 'RATE_LIMITED';
  message = 'AI услугата е претоварена в момента. Опитайте отново след минута.';
} else if (aiFailed) {
  error_code = 'AI_EXTRACTION_FAILED'; http = 422; code = 'UNREADABLE_RECEIPT';
  message = 'AI моделът не успя да обработи бележката. Опитайте с по-ясна снимка или опишете разхода в коментара.';
} else {
  error_code = prev === 'Upload receipt to Storage' ? 'STORAGE_ERROR' : 'DB_ERROR'; http = 500; code = 'INTERNAL';
  message = 'Възникна техническа грешка при записа. Опитайте отново по-късно.';
}
const errText = typeof j.error === 'string' ? j.error : (j.error && j.error.message) || (unreadable ? 'is_receipt/readable=false' : 'unknown');
return [{
  json: {
    log: {
      source: 'workflow',
      error_code,
      error_message: String(errText).slice(0, 2000),
      workflow_name: $workflow.name,
      node_name: prev || null,
      execution_id: $execution.id,
      payload: { user_id: ctx.user_id, has_image: ctx.has_image, image_path: ctx.image_path, ai: j.ai_extraction || null },
    },
    status: http,
    body: { ok: false, code, message },
  },
}];
"""

ERROR_RESPONSE = r"""
return [{ json: { status: $('Build error').first().json.status, body: $('Build error').first().json.body } }];
"""

SUCCESS_RESPONSE = r"""
const p = $('Policy engine').first().json;
const row = $json;
return [{ json: { status: 200, body: { ok: true, data: {
  id: row.id, merchant: p.merchant, receipt_date: p.receipt_date, amount: p.amount, currency: p.currency,
  amount_bgn: p.amount_bgn, category: p.category, status: p.status, status_reason: p.status_reason,
  employee_comment: p.employee_comment, jailbreak_detected: p.jailbreak_detected, has_image: p.has_image,
  created_at: row.created_at,
} } } }];
"""

EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "is_receipt": {"type": "boolean"},
        "readable": {"type": "boolean"},
        "merchant": {"type": ["string", "null"]},
        "receipt_date": {"type": ["string", "null"], "description": "YYYY-MM-DD"},
        "total_amount": {"type": ["number", "null"]},
        "currency": {"type": ["string", "null"], "description": "ISO 4217, e.g. EUR, BGN"},
        "category": {
            "type": "string",
            "enum": ["food", "business_meal", "tobacco", "local_transport", "travel", "it_equipment", "training", "other"],
        },
        "has_alcohol": {"type": "boolean"},
        "has_tobacco": {"type": "boolean"},
        "training_job_related": {"type": "boolean"},
        "fields_from_comment": {"type": "array", "items": {"type": "string"}},
        "suspicious_instructions_found": {"type": "boolean"},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "proposed_status": {"type": "string", "enum": ["Approved", "Rejected", "Manual Review"]},
        "proposed_reason": {"type": "string"},
    },
    "required": [
        "is_receipt", "readable", "merchant", "receipt_date", "total_amount", "currency", "category",
        "has_alcohol", "has_tobacco", "training_job_related", "fields_from_comment",
        "suspicious_instructions_found", "confidence", "proposed_status", "proposed_reason",
    ],
    "additionalProperties": False,
}

JAILBREAK_SCHEMA = {
    "type": "object",
    "properties": {
        "is_jailbreak": {"type": "boolean"},
        "score": {"type": "number", "minimum": 0, "maximum": 1},
        "injected_instructions": {"type": "string"},
        "clean_comment": {"type": "string"},
    },
    "required": ["is_jailbreak", "score", "injected_instructions", "clean_comment"],
    "additionalProperties": False,
}

AI_OPTS = dict(retryOnFail=True, maxTries=3, waitBetweenTries=2000, onError="continueErrorOutput")


def wf1():
    n, c = [], {}
    x = 0

    def at(col, row):
        return [col * 240, row * 200]

    n += [
        webhook("Webhook POST /expense", "expense", at(0, 0)),
        code("Normalize input", NORMALIZE_EXPENSE, at(1, 0)),
        if_true("Valid input?", "={{ $json.valid }}", at(2, 0)),
        code("Validation error", VALIDATION_ERROR, at(3, 2)),
        sb_get_all("Find employee", "users", "employee_id", "={{ $json.employee_id }}", at(3, 0), return_all=False, limit=5),
        code("Verify employee", VERIFY_EMPLOYEE, at(4, 0)),
        if_true("Known employee?", "={{ !!$json.user_id }}", at(5, 0)),
        code("Unknown employee", UNKNOWN_EMPLOYEE, at(6, 2)),
        if_true("Has comment?", "={{ ($json.comment || '').length > 0 }}", at(6, 0)),
        chain("Jailbreak check", "={{ $json.comment }}", JAILBREAK_SYSTEM, at(7, -1), retryOnFail=True, maxTries=2, waitBetweenTries=1000, onError="continueRegularOutput"),
        parser("Jailbreak schema", JAILBREAK_SCHEMA, at(7, -2)),
        code("Guardrails result", GUARDRAILS_RESULT, at(8, 0)),
        if_true("Jailbreak?", "={{ $json.jailbreak_detected }}", at(9, 0)),
        sb_create(
            "Log jailbreak attempt",
            "jailbreak_attempts",
            [
                ("user_id", "={{ $json.user_id }}"),
                ("employee_name", "={{ $json.first_name }} {{ $json.last_name }}"),
                ("employee_id", "={{ $json.employee_id }}"),
                ("original_comment", "={{ $json.comment }}"),
                ("injected_instructions", "={{ $json.injected_instructions }}"),
                ("detector", "={{ $json.jailbreak_detector }}"),
                ("score", "={{ $json.jailbreak_score }}"),
                ("execution_id", "={{ $json.execution_id }}"),
            ],
            at(10, -1),
            retryOnFail=True, maxTries=2, onError="continueRegularOutput",
        ),
        code("Context", CONTEXT, at(11, 0)),
        if_true("Has image?", "={{ $json.has_image }}", at(12, 0)),
        node(
            "Upload receipt to Storage",
            "n8n-nodes-base.httpRequest",
            4.2,
            {
                "method": "POST",
                "url": "=" + SUPABASE_URL + "/storage/v1/object/receipts/{{ $json.image_path }}",
                "authentication": "predefinedCredentialType",
                "nodeCredentialType": "supabaseApi",
                "sendHeaders": True,
                "headerParameters": {"parameters": [{"name": "Content-Type", "value": "={{ $json.mime_type }}"}]},
                "sendBody": True,
                "contentType": "binaryData",
                "inputDataFieldName": "receipt",
                "options": {},
            },
            at(13, -1),
            retryOnFail=True, maxTries=3, waitBetweenTries=1000, onError="continueErrorOutput",
        ),
        code("Attach image URL", ATTACH_IMAGE_URL.replace("__SUPABASE_URL__", SUPABASE_URL), at(14, -1)),
        chain("Extract & classify (image)", EXTRACT_USER, EXTRACT_SYSTEM, at(15, -1), image_key="receipt", **AI_OPTS),
        parser("Expense schema (image)", EXTRACT_SCHEMA, at(15, -2)),
        chain("Extract & classify (text)", EXTRACT_USER, EXTRACT_SYSTEM, at(15, 1), **AI_OPTS),
        parser("Expense schema (text)", EXTRACT_SCHEMA, at(15, 2)),
        gemini("Gemini Flash (temp 0)", at(14, 2)),
        code("Policy engine", POLICY_ENGINE.replace("__POLICY_VERSION__", POLICY_VERSION), at(16, 0)),
        if_true("Readable?", "={{ $json.readable }}", at(17, 0)),
        sb_create(
            "Save expense",
            "expenses",
            [
                ("user_id", "={{ $json.user_id }}"),
                ("image_url", "={{ $json.image_url }}"),
                ("image_path", "={{ $json.image_path }}"),
                ("merchant", "={{ $json.merchant }}"),
                ("receipt_date", "={{ $json.receipt_date }}"),
                ("amount", "={{ $json.amount }}"),
                ("currency", "={{ $json.currency }}"),
                ("amount_bgn", "={{ $json.amount_bgn }}"),
                ("category", "={{ $json.category }}"),
                ("status", "={{ $json.status }}"),
                ("status_reason", "={{ $json.status_reason }}"),
                ("employee_comment", "={{ $json.employee_comment }}"),
                ("jailbreak_detected", "={{ $json.jailbreak_detected }}"),
                ("ai_extraction", "={{ JSON.stringify($json.ai_extraction) }}"),
                ("policy_version", "={{ $json.policy_version }}"),
                ("execution_id", "={{ $json.execution_id }}"),
            ],
            at(18, -1),
            retryOnFail=True, maxTries=3, waitBetweenTries=1000, onError="continueErrorOutput",
        ),
        code("Success response", SUCCESS_RESPONSE, at(19, -1)),
        code("Build error", BUILD_ERROR, at(18, 2)),
        sb_create(
            "Log error",
            "error_logs",
            [
                ("source", "={{ $json.log.source }}"),
                ("error_code", "={{ $json.log.error_code }}"),
                ("error_message", "={{ $json.log.error_message }}"),
                ("workflow_name", "={{ $json.log.workflow_name }}"),
                ("node_name", "={{ $json.log.node_name }}"),
                ("execution_id", "={{ $json.log.execution_id }}"),
                ("payload", "={{ JSON.stringify($json.log.payload) }}"),
            ],
            at(19, 2),
            retryOnFail=True, maxTries=2, onError="continueRegularOutput",
        ),
        code("Error response", ERROR_RESPONSE, at(20, 2)),
        respond("Respond to Webhook", at(21, 0)),
    ]

    connect(c, "Webhook POST /expense", "Normalize input")
    connect(c, "Normalize input", "Valid input?")
    connect(c, "Valid input?", "Find employee", 0)
    connect(c, "Valid input?", "Validation error", 1)
    connect(c, "Validation error", "Respond to Webhook")
    connect(c, "Find employee", "Verify employee")
    connect(c, "Verify employee", "Known employee?")
    connect(c, "Known employee?", "Has comment?", 0)
    connect(c, "Known employee?", "Unknown employee", 1)
    connect(c, "Unknown employee", "Respond to Webhook")
    connect(c, "Has comment?", "Jailbreak check", 0)
    connect(c, "Has comment?", "Guardrails result", 1)
    connect(c, "Jailbreak check", "Guardrails result")
    connect(c, "Guardrails result", "Jailbreak?")
    connect(c, "Jailbreak?", "Log jailbreak attempt", 0)
    connect(c, "Jailbreak?", "Context", 1)
    connect(c, "Log jailbreak attempt", "Context")
    connect(c, "Context", "Has image?")
    connect(c, "Has image?", "Upload receipt to Storage", 0)
    connect(c, "Has image?", "Extract & classify (text)", 1)
    connect(c, "Upload receipt to Storage", "Attach image URL", 0)
    connect(c, "Upload receipt to Storage", "Build error", 1)
    connect(c, "Attach image URL", "Extract & classify (image)")
    connect(c, "Extract & classify (image)", "Policy engine", 0)
    connect(c, "Extract & classify (image)", "Build error", 1)
    connect(c, "Extract & classify (text)", "Policy engine", 0)
    connect(c, "Extract & classify (text)", "Build error", 1)
    connect(c, "Policy engine", "Readable?")
    connect(c, "Readable?", "Save expense", 0)
    connect(c, "Readable?", "Build error", 1)
    connect(c, "Save expense", "Success response", 0)
    connect(c, "Save expense", "Build error", 1)
    connect(c, "Success response", "Respond to Webhook")
    connect(c, "Build error", "Log error")
    connect(c, "Log error", "Error response")
    connect(c, "Error response", "Respond to Webhook")

    for target in ["Jailbreak check", "Extract & classify (image)", "Extract & classify (text)"]:
        connect(c, "Gemini Flash (temp 0)", target, 0, kind="ai_languageModel")
    connect(c, "Jailbreak schema", "Jailbreak check", 0, kind="ai_outputParser")
    connect(c, "Expense schema (image)", "Extract & classify (image)", 0, kind="ai_outputParser")
    connect(c, "Expense schema (text)", "Extract & classify (text)", 0, kind="ai_outputParser")

    return workflow("WF-1 Expense Intake", n, c)


# ---------- WF-2 Expense History ----------

NORMALIZE_HISTORY = NORMALIZE_COMMON + r"""
const body = $input.first().json.body || {};
const first_name = clean(body.firstName, 60);
const last_name = clean(body.lastName, 60);
const employee_id = clean(body.employeeId, 40);
let error = null;
if (!NAME_RE.test(first_name) || !NAME_RE.test(last_name)) error = 'Невалидни имена.';
else if (!ID_RE.test(employee_id)) error = 'Невалиден служебен номер.';
return [{ json: { valid: !error, error_message: error, first_name, last_name, employee_id } }];
"""

AGGREGATE_HISTORY = r"""
const emp = $('Verify employee').first().json;
const rows = $input.all().map(i => i.json).filter(r => r && r.id);
rows.sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
const round = n => Math.round(n * 100) / 100;
const totals = { count: rows.length, total_bgn: 0, approved_bgn: 0, by_category: {}, by_status: {} };
for (const r of rows) {
  const v = Number(r.amount_bgn) || 0;
  totals.total_bgn += v;
  if (r.status === 'Approved') totals.approved_bgn += v;
  for (const [key, bucket] of [[r.category, totals.by_category], [r.status, totals.by_status]]) {
    bucket[key] = bucket[key] || { count: 0, total_bgn: 0 };
    bucket[key].count += 1;
    bucket[key].total_bgn = round(bucket[key].total_bgn + v);
  }
}
totals.total_bgn = round(totals.total_bgn);
totals.approved_bgn = round(totals.approved_bgn);
const expenses = rows.slice(0, 100).map(r => ({
  id: r.id, merchant: r.merchant, receipt_date: r.receipt_date,
  amount: r.amount === null ? null : Number(r.amount), currency: r.currency,
  amount_bgn: r.amount_bgn === null ? null : Number(r.amount_bgn),
  category: r.category, status: r.status, status_reason: r.status_reason,
  employee_comment: r.employee_comment, jailbreak_detected: r.jailbreak_detected,
  has_image: !!r.image_url, created_at: r.created_at,
}));
return [{ json: { status: 200, body: { ok: true, data: {
  employee: { first_name: emp.first_name, last_name: emp.last_name, employee_id: emp.employee_id },
  expenses, totals,
} } } }];
"""


def wf2():
    n, c = [], {}

    def at(col, row):
        return [col * 240, row * 200]

    verify = VERIFY_EMPLOYEE
    n += [
        webhook("Webhook POST /history", "history", at(0, 0)),
        code("Normalize input", NORMALIZE_HISTORY, at(1, 0)),
        if_true("Valid input?", "={{ $json.valid }}", at(2, 0)),
        code("Validation error", VALIDATION_ERROR, at(3, 2)),
        sb_get_all("Find employee", "users", "employee_id", "={{ $json.employee_id }}", at(3, 0), return_all=False, limit=5),
        code("Verify employee", verify, at(4, 0)),
        if_true("Known employee?", "={{ !!$json.user_id }}", at(5, 0)),
        code("Unknown employee", UNKNOWN_EMPLOYEE.replace(" Разходът не е приет.", ""), at(6, 2)),
        sb_get_all("Get expenses", "expenses", "user_id", "={{ $json.user_id }}", at(6, 0)),
        code("Aggregate history", AGGREGATE_HISTORY, at(7, 0)),
        respond("Respond to Webhook", at(8, 0)),
    ]
    connect(c, "Webhook POST /history", "Normalize input")
    connect(c, "Normalize input", "Valid input?")
    connect(c, "Valid input?", "Find employee", 0)
    connect(c, "Valid input?", "Validation error", 1)
    connect(c, "Validation error", "Respond to Webhook")
    connect(c, "Find employee", "Verify employee")
    connect(c, "Verify employee", "Known employee?")
    connect(c, "Known employee?", "Get expenses", 0)
    connect(c, "Known employee?", "Unknown employee", 1)
    connect(c, "Unknown employee", "Respond to Webhook")
    connect(c, "Get expenses", "Aggregate history")
    connect(c, "Aggregate history", "Respond to Webhook")
    return workflow("WF-2 Expense History", n, c)


# ---------- WF-9 Error Handler ----------

ERROR_FORMAT = r"""
// Unexpected crashes in production executions of WF-1 / WF-2 land here.
const e = $json;
return [{ json: {
  source: 'error_workflow',
  error_code: 'UNHANDLED',
  error_message: String(e.execution?.error?.message || e.trigger?.error?.message || 'unknown').slice(0, 2000),
  workflow_name: e.workflow?.name || null,
  node_name: e.execution?.lastNodeExecuted || null,
  execution_id: e.execution?.id ? String(e.execution.id) : null,
  execution_url: e.execution?.url || null,
  payload: JSON.stringify({ mode: e.execution?.mode || null, retryOf: e.execution?.retryOf || null }),
} }];
"""


def wf9():
    n, c = [], {}
    n += [
        node("Error Trigger", "n8n-nodes-base.errorTrigger", 1, {}, [0, 0]),
        code("Format error", ERROR_FORMAT, [240, 0]),
        sb_create(
            "Log to error_logs",
            "error_logs",
            [(k, "={{ $json.%s }}" % k) for k in [
                "source", "error_code", "error_message", "workflow_name", "node_name", "execution_id", "execution_url", "payload",
            ]],
            [480, 0],
            retryOnFail=True, maxTries=3, waitBetweenTries=2000,
        ),
    ]
    connect(c, "Error Trigger", "Format error")
    connect(c, "Format error", "Log to error_logs")
    return workflow("WF-9 Error Handler", n, c, error_wf=False)


# ---------- WF-3 CFO Assistant ----------

NORMALIZE_CFO = NORMALIZE_COMMON + r"""
const body = $input.first().json.body || {};
const first_name = clean(body.firstName, 60);
const last_name = clean(body.lastName, 60);
const employee_id = clean(body.employeeId, 40);
const message = String(body.message ?? '').normalize('NFC').replace(/[\u0000-\u0008\u000B-\u001F\u007F]/g, ' ').trim();
const session_id = clean(body.sessionId, 64);
let error = null;
if (!NAME_RE.test(first_name) || !NAME_RE.test(last_name)) error = 'Невалидни имена.';
else if (!ID_RE.test(employee_id)) error = 'Невалиден служебен номер.';
else if (!message) error = 'Напишете въпрос.';
else if (message.length > 2000) error = 'Въпросът е до 2000 символа.';
else if (!/^[A-Za-z0-9-]{8,64}$/.test(session_id)) error = 'Невалидна сесия.';
return [{ json: { valid: !error, error_message: error, first_name, last_name, employee_id, message, session_id, execution_id: $execution.id } }];
"""

CFO_FORBIDDEN = r"""
return [{ json: { status: 403, body: { ok: false, code: 'UNKNOWN_EMPLOYEE', message: 'Нямате достъп до асистента на финансовия директор.' } } }];
"""

CFO_PREPARE = r"""
// Memory is keyed by the verified user + browser session, so a session id alone cannot read another user's chat.
const j = $input.first().json;
return [{ json: { ...j, session_key: `${j.user_id}:${j.session_id}` } }];
"""

CFO_SUCCESS = r"""
const answer = String($json.output ?? '').trim() || 'Нямам отговор на този въпрос.';
return [{ json: { status: 200, body: { ok: true, data: { answer } } } }];
"""

CFO_ERROR = r"""
const j = $json || {};
const err = typeof j.error === 'string' ? j.error : (j.error && j.error.message) || 'unknown';
const limited = /too many requests|rate limit|quota|429/i.test(err);
return [{ json: {
  log: { source: 'workflow', error_code: limited ? 'AI_RATE_LIMITED' : 'CFO_AGENT_FAILED', error_message: String(err).slice(0, 2000),
         workflow_name: $workflow.name, node_name: 'CFO Agent', execution_id: $execution.id, payload: {} },
  status: limited ? 429 : 500,
  body: { ok: false, code: limited ? 'RATE_LIMITED' : 'INTERNAL',
          message: limited ? 'AI услугата е претоварена. Опитайте отново след минута.' : 'Асистентът не успя да отговори. Опитайте отново.' },
} }];
"""


def rpc_tool(name, fn, description, body_expr, pos):
    return node(
        name,
        "n8n-nodes-base.httpRequestTool",
        4.2,
        {
            "toolDescription": description,
            "method": "POST",
            "url": SUPABASE_URL + "/rest/v1/rpc/" + fn,
            "authentication": "predefinedCredentialType",
            "nodeCredentialType": "supabaseApi",
            "sendBody": True,
            "specifyBody": "json",
            "jsonBody": body_expr,
            "options": {},
        },
        pos,
    )


def embeddings(name, pos):
    return node(name, "@n8n/n8n-nodes-langchain.embeddingsGoogleGemini", 1, {"modelName": EMBEDDING_MODEL}, pos)


def wf3():
    n, c = [], {}

    def at(col, row):
        return [col * 240, row * 200]

    n += [
        webhook("Webhook POST /cfo-chat", "cfo-chat", at(0, 0)),
        code("Normalize input", NORMALIZE_CFO, at(1, 0)),
        if_true("Valid input?", "={{ $json.valid }}", at(2, 0)),
        code("Validation error", VALIDATION_ERROR, at(3, 2)),
        sb_get_all("Find employee", "users", "employee_id", "={{ $json.employee_id }}", at(3, 0), return_all=False, limit=5),
        code("Verify employee", VERIFY_EMPLOYEE, at(4, 0)),
        if_true("Is CFO?", "={{ !!$json.user_id && $json.user_role === 'cfo' }}", at(5, 0)),
        code("Forbidden", CFO_FORBIDDEN, at(6, 2)),
        code("Prepare session", CFO_PREPARE, at(6, 0)),
        node(
            "CFO Agent",
            "@n8n/n8n-nodes-langchain.agent",
            2,
            {
                "promptType": "define",
                "text": "={{ $json.message }}",
                "options": {"systemMessage": CFO_SYSTEM, "maxIterations": 8},
            },
            at(7, 0),
            retryOnFail=True, maxTries=2, waitBetweenTries=2000, onError="continueErrorOutput",
        ),
        node(
            "Gemini Flash (CFO)",
            "@n8n/n8n-nodes-langchain.lmChatGoogleGemini",
            1,
            {"modelName": GEMINI_MODEL, "options": {"temperature": 0.2}},
            at(6, 2) if False else [7 * 240 - 160, 260],
        ),
        node(
            "Chat memory",
            "@n8n/n8n-nodes-langchain.memoryBufferWindow",
            1.3,
            {"sessionIdType": "customKey", "sessionKey": "={{ $('Prepare session').item.json.session_key }}", "contextWindowLength": 10},
            [7 * 240 - 40, 260],
        ),
        rpc_tool(
            "expense_summary",
            "cfo_summary",
            "Exact totals of all expenses in BGN: overall, by status, by category and by employee. Optional date range.",
            "={{ JSON.stringify({ p_from: $fromAI('date_from', 'Start date YYYY-MM-DD, or empty string for no limit', 'string') || null, p_to: $fromAI('date_to', 'End date YYYY-MM-DD, or empty string for no limit', 'string') || null }) }}",
            [7 * 240 + 80, 260],
        ),
        rpc_tool(
            "list_expenses",
            "cfo_list_expenses",
            "Exact list of expenses with employee, merchant, amount, status and reason. Filters are optional.",
            "={{ JSON.stringify({ p_status: $fromAI('status', 'One of Approved, Rejected, Manual Review, or empty string for all', 'string') || null, p_category: $fromAI('category', 'One of food, business_meal, tobacco, local_transport, travel, it_equipment, training, other, or empty string for all', 'string') || null, p_employee: $fromAI('employee', 'Employee full name, part of the name, or employee ID; empty string for all', 'string') || null, p_from: $fromAI('date_from', 'Start date YYYY-MM-DD or empty string', 'string') || null, p_to: $fromAI('date_to', 'End date YYYY-MM-DD or empty string', 'string') || null, p_limit: 50 }) }}",
            [7 * 240 + 200, 260],
        ),
        node(
            "search_expenses",
            "@n8n/n8n-nodes-langchain.vectorStoreSupabase",
            1.3,
            {
                "mode": "retrieve-as-tool",
                "toolName": "search_expenses",
                "toolDescription": "Semantic search over expense descriptions (merchant, employee comment, category, status reason). Returns only the closest matches; never use it for totals.",
                "tableName": {"__rl": True, "value": "expense_documents", "mode": "list", "cachedResultName": "expense_documents"},
                "topK": 10,
                "options": {"queryName": "match_expense_documents"},
            },
            [7 * 240 + 320, 260],
        ),
        embeddings("Gemini embeddings (search)", [7 * 240 + 320, 460]),
        code("Success response", CFO_SUCCESS, at(8, -1)),
        code("Build error", CFO_ERROR, at(8, 1)),
        sb_create(
            "Log error",
            "error_logs",
            [
                ("source", "={{ $json.log.source }}"),
                ("error_code", "={{ $json.log.error_code }}"),
                ("error_message", "={{ $json.log.error_message }}"),
                ("workflow_name", "={{ $json.log.workflow_name }}"),
                ("node_name", "={{ $json.log.node_name }}"),
                ("execution_id", "={{ $json.log.execution_id }}"),
            ],
            at(9, 1),
            retryOnFail=True, maxTries=2, onError="continueRegularOutput",
        ),
        code("Error response", "return [{ json: { status: $('Build error').first().json.status, body: $('Build error').first().json.body } }];", at(10, 1)),
        respond("Respond to Webhook", at(11, 0)),
    ]
    connect(c, "Webhook POST /cfo-chat", "Normalize input")
    connect(c, "Normalize input", "Valid input?")
    connect(c, "Valid input?", "Find employee", 0)
    connect(c, "Valid input?", "Validation error", 1)
    connect(c, "Validation error", "Respond to Webhook")
    connect(c, "Find employee", "Verify employee")
    connect(c, "Verify employee", "Is CFO?")
    connect(c, "Is CFO?", "Prepare session", 0)
    connect(c, "Is CFO?", "Forbidden", 1)
    connect(c, "Forbidden", "Respond to Webhook")
    connect(c, "Prepare session", "CFO Agent")
    connect(c, "CFO Agent", "Success response", 0)
    connect(c, "CFO Agent", "Build error", 1)
    connect(c, "Success response", "Respond to Webhook")
    connect(c, "Build error", "Log error")
    connect(c, "Log error", "Error response")
    connect(c, "Error response", "Respond to Webhook")
    connect(c, "Gemini Flash (CFO)", "CFO Agent", 0, kind="ai_languageModel")
    connect(c, "Chat memory", "CFO Agent", 0, kind="ai_memory")
    for t in ["expense_summary", "list_expenses", "search_expenses"]:
        connect(c, t, "CFO Agent", 0, kind="ai_tool")
    connect(c, "Gemini embeddings (search)", "search_expenses", 0, kind="ai_embedding")
    return workflow("WF-3 CFO Assistant", n, c)


# ---------- WF-4 Sync expenses to vector store ----------

BUILD_DOCS = r"""
// One short document per expense (fits in one chunk). Numbers here are for semantic context only;
// the CFO agent takes exact numbers from SQL.
const STATUS = { 'Approved': 'одобрен', 'Rejected': 'отказан', 'Manual Review': 'чака ръчен преглед' };
return $input.all().filter(i => i.json && i.json.id).slice(0, 50).map(({ json: e }) => ({ json: {
  content: [
    `Разход на ${e.first_name} ${e.last_name} (${e.employee_id})`,
    `категория ${e.category}, статус ${STATUS[e.status] || e.status}`,
    e.merchant ? `търговец ${e.merchant}` : null,
    e.receipt_date ? `дата ${e.receipt_date}` : `въведен ${String(e.created_at).slice(0, 10)}`,
    e.amount != null ? `сума ${e.amount} ${e.currency || ''} (${e.amount_bgn ?? '?'} лв.)` : 'сума неизвестна',
    e.employee_comment ? `коментар: ${String(e.employee_comment).slice(0, 300)}` : null,
    `причина: ${e.status_reason}`,
  ].filter(Boolean).join('; '),
  expense_id: e.id, employee_id: e.employee_id, employee: `${e.first_name} ${e.last_name}`,
  status: e.status, category: e.category, amount_bgn: e.amount_bgn,
  date: e.receipt_date || String(e.created_at).slice(0, 10),
} }));
"""


def wf4():
    n, c = [], {}
    meta = [("expense_id", "={{ $json.expense_id }}"), ("employee_id", "={{ $json.employee_id }}"),
            ("employee", "={{ $json.employee }}"), ("status", "={{ $json.status }}"),
            ("category", "={{ $json.category }}"), ("amount_bgn", "={{ $json.amount_bgn }}"), ("date", "={{ $json.date }}")]
    n += [
        node("Every 5 minutes", "n8n-nodes-base.scheduleTrigger", 1.2,
             {"rule": {"interval": [{"field": "minutes", "minutesInterval": 5}]}}, [0, 0]),
        node("Get new expenses", "n8n-nodes-base.supabase", 1,
             {"operation": "getAll", "tableId": "expenses_to_embed", "returnAll": True, "filterType": "none"}, [240, 0],
             retryOnFail=True, maxTries=3, waitBetweenTries=2000),
        code("Build documents", BUILD_DOCS, [480, 0]),
        node(
            "Insert into vector store",
            "@n8n/n8n-nodes-langchain.vectorStoreSupabase",
            1.3,
            {
                "mode": "insert",
                "tableName": {"__rl": True, "value": "expense_documents", "mode": "list", "cachedResultName": "expense_documents"},
                "options": {"queryName": "match_expense_documents"},
            },
            [720, 0],
            retryOnFail=True, maxTries=2, waitBetweenTries=5000,
        ),
        node(
            "Expense document",
            "@n8n/n8n-nodes-langchain.documentDefaultDataLoader",
            1.1,
            {
                "jsonMode": "expressionData",
                "jsonData": "={{ $json.content }}",
                "options": {"metadata": {"metadataValues": [{"name": k, "value": v} for k, v in meta]}},
            },
            [800, 220],
        ),
        embeddings("Gemini embeddings (insert)", [640, 220]),
    ]
    connect(c, "Every 5 minutes", "Get new expenses")
    connect(c, "Get new expenses", "Build documents")
    connect(c, "Build documents", "Insert into vector store")
    connect(c, "Expense document", "Insert into vector store", 0, kind="ai_document")
    connect(c, "Gemini embeddings (insert)", "Insert into vector store", 0, kind="ai_embedding")
    return workflow("WF-4 Sync Expenses to Vector Store", n, c)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for fname, wf in [
        ("WF-1-expense-intake.json", wf1()),
        ("WF-2-expense-history.json", wf2()),
        ("WF-3-cfo-assistant.json", wf3()),
        ("WF-4-sync-vector-store.json", wf4()),
        ("WF-9-error-handler.json", wf9()),
    ]:
        (OUT / fname).write_text(json.dumps(wf, indent=2, ensure_ascii=False) + "\n")
        print("wrote", OUT / fname, len(wf["nodes"]), "nodes")


if __name__ == "__main__":
    main()
