-- n8n-quickbooks-invoice-automation / 01_tables
-- Invoice intake from email: emails -> documents (PDF) -> invoices (+ lines) -> QuickBooks Bill.

create table public.settings (
  key   text primary key,
  value text not null,
  note  text
);

create table public.vendors (
  id                     bigint generated always as identity primary key,
  name                   text not null unique,
  aliases                text[] not null default '{}',
  qbo_vendor_id          text unique,
  qbo_expense_account_id text not null,
  created_at             timestamptz not null default now()
);

create table public.emails (
  id               bigint generated always as identity primary key,
  message_id       text not null unique,          -- duplicate level 1
  from_address     text,
  to_address       text,
  subject          text,
  received_at      timestamptz,
  attachment_count int not null default 0,
  status           text not null default 'received'
                   check (status in ('received', 'skipped_no_attachment', 'processed')),
  created_at       timestamptz not null default now()
);

create table public.documents (
  id             bigint generated always as identity primary key,
  email_id       bigint not null references public.emails (id),
  file_name      text not null,
  mime_type      text,
  size_bytes     int,
  sha256         text,
  storage_path   text,
  text_chars     int,                              -- Extract from File result length
  is_scan        boolean,                          -- no text layer
  created_at     timestamptz not null default now(),
  unique (email_id, file_name)
);

create table public.invoices (
  id                 bigint generated always as identity primary key,
  document_id        bigint not null unique references public.documents (id),
  is_invoice         boolean,
  vendor_name_raw    text,
  vendor_id          bigint references public.vendors (id),
  invoice_number     text,
  invoice_date       date,
  due_date           date,
  currency           text,
  subtotal           numeric(12,2),
  tax                numeric(12,2),
  discount           numeric(12,2) not null default 0,
  total              numeric(12,2),
  extraction         jsonb,                        -- raw model answer
  model              text,
  input_tokens       int,
  output_tokens      int,
  status             text not null default 'extracted'
                     check (status in ('extracted', 'skipped_not_invoice', 'rejected', 'pending_approval',
                                       'approved', 'declined', 'approval_timeout', 'posting', 'posted', 'error')),
  reasons            text[] not null default '{}',
  qbo_bill_id        text,
  qbo_attachable_id  text,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);

create table public.invoice_lines (
  id          bigint generated always as identity primary key,
  invoice_id  bigint not null references public.invoices (id),
  line_no     int not null,
  description text,
  quantity    numeric(14,4),
  unit_price  numeric(14,4),
  amount      numeric(12,2),
  unique (invoice_id, line_no)
);

create table public.approvals (
  id            bigint generated always as identity primary key,
  invoice_id    bigint not null references public.invoices (id),
  slack_channel text,
  slack_ts      text,
  requested_at  timestamptz not null default now(),
  decided_at    timestamptz,
  decision      text check (decision in ('approve', 'decline', 'timeout')),
  decided_by    text
);

-- Append-only journal: the app role gets select and insert only.
create table public.events (
  id         bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  entity     text not null check (entity in ('email', 'document', 'invoice', 'approval')),
  entity_id  bigint not null,
  event      text not null,
  detail     jsonb not null default '{}',
  actor      text not null default 'n8n'
);

create table public.test_expectations (
  email_no        int primary key,
  case_name       text not null,
  subject         text not null,
  expected_status text not null,
  slack_button    text,
  expected_result text,
  note            text,
  documents       jsonb not null default '[]'
);

create index invoices_vendor_number_idx on public.invoices (vendor_id, invoice_number);
create index invoices_vendor_total_date_idx on public.invoices (vendor_id, total, invoice_date);
create index events_entity_idx on public.events (entity, entity_id);

create or replace function public.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

create trigger invoices_touch before update on public.invoices
  for each row execute function public.touch_updated_at();

alter table public.settings          enable row level security;
alter table public.vendors           enable row level security;
alter table public.emails            enable row level security;
alter table public.documents         enable row level security;
alter table public.invoices          enable row level security;
alter table public.invoice_lines     enable row level security;
alter table public.approvals         enable row level security;
alter table public.events            enable row level security;
alter table public.test_expectations enable row level security;
