import os
import re
import json
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timezone
import requests
import telebot
from telebot import types

# ================= ENVIRONMENT VARIABLES =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "0"))
SUPPORT_TOPIC_ID = int(os.getenv("SUPPORT_TOPIC_ID", "0"))

WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
PORT = int(os.getenv("PORT", "10000"))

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

DEFAULT_DATA = {
    "settings": {
        "kpay_phone": "09xxxxxxxxx",
        "kpay_name": "Owner Name",
        "wave_phone": "09xxxxxxxxx",
        "wave_name": "Owner Name",
        "payment_note": "ငွေလွှဲပြီးပါက App ထဲတွင် ဖွင့်ထားသော Email နှင့် Screenshot ပို့ရန် လိုအပ်ပါသည်။",
        "pro_price": "10,000 Ks / 1 Month",
        "vip_price": "25,000 Ks / 1 Month",
        "ref_rate": "250 Ks / ယောက်",
        "pro_ref_target": "12",
        "vip_ref_target": "20",
        "support_username": "mikef07",
        "support_topic_id": SUPPORT_TOPIC_ID,
    },
    "notifications": {
        "welcome_msg": "🎉 မင်္ဂလာပါ {full_name}!\nAYK Recap Bot မှ ကြိုဆိုပါသည်။",
        "buy_plan_msg": "🛒 ဝယ်ယူလိုသော Plan ကို ရွေးချယ်ပါ။",
        "support_prompt": "📩 မေးလိုသည်များ သို့မဟုတ် အကူအညီ လိုအပ်ပါက ဤ Chat ထဲတွင် စာရိုက်ပို့ပါ။",
        "plan_update_msg": "🚀 Plan နှင့် ဆက်တင်များ အပ်ဒိတ်လုပ်ထားပါသည်။",
        "policy_msg": "📜 ဝန်ဆောင်မှု စည်းမျဉ်းစည်းကမ်းများကို လိုက်နာပါ။",
    },
    "known_users": {},
    "banned_users": [],
    "referrals": {},
    "admin_config": {
        "global_permissions": {
            "can_approve": True,
            "can_reject": True,
            "can_ban_spam": True,
            "can_reply_support": True,
        },
        "admins": {},
    },
    "support_map": {},
}

def supabase_enabled() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY and SUPABASE_TABLE)

def _merge_with_defaults(loaded: dict) -> dict:
    merged = json.loads(json.dumps(DEFAULT_DATA))
    if not isinstance(loaded, dict):
        return merged
    for k, v in loaded.items():
        if k in ("settings", "notifications", "admin_config") and isinstance(v, dict):
            merged[k].update(v)
        else:
            merged[k] = v
    return merged

def _write_local_file(data: dict):
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Local file write error: {e}")

def sync_to_supabase_now(data: dict) -> bool:
    if not supabase_enabled():
        return False
    endpoint = f"{SUPABASE_URL}/rest/v1/{SUPABASE_TABLE}?on_conflict=id"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }
    payload = {
        "id": SUPABASE_ROW_ID,
        "data": data,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=10)
        if resp.status_code in (200, 201, 204):
            return True
        print(f"Supabase sync failed ({resp.status_code}): {resp.text}")
        return False
    except Exception as e:
        print(f"Supabase sync exception: {e}")
        return False

def load_from_supabase() -> dict | None:
    if not supabase_enabled():
        return None
    endpoint = f"{SUPABASE_URL}/rest/v1/{SUPABASE_TABLE}?id=eq.{SUPABASE_ROW_ID}&select=data"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
    }
    try:
        resp = requests.get(endpoint, headers=headers, timeout=10)
        if resp.status_code == 200:
            rows = resp.json()
            if isinstance(rows, list) and rows and isinstance(rows[0].get("data"), dict):
                return rows[0]["data"]
    except Exception as e:
        print(f"Supabase load error: {e}")
    return None

def load_data() -> dict:
    with _data_lock:
        supa_data = load_from_supabase()
        if isinstance(supa_data, dict):
            merged = _merge_with_defaults(supa_data)
            _write_local_file(merged)
            return merged
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                return _merge_with_defaults(raw)
            except Exception as e:
                print(f"Local load error: {e}")
        return json.loads(json.dumps(DEFAULT_DATA))

def save_data(data: dict, immediate_supabase: bool = True):
    with _data_lock:
        _write_local_file(data)
        if immediate_supabase and supabase_enabled():
            sync_to_supabase_now(data)

bot_data = load_data()
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
