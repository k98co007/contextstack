Liquibase: write a YAML changelog (`databaseChangeLog`) that adds a verified flag to an existing `users` table.

- changeSet 1: `addColumn` to `users`: column `email_verified`, type `boolean`, `defaultValueBoolean: false`, not null.
  Guard it with `preConditions` (`onFail: MARK_RAN`) that run it only if the column does not exist yet (`not` + `columnExists`).
- changeSet 2: an `update` change on `users` that sets `email_verified` to true `where` `email_confirmed_at IS NOT NULL`,
  with an explicit `rollback` (setting the column back to false is fine).

Every changeSet needs a unique `id` and an `author`. Output one ```yaml code block.
