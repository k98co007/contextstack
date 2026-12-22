const assert = require('assert');
const sets = ctx => { const d = ctx.yaml.find(Boolean); assert.ok(d && Array.isArray(d.databaseChangeLog), 'databaseChangeLog list'); return d.databaseChangeLog.filter(e => e.changeSet).map(e => e.changeSet); };
const flat = x => Array.isArray(x) ? x.flatMap(flat) : x && typeof x === 'object' ? [x, ...Object.values(x).flatMap(flat)] : [];
module.exports = {
  ids_authors: ctx => { const s = sets(ctx); assert.ok(s.length >= 2); const ids = s.map(x => String(x.id)); assert.strictEqual(new Set(ids).size, ids.length); assert.ok(s.every(x => x.author)); },
  add_column: ctx => { const s = sets(ctx).find(x => (x.changes || []).some(c => c.addColumn)); assert.ok(s, 'addColumn changeSet');
    const ac = s.changes.find(c => c.addColumn).addColumn; assert.strictEqual(ac.tableName, 'users'); const col = ac.columns[0].column;
    assert.strictEqual(col.name, 'email_verified'); assert.ok(/bool/i.test(col.type)); assert.strictEqual(col.defaultValueBoolean, false);
    assert.ok(col.constraints && col.constraints.nullable === false, 'not null');
    const pc = Array.isArray(s.preConditions) ? s.preConditions : [s.preConditions]; const pcs = flat(pc);
    assert.ok(pcs.some(o => o.onFail === 'MARK_RAN'), 'onFail MARK_RAN'); assert.ok(pcs.some(o => o.not && flat(o.not).some(x => x.columnExists)), 'not columnExists');
    const ce = pcs.find(o => o.columnExists).columnExists; assert.strictEqual(ce.tableName, 'users'); assert.strictEqual(ce.columnName, 'email_verified'); },
  update: ctx => { const s = sets(ctx).find(x => (x.changes || []).some(c => c.update)); assert.ok(s, 'update changeSet');
    const u = s.changes.find(c => c.update).update; assert.strictEqual(u.tableName, 'users'); assert.ok(/email_confirmed_at\s+is\s+not\s+null/i.test(u.where), 'where');
    const col = u.columns[0].column; assert.strictEqual(col.name, 'email_verified'); assert.ok(col.valueBoolean === true || /true/i.test(String(col.value)), 'value true');
    assert.ok(s.rollback !== undefined && s.rollback !== null, 'explicit rollback'); },
};
