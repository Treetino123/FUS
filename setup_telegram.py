"""Interactive 30-second Telegram setup for Heads-Up CEO.

Usage:
    ./venv/bin/python setup_telegram.py [BOT_TOKEN]

1. Validates BOT_TOKEN via Telegram getMe.
2. Opens your new bot in Telegram and auto-detects your TELEGRAM_CHAT_ID as soon as you press Start.
3. Writes TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to .env and sends a live test card.
"""
import subprocess
import sys
import time
from pathlib import Path
import requests

ENV_PATH = Path(__file__).resolve().parent / ".env"


def save_env_keys(updates: dict[str, str]):
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    seen = set()
    out = []
    for line in lines:
        matched = False
        for k, v in updates.items():
            if line.startswith(f"{k}="):
                out.append(f"{k}={v}")
                seen.add(k)
                matched = True
                break
        if not matched:
            out.append(line)
    for k, v in updates.items():
        if k not in seen:
            out.append(f"{k}={v}")
    ENV_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")


def main():
    token = sys.argv[1].strip() if len(sys.argv) > 1 else input("Paste TELEGRAM_BOT_TOKEN from @BotFather: ").strip()
    if not token or ":" not in token:
        print("Invalid bot token format.")
        sys.exit(1)

    me = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=10).json()
    if not me.get("ok"):
        print("Telegram rejected token:", me)
        sys.exit(1)

    username = me["result"]["username"]
    print(f"Bot verified: @{username}")
    print(f"Opening https://t.me/{username} — click Start (or send 'hi') in Telegram...")
    try:
        subprocess.run(["open", f"tg://resolve?domain={username}"], check=False)
    except Exception:
        pass

    chat_id = None
    for _ in range(45):
        upd = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=10).json()
        for item in reversed(upd.get("result", [])):
            msg = item.get("message") or item.get("edited_message")
            if msg and msg.get("chat", {}).get("id"):
                chat_id = str(msg["chat"]["id"])
                break
        if chat_id:
            break
        time.sleep(2)

    if not chat_id:
        print("Timed out waiting for a message. Send /start to your bot and re-run this script.")
        sys.exit(1)

    save_env_keys({"TELEGRAM_BOT_TOKEN": token, "TELEGRAM_CHAT_ID": chat_id})
    print(f"Saved TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID={chat_id} to .env")

    send = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={
            "chat_id": chat_id,
            "text": "<b>Heads-Up CEO connected.</b>\nYour AI employees are now live on Telegram and synced with Even Realities G2.",
            "parse_mode": "HTML",
        },
        timeout=10,
    ).json()
    if send.get("ok"):
        print("Sent live confirmation message to your Telegram!")
    else:
        print("Saved to .env, but test message failed:", send)


if __name__ == "__main__":
    main()
