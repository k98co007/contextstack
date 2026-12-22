```yaml
databaseChangeLog:
  - changeSet:
      id: payments-1
      author: dev
      changes:
        - createTable:
            tableName: payments
            columns:
              - column: { name: id, type: bigint, autoIncrement: true, constraints: { primaryKey: true, nullable: false } }
              - column: { name: order_id, type: bigint, constraints: { nullable: false } }
              - column: { name: amount_cents, type: bigint, constraints: { nullable: false } }
              - column: { name: status, type: varchar(20), defaultValue: PENDING, constraints: { nullable: false } }
              - column: { name: created_at, type: timestamp, defaultValueComputed: now(), constraints: { nullable: false } }
  - changeSet:
      id: payments-2
      author: dev
      changes:
        - addForeignKeyConstraint:
            baseTableName: payments
            baseColumnNames: order_id
            referencedTableName: orders
            referencedColumnNames: id
            constraintName: fk_payments_order
            onDelete: SET NULL
  - changeSet:
      id: payments-3
      author: dev
      changes:
        - createIndex:
            indexName: idx_payments_order_id
            tableName: payments
            columns:
              - column: { name: order_id }
```
