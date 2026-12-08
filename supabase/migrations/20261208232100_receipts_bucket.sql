-- Applied via Supabase MCP (apply_migration "receipts_bucket").
-- Private bucket for receipt images (5 MB, images only). No storage policies: access only via service_role (n8n).
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('receipts', 'receipts', false, 5242880, array['image/jpeg','image/png','image/webp','image/gif'])
on conflict (id) do nothing;
