// SPDX-License-Identifier: MIT
// Benchmark lookup: real declarations of the library APIs behind the tsc errors of an answer (see fixloop/apilookup.js).
// Usage: node lookup.js <taskId> <answer.md> [maxChars=6000]
// Prints JSON {items: [{error, symbol, file, decl}], text}. Only declarations that live under node_modules are returned.
const fs = require('fs'), path = require('path');
const ts = require('typescript');
const [task, file, maxArg] = process.argv.slice(2);
const MAX = parseInt(maxArg || '6000', 10);
const md = fs.readFileSync(file, 'utf8');

function blocks(text) {
  const re = /```([\w-]*)[^\n]*\n([\s\S]*?)```/g; const out = []; let m;
  while ((m = re.exec(text))) {
    const before = text.slice(Math.max(0, m.index - 200), m.index).split('\n').filter(l => l.trim()).pop() || '';
    const pm = before.match(/([\w./-]+\.ts)\b/);
    const inner = m[2].match(/^\s*\/\/\s*([\w./-]+\.ts)\s*$/m);
    out.push({ lang: m[1].toLowerCase(), code: m[2], path: pm ? pm[1] : inner ? inner[1] : null });
  }
  return out;
}
const tb = blocks(md).filter(b => ['ts', 'typescript'].includes(b.lang));
const dir = path.join(__dirname, 'work', task + '-lookup');
fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir, { recursive: true });
const files = [];
tb.forEach((b, i) => {
  const rel = (b.path || `block${i}.ts`).replace(/^\.?\/*(src\/)?/, '');
  const f = path.join(dir, rel); fs.mkdirSync(path.dirname(f), { recursive: true });
  fs.writeFileSync(f, b.code); files.push(f);
});
const opts = {
  strict: true, strictPropertyInitialization: false, noEmit: true, skipLibCheck: true,
  experimentalDecorators: true, emitDecoratorMetadata: true, target: ts.ScriptTarget.ES2022,
  module: ts.ModuleKind.CommonJS, moduleResolution: ts.ModuleResolutionKind.Node10, esModuleInterop: true,
  types: ['node'], typeRoots: [path.join(__dirname, 'node_modules', '@types')], baseUrl: __dirname,
  paths: { '*': [path.join(__dirname, 'node_modules', '*')] },
};
const prog = ts.createProgram(files, opts);
const diags = ts.getPreEmitDiagnostics(prog).filter(d => d.file && files.includes(path.resolve(d.file.fileName)) || (d.file && !d.file.fileName.includes('node_modules')));

const { lookup } = require('../fixloop/apilookup.js');
console.log(JSON.stringify(lookup(ts, prog, diags, dir, MAX)));
