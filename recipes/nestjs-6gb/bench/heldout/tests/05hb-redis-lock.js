const assert = require('assert'); const Redis = require('./_redis');
module.exports = {
  acquire_release: async ({ mod }) => { const r = new Redis(); await r.flushall(); const l = new mod.RedisLock(r);
    const t = await l.acquire('lk', 5000); assert.ok(typeof t === 'string' && t.length > 0); assert.strictEqual(await l.acquire('lk', 5000), null);
    const ttl = await r.pttl('lk'); assert.ok(ttl > 0 && ttl <= 5000, 'pttl ' + ttl);
    assert.strictEqual(await l.release('lk', 'wrong'), false); assert.strictEqual(await r.get('lk'), t);
    assert.strictEqual(await l.release('lk', t), true); assert.strictEqual(await r.get('lk'), null); },
  tokens_unique: async ({ mod }) => { const r = new Redis(); await r.flushall(); const l = new mod.RedisLock(r);
    const a = await l.acquire('x1', 1000), b = await l.acquire('x2', 1000); assert.notStrictEqual(a, b); },
  with_lock: async ({ mod }) => { const r = new Redis(); await r.flushall(); const l = new mod.RedisLock(r);
    assert.strictEqual(await l.withLock('w', 1000, async () => 42), 42); assert.strictEqual(await r.get('w'), null);
    await assert.rejects(l.withLock('w', 1000, async () => { throw new Error('inner'); }), /inner/); assert.strictEqual(await r.get('w'), null);
    await r.set('w', 'other'); await assert.rejects(l.withLock('w', 1000, async () => 1), /LOCKED/); assert.strictEqual(await r.get('w'), 'other'); },
  uses_eval: async ({ mod }) => { assert.ok(/\.eval(sha)?\(|defineCommand/.test(mod.RedisLock.prototype.release.toString()), 'release must use a Lua script'); },
};
