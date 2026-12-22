const assert = require('assert'); const { BadRequestException } = require('@nestjs/common');
const meta = { type: 'query' };
const bad = (p, q, word) => { try { p.transform(q, meta); } catch (e) { assert.ok(e instanceof BadRequestException, 'not BadRequestException');
  if (word) assert.ok(JSON.stringify(e.getResponse()).includes(word), 'message should name ' + word); return; } assert.fail('no throw for ' + JSON.stringify(q)); };
module.exports = {
  defaults: ({ mod }) => assert.deepStrictEqual(new mod.ParsePageQueryPipe().transform({}, meta), { page: 1, size: 20, offset: 0 }),
  values: ({ mod }) => assert.deepStrictEqual(new mod.ParsePageQueryPipe().transform({ page: '3', size: '50' }, meta), { page: 3, size: 50, offset: 100 }),
  rejects: ({ mod }) => { const p = new mod.ParsePageQueryPipe(); bad(p, { page: '0' }, 'page'); bad(p, { page: '2.5' }, 'page'); bad(p, { page: 'abc' }, 'page');
    bad(p, { size: '101' }, 'size'); bad(p, { size: '0' }, 'size'); bad(p, { size: '1e2' }, 'size'); },
};
