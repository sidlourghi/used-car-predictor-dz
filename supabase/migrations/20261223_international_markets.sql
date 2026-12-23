-- International markets: log the country, currency, dataset and model behind every prediction.
-- Safe to run on an existing project, and safe to run twice. Nothing is deleted.
-- Run in Supabase -> SQL Editor. New projects: run supabase/schema.sql instead (same result).

begin;

alter table public.predictions
  add column if not exists country_code    text,
  add column if not exists currency        text,
  add column if not exists dataset_id      text,
  add column if not exists dataset_version text,
  add column if not exists price           bigint,
  add column if not exists low             bigint,
  add column if not exists high            bigint,
  add column if not exists features        jsonb not null default '{}'::jsonb;

-- The first version only knew dinars and required these three columns, so rows in any
-- other currency were refused. They stay for old rows but are no longer required.
alter table public.predictions
  alter column price_dzd drop not null,
  alter column low_dzd   drop not null,
  alter column high_dzd  drop not null;

update public.predictions
   set price = price_dzd, low = low_dzd, high = high_dzd, currency = 'DZD'
 where price is null and price_dzd is not null;

alter table public.predictions drop constraint if exists predictions_country_code_format;
alter table public.predictions add  constraint predictions_country_code_format check (country_code ~ '^[A-Z]{2}$');
alter table public.predictions drop constraint if exists predictions_currency_format;
alter table public.predictions add  constraint predictions_currency_format check (currency ~ '^[A-Z]{3}$');
alter table public.predictions drop constraint if exists predictions_price_present;
alter table public.predictions add  constraint predictions_price_present check (price is not null and currency is not null);
alter table public.predictions drop constraint if exists predictions_range_order;
alter table public.predictions add  constraint predictions_range_order check (low <= price and price <= high) not valid;

create index if not exists predictions_country_created_idx on public.predictions (country_code, created_at desc);

-- Unchanged on purpose: Row Level Security stays on with no policy, so the public key can
-- neither read nor write. Only the API server (service role key) can.
alter table public.predictions enable row level security;

commit;
