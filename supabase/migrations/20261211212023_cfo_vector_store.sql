-- Applied via Supabase MCP (apply_migration "cfo_vector_store").
-- Bonus: CFO assistant. Vector store of expenses (gemini-embedding-2, 3072 dims) + exact-number RPCs.
create extension if not exists vector with schema extensions;

-- Layout expected by the n8n "Supabase Vector Store" node (content, metadata, embedding)
create table public.expense_documents (
  id bigserial primary key,
  expense_id uuid not null unique references public.expenses(id) on delete cascade,
  content text not null,
  metadata jsonb not null default '{}'::jsonb,
  embedding extensions.vector(3072),
  created_at timestamptz not null default now()
);
alter table public.expense_documents enable row level security;
revoke all on public.expense_documents from anon, authenticated;

-- Similarity search used by the vector store node (queryName = match_expense_documents)
create or replace function public.match_expense_documents(
  query_embedding extensions.vector(3072),
  match_count int default 10,
  filter jsonb default '{}'::jsonb
) returns table (id bigint, content text, metadata jsonb, similarity float)
language sql stable
set search_path = public, extensions
as $$
  select d.id, d.content, d.metadata, 1 - (d.embedding <=> query_embedding) as similarity
  from public.expense_documents d
  where d.metadata @> filter and d.embedding is not null
  order by d.embedding <=> query_embedding
  limit least(greatest(match_count, 1), 50);
$$;

-- Expenses that still need an embedding (read by n8n WF-4)
create or replace view public.expenses_to_embed with (security_invoker = true) as
select e.id, e.created_at, e.merchant, e.receipt_date, e.amount, e.currency, e.amount_bgn,
       e.category, e.status, e.status_reason, e.employee_comment,
       u.first_name, u.last_name, u.employee_id
from public.expenses e
join public.users u on u.id = e.user_id
left join public.expense_documents d on d.expense_id = e.id
where d.id is null;
revoke all on public.expenses_to_embed from anon, authenticated;

-- Exact aggregates for the CFO (numbers must come from SQL, not from top-k vector search)
create or replace function public.cfo_summary(p_from date default null, p_to date default null)
returns jsonb
language sql stable
set search_path = public
as $$
  with x as (
    select e.*, u.first_name || ' ' || u.last_name as employee_name, u.employee_id as emp_code
    from public.expenses e join public.users u on u.id = e.user_id
    where (p_from is null or coalesce(e.receipt_date, e.created_at::date) >= p_from)
      and (p_to is null or coalesce(e.receipt_date, e.created_at::date) <= p_to)
  )
  select jsonb_build_object(
    'period', jsonb_build_object('from', p_from, 'to', p_to),
    'currency', 'BGN',
    'total', jsonb_build_object('count', count(*), 'sum_bgn', coalesce(round(sum(amount_bgn), 2), 0)),
    'by_status', coalesce((select jsonb_object_agg(status, jsonb_build_object('count', c, 'sum_bgn', s))
                  from (select status, count(*) c, coalesce(round(sum(amount_bgn), 2), 0) s from x group by status) t), '{}'::jsonb),
    'by_category', coalesce((select jsonb_object_agg(category, jsonb_build_object('count', c, 'sum_bgn', s))
                  from (select category, count(*) c, coalesce(round(sum(amount_bgn), 2), 0) s from x group by category) t), '{}'::jsonb),
    'by_employee', coalesce((select jsonb_agg(jsonb_build_object('employee', employee_name, 'employee_id', emp_code,
                   'count', c, 'sum_bgn', s, 'approved_bgn', a, 'pending_count', p) order by s desc)
                  from (select employee_name, emp_code, count(*) c,
                               coalesce(round(sum(amount_bgn), 2), 0) s,
                               coalesce(round(sum(amount_bgn) filter (where status = 'Approved'), 2), 0) a,
                               count(*) filter (where status = 'Manual Review') p
                        from x group by employee_name, emp_code) t), '[]'::jsonb)
  ) from x;
$$;

create or replace function public.cfo_list_expenses(
  p_status text default null,
  p_category text default null,
  p_employee text default null,
  p_from date default null,
  p_to date default null,
  p_limit int default 50
) returns table (
  expense_id uuid, created_at timestamptz, receipt_date date, employee_name text, employee_id text,
  merchant text, amount numeric, currency text, amount_bgn numeric, category text, status text,
  status_reason text, employee_comment text, jailbreak_detected boolean
)
language sql stable
set search_path = public
as $$
  select e.id, e.created_at, e.receipt_date, u.first_name || ' ' || u.last_name, u.employee_id,
         e.merchant, e.amount, e.currency::text, e.amount_bgn, e.category, e.status,
         e.status_reason, e.employee_comment, e.jailbreak_detected
  from public.expenses e join public.users u on u.id = e.user_id
  where (p_status is null or e.status = p_status)
    and (p_category is null or e.category = p_category)
    and (p_employee is null or u.employee_id = p_employee
         or (u.first_name || ' ' || u.last_name) ilike '%' || p_employee || '%')
    and (p_from is null or coalesce(e.receipt_date, e.created_at::date) >= p_from)
    and (p_to is null or coalesce(e.receipt_date, e.created_at::date) <= p_to)
  order by e.created_at desc
  limit least(greatest(coalesce(p_limit, 50), 1), 200);
$$;

-- Only service_role (n8n) may call these
revoke all on function public.match_expense_documents(extensions.vector, int, jsonb) from public, anon, authenticated;
revoke all on function public.cfo_summary(date, date) from public, anon, authenticated;
revoke all on function public.cfo_list_expenses(text, text, text, date, date, int) from public, anon, authenticated;
grant execute on function public.match_expense_documents(extensions.vector, int, jsonb) to service_role;
grant execute on function public.cfo_summary(date, date) to service_role;
grant execute on function public.cfo_list_expenses(text, text, text, date, date, int) to service_role;
