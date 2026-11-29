import os
import re
import json
import uuid
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timezone, timedelta
import requests
import telebot
from telebot import types

# ==================== ENVIRONMENT VARIABLES ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "8909534863:AAG9F4ZwZRaT0RYovkaEKauvEtzM91-j2qk")
OWNER_ID = int(os.getenv("OWNER_ID", "8415289516"))
ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "-1004448651266"))
SUPPORT_TOPIC_ID = int(os.getenv("SUPPORT_TOPIC_ID", "99"))

WEBHOOK_URL = os.getenv(
    "WEBHOOK_URL",
    "https://aykrecaptool.lovable.app/api/public/subscription/update"
)
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "OSv2efvHvWGB6b4l6jGsr87IZvyYLhMcH5V2YHuHgvSWKpJt")
PORT = int(os.getenv("PORT", "10000"))

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ==================== DATA PERSISTENCE ====================
DATA_FILE = "bot_data.json"

DEFAULT_DATA = {
    "settings": {
        "kpay_phone": "09965376292",
        "kpay_name": "Ko Myo Min Naing",
        "wave_phone": "09780695452",
        "wave_name": "Khin Myo Nwe",
        "payment_note": "Note / Remark တွင် သင့် Telegram ID သို့မဟုတ် App Email ကို ထည့်သွင်းပေးပါ။",
        "pro_price": "3,000 Ks / 1 Month",
        "vip_price": "5,000 Ks / 1 Month",
        "ref_rate": "250 Ks / ယောက်",
        "pro_ref_target": "12 ယောက်",
        "vip_ref_target": "20 ယောက်",
        "support_username": "boostmmowner"
    },
    "notifications": {
        "welcome_msg": "👋 မင်္ဂလာပါ <b>{first_name}</b>!\n\nAYK Recap Bot မှ ကြိုဆိုပါသည်။ အောက်ပါ Menu မှတစ်ဆင့် အသုံးပြုနိုင်ပါပြီ။",
        "buy_plan_msg": "ငွေလွှဲပြီးပါက App ထဲတွင် ဖွင့်ထားသော <b>သင့်အကောင့် Email</b> ကို အောက်တွင် ရိုက်ထည့်ပေးပါ-",
        "support_prompt": "💬 Admin ထံ ဆက်သွယ်လိုသော မက်ဆေ့ခ်ျကို ရိုက်ပို့ပေးပါ။",
        "plan_update_msg": "✨ Plan Update: သင့် Plan အခြေအနေ ပြောင်းလဲသွားပါပြီ။",
        "policy_msg": (
            "📜 <b>Bot & Service Policy</b>\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "1. ငွေလွှဲပြီးပါက မှန်ကန်သော App Email နှင့် Screenshot ကို ပေးပို့ရပါမည်။\n"
            "2. ငွေလွှဲပမာဏ မလုံလောက်ခြင်း သို့မဟုတ် အချက်အလက် မှားယွင်းပါက ပြန်အမ်းခြင်း/အတည်ပြုခြင်း မပြုလုပ်နိုင်ပါ။\n"
            "3. Spam သို့မဟုတ် Fake Slip ပေးပို့ပါက Bot အသုံးပြုခွင့်ကို ပိတ်သိမ်း (Ban) ပါမည်။"
        )
    },
    "admin_config": {
        "global_permissions": {
            "can_approve": True,
            "can_reject": True,
            "can_reply_support": True
        },
        "admins": {}  # { str(admin_id): {"name": ..., "can_approve": True, "can_reject": True, "can_reply_support": True} }
    },
    "known_users": {},   # { str(user_id): {"name": ..., "username": ..., "last_seen": ...} }
    "banned_users": [],  # [ int(user_id), ... ]
    "referrals": {}      # { str(user_id): str(referrer_id) }
}

