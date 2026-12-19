-- n8n-quickbooks-invoice-automation / 02_functions
-- Arithmetic, vendor matching and duplicate search live in SQL, not in the model.

-- Normalised vendor name: lower case, '&' -> 'and', punctuation removed,
-- legal suffixes dropped, spaces collapsed.
create or replace function public.norm_vendor(p text) returns text
language sql immutable set search_path = '' as $$
  select nullif(trim(regexp_replace(
           regexp_replace(
             regexp_replace(replace(lower(coalesce(p, '')), '&', ' and '), '[^a-z0-9]+', ' ', 'g'),
             '\m(co|company|inc|incorporated|llc|ltd|corp|corporation)\M', ' ', 'g'),
           '\s+', ' ', 'g')), '')
$$;

-- Vendor by name or by any alias, compared in normalised form.
create or replace function public.match_vendor(p_name text) returns bigint
language sql stable set search_path = '' as $$
  select v.id
  from public.vendors v
  where public.norm_vendor(p_name) is not null
    and (public.norm_vendor(v.name) = public.norm_vendor(p_name)
         or exists (select 1 from unnest(v.aliases) a where public.norm_vendor(a) = public.norm_vendor(p_name)))
  order by v.id
  limit 1
$$;

-- Rule check of one extracted invoice. Sets vendor_id, status and reasons,
-- writes an 'evaluated' event and returns the result.
-- Severity: skip (not an invoice) > reject > Slack > automatic.
create or replace function public.evaluate_invoice(p_invoice_id bigint)
returns table (invoice_id bigint, status text, reasons text[], vendor_id bigint)
language plpgsql set search_path = '' as $$
declare
  inv        public.invoices%rowtype;
  doc_scan   boolean;
  v_id       bigint;
  v_key      text;
  r          text[] := '{}';
  lines_n    int;
  lines_sum  numeric(14,2);
  new_status text;
  reject_reasons constant text[] := array['missing_vendor', 'missing_number', 'missing_date', 'missing_total',
                                          'currency_not_usd', 'duplicate_number'];
  active     constant text[] := array['pending_approval', 'approved', 'posting', 'posted'];
begin
  select * into inv from public.invoices i where i.id = p_invoice_id for update;
  if not found then
    raise exception 'invoice % not found', p_invoice_id;
  end if;

  select d.is_scan into doc_scan from public.documents d where d.id = inv.document_id;

  if inv.is_invoice is false then
    r := array['not_invoice'];
    new_status := 'skipped_not_invoice';
  else
    -- required fields
    if public.norm_vendor(inv.vendor_name_raw) is null then r := array_append(r, 'missing_vendor'); end if;
    if nullif(trim(coalesce(inv.invoice_number, '')), '') is null then r := array_append(r, 'missing_number'); end if;
    if inv.invoice_date is null then r := array_append(r, 'missing_date'); end if;
    if inv.total is null then r := array_append(r, 'missing_total'); end if;
    if coalesce(upper(inv.currency), '') <> 'USD' then r := array_append(r, 'currency_not_usd'); end if;

    -- vendor
    v_id := public.match_vendor(inv.vendor_name_raw);
    if v_id is null and public.norm_vendor(inv.vendor_name_raw) is not null then r := array_append(r, 'new_vendor'); end if;
    v_key := coalesce(v_id::text, 'n:' || public.norm_vendor(inv.vendor_name_raw));

    -- arithmetic
    select count(*), sum(l.amount) into lines_n, lines_sum from public.invoice_lines l where l.invoice_id = inv.id;
    if lines_n = 0 then
      r := array_append(r, 'no_lines');
    elsif inv.subtotal is null or lines_sum <> inv.subtotal then
      r := array_append(r, 'lines_sum_mismatch');
    end if;
    if inv.subtotal is not null and inv.total is not null
       and inv.subtotal - coalesce(inv.discount, 0) + coalesce(inv.tax, 0) <> inv.total then
      r := array_append(r, 'total_mismatch');
    end if;

    -- date plausibility
    if inv.invoice_date is not null
       and (inv.invoice_date > current_date + 30 or inv.invoice_date < current_date - 365) then
      r := array_append(r, 'date_implausible');
    end if;

    -- scan: confidence comes from a checkable property, not from the model
    if doc_scan is true then r := array_append(r, 'scan'); end if;

    -- duplicates among invoices that are posted or still waiting for a decision
    if nullif(trim(coalesce(inv.invoice_number, '')), '') is not null and exists (
         select 1 from public.invoices o
         where o.id <> inv.id and o.status = any (active)
           and coalesce(o.vendor_id::text, 'n:' || public.norm_vendor(o.vendor_name_raw)) = v_key
           and upper(trim(o.invoice_number)) = upper(trim(inv.invoice_number))) then
      r := array_append(r, 'duplicate_number');
    elsif inv.total is not null and inv.invoice_date is not null and exists (
         select 1 from public.invoices o
         where o.id <> inv.id and o.status = any (active)
           and coalesce(o.vendor_id::text, 'n:' || public.norm_vendor(o.vendor_name_raw)) = v_key
           and o.total = inv.total and o.invoice_date = inv.invoice_date) then
      r := array_append(r, 'possible_duplicate');
    end if;

    if r && reject_reasons then
      new_status := 'rejected';
    elsif cardinality(r) > 0 then
      new_status := 'pending_approval';
    else
      new_status := 'approved';
    end if;
  end if;

  update public.invoices i
     set status = new_status, reasons = r, vendor_id = v_id
   where i.id = inv.id;

  insert into public.events (entity, entity_id, event, detail, actor)
  values ('invoice', inv.id, 'evaluated',
          jsonb_build_object('status', new_status, 'reasons', to_jsonb(r), 'vendor_id', v_id,
                             'lines', lines_n, 'lines_sum', lines_sum),
          'rules');

  return query select inv.id, new_status, r, v_id;
end $$;
