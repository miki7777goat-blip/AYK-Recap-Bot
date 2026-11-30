import os
import json
import time
import logging
from flask import Flask, request
import telebot
from telebot import types

# =====================================================================
# PART 1: CONFIG, EMOJI SETTINGS & DATA PERSISTENCE (bot_data.json)
# =====================================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "")  # e.g. https://your-domain.com/webhook
PORT = int(os.getenv("PORT", 8080))
DATA_FILE = os.getenv("DATA_FILE", "bot_data.json")

# Super Admin IDs (comma-separated in ENV or edit list directly)
RAW_SUPER_ADMINS = os.getenv("SUPER_ADMIN_IDS", "")
SUPER_ADMIN_IDS = [
    int(x.strip()) for x in RAW_SUPER_ADMINS.split(",") if x.strip().isdigit()
]
if not SUPER_ADMIN_IDS:
    SUPER_ADMIN_IDS = [123456789]  # <-- သင့် Telegram User ID ကို ထည့်ပါ

# Admin Group Chat ID (negative integer, e.g. -1001234567890)
ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "-1001234567890"))

# Custom Emoji toggle:
# True  -> <tg-emoji emoji-id="...">...</tg-emoji> သုံးမည် (Telegram Premium / Custom Emoji ID ရှိလျှင်)
# False -> ပုံမှန် Emoji (Unicode) တိုက်ရိုက်သုံးမည် (ဘယ်သူမဆို မြင်ရသည်)
USE_CUSTOM_EMOJI = False

