import os
import re
import json
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timezone
import requests
import telebot
from telebot import types

# ==================== ENVIRONMENT VARIABLES ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "8909534863:AAG9F4ZwZRaT0RYovkaEKauvEtzM91-j2qk").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "8415289516"))
ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "-1004448651266"))
SUPPORT_TOPIC_ID = int(os.getenv("SUPPORT_TOPIC_ID", "0") or "0")

WEBHOOK_URL = os.getenv(
    "WEBHOOK_URL",
    "https://aykrecaptool.lovable.app/api/public/subscription/update"
).strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "OSv2efvHvWGB6b4l6jGsr87IZvyYLhMcH5V2YHuHgvSWKpJt").strip()
PORT = int(os.getenv("PORT", "10000"))

# Supabase Config (Immediate Sync)
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "").strip()
SUPABASE_TABLE = os.getenv("SUPABASE_TABLE", "bot_state").strip()
SUPABASE_ROW_ID = os.getenv("SUPABASE_ROW_ID", "ayk_recap_bot").strip()

# Custom Emoji Settings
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
    "app_icon": "📱",
}


def em(key: str) -> str:
    fallback = NORMAL_EMOJIS.get(key, "✨")
    eid = str(CUSTOM_EMOJI_IDS.get(key, "")).strip()
    if USE_CUSTOM_EMOJI and eid:
        return f'<tg-emoji emoji-id="{eid}">{fallback}</tg-emoji>'
    return fallback


DATA_FILE = os.getenv("DATA_FILE", "bot_data.json").strip()

