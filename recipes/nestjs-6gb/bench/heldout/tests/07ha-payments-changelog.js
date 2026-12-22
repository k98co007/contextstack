const assert = require('assert');
const sets = ctx => { const d = ctx.yaml.find(Boolean); assert.ok(d && Array.isArray(d.databaseChangeLog), 'databaseChangeLog list'); return d.databaseChangeLog.filter(e => e.changeSet).map(e => e.changeSet); };
const changes = ctx => sets(ctx).flatMap(s => (s.changes || []));
const find = (ctx, k) => changes(ctx).map(c => c[k]).filter(Boolean);
module.exports = {
  ids_authors: ctx => { const s = sets(ctx); assert.ok(s.length >= 3); const ids = s.map(x => String(x.id)); assert.strictEqual(new Set(ids).size, ids.length, 'ids unique'); assert.ok(s.every(x => x.author), 'author'); },
  table: ctx => { const t = find(ctx, 'createTable').find(t => t.tableName === 'payments'); assert.ok(t, 'createTable payments');
    const cols = Object.fromEntries(t.columns.map(c => [c.column.name, c.column]));
    for (const n of ['id', 'order_id', 'amount_cents', 'status', 'created_at']) assert.ok(cols[n], 'column ' + n);
    assert.ok(cols.id.autoIncrement === true && cols.id.constraints && cols.id.constraints.primaryKey === true, 'id pk autoinc');
    assert.ok(/bigint/i.test(cols.id.type) && /bigint/i.test(cols.order_id.type) && /bigint/i.test(cols.amount_cents.type), 'bigint types');
    for (const n of ['order_id', 'amount_cents', 'status', 'created_at']) assert.ok(cols[n].constraints && cols[n].constraints.nullable === false, n + ' not null');
    assert.ok(/varchar\(\s*20\s*\)/i.test(cols.status.type) && cols.status.defaultValue === 'PENDING', 'status');
    assert.ok(/timestamp/i.test(cols.created_at.type) && /now\(\)/i.test(String(cols.created_at.defaultValueComputed)), 'created_at'); },
  fk: ctx => { const f = find(ctx, 'addForeignKeyConstraint')[0]; assert.ok(f, 'fk');
    assert.strictEqual(f.baseTableName, 'payments'); assert.strictEqual(f.baseColumnNames, 'order_id'); assert.strictEqual(f.referencedTableName, 'orders');
    assert.strictEqual(f.referencedColumnNames, 'id'); assert.strictEqual(f.constraintName, 'fk_payments_order'); assert.strictEqual(String(f.onDelete).toUpperCase(), 'CASCADE'); },
  index: ctx => { const i = find(ctx, 'createIndex')[0]; assert.ok(i, 'index'); assert.strictEqual(i.indexName, 'idx_payments_order_id'); assert.strictEqual(i.tableName, 'payments');
    assert.deepStrictEqual(i.columns.map(c => c.column.name), ['order_id']); },
};
