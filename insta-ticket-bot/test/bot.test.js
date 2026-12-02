import { test } from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import crypto from 'node:crypto';
import { createBot } from '../src/bot.js';
import { openStore } from '../src/store.js';
import { loadConfig } from '../src/config.js';
import { createApp } from '../src/server.js';

const silent = { info() {}, warn() {}, error() {} };

function fakeInstagram({ following = {} } = {}) {
  const calls = [];
  return {
    calls,
    following,
    async sendPrivateReply(commentId, message) { calls.push({ type: 'private', commentId, message }); },
    async sendMessage(igsid, message) { calls.push({ type: 'dm', igsid, message }); },
    async replyToComment(commentId, text) { calls.push({ type: 'public', commentId, text }); },
    async getUserProfile(igsid) {
      return { username: `user_${igsid}`, name: 'Test User', is_user_follow_business: !!this.following[igsid] };
    },
  };
}

async function setup(opts) {
  const config = loadConfig({ igUserId: 'BIZ', keyword: 'LINK', ticketPrefix: 'TKT' });
  const store = await openStore(null);
  const ig = fakeInstagram(opts);
  const bot = createBot({ ig, store, config, log: silent });
  return { config, store, ig, bot };
}

const comment = (id, fromId, username, text = 'LINK') => ({
  entry: [{ changes: [{ field: 'comments', value: { id, text, from: { id: fromId, username }, media: { id: 'M1', media_product_type: 'REELS' } } }] }],
});
const tap = (mid, igsid, payload) => ({
  entry: [{ messaging: [{ sender: { id: igsid }, recipient: { id: 'BIZ' }, message: { mid, text: 'x', quick_reply: { payload } } }] }],
});

test('full flow: comment -> not following -> follows -> ticket -> comments again', async () => {
  const { bot, ig, store } = await setup();

  assert.deepEqual(await bot.handleWebhook(comment('C1', 'U1', 'alice')), ['dm-sent']);
  const dm = ig.calls.find((c) => c.type === 'private');
  assert.equal(dm.commentId, 'C1');
  assert.equal(dm.message.quick_replies[0].payload, 'GET_TICKET:C1');
  assert.ok(ig.calls.some((c) => c.type === 'public'));

  // Taps "Get my ticket" but doesn't follow yet
  assert.deepEqual(await bot.handleWebhook(tap('m1', 'S1', 'GET_TICKET:C1')), ['not-following']);
  assert.equal(ig.calls.at(-1).message.quick_replies[0].payload, 'CHECK_FOLLOW:C1');
  assert.equal(store.listParticipants().length, 0);

  // Follows, taps "I've followed"
  ig.following.S1 = true;
  assert.deepEqual(await bot.handleWebhook(tap('m2', 'S1', 'CHECK_FOLLOW:C1')), ['ticket-issued']);
  const [p] = store.listParticipants();
  assert.match(p.ticketId, /^TKT-[A-Z2-9]{6}$/);
  assert.equal(p.igsid, 'S1');
  assert.deepEqual(p.commenterIds, ['U1']);
  assert.match(ig.calls.at(-1).message.text, new RegExp(p.ticketId));

  // Comments LINK on another reel -> already in
  assert.deepEqual(await bot.handleWebhook(comment('C2', 'U1', 'alice')), ['already-in']);
  assert.match(ig.calls.find((c) => c.commentId === 'C2' && c.type === 'private').message.text, /already in.*TKT-/);

  // Taps the button again -> already in, still one ticket
  assert.deepEqual(await bot.handleWebhook(tap('m3', 'S1', 'GET_TICKET:C1')), ['already-in']);
  assert.equal(store.listParticipants().length, 1);
});

test('ignores comments without the keyword, own comments, and duplicates', async () => {
  const { bot, ig } = await setup();
  assert.deepEqual(await bot.handleWebhook(comment('C1', 'U1', 'bob', 'nice reel')), ['ignored:no-keyword']);
  assert.deepEqual(await bot.handleWebhook(comment('C2', 'U1', 'bob', 'linking')), ['ignored:no-keyword']);
  assert.deepEqual(await bot.handleWebhook(comment('C3', 'BIZ', 'me')), ['ignored:own-comment']);
  assert.deepEqual(await bot.handleWebhook(comment('C4', 'U1', 'bob', 'link please! 🙏')), ['dm-sent']);
  assert.deepEqual(await bot.handleWebhook(comment('C4', 'U1', 'bob', 'link please! 🙏')), ['ignored:duplicate']);
  assert.equal(ig.calls.filter((c) => c.type === 'private').length, 1);
});

test('rapid double tap only creates one ticket', async () => {
  const { bot, store, ig } = await setup({ following: { S9: true } });
  await bot.handleWebhook(comment('C1', 'U9', 'carol'));
  const results = await Promise.all([
    bot.handleWebhook(tap('a', 'S9', 'GET_TICKET:C1')),
    bot.handleWebhook(tap('b', 'S9', 'GET_TICKET:C1')),
  ]);
  assert.deepEqual(results.flat().sort(), ['already-in', 'ticket-issued']);
  assert.equal(store.listParticipants().length, 1);
  assert.ok(ig.calls.length > 0);
});

test('unrelated DMs are ignored; typing TICKET works', async () => {
  const { bot } = await setup({ following: { S5: true } });
  const dm = (mid, text) => ({ entry: [{ messaging: [{ sender: { id: 'S5' }, message: { mid, text } }] }] });
  assert.deepEqual(await bot.handleWebhook(dm('x1', 'hi, love your content')), ['ignored:not-a-request']);
  assert.deepEqual(await bot.handleWebhook(dm('x2', 'ticket')), ['ticket-issued']);
});

test('server: webhook verification and signature check', async () => {
  const { bot, store } = await setup();
  const config = loadConfig({ verifyToken: 'vt', appSecret: 'secret', adminPassword: 'pw', igUserId: 'BIZ' });
  const server = http.createServer(createApp({ config, bot, store, log: silent }));
  await new Promise((r) => server.listen(0, r));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    let res = await fetch(`${base}/webhook?hub.mode=subscribe&hub.verify_token=vt&hub.challenge=123`);
    assert.equal(res.status, 200);
    assert.equal(await res.text(), '123');
    res = await fetch(`${base}/webhook?hub.mode=subscribe&hub.verify_token=nope&hub.challenge=123`);
    assert.equal(res.status, 403);

    const body = JSON.stringify(comment('C1', 'U1', 'dave'));
    res = await fetch(`${base}/webhook`, { method: 'POST', body, headers: { 'x-hub-signature-256': 'sha256=bad' } });
    assert.equal(res.status, 401);
    const sig = 'sha256=' + crypto.createHmac('sha256', 'secret').update(body).digest('hex');
    res = await fetch(`${base}/webhook`, { method: 'POST', body, headers: { 'x-hub-signature-256': sig } });
    assert.equal(res.status, 200);

    res = await fetch(`${base}/admin/api/participants`);
    assert.equal(res.status, 401);
    res = await fetch(`${base}/admin/api/participants`, {
      headers: { authorization: 'Basic ' + Buffer.from('admin:pw').toString('base64') },
    });
    assert.equal(res.status, 200);
  } finally {
    server.close();
  }
});
