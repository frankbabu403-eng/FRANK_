# Frank Hosting

Render: set BOT_TOKEN, deploy. Everything else is automatic.
Local mode hosts only the OWNER_ID projects (no sandbox).
Other users need RUNNER_MODE=remote with a Docker VPS running runner_api.py.

## नया
- LOGGER_CHANNEL_ID: private channel का ID (-100...), bot को उसमें admin बनाएँ। खाली हो तो log Owner को जाता है।
- Owner commands: /users /ban ID /unban ID /broadcast (message को reply करें) /cancel /backup
- Render: BOT_TOKEN, OWNER_ID सेट करें। DATA_DIR disk पर रखें।
- Railway: public domain बनाएँ, Volume लगाकर DATA_DIR उस पर रखें।
- VPS: pip install -r requirements.txt, env सेट करें, python service.py; Mini App के लिए HTTPS reverse proxy और MINI_APP_URL ज़रूरी।
- दूसरे users की hosting के लिए RUNNER_MODE=remote और अलग runner चाहिए।
