import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { runInNewContext } from 'node:vm';

const tracker = readFileSync(new URL('../dist/assets/course-pageview.js', import.meta.url), 'utf8');
const origin = 'https://courselab.jacobdanderson.net';
const websiteId = '35326d81-88c1-4046-9b77-e31431d31f96';

async function track({ locationOrigin = origin, privacy = {}, config = { websiteId } } = {}) {
  const calls = [];
  runInNewContext(tracker, {
    document: { currentScript: { dataset: { pagePath: '/courses/' } } },
    location: { origin: locationOrigin, search: '?private=1', hash: '#private' },
    navigator: privacy,
    fetch: async (url, options) => {
      calls.push({ url, options });
      return { ok: !!config, json: async () => config };
    },
  });
  await new Promise(resolve => setImmediate(resolve));
  return calls;
}

test('sends only a public page path to the shared collector', async () => {
  const calls = await track();
  assert.deepEqual(calls.map(call => call.url), ['/_courselab-analytics.json', 'https://analytics.jacobdanderson.net/api/send']);
  assert.deepEqual(JSON.parse(calls[1].options.body), {
    type: 'event',
    payload: { website: websiteId, hostname: 'courselab.jacobdanderson.net', url: '/courses/' },
  });
  for (const { options } of calls) {
    assert.equal(options.credentials, 'omit');
    assert.equal(options.referrerPolicy, 'no-referrer');
    assert.equal(options.redirect, 'error');
  }
});

test('respects privacy signals and stays off outside the canonical host or without provisioning', async () => {
  assert.deepEqual(await track({ privacy: { globalPrivacyControl: true } }), []);
  assert.deepEqual(await track({ privacy: { doNotTrack: '1' } }), []);
  assert.deepEqual(await track({ locationOrigin: 'http://127.0.0.1:4178' }), []);
  assert.equal((await track({ config: null })).length, 1);
  assert.equal((await track({ config: { websiteId: 'invalid' } })).length, 1);
});
