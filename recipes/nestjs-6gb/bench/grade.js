// SPDX-License-Identifier: MIT
// Held-out grader. Usage: node grade.js <taskId> <answer.md>   |   node grade.js --selftest
// Pass = (1) the same objective check the repair loop sees (checker/check2.js: strict tsc / YAML+Liquibase / JSON)
//        AND (2) hidden behaviour tests in heldout/tests/<taskId>.js (runtime tests for TS, structure assertions for YAML/JSON).
// Prints JSON {pass, check, tests: [{name, ok, msg}]}.
const fs = require('fs'), path = require('path'), cp = require('child_process');
const ts = require('typescript'), YAML = require('yaml');
if (process.argv[2] === '--selftest') {  // every reference answer: *.good*.md must pass, *.bad.md must fail
  let bad = 0;
  for (const f of fs.readdirSync(path.join(__dirname, 'heldout', 'ref')).sort()) {
    const m = f.match(/^(.+?)\.(good\d*|bad)\.md$/); if (!m) continue;
    const r = JSON.parse(cp.execFileSync('node', [__filename, m[1], path.join(__dirname, 'heldout', 'ref', f)], { encoding: 'utf8' }));
    const ok = r.pass === m[2].startsWith('good'); if (!ok) bad++;
    console.log(`${ok ? 'ok  ' : 'FAIL'} ${f} -> pass=${r.pass}`);
  }
  console.log(bad ? `${bad} reference answers graded wrongly` : 'all reference answers graded as expected');
  process.exit(bad ? 1 : 0);
}
const [task, file] = process.argv.slice(2);
const md = fs.readFileSync(file, 'utf8');
const check = JSON.parse(cp.execFileSync('node', [path.join(__dirname, 'check.js'), task, file], { encoding: 'utf8' }));
function blocks(text) {
  const re = /```([\w-]*)[^\n]*\n([\s\S]*?)```/g; const out = []; let m;
  while ((m = re.exec(text))) {
    const before = text.slice(Math.max(0, m.index - 200), m.index).split('\n').filter(l => l.trim()).pop() || '';
    const pm = before.match(/([\w./-]+\.ts)\b/); const inner = m[2].match(/^\s*\/\/\s*([\w./-]+\.ts)\s*$/m);
    out.push({ lang: m[1].toLowerCase(), code: m[2], path: pm ? pm[1] : inner ? inner[1] : null });
  }
  return out;
}
const B = blocks(md); const kind = task.slice(0, 2);
const spec = require(path.join(__dirname, 'heldout', 'tests', task + '.js'));
let ctx = {};
if (['01', '02', '03', '05'].includes(kind)) {
  const dir = path.join(__dirname, 'work', task); fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir, { recursive: true });
  const files = [];
  B.filter(b => ['ts', 'typescript'].includes(b.lang)).forEach((b, i) => {
    const rel = (b.path || `block${i}.ts`).replace(/^\.?\/*(src\/)?/, '').replace(/\.ts$/, '.js');
    const f = path.join(dir, rel); fs.mkdirSync(path.dirname(f), { recursive: true });
    const out = ts.transpileModule(b.code, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
      experimentalDecorators: true, emitDecoratorMetadata: true, esModuleInterop: true } }).outputText;
    fs.writeFileSync(f, out); files.push(f);
  });
  ctx.files = files;
} else if (kind === '07') ctx.yaml = B.filter(b => ['yaml', 'yml'].includes(b.lang)).map(b => { try { return YAML.parse(b.code); } catch { return null; } });
else if (kind === '08') ctx.json = B.filter(b => b.lang === 'json').map(b => { try { return JSON.parse(b.code); } catch { return null; } });
(async () => {
  const results = [];
  if (ctx.files) {  // run TS behaviour tests in a child process (timeout, isolation)
    const r = cp.spawnSync('node', [path.join(__dirname, 'runtests.js'), task, ...ctx.files], { encoding: 'utf8', timeout: 30000 });
    try { results.push(...JSON.parse(r.stdout.trim().split('\n').pop())); }
    catch { results.push({ name: 'run', ok: false, msg: (r.error ? 'timeout/crash ' : '') + (r.stderr || r.stdout || '').slice(0, 300) }); }
  } else {
    for (const [name, fn] of Object.entries(spec)) {
      try { await fn(ctx); results.push({ name, ok: true }); } catch (e) { results.push({ name, ok: false, msg: String(e.message || e).slice(0, 200) }); }
    }
  }
  const pass = check.status === 'ok' && results.length > 0 && results.every(r => r.ok);
  console.log(JSON.stringify({ pass, check: check.status, check_errors: check.errors.slice(0, 3), tests: results }));
})();
