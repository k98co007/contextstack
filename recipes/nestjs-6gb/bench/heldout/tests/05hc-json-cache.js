const assert = require('assert'); const Redis = require('./_redis');
module.exports = {
  get_set: async ({ mod }) => { const r = new Redis(); await r.flushall(); const c = new mod.JsonCache(r, 'app');
    assert.strictEqual(await c.get('a'), null); await c.set('a', { x: [1, 2] }, 30); assert.deepStrictEqual(await c.get('a'), { x: [1, 2] });
    assert.ok(await r.get('app:a')); const t = await r.ttl('app:a'); assert.ok(t > 0 && t <= 30); },
  get_or_load: async ({ mod }) => { const r = new Redis(); await r.flushall(); const c = new mod.JsonCache(r, 'p'); let n = 0;
    const load = async () => { n++; return { v: 7 }; };
    assert.deepStrictEqual(await c.getOrLoad('k', 10, load), { v: 7 }); assert.deepStrictEqual(await c.getOrLoad('k', 10, load), { v: 7 }); assert.strictEqual(n, 1); },
  invalidate: async ({ mod }) => { const r = new Redis(); await r.flushall(); const c = new mod.JsonCache(r, 'inv');
    for (let i = 0; i < 25; i++) await c.set('k' + i, i, 100); await r.set('other:k', '1'); await r.set('inv2:k', '1');
    assert.strictEqual(await c.invalidatePrefix(), 25); assert.strictEqual(await r.get('other:k'), '1'); assert.strictEqual(await r.get('inv2:k'), '1');
    assert.strictEqual(await c.get('k3'), null); },
  no_keys_command: async ({ mod }) => { const s = mod.JsonCache.prototype.invalidatePrefix.toString(); assert.ok(/scan/i.test(s) && !/\.keys\(/.test(s), 'must use SCAN, not KEYS'); },
};
