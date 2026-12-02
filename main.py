import os
import re
import json
import threading
from typing import Optional
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timezone
import requests
import telebot
from telebot import types

# ================= ENVIRONMENT VARIABLES =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or "0")

ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "0") or "0")
OWNER_TOPIC_ID = int(os.getenv("OWNER_TOPIC_ID", "0") or "0")
ADMIN_CHAT_ID = int(os.getenv("ADMIN_CHAT_ID", "0") or "0")

WEBHOOK_URL = os.getenv(
    "WEBHOOK_URL",
    "https://aykrecaptool.lovable.app/api/public/subscription/update",
).strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
PORT = int(os.getenv("PORT", "10000") or "10000")

# ================= SUPABASE CONFIG =================
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "").strip()
SUPABASE_TABLE = os.getenv("SUPABASE_TABLE", "bot_config").strip()
SUPABASE_ROW_ID = os.getenv("SUPABASE_ROW_ID", "ayk_recap_bot").strip()

# ================= EMOJI CONFIG =================
USE_CUSTOM_EMOJI = False
CUSTOM_EMOJI_IDS = {
    "kpay": "",
    "wave": "",
    "pro": "",
    "vip": "",
    "gem": "",
    "app_icon": "",
}

NORMAL_EMOJIS = {
    "kpay": "💳",
    "wave": "🌊",
    "pro": "👑",
    "vip": "⚡",
    "gem": "💎",
    "app_icon": "🎬",
}


def em(key: str) -> str:
    fallback = NORMAL_EMOJIS.get(key, "✨")
    eid = CUSTOM_EMOJI_IDS.get(key, "")
    if USE_CUSTOM_EMOJI and eid:
        return f'<tg-emoji emoji-id="{eid}">{fallback}</tg-emoji>'
    return fallback


DATA_FILE = os.getenv("DATA_FILE", "bot_data.json")
_data_lock = threading.Lock()
_user_states = {}
_USER_ID_PATTERN = re.compile(r"User ID:\s*`?(\d+)`?")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is missing!")
    
