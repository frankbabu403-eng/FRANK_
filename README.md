# Frank Premium Hosting
Set BOT_TOKEN (and optionally MINI_APP_URL), then run `python service.py`.

Firebase backup: set FIREBASE_SECRET (Project settings > Service accounts > Database secrets)
and set Realtime Database rules to {"rules":{".read":false,".write":false}}.

Owner commands: /promote ID, /demote ID, /setvideo (reply to a video), /setplan, /ban, /unban, /broadcast.
RUNNER_MODE=local: owner and promoted users only (no sandbox). RUNNER_MODE=remote: all members.
Use an always-on host with a restart policy so the hosting bot itself comes back after a crash.
