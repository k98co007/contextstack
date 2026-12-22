// SPDX-License-Identifier: MIT
// API lookup: for each TypeScript error, find the library symbol involved (call, property access, decorator, import,
// type reference) and return its real declaration from the installed .d.ts files, using the type checker (not grep).
// Large overload sets (ioredis set() has ~100) are narrowed to the overloads that match the call's literal tokens, plus
// the two shortest ones that use them. Used by bench/lookup.js and fixloop/tscheck.js.
//   lookup(ts, prog, diags, relDir, maxChars) -> {items: number, text}
function lookup(ts, prog, diags, dir, MAX) {
  const path = require('path');
  const tc = prog.getTypeChecker();
  const isLib = f => f.includes('node_modules') && !/node_modules[\\/](typescript|@types[\\/]node)[\\/]/.test(f);
  function nodeAt(sf, pos) {
    let found = sf;
    (function visit(n) { if (pos >= n.getStart(sf) && pos < n.getEnd()) { found = n; ts.forEachChild(n, visit); } })(sf);
    return found;
  }
  function declText(decl) {
    const sf = decl.getSourceFile();
    let text = decl.getText(sf).replace(/\s+/g, ' ');
    if (ts.isClassDeclaration(decl) || ts.isInterfaceDeclaration(decl) || ts.isModuleDeclaration(decl))
      text = text.slice(0, 600) + (text.length > 600 ? ' …' : '');  // big containers: header + start only
    if (text.length > 700) text = text.slice(0, 700) + ' …';
    return text;
  }
  function symbolsFor(n) {
    // walk up to the nearest call / new / property access / import and collect the library symbols involved
    const out = []; CALL = null;
    for (let k = n, depth = 0; k && depth < 6; k = k.parent, depth++) {
      let target = null;
      if (ts.isCallExpression(k) || ts.isNewExpression(k)) { target = k.expression; CALL = k; }
      else if (ts.isPropertyAccessExpression(k)) target = k;
      else if (ts.isImportSpecifier(k)) target = k.name;
      else if (ts.isDecorator(k)) target = ts.isCallExpression(k.expression) ? k.expression.expression : k.expression;
      else if (ts.isTypeReferenceNode(k)) target = k.typeName;
      else if (ts.isObjectLiteralExpression(k) && k.parent && (ts.isCallExpression(k.parent) || ts.isNewExpression(k.parent))) { target = k.parent.expression; CALL = k.parent; }
      if (!target) continue;
      let s = tc.getSymbolAtLocation(ts.isPropertyAccessExpression(target) ? target.name : target);
      if (s && s.flags & ts.SymbolFlags.Alias) { try { s = tc.getAliasedSymbol(s); } catch (e) {} }
      if (s && s.declarations && s.declarations.some(d => isLib(d.getSourceFile().fileName))) out.push(s);
      if (out.length) break;
    }
    return out;
  }
  let CALL = null;
  function pickOverloads(decls) {
    // many overloads (ioredis has ~100 for set): keep the ones that best match the literal tokens used in the call
    if (decls.length <= 6 || !CALL || !CALL.arguments) return decls;
    const toks = CALL.arguments.filter(a => ts.isStringLiteral(a)).map(a => "'" + a.text + "'");
    // option objects such as { nx: true, px: 5000 } -> also try the positional tokens 'NX', 'PX'
    for (const a of CALL.arguments) if (ts.isObjectLiteralExpression(a))
      for (const p of a.properties) if (p.name) toks.push("'" + p.name.getText().replace(/['"]/g, '').toUpperCase() + "'");
    const n = CALL.arguments.length;
    const score = d => { const t = d.getText(); let sc = 0; for (const k of toks) if (t.includes(k)) sc += 3;
      const np = d.parameters ? d.parameters.filter(p => !p.questionToken && !/callback/i.test(p.name.getText())).length : 0;
      return sc - Math.abs(np - n); };
    const top = decls.map(d => [score(d), d]).sort((a, b) => b[0] - a[0]).slice(0, 6).map(x => x[1]);
    // phase 25: also show the 2 shortest overloads that use one of the call's tokens (the common simple forms)
    const np = d => (d.parameters ? d.parameters.length : 99);
    const short = decls.filter(d => !top.includes(d) && toks.some(k => d.getText().includes(k))).sort((a, b) => np(a) - np(b)).slice(0, 2);
    return top.concat(short);
  }
  function objectNote(all) {
    // phase 25: the call passes an options object but no overload has an object-typed parameter
    if (!CALL || !CALL.arguments || !CALL.arguments.some(a => ts.isObjectLiteralExpression(a)) || all.length < 2) return '';
    const objParam = all.some(d => d.parameters && d.parameters.some(p => p.type && (ts.isTypeLiteralNode(p.type) || /Options|Config|\{/.test(p.type.getText()))));
    return objParam ? '' : `\nNote: none of the ${all.length} overloads takes an options object; pass the options as positional arguments as declared above.`;
  }
  const seen = new Set(); const items = [];
  for (const d of diags) {
    const msg = ts.flattenDiagnosticMessageText(d.messageText, ' ');
    const line = d.file.getLineAndCharacterOfPosition(d.start).line + 1;
    const err = `${path.relative(dir, d.file.fileName)}:${line} TS${d.code}: ${msg}`.slice(0, 200);
    // module-level problems: list what the module really exports
    const mm = msg.match(/Module '"([^"]+)"' has no exported member '([^']+)'/);
    if (mm) {
      const modSym = prog.getSourceFiles().map(sf => sf).find(() => false);
      const imp = nodeAt(d.file, d.start); let decl = imp; while (decl && !ts.isImportDeclaration(decl)) decl = decl.parent;
      if (decl) { const ms = tc.getSymbolAtLocation(decl.moduleSpecifier);
        if (ms && !seen.has('mod:' + mm[1])) { seen.add('mod:' + mm[1]);
          const names = tc.getExportsOfModule(ms).map(e => e.name).slice(0, 80).join(', ');
          items.push({ error: err, symbol: mm[1], file: 'exports', decl: `module '${mm[1]}' exports: ${names}` }); } }
      continue;
    }
    for (const s of symbolsFor(nodeAt(d.file, d.start))) {
      const key = s.name + '@' + s.declarations[0].getSourceFile().fileName;
      if (seen.has(key)) continue; seen.add(key);
      const all = s.declarations.filter(x => isLib(x.getSourceFile().fileName));
      const decls = pickOverloads(all);
      const f = decls[0].getSourceFile().fileName.split('node_modules').pop().replace(/\\/g, '/');
      items.push({ error: err, symbol: s.name, file: f, decl: decls.map(declText).join('\n') + (all.length > decls.length ? `\n(${all.length - decls.length} more overloads omitted)` : '') + objectNote(all) });
    }
  }

  let text = '';
  for (const it of items) {
    const chunk = `- \`${it.symbol}\` (${it.file}), for: ${it.error}\n${it.decl}\n`;
    if (text.length + chunk.length > MAX) { text += chunk.slice(0, Math.max(0, MAX - text.length)) + ' …\n'; break; }
    text += chunk;
  }
  return { items: items.length, text };
}
module.exports = { lookup };
