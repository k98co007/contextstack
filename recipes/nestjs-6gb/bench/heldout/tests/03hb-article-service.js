const assert = require('assert'); const { DataSource } = require('typeorm'); const { NotFoundException } = require('@nestjs/common');
async function setup(mod) { const ds = new DataSource({ type: 'sqljs', entities: [mod.Article], synchronize: true }); await ds.initialize();
  const repo = ds.getRepository(mod.Article);
  const rows = [['a', true, 5], ['b', false, 100], ['c', true, 50], ['d', true, 5], ['e', true, 7]];
  for (const [title, published, views] of rows) await repo.save({ title, published, views });
  return { ds, repo, svc: new mod.ArticleService(repo) }; }
module.exports = {
  defaults: async ({ mod }) => { const { ds, repo } = await setup(mod); const x = await repo.save({ title: 'n' }); const y = await repo.findOneBy({ id: x.id });
    assert.strictEqual(y.published, false); assert.strictEqual(y.views, 0); await ds.destroy(); },
  list_published: async ({ mod }) => { const { ds, svc } = await setup(mod); const r = await svc.listPublished(1, 2);
    assert.strictEqual(r.total, 4); assert.strictEqual(r.page, 1); assert.strictEqual(r.size, 2); assert.deepStrictEqual(r.items.map(i => i.title), ['c', 'e']);
    const r2 = await svc.listPublished(2, 2); assert.deepStrictEqual(r2.items.map(i => i.title), ['a', 'd']); await ds.destroy(); },
  increment: async ({ mod }) => { const { ds, repo, svc } = await setup(mod); const a = await repo.findOneBy({ title: 'a' });
    await svc.incrementViews(a.id); await svc.incrementViews(a.id); assert.strictEqual((await repo.findOneBy({ id: a.id })).views, 7);
    await assert.rejects(svc.incrementViews(9999), NotFoundException); await ds.destroy(); },
  atomic: async ({ mod }) => { assert.ok(/increment\(|\+ 1|\+1/.test(mod.ArticleService.prototype.incrementViews.toString()) &&
    !/\.save\(/.test(mod.ArticleService.prototype.incrementViews.toString()), 'expected a database-side increment, not load+save'); },
};
