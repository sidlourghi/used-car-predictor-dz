-- New project: run once in Supabase → SQL Editor.
-- Existing project: run supabase/migrations/20261223_international_markets.sql instead.
-- The API writes with the service role key (server-side), so no public policies are needed.

create table if not exists public.predictions (
  id             bigint generated always as identity primary key,
  created_at     timestamptz not null default now(),
  -- inputs
  brand          text not null,
  model          text not null,
  year           int  not null,
  mileage_km     numeric,
  fuel           text,
  gearbox        text,
  wilaya         text,
  engine_cc      numeric,
  features       jsonb not null default '{}'::jsonb,   -- fields only some markets have (power, body, trim, region)
  -- which market answered
  country_code    text constraint predictions_country_code_format check (country_code ~ '^[A-Z]{2}$'),
  dataset_id      text,
  dataset_version text,
  model_version   text not null,
  -- outputs, in the market's own currency
  currency       text constraint predictions_currency_format check (currency ~ '^[A-Z]{3}$'),
  price          bigint,
  low            bigint,
  high           bigint,
  -- first version of the table (dinars only); kept for old rows
  price_dzd      bigint,
  low_dzd        bigint,
  high_dzd       bigint,
  -- optional user feedback (Week 4 stretch): the real price the user knows
  actual_price_dzd bigint,
  constraint predictions_price_present check (price is not null and currency is not null),
  constraint predictions_range_order check (low <= price and price <= high)
);

-- Row Level Security ON with no policies = the public anon key can neither read nor write.
alter table public.predictions enable row level security;

create index if not exists predictions_created_at_idx on public.predictions (created_at desc);
create index if not exists predictions_country_created_idx on public.predictions (country_code, created_at desc);

-- Handy queries for your README / monitoring:
-- select brand, model, count(*) from predictions group by 1,2 order by 3 desc limit 10;
-- select date_trunc('day', created_at) d, count(*) from predictions group by 1 order by 1;
