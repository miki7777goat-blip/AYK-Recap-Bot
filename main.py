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
# =====================================================================
# PART 3: USER COMMANDS, PLANS & PAYMENT PROOF FLOW
# =====================================================================

@bot.message_handler(commands=["start", "menu"])
def cmd_start(message: types.Message):
    if message.chat.type != "private":
        return
    u = ensure_user(message.from_user)
    if u.get("banned"):
        bot.send_message(message.chat.id, "🚫 သင့်အကောင့်ကို ပိတ်ပင်ထားပါသည်။")
        return
    if bot_data["settings"].get("maintenance") and not is_super_admin(message.from_user.id):
        bot.send_message(message.chat.id, "🛠️ စနစ်ကို ခေတ္တပြုပြင်နေပါသည်။ ခဏကြာမှ ပြန်ကြိုးစားပါ။")
        return

    text = (
        f"{em('app_icon')} <b>မင်္ဂလာပါ {message.from_user.first_name}</b> {em('gem')}\n\n"
        f"{build_plans_text()}\n\n"
        "ဝယ်ယူလိုသော Plan ကို နှိပ်ပြီး ငွေလွှဲပြေစာ (Photo) ပို့ပေးပါ။"
    )
    bot.send_message(message.chat.id, text, reply_markup=main_menu_keyboard())


@bot.message_handler(commands=["myplan"])
def cmd_myplan(message: types.Message):
    if message.chat.type != "private":
        return
    u = ensure_user(message.from_user)
    if u.get("banned"):
        return
    plan_label = u.get("plan", "free").upper()
    exp_str = format_expiry(u.get("expires_at", 0))
    bot.send_message(
        message.chat.id,
        f"👤 <b>အကောင့်အချက်အလက်</b>\n"
        f"• ID: <code>{message.from_user.id}</code>\n"
        f"• လက်ရှိ Plan: <b>{plan_label}</b>\n"
        f"• သက်တမ်းကုန်ဆုံးချိန်: <code>{exp_str}</code>"
    )


@bot.callback_query_handler(func=lambda c: c.data in ("buy_pro", "buy_vip", "my_plan", "ask_support"))
def handle_user_callbacks(call: types.CallbackQuery):
    u = ensure_user(call.from_user)
    if u.get("banned"):
        bot.answer_callback_query(call.id, "Banned.", show_alert=True)
        return

    if call.data == "my_plan":
        plan_label = u.get("plan", "free").upper()
        exp_str = format_expiry(u.get("expires_at", 0))
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            f"👤 <b>လက်ရှိ Plan:</b> <b>{plan_label}</b>\n"
            f"⏳ <b>သက်တမ်းကုန်ဆုံးချိန်:</b> <code>{exp_str}</code>"
        )
        return

    if call.data == "ask_support":
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            "💬 သိလိုသည်များ သို့မဟုတ် အခက်အခဲရှိပါက ဤ Chat ထဲတွင် စာရိုက်ပြီး တိုက်ရိုက်ပို့ပေးပါ။"
        )
        return

    selected_plan = "pro" if call.data == "buy_pro" else "vip"
    u["pending_plan"] = selected_plan
    save_data(bot_data)

    bot.answer_callback_query(call.id, f"{selected_plan.upper()} Plan ရွေးချယ်ပြီးပါပြီ")
    bot.send_message(
        call.message.chat.id,
        f"{build_plans_text(highlight_plan=selected_plan)}\n\n"
        f"✅ <b>{selected_plan.upper()} Plan</b> အတွက် ငွေလွှဲပြီးပါက <b>Screenshot ပုံ</b> ကို ယခုပို့ပေးပါ။"
    )


@bot.message_handler(content_types=["photo"], func=lambda m: m.chat.type == "private")
def handle_payment_photo(message: types.Message):
    u = ensure_user(message.from_user)
    if u.get("banned"):
        return

    plan = u.get("pending_plan", "pro")
    order_id = f"ORD{int(time.time())}{message.from_user.id % 1000}"
    photo_file_id = message.photo[-1].file_id

    admin_kb = types.InlineKeyboardMarkup(row_width=2)
    admin_kb.add(
        types.InlineKeyboardButton("✅ Approve (30d)", callback_data=f"ord_app_{order_id}"),
        types.InlineKeyboardButton("❌ Reject", callback_data=f"ord_rej_{order_id}"),
    )
    admin_kb.add(
        types.InlineKeyboardButton("🚫 Ban Spam User", callback_data=f"ord_ban_{order_id}")
    )

    caption = (
        f"🧾 <b>ငွေလွှဲပြေစာ အသစ်ရောက်ရှိသည်</b>\n"
        f"• Order ID: <code>{order_id}</code>\n"
        f"• User: {message.from_user.first_name} (<code>{message.from_user.id}</code>)\n"
        f"• Username: @{message.from_user.username or 'none'}\n"
        f"• Plan: <b>{plan.upper()}</b>\n"
        f"• Status: <b>PENDING</b>\n\n"
        "ℹ️ User ကို စာပြန်လိုလျှင် ဤ Message ကို <b>Reply</b> ၍ စာရေးပို့ပါ။"
    )

    sent_msg = bot.send_photo(
        ADMIN_GROUP_ID,
        photo_file_id,
        caption=caption,
        reply_markup=admin_kb
    )

    bot_data["orders"][order_id] = {
        "user_id": message.from_user.id,
        "plan": plan,
        "status": "pending",
        "group_msg_id": sent_msg.message_id,
        "created_at": int(time.time()),
    }
    bot_data["support_map"][str(sent_msg.message_id)] = message.from_user.id
    save_data(bot_data)

    bot.send_message(
        message.chat.id,
        f"📩 သင့်ပြေစာကို လက်ခံရရှိပါပြီ (<code>{order_id}</code>)။\n"
        "Admin များမှ စစ်ဆေးပြီး Plan ဖွင့်ပေးပါလိမ့်မယ်။"
    )

