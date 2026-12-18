PostgreSQL design question. Table `orders(id bigserial pk, customer_id bigint not null, status text not null, created_at timestamptz not null, total_cents bigint not null)` has 200M rows. The hot query is:
"latest 20 orders for a customer with status in ('PAID','SHIPPED'), newest first, with keyset pagination".
1) Write the query with keyset pagination (cursor = created_at,id).
2) Propose the best index (exact CREATE INDEX statement) and explain why, including whether a partial index helps.
3) Explain how you would verify with EXPLAIN (ANALYZE, BUFFERS) and what plan you expect.
Put SQL in ```sql blocks.
