const assert = require('assert');
const two = ctx => { assert.strictEqual(ctx.json.length, 2, 'two json blocks'); assert.ok(ctx.json.every(Boolean), 'both parse'); return ctx.json; };
module.exports = {
  search: ctx => { const [s] = two(ctx);
    // non-scoring filter: bool.filter, or post_filter (accepted after the first graded run, see results)
    const b = s.query.bool || { must: s.query.multi_match ? [s.query] : [] };
    const mm = [].concat(b.must || []).find(c => c.multi_match) || (b.must && b.must.multi_match ? b.must : null);
    assert.ok(mm, 'multi_match (in bool.must or as the query)'); const m = mm.multi_match; assert.strictEqual(m.query, 'wireless headphones'); assert.deepStrictEqual(m.fields.slice().sort(), ['description', 'name^3']);
    assert.strictEqual(m.fuzziness, 'AUTO'); const f = [].concat(b.filter || [], s.post_filter || []); assert.ok(f.some(c => c.term && (c.term.in_stock === true || c.term.in_stock?.value === true)), 'filter in_stock');
    assert.strictEqual(s.size, 20); assert.deepStrictEqual(s.search_after, [12.5, 'p-100']); },
  sort_source: ctx => { const [s] = two(ctx); const so = s.sort.map(x => typeof x === 'string' ? { [x]: 'asc' } : x);
    const k = so.map(x => Object.keys(x)[0]); assert.deepStrictEqual(k, ['_score', 'id']);
    const ord = x => typeof x === 'string' ? x : x.order; assert.strictEqual(ord(so[0]._score), 'desc'); assert.strictEqual(ord(so[1].id), 'asc');
    const src = Array.isArray(s._source) ? s._source : s._source.includes; assert.deepStrictEqual(src.slice().sort(), ['id', 'name', 'price']); },
  update_by_query: ctx => { const [, u] = two(ctx); assert.ok(u.query.term && (u.query.term.stock === 0 || u.query.term.stock?.value === 0), 'term stock 0');
    assert.ok(/ctx\._source\.in_stock\s*=\s*false/.test(u.script.source), 'script'); assert.ok(!u.script.lang || u.script.lang === 'painless'); },
};
