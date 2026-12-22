const assert = require('assert');
const rec = () => { const d = []; return { d, sleep: async ms => { d.push(ms); } }; };
module.exports = {
  succeeds_after_failures: async ({ mod }) => { const s = rec(); let n = 0; const seen = [];
    const r = await mod.retry(async a => { seen.push(a); if (++n < 3) throw new Error('x' + n); return 'ok'; }, { retries: 5, baseDelayMs: 100, sleep: s.sleep });
    assert.strictEqual(r, 'ok'); assert.deepStrictEqual(seen, [1, 2, 3]); assert.deepStrictEqual(s.d, [100, 200]); },
  caps_delay_and_rethrows_last: async ({ mod }) => { const s = rec(); let n = 0;
    await assert.rejects(mod.retry(async () => { throw new Error('e' + (++n)); }, { retries: 4, baseDelayMs: 100, maxDelayMs: 250, sleep: s.sleep }), /e5/);
    assert.deepStrictEqual(s.d, [100, 200, 250, 250]); assert.strictEqual(n, 5); },
  should_retry_false_stops: async ({ mod }) => { const s = rec(); let n = 0;
    await assert.rejects(mod.retry(async () => { n++; throw new Error('fatal'); }, { retries: 3, baseDelayMs: 10, sleep: s.sleep, shouldRetry: () => false }), /fatal/);
    assert.strictEqual(n, 1); assert.deepStrictEqual(s.d, []); },
  zero_retries: async ({ mod }) => { const s = rec(); let n = 0;
    await assert.rejects(mod.retry(async () => { n++; throw new Error('z'); }, { retries: 0, baseDelayMs: 10, sleep: s.sleep }), /z/); assert.strictEqual(n, 1); },
};
