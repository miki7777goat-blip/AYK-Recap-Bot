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

# =====================================================================
# PART 4: ADMIN GROUP CONTROLS, GRANULAR PERMISSIONS & SUPPORT REPLY
# =====================================================================

@bot.callback_query_handler(func=lambda c: c.data.startswith(("ord_app_", "ord_rej_", "ord_ban_")))
def handle_admin_order_actions(call: types.CallbackQuery):
    actor_id = call.from_user.id
    parts = call.data.split("_", 2)
    action = parts[1]   # app | rej | ban
    order_id = parts[2]

    order = bot_data["orders"].get(order_id)
    if not order:
        bot.answer_callback_query(call.id, "Order မတွေ့ပါ။", show_alert=True)
        return

    if action == "app":
        if not has_perm(actor_id, "can_approve"):
            bot.answer_callback_query(call.id, "❌ Approve လုပ်ပိုင်ခွင့် (can_approve) မရှိပါ။", show_alert=True)
            return
        if order["status"] != "pending":
            bot.answer_callback_query(call.id, f"ဤ Order ကို {order['status']} လုပ်ပြီးသား ဖြစ်ပါသည်။", show_alert=True)
            return

        uid_str = str(order["user_id"])
        u = bot_data["users"].setdefault(uid_str, {
            "name": "User", "username": "", "plan": "free", "expires_at": 0, "banned": False
        })
        now = int(time.time())
        base_ts = u["expires_at"] if u.get("expires_at", 0) > now else now
        new_exp = base_ts + 30 * 86400

        u["plan"] = order["plan"]
        u["expires_at"] = new_exp
        order["status"] = "approved"
        save_data(bot_data)

        try:
            bot.send_message(
                order["user_id"],
                f"🎉 <b>ဂုဏ်ယူပါသည်!</b>\n"
                f"သင့်ရဲ့ <b>{order['plan'].upper()} Plan</b> ကို အတည်ပြုပေးပြီးပါပြီ။\n"
                f"• Order ID: <code>{order_id}</code>\n"
                f"• သက်တမ်းကုန်ဆုံးချိန်: <code>{format_expiry(new_exp)}</code>"
            )
        except Exception as e:
            logger.warning(f"Could not notify user {order['user_id']}: {e}")

        updated_cap = (
            f"{call.message.caption}\n\n"
            f"✅ <b>APPROVED</b> by {call.from_user.first_name} (<code>{actor_id}</code>)"
        )
        bot.edit_message_caption(caption=updated_cap, chat_id=call.message.chat.id, message_id=call.message.message_id)
        bot.answer_callback_query(call.id, "Approved & Plan Activated!")

    elif action == "rej":
        if not has_perm(actor_id, "can_reject"):
            bot.answer_callback_query(call.id, "❌ Reject လုပ်ပိုင်ခွင့် (can_reject) မရှိပါ။", show_alert=True)
            return
        if order["status"] != "pending":
            bot.answer_callback_query(call.id, f"ဤ Order ကို {order['status']} လုပ်ပြီးသား ဖြစ်ပါသည်။", show_alert=True)
            return

        order["status"] = "rejected"
        save_data(bot_data)

        try:
            bot.send_message(
                order["user_id"],
                f"❌ <b>ငွေလွှဲပြေစာ ပယ်ချခံရပါသည်</b>\n"
                f"Order ID: <code>{order_id}</code> — အချက်အလက် ထပ်မံစစ်ဆေးပြီး ပြန်လည်ပို့ပေးပါ။"
            )
        except Exception as e:
            logger.warning(f"Could not notify user {order['user_id']}: {e}")

        updated_cap = (
            f"{call.message.caption}\n\n"
            f"❌ <b>REJECTED</b> by {call.from_user.first_name} (<code>{actor_id}</code>)"
        )
        bot.edit_message_caption(caption=updated_cap, chat_id=call.message.chat.id, message_id=call.message.message_id)
        bot.answer_callback_query(call.id, "Rejected!")

    elif action == "ban":
        if not has_perm(actor_id, "can_ban_spam"):
            bot.answer_callback_query(call.id, "❌ Ban လုပ်ပိုင်ခွင့် (can_ban_spam) မရှိပါ။", show_alert=True)
            return

        uid_str = str(order["user_id"])
        u = bot_data["users"].setdefault(uid_str, {
            "name": "User", "username": "", "plan": "free", "expires_at": 0, "banned": False
        })
        u["banned"] = True
        order["status"] = "banned"
        save_data(bot_data)

        updated_cap = (
            f"{call.message.caption}\n\n"
            f"🚫 <b>BANNED (SPAM)</b> by {call.from_user.first_name} (<code>{actor_id}</code>)"
        )
        bot.edit_message_caption(caption=updated_cap, chat_id=call.message.chat.id, message_id=call.message.message_id)
        bot.answer_callback_query(call.id, "User banned for spam!")


@bot.message_handler(
    func=lambda m: m.chat.id == ADMIN_GROUP_ID and m.reply_to_message is not None,
    content_types=["text", "photo"]
)
def handle_admin_group_reply(message: types.Message):
    actor_id = message.from_user.id
    if not has_perm(actor_id, "can_reply_support"):
        bot.reply_to(message, "❌ Support စာပြန်ပိုင်ခွင့် (can_reply_support) မရှိပါ။")
        return

    replied_id = str(message.reply_to_message.message_id)
    target_user_id = bot_data["support_map"].get(replied_id)
    if not target_user_id:
        return

    try:
        if message.content_type == "text":
            bot.send_message(
                target_user_id,
                f"💬 <b>Admin မှ ပြန်ကြားချက်:</b>\n{message.text}"
            )
        elif message.content_type == "photo":
            bot.send_photo(
                target_user_id,
                message.photo[-1].file_id,
                caption=f"💬 <b>Admin မှ ပြန်ကြားချက်:</b>\n{message.caption or ''}"
            )
        bot.reply_to(message, "✅ User ထံသို့ ပို့ပြီးပါပြီ။")
    except Exception as e:
        bot.reply_to(message, f"⚠️ User ထံ ပို့မရပါ: {e}")


