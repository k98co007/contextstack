// SPDX-License-Identifier: MIT
// Objective checks for model answers (Markdown with fenced code blocks).
//   node check.js <kind> <answer.md>      kind: ts | liquibase-yaml | opensearch-json | json | auto
// Prints JSON {status: "ok" | "errors" | "n/a", errors: [...]}.
// Only generic checks (type-check / parse / schema shape), so feeding the errors back to the model does not leak a rubric.
const fs = require('fs'), os = require('os'), path = require('path');
const ts = require('typescript'), YAML = require('yaml');
const [kindArg, file] = process.argv.slice(2);
const md = fs.readFileSync(file, 'utf8');

function blocks(text) {
  const re = /```([\w-]*)[^\n]*\n([\s\S]*?)```/g; const out = []; let m;
  while ((m = re.exec(text))) {
    // file path on the line just before the fence ("users.service.ts", "**dto/x.ts**") or a `// path.ts` first line
    const before = text.slice(Math.max(0, m.index - 200), m.index).split('\n').filter(l => l.trim()).pop() || '';
    const pm = before.match(/([\w./-]+\.tsx?)\b/);
    const inner = m[2].match(/^\s*\/\/\s*([\w./-]+\.tsx?)\s*$/m);
    out.push({ lang: m[1].toLowerCase(), code: m[2], path: pm ? pm[1] : inner ? inner[1] : null });
  }
  return out;
}
const B = blocks(md);
const of = (...langs) => B.filter(b => langs.includes(b.lang));

