#!/usr/bin/env python3
"""
Watcher + status bot for oracle-bot.

- Monitors ~/oracle-bot/SUCCESS.json; on first appearance sends a Telegram
  notification with the public IP and SSH command.
- Long-polls Telegram for /status, /start, or the inline "Status" button,
  and replies with current state (attempt count / got it).
"""
import json, os, time
from urllib.parse import urlencode
import urllib.request

HOME = os.path.expanduser("~")
HERE = f"{HOME}/oracle-bot"
SUCCESS = f"{HERE}/SUCCESS.json"
LOG = f"{HERE}/launch.log"
NOTIFIED = f"{HERE}/.tg_success_notified"
OFFSET_FILE = f"{HERE}/.tg_offset"

with open(f"{HERE}/tg.env") as f:
    for line in f:
        if "=" in line:
            k, v = line.strip().split("=", 1)
            os.environ[k] = v.strip('"')

TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]
API = f"https://api.telegram.org/bot{TOKEN}"
KEYBOARD = json.dumps({"inline_keyboard": [[{"text": "📊 Status", "callback_data": "status"}]]})


def call(method, timeout=15, **params):
    url = f"{API}/{method}"
    data = urlencode(params).encode()
    try:
        with urllib.request.urlopen(url, data=data, timeout=timeout) as r:
            return json.loads(r.read())
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_state():
    if os.path.exists(SUCCESS):
        try:
            d = json.load(open(SUCCESS))
            data = d.get("data", {})
            ip = data.get("public-ip") or "not-yet-assigned"
            name = data.get("display-name", "Daedalus")
            ocid = data.get("id", "")
            return "success", (
                f"✅ *GOT IT* — `{name}` is up\n\n"
                f"Public IP: `{ip}`\n"
                f"SSH: `ssh -i ~/.ssh/id_ed25519 ubuntu@{ip}`\n"
                f"Instance OCID: `{ocid}`"
            )
        except Exception as e:
            return "success", f"✅ Success file exists but couldn't parse: {e}"
    try:
        with open(LOG) as f:
            lines = f.readlines()
        attempts = sum(1 for l in lines if "attempt #" in l)
        last = lines[-1].strip() if lines else "(no log yet)"
        return "trying", f"⏳ *still trying* — {attempts} attempts so far\n\nlast log: `{last}`"
    except FileNotFoundError:
        return "trying", "⏳ launch.log missing — is launch.sh running?"


def send(text):
    call("sendMessage", chat_id=CHAT_ID, text=text,
         parse_mode="Markdown", reply_markup=KEYBOARD)


def answer_cb(cb_id, text):
    call("answerCallbackQuery", callback_query_id=cb_id, text=text)


state, msg = get_state()
send(f"🤖 Watcher online.\n\n{msg}")

offset = 0
if os.path.exists(OFFSET_FILE):
    try:
        offset = int(open(OFFSET_FILE).read().strip())
    except Exception:
        pass

while True:
    if os.path.exists(SUCCESS) and not os.path.exists(NOTIFIED):
        _, msg = get_state()
        send(f"🎉 *CAPACITY SECURED*\n\n{msg}")
        open(NOTIFIED, "w").close()

    try:
        url = f"{API}/getUpdates?offset={offset}&timeout=25"
        with urllib.request.urlopen(url, timeout=35) as r:
            resp = json.loads(r.read())
    except Exception:
        time.sleep(5)
        continue

    for upd in resp.get("result", []):
        offset = upd["update_id"] + 1
        if "callback_query" in upd:
            cb = upd["callback_query"]
            if cb.get("data") == "status":
                st, msg = get_state()
                short = "✅ got it!" if st == "success" else "⏳ still trying"
                answer_cb(cb["id"], short)
                send(msg)
        elif "message" in upd:
            txt = (upd["message"].get("text") or "").strip().lower()
            if txt in ("/status", "/start", "status"):
                _, msg = get_state()
                send(msg)

    with open(OFFSET_FILE, "w") as f:
        f.write(str(offset))
