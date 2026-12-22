const assert = require('assert'); const Redis = require('./_redis');
module.exports = {
  counts_and_limits: async ({ mod }) => { const r = new Redis(); await r.flushall(); const l = new mod.FixedWindowRateLimiter(r, 3, 60);
    const res = []; for (let i = 0; i < 4; i++) res.push(await l.hit('u1'));
    assert.deepStrictEqual(res.map(x => x.allowed), [true, true, true, false]); assert.deepStrictEqual(res.map(x => x.remaining), [2, 1, 0, 0]);
    assert.ok(res[0].resetSec > 0 && res[0].resetSec <= 60, 'resetSec ' + res[0].resetSec); assert.strictEqual(await r.get('rl:u1'), '4'); },
  sets_ttl_once: async ({ mod }) => { const r = new Redis(); await r.flushall(); const l = new mod.FixedWindowRateLimiter(r, 10, 60);
    await l.hit('k'); await r.expire('rl:k', 5); await l.hit('k'); const t = await r.ttl('rl:k'); assert.ok(t > 0 && t <= 5, 'window was extended, ttl=' + t); },
  separate_keys: async ({ mod }) => { const r = new Redis(); await r.flushall(); const l = new mod.FixedWindowRateLimiter(r, 1, 60);
    assert.strictEqual((await l.hit('a')).allowed, true); assert.strictEqual((await l.hit('b')).allowed, true); assert.strictEqual((await l.hit('a')).allowed, false); },
};
