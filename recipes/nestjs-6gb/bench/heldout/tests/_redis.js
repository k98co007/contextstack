// ioredis-mock 9 ignores the NX/XX/GT/LT options of EXPIRE/PEXPIRE (Redis 7). Real Redis honours them, and a correct
// answer may use `EXPIRE key sec NX`, so this loads the mock with those two commands patched. Nothing else changes.
const fs = require('fs'), Module = require('module'), path = require('path');
const file = require.resolve('ioredis-mock');
let src = fs.readFileSync(file, 'utf8');
const opt = `function __opt(self, key, at, flag) {
  if (!self.data.has(key)) return 0;
  const cur = self.expires.has(key) ? self.expires.get(key) : null, f = String(flag || '').toUpperCase();
  if (f === 'NX' && cur !== null) return 0;
  if (f === 'XX' && cur === null) return 0;
  if (f === 'GT' && (cur === null || at <= cur)) return 0;
  if (f === 'LT' && cur !== null && at >= cur) return 0;
  self.expires.set(key, at); return 1;
}
`;
const a = 'function expire(key, seconds) {', b = 'function pexpire(key, milliseconds) {';
if (!src.includes(a) || !src.includes(b)) throw new Error('ioredis-mock layout changed; update tests/_redis.js');
src = src.replace(a, opt + 'function expire(key, seconds, flag) { return __opt(this, key, seconds * 1e3 + Date.now(), flag);\n')
         .replace(b, 'function pexpire(key, milliseconds, flag) { return __opt(this, key, +milliseconds + Date.now(), flag);\n');
const m = new Module(file, module); m.filename = file; m.paths = Module._nodeModulePaths(path.dirname(file));
m._compile(src, file);
module.exports = m.exports.default || m.exports;
