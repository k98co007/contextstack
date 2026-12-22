const assert = require('assert'); const { UnauthorizedException, Controller, Get } = require('@nestjs/common'); const { Reflector } = require('@nestjs/core');
function ctx(headers, handler, cls) { return { switchToHttp: () => ({ getRequest: () => ({ headers }) }), getHandler: () => handler, getClass: () => cls, getType: () => 'http' }; }
module.exports = {
  tokens: ({ mod }) => { assert.strictEqual(mod.API_KEYS, 'API_KEYS'); assert.strictEqual(mod.IS_PUBLIC_KEY, 'isPublic'); },
  valid_key: ({ mod }) => { class C { h() {} } const g = new mod.ApiKeyGuard(['k1', 'k2'], new Reflector()); assert.strictEqual(g.canActivate(ctx({ 'x-api-key': 'k2' }, C.prototype.h, C)), true); },
  invalid_key: ({ mod }) => { class C { h() {} } const g = new mod.ApiKeyGuard(['k1'], new Reflector());
    assert.throws(() => g.canActivate(ctx({ 'x-api-key': 'nope' }, C.prototype.h, C)), UnauthorizedException);
    assert.throws(() => g.canActivate(ctx({}, C.prototype.h, C)), UnauthorizedException); },
  public_handler: ({ mod }) => { class C { h() {} } const d = Object.getOwnPropertyDescriptor(C.prototype, 'h'); mod.Public()(C.prototype, 'h', d);
    const g = new mod.ApiKeyGuard(['k1'], new Reflector()); assert.strictEqual(g.canActivate(ctx({}, C.prototype.h, C)), true); },
  public_class: ({ mod }) => { class C { h() {} } mod.Public()(C); const g = new mod.ApiKeyGuard(['k1'], new Reflector());
    assert.strictEqual(g.canActivate(ctx({}, C.prototype.h, C)), true); },
};