CUSTOM_EMOJI_IDS = {
    "kpay": "",      # <-- WavePay/KPay Pack မှ ရသော custom_emoji_id ထည့်ရန်
    "wave": "",      # <-- WavePay 3D Emoji custom_emoji_id ထည့်ရန်
    "pro": "",       # <-- Pro Plan custom_emoji_id ထည့်ရန်
    "vip": "",       # <-- VIP Plan custom_emoji_id ထည့်ရန်
    "gem": "",       # <-- Gem/Brand custom_emoji_id ထည့်ရန်
    "app_icon": "",  # <-- App Icon custom_emoji_id ထည့်ရန်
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
    """Return HTML custom emoji tag if enabled & ID set, otherwise normal emoji."""
    fallback = NORMAL_EMOJIS.get(key, "✨")
    emoji_id = CUSTOM_EMOJI_IDS.get(key, "").strip()
    if USE_CUSTOM_EMOJI and emoji_id:
        return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'
    return fallback


# Emoji Pack names for /getemojis inspection
EMOJI_PACKS = [
    # "YourPackName_by_YourBot",
]

DEFAULT_DATA = {
    "settings": {
        "pro_price": "10,000 MMK / လ",
        "vip_price": "25,000 MMK / လ",
        "kpay_phone": "09xxxxxxxxx",
        "kpay_name": "Account Name",
        "wave_phone": "09xxxxxxxxx",
        "wave_name": "Account Name",
        "payment_note": "ငွေလွှဲပြီး Screenshot ကို Bot ထဲသို့ တိုက်ရိုက်ပို့ပေးပါ။",
        "maintenance": False,
    },
    "users": {},         # str(user_id): {"name": ..., "username": ..., "plan": "free"|"pro"|"vip", "expires_at": int, "banned": bool}
    "admins": {},        # str(user_id): {"can_approve": bool, "can_reject": bool, "can_reply_support": bool, "can_ban_spam": bool}
    "orders": {},        # order_id: {"user_id": int, "plan": "pro"|"vip", "status": "pending"|"approved"|"rejected", "group_msg_id": int, "created_at": int}
    "support_map": {},   # str(group_msg_id): user_id
}


def load_data() -> dict:
    if not os.path.exists(DATA_FILE):
        save_data(DEFAULT_DATA)
        return json.loads(json.dumps(DEFAULT_DATA))
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
    except Exception as e:
        logger.error(f"Failed to load {DATA_FILE}: {e}")
        return json.loads(json.dumps(DEFAULT_DATA))

    merged = json.loads(json.dumps(DEFAULT_DATA))
    for k, v in loaded.items():
        if isinstance(v, dict) and k in merged and isinstance(merged[k], dict):
            merged[k].update(v)
        else:
            merged[k] = v
    return merged


def save_data(data: dict) -> None:
    tmp_path = f"{DATA_FILE}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, DATA_FILE)


bot_data = load_data()
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
app = Flask(__name__)
# =====================================================================
# PART 2: HELPER FUNCTIONS & GRANULAR ADMIN PERMISSIONS
# =====================================================================

def ensure_user(user: types.User) -> dict:
    uid = str(user.id)
    now = int(time.time())
    if uid not in bot_data["users"]:
        bot_data["users"][uid] = {
            "name": user.first_name or "User",
            "username": user.username or "",
            "plan": "free",
            "expires_at": 0,
            "banned": False,
            "joined_at": now,
        }
        save_data(bot_data)
    else:
        u = bot_data["users"][uid]
        u["name"] = user.first_name or u.get("name", "User")
        u["username"] = user.username or u.get("username", "")
        if u.get("plan") in ("pro", "vip") and u.get("expires_at", 0) > 0 and now > u["expires_at"]:
            u["plan"] = "free"
            u["expires_at"] = 0
            save_data(bot_data)
    return bot_data["users"][uid]


def is_super_admin(user_id: int) -> bool:
    return user_id in SUPER_ADMIN_IDS


def get_admin_perms(user_id: int) -> dict:
    if is_super_admin(user_id):
        return {
            "can_approve": True,
            "can_reject": True,
            "can_reply_support": True,
            "can_ban_spam": True,
        }
    return bot_data["admins"].get(str(user_id), {
        "can_approve": False,
        "can_reject": False,
        "can_reply_support": False,
        "can_ban_spam": False,
    })


def has_perm(user_id: int, perm_name: str) -> bool:
    return bool(get_admin_perms(user_id).get(perm_name, False))


def format_expiry(ts: int) -> str:
    if not ts:
        return "—"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def build_plans_text(highlight_plan: str = "") -> str:
    st = bot_data["settings"]
    pro_tag = " <b>[ရွေးချယ်ထားသည်]</b>" if highlight_plan == "pro" else ""
    vip_tag = " <b>[ရွေးချယ်ထားသည်]</b>" if highlight_plan == "vip" else ""
    return (
        f"{em('gem')} <b>Plan များ ဝယ်ယူရန် ငွေလွှဲအကောင့်များ</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{em('pro')} <b>Pro Plan:</b> {st['pro_price']}{pro_tag}\n"
        f"{em('vip')} <b>VIP Plan:</b> {st['vip_price']}{vip_tag}\n\n"
        f"{em('kpay')} <b>KPay:</b>\n"
        f"• နံပါတ်: <code>{st['kpay_phone']}</code>\n"
        f"• အမည်: {st['kpay_name']}\n\n"
        f"{em('wave')} <b>WavePay:</b>\n"
        f"• နံပါတ်: <code>{st['wave_phone']}</code>\n"
        f"• အမည်: {st['wave_name']}\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"ℹ️ {st['payment_note']}"
    )


def main_menu_keyboard() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f"{NORMAL_EMOJIS['pro']} ဝယ်ယူမည် - Pro", callback_data="buy_pro"),
        types.InlineKeyboardButton(f"{NORMAL_EMOJIS['vip']} ဝယ်ယူမည် - VIP", callback_data="buy_vip"),
    )
    kb.add(
        types.InlineKeyboardButton("👤 ကျွန်ုပ်၏ Plan", callback_data="my_plan"),
        types.InlineKeyboardButton("💬 Support / မေးရန်", callback_data="ask_support"),
    )
    return kb