// ---------------------------------------------------------------- TypeScript: strict tsc against the real package typings
function tscProject(tsBlocks) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'cs-check-'));
  const files = [];
  tsBlocks.forEach((b, i) => {
    const rel = (b.path || `block${i}.ts`).replace(/^\.?\/*(src\/)?/, '');
    const f = path.join(dir, rel); fs.mkdirSync(path.dirname(f), { recursive: true });
    fs.writeFileSync(f, b.code); files.push(f);
  });
  const opts = {
    strict: true, strictPropertyInitialization: false, noEmit: true, skipLibCheck: true,   // as in a Nest project
    experimentalDecorators: true, emitDecoratorMetadata: true, target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.CommonJS, moduleResolution: ts.ModuleResolutionKind.Node10, esModuleInterop: true,
    types: ['node'], typeRoots: [path.join(__dirname, 'node_modules', '@types')], baseUrl: __dirname,
    paths: { '*': [path.join(__dirname, 'node_modules', '*')] },
  };
  const p = ts.createProgram(files, opts);
  const errs = ts.getPreEmitDiagnostics(p).map(d => {
    const where = d.file ? `${path.relative(dir, d.file.fileName).split(path.sep).join('/')}:${d.file.getLineAndCharacterOfPosition(d.start).line + 1}` : '';
    return `${where} TS${d.code}: ${ts.flattenDiagnosticMessageText(d.messageText, ' ')}`;
  });
  fs.rmSync(dir, { recursive: true, force: true });
  return errs;
}

// ---------------------------------------------------------------- Liquibase YAML changelog structure
const KNOWN_CHANGES = new Set(['createTable', 'addColumn', 'addForeignKeyConstraint', 'createIndex', 'addUniqueConstraint',
  'addNotNullConstraint', 'dropTable', 'dropColumn', 'dropIndex', 'dropForeignKeyConstraint', 'sql', 'sqlFile',
  'renameColumn', 'renameTable', 'modifyDataType', 'addPrimaryKey', 'addDefaultValue', 'createSequence', 'insert',
  'update', 'delete', 'tagDatabase', 'addAutoIncrement', 'dropNotNullConstraint', 'dropUniqueConstraint', 'createView', 'dropView',
  'loadData', 'dropPrimaryKey', 'dropDefaultValue', 'dropSequence', 'output', 'empty', 'stop']);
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
    const cs = entry.changeSet || {};
    for (const k of Object.keys(cs)) if (!CHANGESET_KEYS.has(k)) e.push(`changeSet[${i}]: unknown attribute '${k}'`);
    if (cs.id == null || !cs.author) e.push(`changeSet[${i}]: id and author are required`);
    if (!Array.isArray(cs.changes) || !cs.changes.length) return e.push(`changeSet[${i}]: 'changes' must be a non-empty list`);
    cs.changes.forEach((ch, j) => {
      const ck = Object.keys(ch || {});
      if (ck.length !== 1 || !KNOWN_CHANGES.has(ck[0])) return e.push(`changeSet[${i}].changes[${j}]: unknown change type ${JSON.stringify(ck)}`);
      const body = ch[ck[0]] || {};
      if (['createTable', 'addColumn'].includes(ck[0])) {
        if (!body.tableName) e.push(`changeSet[${i}].${ck[0]}: tableName required`);
        if (!Array.isArray(body.columns) || body.columns.some(c => !c || !c.column || !c.column.name || !c.column.type))
          e.push(`changeSet[${i}].${ck[0]}: columns must be a list of {column: {name, type, ...}}`);
      }
    });
  });
  return e;
}

// ---------------------------------------------------------------- OpenSearch request bodies (shape only)
const FIELD_TYPES = new Set(['text', 'keyword', 'match_only_text', 'long', 'integer', 'short', 'byte', 'double', 'float', 'half_float',
  'scaled_float', 'unsigned_long', 'date', 'date_nanos', 'boolean', 'binary', 'object', 'nested', 'flat_object', 'join', 'ip',
  'geo_point', 'geo_shape', 'completion', 'search_as_you_type', 'token_count', 'alias', 'knn_vector', 'rank_feature', 'rank_features',
  'percolator', 'integer_range', 'long_range', 'float_range', 'double_range', 'date_range', 'ip_range', 'wildcard', 'constant_keyword']);
const QUERY_CLAUSES = new Set(['bool', 'match', 'match_phrase', 'match_phrase_prefix', 'multi_match', 'match_all', 'match_none',
  'term', 'terms', 'range', 'exists', 'prefix', 'wildcard', 'regexp', 'fuzzy', 'ids', 'nested', 'query_string', 'simple_query_string',
  'function_score', 'constant_score', 'dis_max', 'boosting', 'geo_distance', 'geo_bounding_box', 'knn', 'script_score', 'intervals',
  'more_like_this', 'has_child', 'has_parent', 'combined_fields', 'neural', 'hybrid', 'terms_set', 'match_bool_prefix']);
function opensearch(body, i) {
  const e = [];
  const props = body && body.mappings && body.mappings.properties;
  const walk = (p, at) => Object.entries(p || {}).forEach(([k, v]) => {
    if (!v || typeof v !== 'object') return e.push(`json block ${i}: mapping '${at}${k}' must be an object`);
    if (v.type && !FIELD_TYPES.has(v.type)) e.push(`json block ${i}: unknown field type '${v.type}' at '${at}${k}'`);
    if (v.properties) walk(v.properties, `${at}${k}.`);
    if (v.fields) walk(v.fields, `${at}${k}.`);
  });
  if (props) walk(props, '');
  const q = body && body.query;
  const walkQ = (node, at) => {
    if (!node || typeof node !== 'object') return;
    const keys = Object.keys(node);
    if (keys.length !== 1) return e.push(`json block ${i}: query at '${at}' must have exactly one clause, got ${JSON.stringify(keys)}`);
    const [k] = keys;
    if (!QUERY_CLAUSES.has(k)) return e.push(`json block ${i}: unknown query clause '${k}' at '${at}'`);
    if (k === 'bool') for (const [occ, sub] of Object.entries(node.bool)) {
      if (['must', 'should', 'filter', 'must_not'].includes(occ)) (Array.isArray(sub) ? sub : [sub]).forEach((s, j) => walkQ(s, `${at}.bool.${occ}[${j}]`));
      else if (!['minimum_should_match', 'boost', '_name', 'adjust_pure_negative'].includes(occ)) e.push(`json block ${i}: unknown bool key '${occ}' at '${at}'`);
    }
  };
  if (q) walkQ(q, 'query');
  return e;
}

// ---------------------------------------------------------------- dispatch
function detect() {
  if (of('ts', 'typescript', 'tsx').length) return 'ts';
  if (of('yaml', 'yml').length) return 'liquibase-yaml';
  if (of('json').length) return 'opensearch-json';
  return 'n/a';
}
const kind = kindArg === 'auto' ? detect() : kindArg;
let errors = [], status = 'ok';
if (kind === 'ts') {
  const tb = of('ts', 'typescript', 'tsx');
  errors = tb.length ? tscProject(tb) : ['no ```ts code block found'];
} else if (kind === 'liquibase-yaml') {
  const yb = of('yaml', 'yml');
  if (!yb.length) errors = ['no ```yaml block found'];
  yb.forEach(b => {
    const d = YAML.parseDocument(b.code);
    if (d.errors.length) errors.push(...d.errors.map(x => 'YAML: ' + x.message.split('\n')[0]));
    else errors.push(...liquibase(d.toJS()));
  });
} else if (kind === 'opensearch-json' || kind === 'json') {
  const jb = of('json');
  if (!jb.length) errors.push('no ```json block found');
  jb.forEach((b, i) => {
    let body;
    try { body = JSON.parse(b.code); } catch (x) { return errors.push(`json block ${i}: ${x.message} (put only the JSON body in the block, no HTTP verb line)`); }
    if (kind === 'opensearch-json') errors.push(...opensearch(body, i));
  });
} else status = 'n/a';
if (status !== 'n/a') status = errors.length ? 'errors' : 'ok';
console.log(JSON.stringify({ status, kind, errors: errors.slice(0, 15) }));
