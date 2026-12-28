BEGIN;

CREATE TABLE IF NOT EXISTS orders (
    id bigint PRIMARY KEY,
    customer_id integer NOT NULL,
    amount numeric(10, 2) NOT NULL,
    status text NOT NULL,
    created_at timestamptz NOT NULL
);

-- 10 000 клиентов, по 100 заказов на каждого.
-- Все значения вычисляются из id и совпадают при каждой инициализации.
INSERT INTO orders (id, customer_id, amount, status, created_at)
SELECT
    order_id,
    1 + (order_id - 1) % 10000,
    (100 + (order_id * 37) % 100000)::numeric / 100,
    (ARRAY['pending', 'paid', 'shipped', 'cancelled'])[
        1 + ((order_id - 1) / 10000) % 4
    ],
    TIMESTAMPTZ '2025-01-01 00:00:00+00'
        + (order_id - 1) * INTERVAL '30 seconds'
FROM generate_series(1, 1000000) AS series(order_id)
ON CONFLICT (id) DO NOTHING;

CREATE INDEX IF NOT EXISTS orders_customer_id_idx ON orders (customer_id);

ANALYZE orders;

COMMIT;
