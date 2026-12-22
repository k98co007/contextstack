Liquibase: write a YAML changelog (`databaseChangeLog`) for a new `payments` table in PostgreSQL.

- changeSet 1: `createTable` `payments` with columns `id` (bigint, autoIncrement, primary key), `order_id` (bigint, not null),
  `amount_cents` (bigint, not null), `status` (varchar(20), not null, default value `PENDING`),
  `created_at` (timestamp, not null, default value computed `now()`).
- changeSet 2: `addForeignKeyConstraint` from `payments.order_id` to `orders.id`, named `fk_payments_order`, `onDelete: CASCADE`.
- changeSet 3: `createIndex` `idx_payments_order_id` on `payments(order_id)`.

Every changeSet needs a unique `id` and an `author`. Output one ```yaml code block.
