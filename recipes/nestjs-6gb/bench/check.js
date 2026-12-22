// SPDX-License-Identifier: MIT
// Benchmark checker (the feedback the repair loop sees). Usage: node check.js <taskId e.g. 02-nestjs> <answer.md>
// Prints JSON {status: "ok"|"errors"|"n/a", errors: [...]}. Only generic, objective checks
// (type-check / parse / schema shape) so the feedback loop does not leak the grading rubric.
const fs = require('fs'), path = require('path');
const ts = require('typescript'), YAML = require('yaml');
const [task, file] = process.argv.slice(2);
const md = fs.readFileSync(file, 'utf8');

function blocks(text) {
  const re = /```([\w-]*)[^\n]*\n([\s\S]*?)```/g; const out = []; let m;
  while ((m = re.exec(text))) {
    // file path given on the line(s) just before the fence, e.g. "users.service.ts" or "**dto/x.ts**"
    const before = text.slice(Math.max(0, m.index - 200), m.index).split('\n').filter(l => l.trim()).pop() || '';
    const pm = before.match(/([\w./-]+\.ts)\b/);
    const inner = m[2].match(/^\s*\/\/\s*([\w./-]+\.ts)\s*$/m);
    out.push({ lang: m[1].toLowerCase(), code: m[2], path: pm ? pm[1] : inner ? inner[1] : null });
  }
  return out;
}
const B = blocks(md);
const of = (...langs) => B.filter(b => langs.includes(b.lang));

function tscProject(tsBlocks) {
  const dir = path.join(__dirname, 'work', task);
  fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir, { recursive: true });
  const files = [];
  tsBlocks.forEach((b, i) => {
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
  const p = ts.createProgram(files, opts);
  return ts.getPreEmitDiagnostics(p).map(d => {
    const where = d.file ? `${path.relative(dir, d.file.fileName)}:${d.file.getLineAndCharacterOfPosition(d.start).line + 1}` : '';
    return `${where} TS${d.code}: ${ts.flattenDiagnosticMessageText(d.messageText, ' ')}`;
  });
}

const KNOWN_CHANGES = new Set(['createTable', 'addColumn', 'addForeignKeyConstraint', 'createIndex', 'addUniqueConstraint',
  'addNotNullConstraint', 'dropTable', 'dropColumn', 'dropIndex', 'dropForeignKeyConstraint', 'sql', 'sqlFile',
  'renameColumn', 'renameTable', 'modifyDataType', 'addPrimaryKey', 'addDefaultValue', 'createSequence', 'insert',
  'update', 'delete', 'tagDatabase', 'addAutoIncrement', 'dropNotNullConstraint', 'dropUniqueConstraint']);
const CHANGESET_KEYS = new Set(['id', 'author', 'changes', 'rollback', 'comment', 'preConditions', 'context', 'contextFilter',
  'labels', 'dbms', 'runOnChange', 'runAlways', 'failOnError', 'validCheckSum', 'logicalFilePath', 'runInTransaction', 'created', 'ignore']);
function liquibase(doc) {
  const e = [];
  if (!doc || !Array.isArray(doc.databaseChangeLog)) return ['root must be `databaseChangeLog:` with a YAML list of entries'];
  doc.databaseChangeLog.forEach((entry, i) => {
    const keys = entry && typeof entry === 'object' ? Object.keys(entry) : [];
    if (keys.length !== 1 || !['changeSet', 'include', 'includeAll', 'property', 'preConditions'].includes(keys[0]))
      return e.push(`databaseChangeLog[${i}]: expected a single key changeSet/include/includeAll/property/preConditions, got ${JSON.stringify(keys)}`);
    if (keys[0] !== 'changeSet') return;
    const cs = entry.changeSet;
    for (const k of Object.keys(cs)) if (!CHANGESET_KEYS.has(k)) e.push(`changeSet[${i}]: unknown attribute '${k}'`);
    if (cs.id == null || !cs.author) e.push(`changeSet[${i}]: id and author are required`);
    if (!Array.isArray(cs.changes) || !cs.changes.length) return e.push(`changeSet[${i}]: 'changes' must be a non-empty list`);
    cs.changes.forEach((ch, j) => {
      const ck = Object.keys(ch || {});
      if (ck.length !== 1 || !KNOWN_CHANGES.has(ck[0])) return e.push(`changeSet[${i}].changes[${j}]: unknown change type ${JSON.stringify(ck)}`);
      const body = ch[ck[0]] || {};
      if (['createTable', 'addColumn'].includes(ck[0])) {
        if (!body.tableName) e.push(`changeSet[${i}].${ck[0]}: tableName required`);
        if (!Array.isArray(body.columns) || body.columns.some(c => !c.column || !c.column.name || !c.column.type))
          e.push(`changeSet[${i}].${ck[0]}: columns must be a list of {column: {name, type, ...}}`);
      }
    });
  });
  return e;
}

let errors = [], status = 'ok';
const t = task.slice(0, 2);
if (['01', '02', '03', '05'].includes(t)) {
  const tb = of('ts', 'typescript');
  errors = tb.length ? tscProject(tb) : ['no ```ts code block found'];
} else if (t === '07') {
  const yb = of('yaml', 'yml');
  if (!yb.length) errors = ['no ```yaml block found'];
  yb.forEach(b => { const d = YAML.parseDocument(b.code); if (d.errors.length) errors.push(...d.errors.map(x => 'YAML: ' + x.message.split('\n')[0])); else errors.push(...liquibase(d.toJS())); });
} else if (t === '08') {
  const jb = of('json');
  if (jb.length < 2) errors.push(`expected 2 \`\`\`json blocks, found ${jb.length}`);
  jb.forEach((b, i) => { try { JSON.parse(b.code); } catch (x) { errors.push(`json block ${i}: ${x.message}`); } });
} else status = 'n/a';
if (status !== 'n/a') status = errors.length ? 'errors' : 'ok';
console.log(JSON.stringify({ status, errors: errors.slice(0, 15) }));