# Super Admin commands for managing granular permissions & general support messages
@bot.message_handler(commands=["setperm"])
def cmd_setperm(message: types.Message):
    if not is_super_admin(message.from_user.id):
        bot.reply_to(message, "❌ Super Admin သာ အသုံးပြုနိုင်ပါသည်။")
        return
    # Usage: /setperm <user_id> <perm_name> <on|off>
    # perm_name: can_approve | can_reject | can_reply_support | can_ban_spam
    args = message.text.split()
    if len(args) != 4 or not args[1].isdigit():
        bot.reply_to(
            message,
            "အသုံးပြုပုံ:\n<code>/setperm USER_ID can_approve|can_reject|can_reply_support|can_ban_spam on|off</code>"
        )
        return

    target_uid = args[1]
    perm_name = args[2]
    state_str = args[3].lower()

    valid_perms = ("can_approve", "can_reject", "can_reply_support", "can_ban_spam")
    if perm_name not in valid_perms or state_str not in ("on", "off"):
        bot.reply_to(message, "❌ Permission အမည် သို့မဟုတ် on/off မှားယွင်းနေပါသည်။")
        return

    perms = bot_data["admins"].setdefault(target_uid, {
        "can_approve": False,
        "can_reject": False,
        "can_reply_support": False,
        "can_ban_spam": False,
    })
    perms[perm_name] = (state_str == "on")
    save_data(bot_data)

    bot.reply_to(
        message,
        f"✅ Admin <code>{target_uid}</code> အတွက် <code>{perm_name}</code> = <b>{state_str.upper()}</b> သတ်မှတ်ပြီးပါပြီ။"
    )


@bot.message_handler(commands=["perms"])
def cmd_perms(message: types.Message):
    if not is_super_admin(message.from_user.id):
        return
    if not bot_data["admins"]:
        bot.reply_to(message, "Admin permission list လွတ်နေပါသည်။")
        return
    lines = ["🛡️ <b>Admin Permissions List</b>"]
    for uid, p in bot_data["admins"].items():
        lines.append(
            f"\n• ID: <code>{uid}</code>\n"
            f"  approve={p.get('can_approve')} | reject={p.get('can_reject')}\n"
            f"  reply={p.get('can_reply_support')} | ban_spam={p.get('can_ban_spam')}"
        )
    bot.reply_to(message, "\n".join(lines))


@bot.message_handler(commands=["getemojis"])
def cmd_getemojis(message: types.Message):
    if not is_super_admin(message.from_user.id):
        return
    if not EMOJI_PACKS:
        bot.reply_to(message, "ℹ️ <code>EMOJI_PACKS</code> list ထဲတွင် Pack Name ထည့်သွင်းရန် လိုအပ်ပါသည်။")
        return
    out_lines = ["🎨 <b>Custom Emoji IDs</b>"]
    for pack_name in EMOJI_PACKS:
        try:
            sticker_set = bot.get_sticker_set(pack_name)
            out_lines.append(f"\n📦 <b>{pack_name}</b>")
            for st in sticker_set.stickers:
                out_lines.append(f"• {st.emoji or '▫️'} <code>{st.custom_emoji_id}</code>")
        except Exception as e:
            out_lines.append(f"\n⚠️ <b>{pack_name}</b>: {e}")
    bot.reply_to(message, "\n".join(out_lines))


@bot.message_handler(content_types=["text"], func=lambda m: m.chat.type == "private" and not m.text.startswith("/"))
def handle_user_support_text(message: types.Message):
    u = ensure_user(message.from_user)
    if u.get("banned"):
        return
    if bot_data["settings"].get("maintenance") and not is_super_admin(message.from_user.id):
        return

    fwd = bot.send_message(
        ADMIN_GROUP_ID,
        f"💬 <b>Support Message</b>\n"
        f"• From: {message.from_user.first_name} (<code>{message.from_user.id}</code>)\n"
        f"• Message: {message.text}\n\n"
        "Reply ၍ ပြန်စာရေးပို့နိုင်ပါသည်။"
    )
    bot_data["support_map"][str(fwd.message_id)] = message.from_user.id
    save_data(bot_data)
    bot.send_message(message.chat.id, "✅ သင့်စာကို Support အဖွဲ့ထံ ပို့ပေးပြီးပါပြီ။")
# =====================================================================
# PART 5: FLASK WEBHOOK SERVER & ENTRYPOINT
# =====================================================================

@app.route("/", methods=["GET"])
def index():
    return "Bot Webhook Server is running.", 200


@app.route("/webhook", methods=["POST"])
def telegram_webhook():
    if request.headers.get("content-type") == "application/json":
        json_string = request.get_data().decode("utf-8")
        update = telebot.types.Update.de_json(json_string)
        bot.process_new_updates([update])
        return "", 200
    return "Invalid content type", 403


def setup_webhook_and_run():
    if WEBHOOK_URL:
        try:
            bot.remove_webhook()
            time.sleep(0.5)
            bot.set_webhook(url=WEBHOOK_URL)
            logger.info(f"Webhook set to: {WEBHOOK_URL}")
        except Exception as e:
            logger.error(f"Webhook setup error: {e}")
    else:
        logger.warning("WEBHOOK_URL not set; Flask server starting without setting remote webhook.")

    app.run(host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    setup_webhook_and_run()
