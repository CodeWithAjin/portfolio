// The comment -> follow check -> ticket flow.
//
// 1. Someone comments the keyword (e.g. LINK) on a reel  -> "comments" webhook.
//    - Already a participant? DM them "you're already in" + their ticket.
//    - Otherwise DM them (private reply) with a "Get my ticket" button.
// 2. They tap the button                                 -> "messages" webhook.
//    Instagram only lets us read follow status for people who have messaged us,
//    which is why the button tap is needed.
//    - Not following? Ask them to follow, with an "I've followed" button.
//    - Following?     Create a ticket ID, save them, DM the ticket.

const GET_TICKET = 'GET_TICKET';
const CHECK_FOLLOW = 'CHECK_FOLLOW';

const fill = (template, vars) =>
  template.replace(/\{(\w+)\}/g, (m, k) => (vars[k] ?? '') + '');

const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

export function createBot({ ig, store, config, log = console }) {
  const keywordRe = new RegExp(`(^|[^\\p{L}\\p{N}])${escapeRe(config.keyword)}($|[^\\p{L}\\p{N}])`, 'iu');
  const dmRequestRe = new RegExp(
    `(^|[^\\p{L}\\p{N}])(${escapeRe(config.keyword)}|ticket|followed)($|[^\\p{L}\\p{N}])`,
    'iu',
  );
  const msg = config.messages;

  // Process events one at a time so two quick taps can't create two tickets.
  let queue = Promise.resolve();
  function enqueue(fn) {
    const run = queue.then(fn);
    queue = run.catch((err) => log.error('[bot] event failed:', err.message));
    return run;
  }

  function quickReply(title, payload) {
    return { content_type: 'text', title: title.slice(0, 20), payload };
  }

  async function handleComment(value) {
    const commentId = value?.id;
    const from = value?.from || {};
    if (!commentId || !from.id) return 'ignored:invalid';
    if (from.id === config.igUserId) return 'ignored:own-comment';
    if (config.reelsOnly && value.media?.media_product_type !== 'REELS') return 'ignored:not-reel';
    if (!keywordRe.test(value.text || '')) return 'ignored:no-keyword';
    if (!store.markProcessed(`comment:${commentId}`)) return 'ignored:duplicate';

    const username = from.username || '';
    const existing = store.findParticipant({ commenterId: from.id, username });

    if (existing) {
      store.linkIdentity(existing, { commenterId: from.id, username });
      await store.save();
      await ig.sendPrivateReply(commentId, {
        text: fill(msg.alreadyIn, { username, ticket: existing.ticketId }),
      });
      await publicReply(commentId, username);
      log.info(`[bot] @${username} commented again — already has ${existing.ticketId}`);
      return 'already-in';
    }

    store.addPending(commentId, { commenterId: from.id, username, mediaId: value.media?.id || null });
    await store.save();

    const text = fill(msg.welcome, { username });
    try {
      await ig.sendPrivateReply(commentId, {
        text,
        quick_replies: [quickReply(msg.btnGetTicket, `${GET_TICKET}:${commentId}`)],
      });
    } catch (err) {
      // If buttons aren't accepted on private replies, fall back to plain text.
      log.warn('[bot] private reply with button failed, retrying as text:', err.message);
      await ig.sendPrivateReply(commentId, { text: `${text}\n\nReply "TICKET" to get it.` });
    }
    await publicReply(commentId, username);
    log.info(`[bot] @${username} commented ${config.keyword} — sent DM`);
    return 'dm-sent';
  }

  async function publicReply(commentId, username) {
    if (!config.publicReply) return;
    try {
      await ig.replyToComment(commentId, fill(msg.publicReply, { username }));
    } catch (err) {
      log.warn('[bot] public reply failed:', err.message);
    }
  }

  async function handleMessage(event) {
    const igsid = event?.sender?.id;
    const message = event?.message;
    if (!igsid || igsid === config.igUserId) return 'ignored:own-message';
    if (message?.is_echo) return 'ignored:echo';

    const payload = message?.quick_reply?.payload || event.postback?.payload || '';
    const text = message?.text || '';
    const isTicketRequest =
      payload.startsWith(`${GET_TICKET}:`) ||
      payload.startsWith(`${CHECK_FOLLOW}:`) ||
      dmRequestRe.test(text);
    if (!isTicketRequest) return 'ignored:not-a-request';

    const mid = message?.mid || event.postback?.mid;
    if (mid && !store.markProcessed(`message:${mid}`)) return 'ignored:duplicate';

    const commentId = payload.includes(':') ? payload.split(':').slice(1).join(':') : null;
    const pending = commentId ? store.getPending(commentId) : null;

    let existing = store.findParticipant({ igsid });
    if (existing) {
      await ig.sendMessage(igsid, {
        text: fill(msg.alreadyIn, { username: existing.username || '', ticket: existing.ticketId }),
      });
      return 'already-in';
    }

    const profile = await ig.getUserProfile(igsid);
    const username = profile.username || pending?.username || '';

    // Same person, but we only knew them by commenter ID / username so far.
    existing = store.findParticipant({ commenterId: pending?.commenterId, username });
    if (existing) {
      store.linkIdentity(existing, { igsid, commenterId: pending?.commenterId, username });
      await store.save();
      await ig.sendMessage(igsid, {
        text: fill(msg.alreadyIn, { username, ticket: existing.ticketId }),
      });
      return 'already-in';
    }

    if (profile.is_user_follow_business !== true) {
      await ig.sendMessage(igsid, {
        text: fill(msg.notFollowing, { username }),
        quick_replies: [quickReply(msg.btnFollowed, `${CHECK_FOLLOW}:${commentId || ''}`)],
      });
      await store.save();
      log.info(`[bot] @${username} is not following yet`);
      return 'not-following';
    }

    const participant = store.createParticipant({
      igsid,
      commenterId: pending?.commenterId,
      username,
      name: profile.name,
      mediaId: pending?.mediaId,
      commentId,
      prefix: config.ticketPrefix,
    });
    await store.save();
    await ig.sendMessage(igsid, {
      text: fill(msg.ticket, { username, ticket: participant.ticketId }),
    });
    log.info(`[bot] @${username} got ticket ${participant.ticketId}`);
    return 'ticket-issued';
  }

  /** Handle one webhook POST body. Resolves to a list of outcomes (useful for tests/logs). */
  function handleWebhook(body) {
    const jobs = [];
    for (const entry of body?.entry || []) {
      for (const change of entry.changes || []) {
        if (change.field === 'comments') jobs.push(enqueue(() => handleComment(change.value)));
      }
      for (const event of entry.messaging || []) {
        jobs.push(enqueue(() => handleMessage(event)));
      }
    }
    return Promise.allSettled(jobs).then((results) =>
      results.map((r) => (r.status === 'fulfilled' ? r.value : `error:${r.reason?.message}`)),
    );
  }

  return { handleWebhook, handleComment, handleMessage };
}
