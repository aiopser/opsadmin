const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const { requests } = require('./observability-api-contracts.cjs');

test('Monitoring API calls match the shared backend route contract', () => {
  const expected = JSON.parse(
    fs.readFileSync(path.join(__dirname, '../../docs/integrations/observability-api-contracts.json'), 'utf8')
  );
  assert.deepEqual(JSON.parse(JSON.stringify(requests())), expected);
});
