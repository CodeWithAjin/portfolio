const env = process.env;

const bool = (v, dflt) => (v === undefined || v === '' ? dflt : /^(1|true|yes|on)$/i.test(v));

export function loadConfig(overrides = {}) {
  const config = {
    port: Number(env.PORT || 3000),
    accessToken: env.IG_ACCESS_TOKEN || '',
    igUserId: env.IG_USER_ID || '',
    appSecret: env.IG_APP_SECRET || '',
    verifyToken: env.WEBHOOK_VERIFY_TOKEN || '',
    adminPassword: env.ADMIN_PASSWORD || '',
    apiVersion: env.GRAPH_API_VERSION || 'v25.0',
    dataFile: env.DATA_FILE || './data/store.json',
    keyword: env.KEYWORD || 'LINK',
    reelsOnly: bool(env.REELS_ONLY, false),
    ticketPrefix: env.TICKET_PREFIX || 'TKT',
    publicReply: bool(env.PUBLIC_REPLY, true),
    messages: {
      welcome: env.MSG_WELCOME || 'Hey @{username}! 👋 Tap the button below to get your ticket.',
      alreadyIn: env.MSG_ALREADY_IN || "Hey @{username}, you're already in! 🎉 Your ticket ID is {ticket}.",
      notFollowing:
        env.MSG_NOT_FOLLOWING ||
        'Almost there! 🙏 Please follow our page first, then tap "I\'ve followed" below.',
      ticket: env.MSG_TICKET || "You're in! 🎟️ Your ticket ID is {ticket}. Good luck!",
      publicReply: env.MSG_PUBLIC_REPLY || 'Check your DMs @{username} 📩',
      btnGetTicket: env.BTN_GET_TICKET || 'Get my ticket 🎟️',
      btnFollowed: env.BTN_FOLLOWED || "I've followed ✅",
    },
    ...overrides,
  };
  return config;
}

export function missingRequired(config) {
  const required = {
    IG_ACCESS_TOKEN: config.accessToken,
    IG_USER_ID: config.igUserId,
    IG_APP_SECRET: config.appSecret,
    WEBHOOK_VERIFY_TOKEN: config.verifyToken,
    ADMIN_PASSWORD: config.adminPassword,
  };
  return Object.entries(required)
    .filter(([, v]) => !v)
    .map(([k]) => k);
}
