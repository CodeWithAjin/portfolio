// Tiny JSON-file store. Good for a single server process and thousands of participants.
// Swap for a real database (Postgres, SQLite, Firestore...) if you outgrow it.
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';

const PROCESSED_TTL_MS = 8 * 24 * 60 * 60 * 1000; // Meta retries for a few days at most
const TICKET_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; // no 0/O/1/I

export async function openStore(file) {
  let data = { participants: [], pending: {}, processed: {} };
  if (file) {
    try {
      data = { ...data, ...JSON.parse(await fs.readFile(file, 'utf8')) };
    } catch (err) {
      if (err.code !== 'ENOENT') throw err;
    }
  }

  let writing = Promise.resolve();
  function save() {
    if (!file) return Promise.resolve();
    const now = Date.now();
    for (const [k, t] of Object.entries(data.processed)) {
      if (now - t > PROCESSED_TTL_MS) delete data.processed[k];
    }
    for (const [k, p] of Object.entries(data.pending)) {
      if (now - Date.parse(p.at) > PROCESSED_TTL_MS) delete data.pending[k];
    }
    const snapshot = JSON.stringify(data, null, 2);
    writing = writing.then(async () => {
      await fs.mkdir(path.dirname(file), { recursive: true });
      const tmp = `${file}.tmp`;
      await fs.writeFile(tmp, snapshot);
      await fs.rename(tmp, file);
    });
    return writing;
  }

  const norm = (u) => (u || '').toLowerCase().replace(/^@/, '');

  return {
    /** Returns true the first time a key is seen (used to ignore duplicate webhook deliveries). */
    markProcessed(key) {
      if (data.processed[key]) return false;
      data.processed[key] = Date.now();
      return true;
    },

    findParticipant({ igsid, commenterId, username } = {}) {
      return (
        data.participants.find(
          (p) =>
            (igsid && p.igsid === igsid) ||
            (commenterId && p.commenterIds.includes(commenterId)) ||
            (username && norm(p.username) === norm(username)),
        ) || null
      );
    },

    /** Remember who commented, so we can link the comment to the DM conversation later. */
    addPending(commentId, info) {
      data.pending[commentId] = { ...info, at: new Date().toISOString() };
    },
    getPending(commentId) {
      return data.pending[commentId] || null;
    },

    linkIdentity(participant, { igsid, commenterId, username }) {
      if (igsid && !participant.igsid) participant.igsid = igsid;
      if (commenterId && !participant.commenterIds.includes(commenterId)) {
        participant.commenterIds.push(commenterId);
      }
      if (username) participant.username = username;
    },

    createParticipant({ igsid, commenterId, username, name, mediaId, commentId, prefix = 'TKT' }) {
      let ticketId;
      do {
        const bytes = crypto.randomBytes(6);
        ticketId = `${prefix}-${[...bytes].map((b) => TICKET_ALPHABET[b % TICKET_ALPHABET.length]).join('')}`;
      } while (data.participants.some((p) => p.ticketId === ticketId));

      const participant = {
        ticketId,
        igsid: igsid || null,
        commenterIds: commenterId ? [commenterId] : [],
        username: username || null,
        name: name || null,
        mediaId: mediaId || null,
        commentId: commentId || null,
        createdAt: new Date().toISOString(),
      };
      data.participants.push(participant);
      return participant;
    },

    listParticipants() {
      return [...data.participants];
    },

    save,
  };
}
