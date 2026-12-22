// SPDX-License-Identifier: MIT
// Type-check a TypeScript project with ITS OWN typescript package and tsconfig.json, with pending edits applied in memory.
//   node tscheck.js <projectDir> [--lookup]  < {"files": {"src/a.ts": "<content>", ...}}
// Prints JSON {errors: ["src/a.ts:12 TS2345: ...", ...], lookup: "<declarations>"}.
// Only errors in the project's own files are reported (node_modules is skipped). Nothing is written to disk.
const fs = require('fs'), path = require('path');
const root = path.resolve(process.argv[2] || '.');
const wantLookup = process.argv.includes('--lookup');
let ts;
try { ts = require(require.resolve('typescript', { paths: [root] })); }
catch (e) { console.log(JSON.stringify({ fatal: `typescript is not installed in ${root} (run npm install there)` })); process.exit(0); }

const overlay = new Map();
const input = fs.readFileSync(0, 'utf8');
for (const [rel, text] of Object.entries((input.trim() ? JSON.parse(input) : {}).files || {}))
  overlay.set(path.resolve(root, rel), text);
const key = f => path.resolve(f);

const cfgPath = ts.findConfigFile(root, ts.sys.fileExists, 'tsconfig.json');
if (!cfgPath || path.resolve(path.dirname(cfgPath)) !== root) { console.log(JSON.stringify({ fatal: `no tsconfig.json in ${root}` })); process.exit(0); }
const host = ts.createCompilerHost({});
const sysHost = {
  ...ts.sys,
  fileExists: f => overlay.has(key(f)) || ts.sys.fileExists(f),
  readFile: f => overlay.has(key(f)) ? overlay.get(key(f)) : ts.sys.readFile(f),
  readDirectory: (dir, ext, exc, inc, depth) => {
    const found = ts.sys.readDirectory(dir, ext, exc, inc, depth);
    for (const f of overlay.keys()) if (/\.tsx?$/.test(f) && !found.some(x => key(x) === f) && f.startsWith(key(dir) + path.sep)) found.push(f.split(path.sep).join('/'));
    return found;
  },
};
const cfg = ts.readConfigFile(cfgPath, sysHost.readFile);
const parsed = ts.parseJsonConfigFileContent(cfg.config, { ...sysHost, useCaseSensitiveFileNames: ts.sys.useCaseSensitiveFileNames }, root);
const opts = { ...parsed.options, noEmit: true };
delete opts.incremental; delete opts.tsBuildInfoFile; delete opts.composite;
const origGet = host.getSourceFile.bind(host);
host.getSourceFile = (f, lang, onErr, create) => overlay.has(key(f)) ? ts.createSourceFile(f, overlay.get(key(f)), lang, true) : origGet(f, lang, onErr, create);
host.fileExists = sysHost.fileExists; host.readFile = sysHost.readFile;
// new folders that exist only in the overlay must be visible to module resolution too
const dirExists = d => { const k = key(d) + path.sep; for (const f of overlay.keys()) if (f.startsWith(k)) return true; return ts.sys.directoryExists(d); };
host.directoryExists = dirExists;
const rootNames = [...new Set([...parsed.fileNames.map(key), ...[...overlay.keys()].filter(f => /\.tsx?$/.test(f))])];
const prog = ts.createProgram(rootNames, opts, host);
const own = d => d.file && !d.file.fileName.includes('node_modules') && key(d.file.fileName).startsWith(root + path.sep);
const diags = ts.getPreEmitDiagnostics(prog).filter(d => !d.file || own(d));
const rel = f => path.relative(root, f).split(path.sep).join('/');
const errors = diags.map(d => {
  const where = d.file ? `${rel(d.file.fileName)}:${d.file.getLineAndCharacterOfPosition(d.start).line + 1}` : '';
  return `${where} TS${d.code}: ${ts.flattenDiagnosticMessageText(d.messageText, ' ')}`.trim();
});
let lookup = '';
if (wantLookup && diags.some(d => d.file)) lookup = require('./apilookup.js').lookup(ts, prog, diags.filter(d => d.file), root, 20000).text;
console.log(JSON.stringify({ errors: errors.slice(0, 30), total: errors.length, lookup }));
