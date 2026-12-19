-- n8n-quickbooks-invoice-automation / 05_selftest  (run by hand, not a migration)
-- Runs the rule check as invoice_app on rows built from test_expectations
-- (as if extraction were perfect) plus synthetic edge cases.
-- Test rows are marked message_id like 'selftest-%' and deleted afterwards by the owner.

create temp table t_res (step int, label text, expected text, status text, reasons text[], vendor_id bigint);
grant select, insert on t_res to invoice_app;

set role invoice_app;

do $$
declare
  te record; d jsonb; e_id bigint; doc_id bigint; inv_id bigint; res record; i int; n int; amt numeric; rest numeric;
  step int := 0;
  exp text;
begin
  for te in select * from public.test_expectations order by email_no loop
    insert into public.emails (message_id, subject, attachment_count, status)
    values ('selftest-' || te.email_no, te.subject, jsonb_array_length(te.documents),
            case when jsonb_array_length(te.documents) = 0 then 'skipped_no_attachment' else 'received' end)
    returning id into e_id;
    if jsonb_array_length(te.documents) = 0 then
      step := step + 1;
      insert into t_res values (step, te.email_no || ' ' || te.case_name, te.expected_status, 'skipped_no_attachment', '{}', null);
    end if;
    for d in select * from jsonb_array_elements(te.documents) loop
      insert into public.documents (email_id, file_name, mime_type, is_scan)
      values (e_id, d->>'file', 'application/pdf', (d->>'file') like '%-scan.pdf') returning id into doc_id;
      insert into public.invoices (document_id, is_invoice, vendor_name_raw, invoice_number, invoice_date, due_date,
                                   currency, subtotal, tax, discount, total, model)
      values (doc_id, (d->>'is_invoice')::boolean, d->>'vendor_name', d->>'invoice_number', (d->>'invoice_date')::date,
              (d->>'due_date')::date, d->>'currency', (d->>'subtotal')::numeric, (d->>'tax')::numeric,
              (d->>'discount')::numeric, (d->>'total')::numeric, 'selftest')
      returning id into inv_id;
      n := (d->>'line_count')::int; rest := (d->>'lines_sum')::numeric;
      for i in 1..n loop
        amt := case when i < n then round((d->>'lines_sum')::numeric / n, 2) else rest end;
        rest := rest - amt;
        insert into public.invoice_lines (invoice_id, line_no, description, quantity, unit_price, amount)
        values (inv_id, i, 'line ' || i, 1, amt, amt);
      end loop;
      select * into res from public.evaluate_invoice(inv_id);
      if res.status = 'approved' then
        update public.invoices set status = 'posted', qbo_bill_id = 'selftest' where id = inv_id;
      end if;
      step := step + 1;
      insert into t_res values (step, te.email_no || ' ' || d->>'file', te.expected_status, res.status, res.reasons, res.vendor_id);
    end loop;
  end loop;

  -- synthetic edge cases: alias match, other currency, implausible date, missing vendor
  for exp, d in select * from (values
      ('approved: alias, case and suffix differ', '{"v":"LIVE OAK LUMBER COMPANY","n":"LOL-SELF-1","dt":"today","cur":"USD"}'::jsonb),
      ('rejected: currency_not_usd',             '{"v":"Mesquite Office Supply","n":"MOS-SELF-2","dt":"today","cur":"EUR"}'::jsonb),
      ('pending: date_implausible',              '{"v":"Caliche Haul and Disposal","n":"CHD-SELF-3","dt":"2024-01-01","cur":"USD"}'::jsonb),
      ('rejected: missing_vendor',               '{"v":null,"n":"X-SELF-4","dt":"today","cur":"USD"}'::jsonb)) s(e, j) loop
    insert into public.emails (message_id, subject, attachment_count) values ('selftest-x-' || (d->>'n'), exp, 1) returning id into e_id;
    insert into public.documents (email_id, file_name, is_scan) values (e_id, (d->>'n') || '.pdf', false) returning id into doc_id;
    insert into public.invoices (document_id, is_invoice, vendor_name_raw, invoice_number, invoice_date, currency, subtotal, tax, discount, total, model)
    values (doc_id, true, d->>'v', d->>'n', case when d->>'dt' = 'today' then current_date else (d->>'dt')::date end,
            d->>'cur', 100.00, 8.25, 0, 108.25, 'selftest')
    returning id into inv_id;
    insert into public.invoice_lines (invoice_id, line_no, description, quantity, unit_price, amount) values (inv_id, 1, 'x', 1, 100, 100);
    select * into res from public.evaluate_invoice(inv_id);
    step := step + 1;
    insert into t_res values (step, 'synthetic ' || (d->>'n'), exp, res.status, res.reasons, res.vendor_id);
  end loop;
end $$;

reset role;

select * from t_res order by step;
