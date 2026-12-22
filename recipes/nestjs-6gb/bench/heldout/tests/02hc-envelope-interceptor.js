const assert = require('assert'); const { of, throwError, lastValueFrom, timer } = require('rxjs'); const { map } = require('rxjs/operators');
const ctx = url => ({ switchToHttp: () => ({ getRequest: () => ({ url }) }), getType: () => 'http', getHandler: () => null, getClass: () => null });
module.exports = {
  wraps: async ({ mod }) => { const r = await lastValueFrom(new mod.EnvelopeInterceptor().intercept(ctx('/users?x=1'), { handle: () => of({ id: 1 }) }));
    assert.deepStrictEqual(r.data, { id: 1 }); assert.strictEqual(r.meta.path, '/users?x=1'); assert.strictEqual(typeof r.meta.durationMs, 'number'); assert.ok(r.meta.durationMs >= 0); },
  measures_time: async ({ mod }) => { const r = await lastValueFrom(new mod.EnvelopeInterceptor().intercept(ctx('/slow'), { handle: () => timer(60).pipe(map(() => 'v')) }));
    assert.strictEqual(r.data, 'v'); assert.ok(r.meta.durationMs >= 40, 'durationMs ' + r.meta.durationMs); },
  errors_pass: async ({ mod }) => { const err = new Error('boom');
    await assert.rejects(lastValueFrom(new mod.EnvelopeInterceptor().intercept(ctx('/e'), { handle: () => throwError(() => err) })), e => e === err); },
};
