// SPDX-License-Identifier: MIT
// child process: require the transpiled answer files, merge their exports, run tests/<task>.js
require('reflect-metadata');
const path = require('path');
const [task, ...files] = process.argv.slice(2);
const mod = {}; const loadErr = [];
for (const f of files) { try { Object.assign(mod, require(f)); } catch (e) { loadErr.push(path.basename(f) + ': ' + e.message); } }
const spec = require(path.join(__dirname, 'heldout', 'tests', task + '.js'));
(async () => {
  const out = [];
  if (loadErr.length) out.push({ name: 'load', ok: false, msg: loadErr.join('; ').slice(0, 300) });
  for (const [name, fn] of Object.entries(spec)) {
    try { await fn({ mod }); out.push({ name, ok: true }); } catch (e) { out.push({ name, ok: false, msg: String(e && e.message || e).slice(0, 200) }); }
  }
  console.log(JSON.stringify(out)); process.exit(0);
})();
