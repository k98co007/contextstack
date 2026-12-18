// SPDX-License-Identifier: MIT
// Emit TypeScript declarations for a set of files. stdin: JSON [{path, code}], stdout: JSON {path: d.ts text}.
// `typescript` is resolved from CONTEXTSTACK_TS_DIR (a folder with node_modules/typescript) or the current directory.
const fs = require('fs'), os = require('os'), path = require('path');
const base = process.env.CONTEXTSTACK_TS_DIR || process.cwd();
const ts = require(require.resolve('typescript', { paths: [base] }));
const files = JSON.parse(fs.readFileSync(0, 'utf8'));
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'cs-dts-'));
const real = files.map(f => {
  const p = path.join(dir, f.path.replace(/^\.?\/*/, ''));
  fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, f.code); return p;
});
const nm = path.join(base, 'node_modules');
const program = ts.createProgram(real, {
  declaration: true, emitDeclarationOnly: true, strict: true, skipLibCheck: true, experimentalDecorators: true,
  target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, moduleResolution: ts.ModuleResolutionKind.Node10,
  esModuleInterop: true, baseUrl: nm, paths: { '*': [path.join(nm, '*')] },
});
const emitted = {};
program.emit(undefined, (name, text) => { emitted[path.normalize(name).toLowerCase()] = text; });
const out = {};
files.forEach((f, i) => {
  const key = path.normalize(real[i].replace(/\.tsx?$/, '.d.ts')).toLowerCase();
  const text = emitted[key] || '';
  out[f.path] = text.split('\n').filter(l => l.trim() && !/^\s*(\/\/|\/\*|\*)/.test(l) && l.trim() !== 'export {};').join('\n');
});
fs.rmSync(dir, { recursive: true, force: true });
process.stdout.write(JSON.stringify(out));
