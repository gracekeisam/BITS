create table if not exists public.transactions (
  transaction_id text primary key,
  timestamp timestamptz not null,
  sender_vpa text not null,
  receiver_vpa text not null,
  amount numeric not null,
  transaction_type text not null,
  device_change boolean not null default false,
  location_change boolean not null default false,
  hourly_txn_count integer not null default 1,
  balance_before numeric not null,
  balance_after numeric not null,
  risk_score numeric not null,
  risk_level text not null,
  fraud_flag boolean not null default false,
  risk_reason text not null
);

create index if not exists idx_transactions_timestamp
on public.transactions (timestamp desc);

create index if not exists idx_transactions_risk_level
on public.transactions (risk_level);

insert into public.transactions (
  transaction_id,
  timestamp,
  sender_vpa,
  receiver_vpa,
  amount,
  transaction_type,
  device_change,
  location_change,
  hourly_txn_count,
  balance_before,
  balance_after,
  risk_score,
  risk_level,
  fraud_flag,
  risk_reason
) values
  ('TXN-1001', '2026-03-29T09:10:00+05:30', 'rahul@upi', 'grocery@upi', 850, 'P2M', false, false, 2, 18000, 17150, 10, 'Low', false, 'Normal transaction behavior'),
  ('TXN-1002', '2026-03-29T09:28:00+05:30', 'priya@upi', 'friend@upi', 4200, 'P2P', false, false, 1, 52000, 47800, 10, 'Low', false, 'Normal transaction behavior'),
  ('TXN-1003', '2026-03-29T10:02:00+05:30', 'vikas@upi', 'electronics@upi', 23500, 'P2M', false, false, 3, 70000, 46500, 20, 'Low', false, 'Above-normal transfer amount'),
  ('TXN-1004', '2026-03-29T10:20:00+05:30', 'meera@upi', 'unknown@upi', 60000, 'P2P', true, false, 6, 95000, 35000, 60, 'Medium', false, 'Large transfer amount, Elevated transaction frequency, Amount is large relative to available balance'),
  ('TXN-1005', '2026-03-29T10:45:00+05:30', 'amit@upi', 'investment@upi', 125000, 'P2M', true, true, 11, 140000, 15000, 100, 'High', true, 'Very high transfer amount, Unusually high transaction frequency, Transaction from a new device, Transaction from an unusual location, Amount uses most of available balance'),
  ('TXN-1006', '2026-03-29T11:00:00+05:30', 'sneha@upi', 'food@upi', 650, 'P2M', false, false, 2, 12000, 11350, 10, 'Low', false, 'Normal transaction behavior'),
  ('TXN-1007', '2026-03-29T11:18:00+05:30', 'arjun@upi', 'bills@upi', 18000, 'P2M', false, true, 4, 40000, 22000, 25, 'Low', false, 'Transaction from an unusual location'),
  ('TXN-1008', '2026-03-29T11:32:00+05:30', 'neha@upi', 'merchant@upi', 72000, 'P2M', true, true, 8, 90000, 18000, 80, 'High', true, 'Large transfer amount, Elevated transaction frequency, Transaction from a new device, Transaction from an unusual location, Amount uses most of available balance'),
  ('TXN-1009', '2026-03-29T12:05:00+05:30', 'karan@upi', 'rent@upi', 15000, 'P2P', false, false, 1, 30000, 15000, 10, 'Low', false, 'Normal transaction behavior'),
  ('TXN-1010', '2026-03-29T12:25:00+05:30', 'isha@upi', 'travel@upi', 51000, 'P2M', false, true, 5, 78000, 27000, 55, 'Medium', false, 'Large transfer amount, Elevated transaction frequency, Transaction from an unusual location, Amount is large relative to available balance')
on conflict (transaction_id) do nothing;
