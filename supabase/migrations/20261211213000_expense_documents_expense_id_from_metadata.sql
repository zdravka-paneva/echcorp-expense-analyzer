-- Applied via Supabase MCP (apply_migration "expense_documents_expense_id_from_metadata").
-- The n8n Supabase Vector Store node writes only content/metadata/embedding.
-- Fill expense_id from metadata.expense_id; one expense may produce more than one chunk.
alter table public.expense_documents alter column expense_id drop not null;
alter table public.expense_documents drop constraint if exists expense_documents_expense_id_key;
create index if not exists expense_documents_expense_id_idx on public.expense_documents (expense_id);

create or replace function public.expense_documents_set_expense_id()
returns trigger language plpgsql set search_path = public as $$
begin
  if new.expense_id is null and new.metadata ? 'expense_id' then
    new.expense_id := (new.metadata->>'expense_id')::uuid;
  end if;
  return new;
end;
$$;
revoke all on function public.expense_documents_set_expense_id() from public, anon, authenticated;

create trigger expense_documents_set_expense_id
before insert on public.expense_documents
for each row execute function public.expense_documents_set_expense_id();
