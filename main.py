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

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or "0")

ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "0") or "0")
OWNER_TOPIC_ID = int(os.getenv("OWNER_TOPIC_ID", "0") or "0")
ADMIN_CHAT_ID = int(os.getenv("ADMIN_CHAT_ID", "0") or "0")

WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip()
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

NOTIFICATION_LABELS = {
    "welcome_msg": "Welcome Message",
    "buy_plan_msg": "Buy Plan Message",
    "support_prompt": "Support / Admin Chat Prompt",
    "plan_update_msg": "Plan Update Message",
    "policy_msg": "Policy Message",
    "slip_submitted_msg": "Slip Submitted Confirmation",
    "slip_approved_msg": "Slip Approved Notice",
    "slip_rejected_msg": "Slip Rejected Notice",
    "slip_low_msg": "Insufficient Amount Notice",
    "banned_msg": "Banned User Notice",
}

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
        "support_username": "boostmmowner",
    },
    "notifications": {
        "welcome_msg": "🎉 မင်္ဂလာပါ {full_name}!\nAYK Recap Bot မှ ကြိုဆိုပါသည်။",
        "buy_plan_msg": "🛒 ဝယ်ယူလိုသော Plan ကို ရွေးချယ်ပါ။",
        "support_prompt": "မေးလိုသည်များ (စာ/ပုံ/ဗီဒီယို/ဖိုင်/media) ကို ဤ Chat ထဲတွင် ပို့ပါ။",
        "plan_update_msg": "🔄 သင့် Plan ကို <b>{plan}</b> သို့ ပြောင်းလဲသတ်မှတ်လိုက်ပါပြီ။",
        "policy_msg": "📜 ဝန်ဆောင်မှု စည်းမျဉ်းစည်းကမ်းများကို လိုက်နာပါ။",
        "slip_submitted_msg": "✅ ငွေလွှဲ Screenshot ကို Admin ထံ ပို့ပြီးပါပြီ။ အတည်ပြုချက်ကို စောင့်ဆိုင်းပေးပါ။",
        "slip_approved_msg": "🎉 သင့် <b>{plan}</b> Plan ကို Admin မှ အတည်ပြုပေးလိုက်ပါပြီ။",
        "slip_rejected_msg": "❌ သင့် <b>{plan}</b> Plan ငွေလွှဲ Slip ကို Admin မှ ပယ်ချလိုက်ပါသည်။ ပြန်လည်စစ်ဆေးပြီး ထပ်ပို့ပေးပါ။",
        "slip_low_msg": "⚠️ သင်ပေးပို့သော <b>{plan}</b> Plan ငွေလွှဲပမာဏမှာ <b>မလုံလောက်ပါ</b>။ လိုအပ်သော ငွေပမာဏအတိုင်း ထပ်မံပေးပို့ပါ။",
        "banned_msg": "🚫 သင့်အကောင့်ကို ပိတ်ပင်ထားပါသည်။",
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
    "owner_case_map": {},
}

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is missing!")
