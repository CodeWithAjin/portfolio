// Thin client for the Instagram API with Instagram Login (graph.instagram.com).

export function createInstagramClient({
  accessToken,
  igUserId = 'me',
  apiVersion = 'v25.0',
  baseUrl = 'https://graph.instagram.com',
  fetchImpl = globalThis.fetch,
}) {
  async function call(method, path, { query = {}, body } = {}) {
    const url = new URL(`${baseUrl}/${apiVersion}/${path}`);
    for (const [k, v] of Object.entries(query)) url.searchParams.set(k, v);
    url.searchParams.set('access_token', accessToken);

    const res = await fetchImpl(url, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.error) {
      const err = new Error(
        `Instagram API ${method} /${path} failed (${res.status}): ${data.error?.message || 'unknown error'}`,
      );
      err.status = res.status;
      err.apiError = data.error;
      throw err;
    }
    return data;
  }

  return {
    /** One DM to the person who wrote the comment (allowed once per comment, within 7 days). */
    sendPrivateReply(commentId, message) {
      return call('POST', `${igUserId}/messages`, {
        body: { recipient: { comment_id: commentId }, message },
      });
    },

    /** Normal DM; only allowed within 24h after the user last messaged you. */
    sendMessage(igsid, message) {
      return call('POST', `${igUserId}/messages`, {
        body: { recipient: { id: igsid }, message },
      });
    },

    /** Public reply under a comment. */
    replyToComment(commentId, text) {
      return call('POST', `${commentId}/replies`, { query: { message: text } });
    },

    /** Profile of someone who has messaged the account, incl. whether they follow it. */
    getUserProfile(igsid) {
      return call('GET', igsid, {
        query: { fields: 'name,username,is_user_follow_business' },
      });
    },
  };
}
