Reference notes (Liquibase YAML changelog format):
- A YAML changelog has one root key `databaseChangeLog:` whose value is a list. Each item is `- changeSet:` (or `- include:` / `- property:`). YAML changelogs have no xmlns / xsi:schemaLocation keys; those exist only in XML.
- changeSet attributes: `id`, `author`, `changes` (a list of change objects), optional `rollback` (a list of change objects, or a string of SQL), `comment`, `preConditions`.
- createTable:
    - createTable:
        tableName: t
        columns:
          - column:
              name: id
              type: BIGINT
              autoIncrement: true
              constraints: { primaryKey: true, nullable: false }
          - column:
              name: created_at
              type: TIMESTAMP WITH TIME ZONE
              defaultValueComputed: now()
- Column constraints keys: primaryKey, nullable, unique, uniqueConstraintName, foreignKeyName, references (e.g. "customer(id)") or referencedTableName + referencedColumnNames, deleteCascade.
- addForeignKeyConstraint: baseTableName, baseColumnNames, referencedTableName, referencedColumnNames, constraintName, onDelete (CASCADE | SET NULL | RESTRICT | NO ACTION).
- createIndex: indexName, tableName, columns: [ - column: { name: customer_id } ].
- addColumn: tableName, columns: [ - column: { name, type } ]. Rollback for it: `rollback: [ - dropColumn: { tableName, columnName } ]`.
