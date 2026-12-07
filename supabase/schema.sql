-- Run once in Supabase → SQL Editor.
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
  -- outputs
  price_dzd      bigint not null,
  low_dzd        bigint not null,
  high_dzd       bigint not null,
  model_version  text not null,
  -- optional user feedback (Week 4 stretch): the real price the user knows
  actual_price_dzd bigint
);

-- Row Level Security ON with no policies = the public anon key can neither read nor write.
alter table public.predictions enable row level security;

create index if not exists predictions_created_at_idx on public.predictions (created_at desc);

-- Handy queries for your README / monitoring:
-- select brand, model, count(*) from predictions group by 1,2 order by 3 desc limit 10;
-- select date_trunc('day', created_at) d, count(*) from predictions group by 1 order by 1;
