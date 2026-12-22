TypeORM (0.3+ API): orders with items, and a per-customer totals query.

In a single ```ts code block export these entities (use portable column types such as `varchar`, `int`, `integer` — the
code must also work on SQLite, so no Postgres-only types):
- `Customer`: `id` (generated PK), `name` (varchar), `orders` (OneToMany → Order).
- `Order`: `id` (generated PK), `customer` (ManyToOne → Customer, not nullable), `items` (OneToMany → OrderItem, `cascade: true`).
- `OrderItem`: `id` (generated PK), `order` (ManyToOne → Order, `onDelete: 'CASCADE'`), `sku` (varchar), `quantity` (int), `unitPriceCents` (int).

and

```ts
export async function customerTotals(ds: DataSource): Promise<Array<{ customerId: number; customerName: string; totalCents: number }>>
```

computed with a QueryBuilder in one SQL query: sum of `quantity * unitPriceCents` per customer, only customers that have
at least one item, ordered by `totalCents` descending (ties: `customerId` ascending). The numbers must be returned as
JavaScript numbers.
