const assert = require('assert'); const { DataSource } = require('typeorm');
async function setup(mod) { const ds = new DataSource({ type: 'sqljs', entities: [mod.Customer, mod.Order, mod.OrderItem], synchronize: true }); await ds.initialize();
  const C = ds.getRepository(mod.Customer), O = ds.getRepository(mod.Order);
  const a = await C.save({ name: 'Alice' }), b = await C.save({ name: 'Bob' }); await C.save({ name: 'Carol' });
  await O.save({ customer: a, items: [{ sku: 'x', quantity: 2, unitPriceCents: 150 }, { sku: 'y', quantity: 1, unitPriceCents: 1000 }] });
  await O.save({ customer: a, items: [{ sku: 'z', quantity: 3, unitPriceCents: 100 }] });
  await O.save({ customer: b, items: [{ sku: 'x', quantity: 10, unitPriceCents: 160 }] });
  return { ds, a, b }; }
module.exports = {
  schema_and_cascade: async ({ mod }) => { const { ds } = await setup(mod); assert.strictEqual(await ds.getRepository(mod.OrderItem).count(), 4); await ds.destroy(); },
  totals: async ({ mod }) => { const { ds, a, b } = await setup(mod); const r = await mod.customerTotals(ds);
    assert.deepStrictEqual(r.map(x => ({ customerId: Number(x.customerId), customerName: x.customerName, totalCents: x.totalCents })),
      [{ customerId: b.id, customerName: 'Bob', totalCents: 1600 }, { customerId: a.id, customerName: 'Alice', totalCents: 1600 }].sort((p, q) => q.totalCents - p.totalCents || p.customerId - q.customerId));
    assert.strictEqual(typeof r[0].totalCents, 'number'); await ds.destroy(); },
  uses_querybuilder: async ({ mod }) => { assert.ok(/createQueryBuilder|\.select\(|addSelect/.test(mod.customerTotals.toString()), 'expected a QueryBuilder'); },
};
