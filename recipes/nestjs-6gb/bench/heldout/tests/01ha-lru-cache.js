const assert = require('assert');
module.exports = {
  rejects_bad_capacity: ({ mod }) => { assert.throws(() => new mod.LruCache(0), RangeError); assert.throws(() => new mod.LruCache(1.5), RangeError); },
  evicts_lru: ({ mod }) => { const c = new mod.LruCache(2); c.set('a', 1); c.set('b', 2); c.get('a'); c.set('c', 3);
    assert.strictEqual(c.has('b'), false); assert.strictEqual(c.get('a'), 1); assert.strictEqual(c.get('c'), 3); assert.strictEqual(c.size, 2); },
  update_refreshes: ({ mod }) => { const c = new mod.LruCache(2); c.set('a', 1); c.set('b', 2); c.set('a', 10); c.set('c', 3);
    assert.strictEqual(c.has('b'), false); assert.strictEqual(c.get('a'), 10); },
  has_no_touch_and_keys_order: ({ mod }) => { const c = new mod.LruCache(3); c.set(1, 'x'); c.set(2, 'y'); c.set(3, 'z'); c.has(1);
    assert.deepStrictEqual(c.keys(), [1, 2, 3]); c.get(1); assert.deepStrictEqual(c.keys(), [2, 3, 1]); c.set(4, 'w'); assert.deepStrictEqual(c.keys(), [3, 1, 4]); },
  delete_and_missing: ({ mod }) => { const c = new mod.LruCache(2); c.set('a', 1); assert.strictEqual(c.delete('a'), true); assert.strictEqual(c.delete('a'), false);
    assert.strictEqual(c.get('a'), undefined); assert.strictEqual(c.size, 0); },
};
