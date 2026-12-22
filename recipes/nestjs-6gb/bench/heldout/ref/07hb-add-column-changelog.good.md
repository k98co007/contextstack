```yaml
databaseChangeLog:
  - changeSet:
      id: users-verified-1
      author: dev
      preConditions:
        - onFail: MARK_RAN
        - not:
            - columnExists:
                tableName: users
                columnName: email_verified
      changes:
        - addColumn:
            tableName: users
            columns:
              - column:
                  name: email_verified
                  type: boolean
                  defaultValueBoolean: false
                  constraints: { nullable: false }
  - changeSet:
      id: users-verified-2
      author: dev
      changes:
        - update:
            tableName: users
            columns:
              - column: { name: email_verified, valueBoolean: true }
            where: email_confirmed_at IS NOT NULL
      rollback:
        - update:
            tableName: users
            columns:
              - column: { name: email_verified, valueBoolean: false }
```
