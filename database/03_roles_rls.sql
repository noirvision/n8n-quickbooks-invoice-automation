-- n8n-quickbooks-invoice-automation / 03_roles_rls
-- Two database roles for n8n. Passwords are NOT set here (migrations are stored
-- in the database); they are set by hand:  alter role <name> with password '...';
--   invoice_app      - workflows: read, insert, update. No delete. Journal: insert only.
--   invoice_readonly - reporting: read only.

create role invoice_app      login noinherit;
create role invoice_readonly login noinherit;

-- The Data API roles get nothing in this schema.
revoke all on all tables    in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
revoke all on all functions in schema public from public, anon, authenticated;
alter default privileges for role postgres in schema public revoke all on tables    from anon, authenticated;
alter default privileges for role postgres in schema public revoke all on sequences from anon, authenticated;
alter default privileges for role postgres in schema public revoke all on functions from public, anon, authenticated;

grant usage on schema public to invoice_app, invoice_readonly;

grant select, insert, update on public.emails, public.documents, public.invoices,
                                public.invoice_lines, public.approvals to invoice_app;
grant select, insert         on public.events                       to invoice_app;
grant select                 on public.vendors, public.settings,
                                public.test_expectations            to invoice_app;
grant insert, update         on public.vendors                      to invoice_app;  -- new vendor after "Approve"
grant usage on all sequences in schema public                       to invoice_app;

grant execute on function public.norm_vendor(text), public.match_vendor(text),
                          public.evaluate_invoice(bigint)           to invoice_app;
grant execute on function public.norm_vendor(text), public.match_vendor(text) to invoice_readonly;

grant select on all tables in schema public to invoice_readonly;

-- Row level security: policies exist only for the two n8n roles.
do $$
declare t text;
begin
  foreach t in array array['emails', 'documents', 'invoices', 'invoice_lines', 'approvals'] loop
    execute format('create policy %1$s_app_select on public.%1$s for select to invoice_app using (true)', t);
    execute format('create policy %1$s_app_insert on public.%1$s for insert to invoice_app with check (true)', t);
    execute format('create policy %1$s_app_update on public.%1$s for update to invoice_app using (true) with check (true)', t);
  end loop;
  foreach t in array array['emails', 'documents', 'invoices', 'invoice_lines', 'approvals', 'events',
                           'vendors', 'settings', 'test_expectations'] loop
    execute format('create policy %1$s_readonly_select on public.%1$s for select to invoice_readonly using (true)', t);
  end loop;
end $$;

create policy events_app_select on public.events for select to invoice_app using (true);
create policy events_app_insert on public.events for insert to invoice_app with check (true);

create policy vendors_app_select on public.vendors for select to invoice_app using (true);
create policy vendors_app_insert on public.vendors for insert to invoice_app with check (true);
create policy vendors_app_update on public.vendors for update to invoice_app using (true) with check (true);

create policy settings_app_select on public.settings for select to invoice_app using (true);
create policy test_expectations_app_select on public.test_expectations for select to invoice_app using (true);