def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                admin_cfg = data.get("admin_config", {})
                return {
                    "settings": {**DEFAULT_DATA["settings"], **data.get("settings", {})},
                    "notifications": {**DEFAULT_DATA["notifications"], **data.get("notifications", {})},
                    "admin_config": {
                        "global_permissions": {
                            **DEFAULT_DATA["admin_config"]["global_permissions"],
                            **admin_cfg.get("global_permissions", {})
                        },
                        "admins": admin_cfg.get("admins", {})
                    },
                    "known_users": data.get("known_users", {}),
                    "banned_users": [int(x) for x in data.get("banned_users", [])],
                    "referrals": data.get("referrals", {})
                }
        except Exception:
            return json.loads(json.dumps(DEFAULT_DATA))
    return json.loads(json.dumps(DEFAULT_DATA))

def save_data(data):
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error saving data: {e}")

bot_data = load_data()
user_states = {}      # { user_id: {"step": ..., ...} }
pending_requests = {} # { req_id: {"user_id": ..., "email": ..., "name": ..., "username": ...} }
support_threads = {}  # { group_msg_id: user_id }

def track_user(user):
    if not user:
        return
    uid_str = str(user.id)
    bot_data["known_users"][uid_str] = {
        "name": user.full_name or user.first_name or "Unknown",
        "username": user.username or "",
        "last_seen": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    }
    save_data(bot_data)

def is_banned(user_id: int) -> bool:
    return int(user_id) in bot_data.get("banned_users", [])

def is_admin_user(user_id: int) -> bool:
    if int(user_id) == OWNER_ID:
        return True
    return str(user_id) in bot_data.get("admin_config", {}).get("admins", {})

def has_admin_perm(user_id: int, perm_key: str) -> bool:
    if int(user_id) == OWNER_ID:
        return True
    uid_str = str(user_id)
    admins = bot_data.get("admin_config", {}).get("admins", {})
    global_perms = bot_data.get("admin_config", {}).get("global_permissions", {})
    if not global_perms.get(perm_key, True):
        return False
    if uid_str in admins:
        return bool(admins[uid_str].get(perm_key, True))
    # If message is sent in ADMIN_GROUP_ID by someone not explicitly listed, fall back to global permission
    return bool(global_perms.get(perm_key, True))

# ==================== WEBHOOK INTEGRATION ====================
def call_subscription_webhook(email: str, plan: str, duration_days: int = 30):
    """App Backend သို့ Webhook ပို့၍ Plan ဖွင့်ပေးခြင်း"""
    if not WEBHOOK_SECRET:
        return {"success": False, "error": "WEBHOOK_SECRET is not configured"}

    headers = {
        "Content-Type": "application/json",
        "X-Webhook-Secret": WEBHOOK_SECRET,
    }
    now_utc = datetime.now(timezone.utc)
    approval_time = now_utc.isoformat()
    calculated_expiry = (now_utc + timedelta(days=duration_days)).isoformat()

    payload = {
        "email": email.strip().lower(),
        "plan": plan.upper(),
        "status": "ACTIVE",
        "startDate": approval_time,
        "durationDays": duration_days
    }

    try:
        res = requests.post(WEBHOOK_URL, headers=headers, json=payload, timeout=20)
        data = res.json() if res.content else {}
        if res.status_code == 200 and data.get("ok", True):
            expiry = data.get("expiryDate") or data.get("expiresAt") or calculated_expiry
            return {"success": True, "data": data, "expiry": expiry}
        return {"success": False, "error": data.get("error", f"HTTP {res.status_code}")}
    except Exception as e:
        return {"success": False, "error": str(e)}

# ==================== KEYBOARDS ====================
def main_menu_keyboard(user_id: int):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("👤 Profile"),
        types.KeyboardButton("💎 Buy Plan"),
        types.KeyboardButton("👥 Referral"),
        types.KeyboardButton("💬 Chat with Admin"),
        types.KeyboardButton("📜 Policy")
    )
    if user_id == OWNER_ID:
        markup.add(types.KeyboardButton("⚙️ Owner Menu"))
    return markup
