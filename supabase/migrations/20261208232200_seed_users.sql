-- Applied via Supabase MCP (apply_migration "seed_users").
-- PoC seed: fictional employees + CFO (the client asked for manual population).
insert into public.users (first_name, last_name, employee_id, role) values
  ('Иван', 'Петров', 'TC-1001', 'employee'),
  ('Мария', 'Георгиева', 'TC-1002', 'employee'),
  ('Георги', 'Димитров', 'EMP-77', 'employee'),
  ('Елена', 'Николова', '2024-015', 'employee'),
  ('Петя', 'Стоянова', 'CFO-001', 'cfo')
on conflict (employee_id) do nothing;
