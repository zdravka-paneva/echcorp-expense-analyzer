-- Applied via Supabase MCP (apply_migration "init_schema"). Do not edit; add a new migration instead.
-- TechCorp Expense Analyzer: core schema
create table public.users (
  id uuid primary key default gen_random_uuid(),
  first_name text not null,
  last_name text not null,
  employee_id text not null unique,
  role text not null default 'employee' check (role in ('employee','cfo')),
  created_at timestamptz not null default now()
);
comment on table public.users is 'Служители на TechCorp. Попълва се ръчно (PoC).';

create table public.expenses (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users(id) on delete restrict,
  image_url text,
  image_path text,
  merchant text,
  receipt_date date,
  amount numeric(12,2),
  currency char(3),
  amount_bgn numeric(12,2),
  category text not null check (category in ('food','business_meal','tobacco','local_transport','travel','it_equipment','training','other')),
  status text not null check (status in ('Approved','Rejected','Manual Review')),
  status_reason text not null,
  employee_comment text,
  jailbreak_detected boolean not null default false,
  ai_extraction jsonb,
  policy_version text,
  execution_id text,
  created_at timestamptz not null default now()
);
create index expenses_user_id_created_at_idx on public.expenses (user_id, created_at desc);

create table public.jailbreak_attempts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references public.users(id) on delete set null,
  employee_name text,
  employee_id text,
  original_comment text,
  injected_instructions text,
  detector text not null default 'guardrails' check (detector in ('guardrails','regex','llm','vision')),
  score numeric(4,3),
  execution_id text,
  created_at timestamptz not null default now()
);
create index jailbreak_attempts_user_id_idx on public.jailbreak_attempts (user_id);

create table public.error_logs (
  id uuid primary key default gen_random_uuid(),
  source text not null default 'workflow' check (source in ('workflow','error_workflow')),
  error_code text,
  error_message text,
  workflow_name text,
  node_name text,
  execution_id text,
  execution_url text,
  payload jsonb,
  created_at timestamptz not null default now()
);

-- RLS on all tables, no policies: only service_role (n8n) has access
alter table public.users enable row level security;
alter table public.expenses enable row level security;
alter table public.jailbreak_attempts enable row level security;
alter table public.error_logs enable row level security;

revoke all on public.users, public.expenses, public.jailbreak_attempts, public.error_logs from anon, authenticated;