DEFAULT_DATA = {
    "settings": {
        "kpay_phone": "09xxxxxxxxx",
        "kpay_name": "Owner Name",
        "wave_phone": "09xxxxxxxxx",
        "wave_name": "Owner Name",
        "payment_note": "ငွေလွှဲပြီးပါက App ထဲတွင် ဖွင့်ထားသော Email နှင့် Screenshot ပုံကို ပို့ပေးပါ။",
        "pro_price": "10,000 Ks / 1 Month",
        "vip_price": "25,000 Ks / 1 Month",
        "ref_rate": "10%",
        "pro_ref_target": "12 ယောက်",
        "vip_ref_target": "20 ယောက်",
        "support_username": "mikef07",
        "duration_days": 30,
        "support_topic_id": SUPPORT_TOPIC_ID,
    },
    "notifications": {
        "welcome_msg": "👋 မင်္ဂလာပါ <b>{first_name}</b>!\n\nAYK Recap Bot မှ ကြိုဆိုပါသည်။ အောက်ပါ Menu မှတစ်ဆင့် အသုံးပြုနိုင်ပါပြီ။",
        "buy_plan_msg": "ဝယ်ယူလိုသော Plan ကို ရွေးချယ်ပြီး ငွေလွှဲအကောင့်များကို စစ်ဆေးပါ-",
        "support_prompt": "မေးလိုသည်များ သို့မဟုတ် အကူအညီလိုအပ်ပါက ဤ Chat ထဲတွင် စာရိုက်ပို့ပေးပါ။",
        "plan_update_msg": "🎉 <b>ဂုဏ်ယူပါသည်!</b>\n\nသင့်အကောင့် (<code>{email}</code>) ကို <b>{plan} Plan</b> အဖြစ် အောင်မြင်စွာ အတည်ပြုဖွင့်လှစ်ပေးလိုက်ပါပြီ။\nသက်တမ်း: <code>{expires_at}</code> ထိ အသုံးပြုနိုင်ပါသည်။",
        "policy_msg": "📜 ဝယ်ယူပြီးသော Plan များအတွက် Refund မရှိပါ။ စည်းကမ်းချက်များကို လိုက်နာပေးပါ။",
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

_data_lock = threading.RLock()


def _merge_with_default(loaded: dict) -> dict:
    fresh = json.loads(json.dumps(DEFAULT_DATA))
    if not isinstance(loaded, dict):
        return fresh
    for k in ("settings", "notifications", "known_users", "referrals", "admin_config", "support_map"):
        if isinstance(loaded.get(k), dict):
            fresh[k].update(loaded[k])
    if isinstance(loaded.get("banned_users"), list):
        fresh["banned_users"] = loaded["banned_users"]
    if isinstance(loaded.get("admin_config"), dict):
        if isinstance(loaded["admin_config"].get("global_permissions"), dict):
            fresh["admin_config"]["global_permissions"].update(
                loaded["admin_config"]["global_permissions"]
            )
        if isinstance(loaded["admin_config"].get("admins"), dict):
            fresh["admin_config"]["admins"] = loaded["admin_config"]["admins"]
    return fresh


def _supabase_headers() -> dict:
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=representation",
    }


def supabase_enabled() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def load_from_supabase():
    if not supabase_enabled():
        return None
    endpoint = f"{SUPABASE_URL}/rest/v1/{SUPABASE_TABLE}"
    params = {"id": f"eq.{SUPABASE_ROW_ID}", "select": "data,updated_at"}
    try:
        resp = requests.get(endpoint, headers=_supabase_headers(), params=params, timeout=15)
        if resp.status_code == 200:
            rows = resp.json()
            if isinstance(rows, list) and rows and isinstance(rows[0].get("data"), dict):
                return rows[0]["data"]
    except Exception as e:
        print(f"Supabase load warning: {e}")
    return None


def sync_to_supabase_now(data: dict) -> bool:
    if not supabase_enabled():
        return False
    endpoint = f"{SUPABASE_URL}/rest/v1/{SUPABASE_TABLE}?on_conflict=id"
    payload = [{
        "id": SUPABASE_ROW_ID,
        "data": data,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }]
    try:
        resp = requests.post(endpoint, headers=_supabase_headers(), json=payload, timeout=15)
        if resp.status_code in (200, 201, 204):
            return True
        print(f"Supabase sync failed ({resp.status_code}): {resp.text}")
        return False
    except Exception as e:
        print(f"Supabase sync error: {e}")
        return False


def load_data() -> dict:
    with _data_lock:
        supa_data = load_from_supabase()
        if isinstance(supa_data, dict):
            merged = _merge_with_default(supa_data)
            _write_local_file(merged)
            return merged

        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                merged = _merge_with_default(loaded)
                if supabase_enabled():
                    sync_to_supabase_now(merged)
                return merged
            except Exception:
                pass

        fresh = _merge_with_default({})
        _write_local_file(fresh)
        if supabase_enabled():
            sync_to_supabase_now(fresh)
        return fresh


def _write_local_file(data: dict) -> None:
    tmp_path = f"{DATA_FILE}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, DATA_FILE)
    except Exception as e:
        print(f"Error saving local data: {e}")


def save_data(data: dict, immediate_supabase: bool = True) -> bool:
    """Save locally and immediately push/update settings & state to Supabase."""
    with _data_lock:
        _write_local_file(data)
        if immediate_supabase and supabase_enabled():
            return sync_to_supabase_now(data)
        return True


def update_setting_and_sync(key: str, value) -> bool:
    """Update a single setting key and immediately persist to Supabase."""
    with _data_lock:
        bot_data.setdefault("settings", {})[key] = value
        return save_data(bot_data, immediate_supabase=True)


bot_data = load_data()
user_states = {}
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")


def get_support_thread_id():
    tid = bot_data.get("settings", {}).get("support_topic_id") or SUPPORT_TOPIC_ID
    try:
        tid_int = int(tid)
        return tid_int if tid_int > 0 else None
    except Exception:
        return None


def send_to_admin_group(text: str, reply_markup=None, use_support_topic: bool = False):
    kwargs = {"reply_markup": reply_markup} if reply_markup else {}
    if use_support_topic:
        thread_id = get_support_thread_id()
        if thread_id:
            kwargs["message_thread_id"] = thread_id
    return bot.send_message(ADMIN_GROUP_ID, text, **kwargs)


def send_photo_to_admin_group(photo_id: str, caption: str, reply_markup=None, use_support_topic: bool = False):
    kwargs = {"caption": caption}
    if reply_markup:
        kwargs["reply_markup"] = reply_markup
    if use_support_topic:
        thread_id = get_support_thread_id()
        if thread_id:
            kwargs["message_thread_id"] = thread_id
    return bot.send_photo(ADMIN_GROUP_ID, photo_id, **kwargs)
