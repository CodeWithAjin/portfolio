# Instagram "comment LINK → get a ticket" bot

When someone comments **LINK** on any of your reels:

```
comment "LINK"
   │
   ├─ already a participant? ──► DM: "You're already in! Your ticket is TKT-XXXXXX"
   │
   └─ new ──► DM: "Tap below to get your ticket"  [Get my ticket 🎟️]
                         │ (user taps)
                         ├─ not following ──► DM: "Please follow us first"  [I've followed ✅]
                         │                         │ (user follows, taps)
                         └─ following ───────────► create ticket ──► DM: "You're in! Ticket TKT-7K3QX9"
```

It also posts a public reply under the comment ("Check your DMs @user 📩"). You can turn that off.
The `/admin` page lists all participants and can export them as CSV.

## Why the "Get my ticket" button?

Instagram's API only tells you whether someone follows you (`is_user_follow_business`)
for people **who have messaged your account**. A comment doesn't count; tapping the
button in the DM does. Tools like ManyChat use the same trick.

Instagram's rules on comment-triggered DMs:
- You can send **one** automatic DM per comment, within 7 days of the comment.
- After the person taps a button (or replies), you can message them for the next 24 hours.

## Requirements

- An Instagram **Business or Creator** account. Personal accounts don't work.
- A Meta developer app using **Instagram API with Instagram Login**.
- A server with a public **HTTPS** URL. GitHub Pages can't run it because it only serves static files.
  Good options: Render, Railway, Fly.io, or any VPS running Node.js 20+.

## Setup

### 1. Create the Meta app
1. Go to https://developers.facebook.com/apps → **Create app** → choose the *Business* type.
2. Add the **Instagram** product → **API setup with Instagram login**.
3. Under *Generate access tokens*, add your Instagram account and generate a token.
   Copy it to `IG_ACCESS_TOKEN`. The account ID shown there goes in `IG_USER_ID`.
4. Copy the **Instagram app secret** to `IG_APP_SECRET`.
5. Turn on the permissions `instagram_business_basic`, `instagram_business_manage_messages`,
   and `instagram_business_manage_comments`.
6. In the Instagram app on your phone: **Settings → Messages and story replies → Message controls →
   Connected tools → Allow access to messages**.

### 2. Deploy this folder
```bash
cp .env.example .env      # fill in the values
npm start                 # no npm install needed, there are no dependencies
```
On a host like Render, set **Root directory** to `insta-ticket-bot`, set the **Start command** to `npm start`,
and enter the values from `.env.example` as environment variables.

> **Data storage:** participants are saved to `DATA_FILE` (a JSON file). On Render or Railway, attach a
> persistent disk/volume and point `DATA_FILE` at it. Otherwise the list is wiped on every redeploy.

### 3. Connect the webhook
In the app dashboard, under **Instagram → API setup with Instagram login → Configure webhooks**:
- Callback URL: `https://YOUR-DOMAIN/webhook`
- Verify token: the same value as `WEBHOOK_VERIFY_TOKEN`
- Subscribe to the **comments** and **messages** fields.

### 4. Go live
In Development mode the bot only responds to people who have a role on the app (admins/testers).
Test with a second account added as an Instagram tester. When everything works, submit the
permissions above for **App Review** and switch the app to **Live** so it works for everyone.

## Settings

See `.env.example`. You can change the keyword (`KEYWORD`), limit the bot to reels (`REELS_ONLY=true`),
change the ticket prefix (`TICKET_PREFIX`), and change every message (`MSG_*`, with `{username}` and `{ticket}` placeholders).

## Development
```bash
npm test   # simulates the whole flow against a fake Instagram API
```
