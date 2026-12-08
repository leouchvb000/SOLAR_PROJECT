-- Run in Supabase: SQL Editor > New query
create table if not exists readings (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  device_id text not null default 'esp32-1',
  voltage double precision not null,      -- V
  current double precision not null,      -- A
  irradiance double precision not null,   -- W/m2
  temperature double precision not null,  -- degC
  fault text not null,
  health text,
  confidence double precision,
  severity text not null,
  power_loss_pct double precision,
  power_w double precision,
  expected_power_w double precision,
  low_light boolean default false,
  alert boolean default false,
  label text                              -- ground truth, only when you log your own training data
);
create index if not exists readings_created_idx on readings (created_at desc);
-- The API uses the service_role key (server side only), so keep RLS on and add no public policies.
alter table readings enable row level security;
