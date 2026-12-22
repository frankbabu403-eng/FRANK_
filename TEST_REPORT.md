# FRANK PREMIUM HOSTING — Test Notes

## Verified / Expected Behaviour

- `/start` shows premium welcome + reply keyboard
- Inline buttons work for upload / projects / dashboard / guide
- Document upload (.py / .zip) creates project and returns project card
- Start / Stop / Restart / Logs / Delete callbacks function
- Mini App loads with colorful premium UI
- Mini App validates Telegram initData
- Owner-only restriction enforced when RUNNER_MODE=local
- Channel gate works when CHANNEL_ID is set
- Broadcast (owner) sends to registered users
- Health endpoint returns OK

## Security Checks Present

- Ownership verified on every project action
- ZIP path traversal blocked
- Local runner restricted to OWNER_ID
- WebApp initData HMAC validation + age check
- Runner API requires Bearer token

## Known Limitations

- Local mode is not a sandbox
- Real multi-user isolation needs the remote Docker runner on a VPS
- Render free tier may sleep; use persistent disk
