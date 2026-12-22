const assert = require('assert');
const two = ctx => { assert.strictEqual(ctx.json.length, 2, 'two json blocks'); assert.ok(ctx.json.every(Boolean), 'both parse'); return ctx.json; };
module.exports = {
  mapping: ctx => { const [m] = two(ctx); assert.strictEqual(Number(m.settings.number_of_shards ?? m.settings.index?.number_of_shards), 1);
    const p = m.mappings.properties; assert.strictEqual(p['@timestamp'].type, 'date'); assert.strictEqual(p.level.type, 'keyword'); assert.strictEqual(p.service.type, 'keyword');
    assert.strictEqual(p.message.type, 'text'); assert.strictEqual(p.message.fields.raw.type, 'keyword'); assert.strictEqual(p.message.fields.raw.ignore_above, 256);
    assert.strictEqual(p.latency_ms.type, 'integer'); assert.strictEqual(p.trace_id.type, 'keyword'); },
  query: ctx => { const [, q] = two(ctx); assert.strictEqual(q.size, 0); const f = q.query.bool.filter; assert.ok(Array.isArray(f), 'bool.filter list');
    assert.ok(!q.query.bool.must && !q.query.bool.should, 'filters only');
    assert.ok(f.some(c => c.range && c.range['@timestamp'] && c.range['@timestamp'].gte === 'now-24h'), 'range');
    assert.ok(f.some(c => c.term && (c.term.level === 'ERROR' || c.term.level?.value === 'ERROR')), 'term level');
    assert.ok(f.some(c => c.terms && JSON.stringify(c.terms.service.slice().sort()) === '["api","worker"]'), 'terms service'); },
  aggs: ctx => { const [, q] = two(ctx); const a = (q.aggs || q.aggregations).per_service; assert.strictEqual(a.terms.field, 'service');
    const sub = a.aggs || a.aggregations; assert.strictEqual(sub.per_hour.date_histogram.field, '@timestamp'); assert.strictEqual(sub.per_hour.date_histogram.fixed_interval, '1h');
    // the task text allows avg_latency next to per_hour or inside it (fixed after the first graded run, see results)
    const hourSub = sub.per_hour.aggs || sub.per_hour.aggregations || {};
    const avg = sub.avg_latency || hourSub.avg_latency; assert.ok(avg, 'avg_latency'); assert.strictEqual(avg.avg.field, 'latency_ms'); },
};
