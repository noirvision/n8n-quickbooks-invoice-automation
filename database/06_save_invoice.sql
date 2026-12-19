-- n8n-quickbooks-invoice-automation / 06_save_invoice
-- Saves the model's extraction for one document (invoice + lines) and runs the rule check,
-- in one call from n8n. A repeated call for a document that has moved past extraction
-- changes nothing and returns its current state (safe for Retry).

create or replace function public.to_num(p text) returns numeric
language sql immutable set search_path = '' as $$
  select case when p is null then null
              else nullif(regexp_replace(p, '[^0-9.\-]', '', 'g'), '')::numeric end
$$;

create or replace function public.to_date_iso(p text) returns date
language sql immutable set search_path = '' as $$
  select case when p ~ '^\d{4}-\d{2}-\d{2}$' then p::date else null end
$$;

create or replace function public.save_invoice(p_document_id bigint, p jsonb, p_model text,
                                               p_input_tokens int, p_output_tokens int)
returns table (invoice_id bigint, status text, reasons text[], vendor_id bigint)
language plpgsql set search_path = '' as $$
#variable_conflict use_column
declare
  inv_id   bigint;
  cur      text;
  li       jsonb;
  n        int := 0;
begin
  select i.id, i.status into inv_id, cur from public.invoices i where i.document_id = p_document_id;

  if inv_id is not null and cur not in ('extracted', 'error') then
    return query select i.id, i.status, i.reasons, i.vendor_id from public.invoices i where i.id = inv_id;
    return;
  end if;

  if inv_id is null then
    insert into public.invoices (document_id) values (p_document_id) returning id into inv_id;
  end if;

  update public.invoices i set
    is_invoice      = case when p ? 'is_invoice' and jsonb_typeof(p->'is_invoice') = 'boolean' then (p->>'is_invoice')::boolean else null end,
    vendor_name_raw = nullif(trim(p->>'vendor_name'), ''),
    invoice_number  = nullif(trim(p->>'invoice_number'), ''),
    invoice_date    = public.to_date_iso(p->>'invoice_date'),
    due_date        = public.to_date_iso(p->>'due_date'),
    currency        = upper(nullif(trim(p->>'currency'), '')),
    subtotal        = public.to_num(p->>'subtotal'),
    tax             = public.to_num(p->>'tax'),
    discount        = coalesce(abs(public.to_num(p->>'discount')), 0),
    total           = public.to_num(p->>'total'),
    extraction      = p,
    model           = p_model,
    input_tokens    = p_input_tokens,
    output_tokens   = p_output_tokens,
    status          = 'extracted',
    reasons         = '{}'
  where i.id = inv_id;

  if jsonb_typeof(p->'line_items') = 'array' then
    for li in select * from jsonb_array_elements(p->'line_items') loop
      n := n + 1;
      insert into public.invoice_lines (invoice_id, line_no, description, quantity, unit_price, amount)
      values (inv_id, n, li->>'description', public.to_num(li->>'quantity'), public.to_num(li->>'unit_price'), public.to_num(li->>'amount'))
      on conflict (invoice_id, line_no) do update
        set description = excluded.description, quantity = excluded.quantity,
            unit_price = excluded.unit_price, amount = excluded.amount;
    end loop;
  end if;

  insert into public.events (entity, entity_id, event, detail, actor)
  values ('invoice', inv_id, 'extracted',
          jsonb_build_object('document_id', p_document_id, 'model', p_model, 'lines', n,
                             'input_tokens', p_input_tokens, 'output_tokens', p_output_tokens),
          'claude');

  return query select * from public.evaluate_invoice(inv_id);
end $$;

revoke all on function public.to_num(text), public.to_date_iso(text),
                       public.save_invoice(bigint, jsonb, text, int, int) from public, anon, authenticated;
grant execute on function public.to_num(text), public.to_date_iso(text),
                          public.save_invoice(bigint, jsonb, text, int, int) to invoice_app;
