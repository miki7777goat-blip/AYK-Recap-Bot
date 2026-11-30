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
        "buy_plan_msg": "ဝယ်ယူလိုသော Plan ကို အောက်ပါခလုတ်မှ ရွေးချယ်ပြီး ငွေလွှဲပေးပါ-",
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
            "can_ban_spam": True,
            "can_reply_support": True
        },
        "admins": {}
    },
    "known_users": {},
    "banned_users": [],
    "referrals": {}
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
user_states = {}
pending_requests = {}
support_threads = {}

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

def select_plan_inline_keyboard():
    st = bot_data["settings"]
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(f"👑 Buy PRO Plan ({st.get('pro_price')})", callback_data="select_plan_PRO"),
        types.InlineKeyboardButton(f"⚡ Buy VIP Plan ({st.get('vip_price')})", callback_data="select_plan_VIP"),
        types.InlineKeyboardButton("❌ Cancel", callback_data="select_plan_CANCEL")
    )
    return markup

def owner_inline_keyboard():
    st = bot_data["settings"]
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("💳 Edit KPay", callback_data="owner_set_kpay"),
        types.InlineKeyboardButton("🌊 Edit Wave", callback_data="owner_set_wave"),
        types.InlineKeyboardButton("📝 Edit Pay Note", callback_data="owner_set_payment_note"),
        types.InlineKeyboardButton("💰 Edit Pro Price", callback_data="owner_set_pro_price"),
        types.InlineKeyboardButton("👑 Edit VIP Price", callback_data="owner_set_vip_price"),
        types.InlineKeyboardButton(f"🎯 Ref Rate ({st.get('ref_rate')})", callback_data="owner_set_ref_rate"),
        types.InlineKeyboardButton(f"🏆 Pro/VIP Ref ({st.get('pro_ref_target')}/{st.get('vip_ref_target')})", callback_data="owner_set_ref_targets"),
        types.InlineKeyboardButton("👥 User Control", callback_data="uc_menu"),
        types.InlineKeyboardButton("🔔 Notification Mgmt", callback_data="notif_menu"),
        types.InlineKeyboardButton("🛡️ Admin Control", callback_data="adm_menu"),
        types.InlineKeyboardButton("📢 Send Broadcast", callback_data="owner_broadcast"),
        types.InlineKeyboardButton("📞 Edit Support", callback_data="owner_set_support"),
        types.InlineKeyboardButton("📋 View Settings", callback_data="owner_view_settings"),
        types.InlineKeyboardButton("🏠 Main Menu", callback_data="owner_main_menu")
    )
    return markup

def notification_mgmt_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("👋 Edit Welcome Msg", callback_data="notif_edit_welcome_msg"),
        types.InlineKeyboardButton("💎 Edit Buy Plan Msg", callback_data="notif_edit_buy_plan_msg"),
        types.InlineKeyboardButton("📝 Edit KPay/Wave Note", callback_data="notif_edit_payment_note"),
        types.InlineKeyboardButton("💬 Edit Support Prompt", callback_data="notif_edit_support_prompt"),
        types.InlineKeyboardButton("✨ Edit Plan Update Msg", callback_data="notif_edit_plan_update_msg"),
        types.InlineKeyboardButton("📜 Edit Policy Msg", callback_data="notif_edit_policy_msg"),
        types.InlineKeyboardButton("⬅️ Back to Owner Panel", callback_data="owner_back_main")
    )
    return markup

def user_control_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🔍 Lookup User ID", callback_data="uc_lookup"),
        types.InlineKeyboardButton("🚫 Ban User ID", callback_data="uc_ban"),
        types.InlineKeyboardButton("✅ Unban User ID", callback_data="uc_unban"),
        types.InlineKeyboardButton("📋 Banned List", callback_data="uc_banned_list"),
        types.InlineKeyboardButton("⬅️ Back to Owner Panel", callback_data="owner_back_main")
    )
    return markup

def admin_control_keyboard():
    g = bot_data["admin_config"]["global_permissions"]
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("➕ Add Admin", callback_data="adm_add"),
        types.InlineKeyboardButton("➖ Remove Admin", callback_data="adm_remove"),
        types.InlineKeyboardButton(
            f"🌐 All Admins Approve: {'✅ ON' if g.get('can_approve') else '❌ OFF'}",
            callback_data="adm_toggle_global_can_approve"
        ),
        types.InlineKeyboardButton(
            f"🌐 All Admins Reject: {'✅ ON' if g.get('can_reject') else '❌ OFF'}",
            callback_data="adm_toggle_global_can_reject"
        ),
        types.InlineKeyboardButton(
            f"🌐 All Admins Spam/Ban: {'✅ ON' if g.get('can_ban_spam', True) else '❌ OFF'}",
            callback_data="adm_toggle_global_can_ban_spam"
        ),
        types.InlineKeyboardButton(
            f"🌐 All Admins Support Reply: {'✅ ON' if g.get('can_reply_support') else '❌ OFF'}",
            callback_data="adm_toggle_global_can_reply_support"
        ),
        types.InlineKeyboardButton("👤 Individual Admin Perms", callback_data="adm_list_perms"),
        types.InlineKeyboardButton("⬅️ Back to Owner Panel", callback_data="owner_back_main")
    )
    return markup

def single_admin_perm_keyboard(admin_id_str: str):
    adm = bot_data["admin_config"]["admins"].get(admin_id_str, {})
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(
            f"Approve: {'✅ Allowed' if adm.get('can_approve', True) else '❌ Denied'}",
            callback_data=f"adm_setperm_{admin_id_str}_can_approve"
        ),
        types.InlineKeyboardButton(
            f"Reject: {'✅ Allowed' if adm.get('can_reject', True) else '❌ Denied'}",
            callback_data=f"adm_setperm_{admin_id_str}_can_reject"
        ),
        types.InlineKeyboardButton(
            f"Spam/Ban: {'✅ Allowed' if adm.get('can_ban_spam', True) else '❌ Denied'}",
            callback_data=f"adm_setperm_{admin_id_str}_can_ban_spam"
        ),
        types.InlineKeyboardButton(
            f"Support Reply: {'✅ Allowed' if adm.get('can_reply_support', True) else '❌ Denied'}",
            callback_data=f"adm_setperm_{admin_id_str}_can_reply_support"
        ),
        types.InlineKeyboardButton("⬅️ Back to Admin Control", callback_data="adm_menu")
    )
    return markup

def build_owner_panel_text():
    st = bot_data["settings"]
    known_count = len(bot_data.get("known_users", {}))
    banned_count = len(bot_data.get("banned_users", []))
    admin_count = len(bot_data.get("admin_config", {}).get("admins", {}))
    return (
        "⚙️ <b>Owner Control Panel</b>\n"
        "━━━━━━━━━━━━━━━━━━━\n"
        f"• KPay: <code>{st.get('kpay_phone')}</code> ({st.get('kpay_name')})\n"
        f"• Wave: <code>{st.get('wave_phone')}</code> ({st.get('wave_name')})\n"
        f"• Pay Note: {st.get('payment_note')}\n"
        f"• Pro Price: {st.get('pro_price')}\n"
        f"• VIP Price: {st.get('vip_price')}\n"
        f"• Ref Rate: {st.get('ref_rate')}\n"
        f"• Pro Ref Target: {st.get('pro_ref_target')} | VIP Ref Target: {st.get('vip_ref_target')}\n"
        f"• Support: @{st.get('support_username')}\n"
        "━━━━━━━━━━━━━━━━━━━\n"
        f"👥 Users: <b>{known_count}</b> | 🚫 Banned: <b>{banned_count}</b> | 🛡️ Admins: <b>{admin_count}</b>"
    )

def build_notification_summary():
    nf = bot_data["notifications"]
    st = bot_data["settings"]
    return (
        "🔔 <b>Notification Management</b>\n"
        "━━━━━━━━━━━━━━━━━━━\n"
        f"<b>1. Welcome Msg:</b>\n{nf.get('welcome_msg')}\n\n"
        f"<b>2. Buy Plan Msg:</b>\n{nf.get('buy_plan_msg')}\n\n"
        f"<b>3. KPay/Wave Note:</b>\n{st.get('payment_note')}\n\n"
        f"<b>4. Support Prompt:</b>\n{nf.get('support_prompt')}\n\n"
        f"<b>5. Plan Update Msg:</b>\n{nf.get('plan_update_msg')}\n\n"
        f"<b>6. Policy Msg:</b>\n{nf.get('policy_msg')}\n\n"
        "ပြင်ဆင်လိုသော မက်ဆေ့ခ်ျကို ရွေးချယ်ပါ-"
    )

def build_admin_control_text():
    admins = bot_data["admin_config"].get("admins", {})
    g = bot_data["admin_config"].get("global_permissions", {})
    lines = [
        "🛡️ <b>Admin Control Panel</b>",
        "━━━━━━━━━━━━━━━━━━━",
        "🌐 <b>Global Permissions:</b>",
        f"• Approve: {'✅ ON' if g.get('can_approve') else '❌ OFF'}",
        f"• Reject: {'✅ ON' if g.get('can_reject') else '❌ OFF'}",
        f"• Spam/Ban: {'✅ ON' if g.get('can_ban_spam', True) else '❌ OFF'}",
        f"• Support Reply: {'✅ ON' if g.get('can_reply_support') else '❌ OFF'}",
        "",
        f"👮 <b>Assigned Admins ({len(admins)}):</b>"
    ]
    if not admins:
        lines.append("• Admin သီးသန့် ထည့်သွင်းထားခြင်း မရှိသေးပါ။")
    else:
        for aid, info in admins.items():
            a_app = "✅" if info.get("can_approve", True) else "❌"
            a_rej = "✅" if info.get("can_reject", True) else "❌"
            a_ban = "✅" if info.get("can_ban_spam", True) else "❌"
            a_rep = "✅" if info.get("can_reply_support", True) else "❌"
            lines.append(
                f"• <code>{aid}</code> ({info.get('name', 'Admin')})\n"
                f"   └ App:{a_app} | Rej:{a_rej} | Ban:{a_ban} | Reply:{a_rep}"
            )
    return "\n".join(lines)
# ==================== BOT HANDLERS ====================
@bot.message_handler(commands=['cancel'])
def handle_cancel(message):
    user_states.pop(message.from_user.id, None)
    bot.reply_to(
        message,
        "✅ လက်ရှိလုပ်ဆောင်ချက်ကို ပယ်ဖျက်လိုက်ပါပြီ။",
        reply_markup=main_menu_keyboard(message.from_user.id)
    )

@bot.message_handler(commands=['start'])
def handle_start(message):
    user_id = message.from_user.id
    if is_banned(user_id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return

    track_user(message.from_user)

    args = message.text.split()
    if len(args) > 1 and args[1].startswith("ref_"):
        referrer = args[1].replace("ref_", "")
        if str(user_id) not in bot_data["referrals"] and referrer != str(user_id):
            bot_data["referrals"][str(user_id)] = referrer
            save_data(bot_data)

    template = bot_data["notifications"].get("welcome_msg", DEFAULT_DATA["notifications"]["welcome_msg"])
    try:
        welcome_text = template.format(
            first_name=message.from_user.first_name or "",
            full_name=message.from_user.full_name or "",
            username=message.from_user.username or "none",
            user_id=user_id
        )
    except Exception:
        welcome_text = template

    bot.send_message(message.chat.id, welcome_text, reply_markup=main_menu_keyboard(user_id))

@bot.message_handler(func=lambda msg: msg.chat.type == "private" and msg.text == "📜 Policy")
def handle_policy(message):
    if is_banned(message.from_user.id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return
    track_user(message.from_user)
    policy_txt = bot_data["notifications"].get("policy_msg", DEFAULT_DATA["notifications"]["policy_msg"])
    bot.send_message(message.chat.id, policy_txt)

@bot.message_handler(func=lambda msg: msg.chat.type == "private" and msg.text == "👤 Profile")
def handle_profile(message):
    if is_banned(message.from_user.id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return
    track_user(message.from_user)
    uid = message.from_user.id
    ref_count = sum(1 for r in bot_data.get("referrals", {}).values() if str(r) == str(uid))
    txt = (
        f"👤 <b>သင့် Profile အချက်အလက်</b>\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"• Telegram ID: <code>{uid}</code>\n"
        f"• Name: {message.from_user.full_name}\n"
        f"• Username: @{message.from_user.username or 'မရှိပါ'}\n"
        f"• Referrals: <b>{ref_count}</b> ယောက်\n\n"
        f"<i>မှတ်ချက် - Web App ပေါ်တွင် Plan အခြေအနေကို စစ်ဆေးနိုင်ပါသည်။</i>"
    )
    bot.send_message(message.chat.id, txt)

@bot.message_handler(func=lambda msg: msg.chat.type == "private" and msg.text in ("💬 Chat with Admin", "💬 Support"))
def handle_chat_with_admin(message):
    user_id = message.from_user.id
    if is_banned(user_id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return
    track_user(message.from_user)
    support_user = bot_data["settings"].get("support_username", "boostmmowner")
    prompt = bot_data["notifications"].get("support_prompt", DEFAULT_DATA["notifications"]["support_prompt"])
    user_states[user_id] = {"step": "WAITING_SUPPORT_MSG"}
    bot.send_message(
        message.chat.id,
        f"💬 <b>Support & Admin Contact</b>\n\n{prompt}\n✉️ Contact: @{support_user}\n<i>(ပယ်ဖျက်ရန် /cancel)</i>"
    )

@bot.message_handler(func=lambda msg: msg.chat.type == "private" and msg.text == "👥 Referral")
def handle_referral(message):
    if is_banned(message.from_user.id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return
    track_user(message.from_user)
    st = bot_data["settings"]
    bot_info = bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{message.from_user.id}"
    ref_count = sum(1 for r in bot_data.get("referrals", {}).values() if str(r) == str(message.from_user.id))
    txt = (
        f"👥 <b>သင့် Referral အချက်အလက်</b>\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"• ဖိတ်ခေါ်ပြီးသူ: <b>{ref_count}</b> ယောက်\n"
        f"• Ref Rate: {st.get('ref_rate')}\n"
        f"• Pro Target: {st.get('pro_ref_target')} | VIP Target: {st.get('vip_ref_target')}\n\n"
        f"<b>Referral Link:</b>\n<code>{ref_link}</code>"
    )
    bot.send_message(message.chat.id, txt)

# ==================== SUPPORT CHAT FORWARD & ADMIN REPLY ====================
@bot.message_handler(
    func=lambda msg: msg.chat.type == "private"
    and user_states.get(msg.from_user.id, {}).get("step") == "WAITING_SUPPORT_MSG"
)
def handle_user_support_message(message):
    user_id = message.from_user.id
    if is_banned(user_id):
        user_states.pop(user_id, None)
        return

    user_states.pop(user_id, None)
    text_body = (message.text or "").strip()
    uname = f"@{message.from_user.username}" if message.from_user.username else "none"
    admin_msg_txt = (
        "❓ <b>User မေးခွန်း / စကားပြောမှု</b>\n"
        "━━━━━━━━━━━━━━━━━━━\n"
        f"• Name: {message.from_user.full_name} ({uname})\n"
        f"• UserID: <code>{user_id}</code>\n"
        f"• Message: {text_body}"
    )

    if ADMIN_GROUP_ID != 0:
        sent = bot.send_message(
            ADMIN_GROUP_ID,
            admin_msg_txt,
            message_thread_id=SUPPORT_TOPIC_ID if SUPPORT_TOPIC_ID else None
        )
        support_threads[sent.message_id] = user_id
        bot.reply_to(message, "✅ သင့်မက်ဆေ့ခ်ျကို Admin ထံ ပို့ပြီးပါပြီ။ ပြန်ကြားစာကို ဤနေရာမှ တစ်ဆင့် ရရှိပါမည်။")
    else:
        bot.reply_to(message, "⚠️ Admin Group ID မသတ်မှတ်ရသေးပါ။")

@bot.message_handler(
    func=lambda msg: msg.chat.id == ADMIN_GROUP_ID
    and msg.reply_to_message is not None
    and not (msg.text or "").startswith("/")
)
def handle_admin_group_reply(message):
    if not has_admin_perm(message.from_user.id, "can_reply_support"):
        bot.reply_to(message, "🚫 သင့်တွင် User Support စာများကို ပြန်ဖြေခွင့် မရှိပါ။")
        return

    replied_id = message.reply_to_message.message_id
    target_uid = support_threads.get(replied_id)

    if not target_uid and message.reply_to_message.text:
        m = re.search(r"UserID:\s*(\d+)", message.reply_to_message.text)
        if m:
            target_uid = int(m.group(1))

    if not target_uid:
        return

    reply_text = (message.text or "").strip()
    if not reply_text:
        return

    try:
        bot.send_message(
            target_uid,
            f"💬 <b>Admin ပြန်ကြားစာ</b>\n━━━━━━━━━━━━━━━━━━━\n{reply_text}"
        )
        bot.reply_to(message, "✅ User ထံ ပြန်ပို့ ပြီးပါပြီ။")
    except Exception as e:
        bot.reply_to(message, f"⚠️ User ထံ ပို့၍မရပါ: <code>{e}</code>")
# ==================== PLAN PURCHASE FLOW (PLAN SELECTION -> EMAIL -> SLIP) ====================
@bot.message_handler(func=lambda msg: msg.chat.type == "private" and msg.text == "💎 Buy Plan")
def handle_buy_plan(message):
    user_id = message.from_user.id
    if is_banned(user_id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return

    track_user(message.from_user)
    st = bot_data["settings"]
    buy_msg = bot_data["notifications"].get("buy_plan_msg", DEFAULT_DATA["notifications"]["buy_plan_msg"])
    pay_note = st.get("payment_note", "")
    note_section = f"\n📝 <b>Payment Note ညွှန်ကြားချက်:</b>\n{pay_note}\n" if pay_note else "\n"

    msg_text = (
        "💎 <b>Plan များ ဝယ်ယူရန် ငွေလွှဲအကောင့်များ</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👑 <b>Pro Plan:</b> {st.get('pro_price')}\n"
        f"⚡ <b>VIP Plan:</b> {st.get('vip_price')}\n\n"
        "💳 <b>KPay:</b>\n"
        f"• နံပါတ်: <code>{st.get('kpay_phone')}</code>\n"
        f"• အမည်: {st.get('kpay_name')}\n\n"
        "🌊 <b>WavePay:</b>\n"
        f"• နံပါတ်: <code>{st.get('wave_phone')}</code>\n"
        f"• အမည်: {st.get('wave_name')}\n"
        f"{note_section}"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{buy_msg}"
    )
    user_states.pop(user_id, None)
    bot.send_message(message.chat.id, msg_text, reply_markup=select_plan_inline_keyboard())

@bot.callback_query_handler(func=lambda call: call.data.startswith("select_plan_"))
def handle_plan_selection(call):
    user_id = call.from_user.id
    if is_banned(user_id):
        bot.answer_callback_query(call.id, "You are banned.", show_alert=True)
        return

    choice = call.data.replace("select_plan_", "")
    if choice == "CANCEL":
        user_states.pop(user_id, None)
        bot.answer_callback_query(call.id, "Cancelled")
        bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
        bot.send_message(call.message.chat.id, "❌ Plan ဝယ်ယူခြင်းကို ပယ်ဖျက်လိုက်ပါပြီ။", reply_markup=main_menu_keyboard(user_id))
        return

    if choice not in ("PRO", "VIP"):
        bot.answer_callback_query(call.id, "Invalid plan")
        return

    st = bot_data["settings"]
    price_str = st.get("pro_price") if choice == "PRO" else st.get("vip_price")

    user_states[user_id] = {
        "step": "WAITING_EMAIL",
        "selected_plan": choice
    }
    bot.answer_callback_query(call.id, f"{choice} Plan ရွေးချယ်ပြီးပါပြီ")
    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
    bot.send_message(
        call.message.chat.id,
        f"✅ သင်ရွေးချယ်ထားသော Plan: <b>{choice} Plan</b> ({price_str})\n\n"
        f"ငွေလွှဲပြီးပါက App ထဲတွင် ဖွင့်ထားသော <b>သင့်အကောင့် Email</b> ကို အောက်တွင် ရိုက်ထည့်ပေးပါ-\n"
        f"<i>(ပယ်ဖျက်လိုပါက /cancel ဟု ရိုက်ပါ။)</i>"
    )

@bot.message_handler(
    func=lambda msg: msg.chat.type == "private"
    and user_states.get(msg.from_user.id, {}).get("step") == "WAITING_EMAIL"
)
def handle_user_email(message):
    user_id = message.from_user.id
    if is_banned(user_id):
        user_states.pop(user_id, None)
        return

    email = (message.text or "").strip()
    if "@" not in email or "." not in email:
        bot.reply_to(message, "❌ အီးမေးလ်ပုံစံ မှားယွင်းနေပါသည်။ သေချာစွာ ပြန်လည်ရိုက်ထည့်ပေးပါ:")
        return

    selected_plan = user_states[user_id].get("selected_plan", "PRO")
    user_states[user_id] = {
        "step": "WAITING_SLIP",
        "selected_plan": selected_plan,
        "email": email
    }
    bot.send_message(
        message.chat.id,
        f"✅ Plan: <b>{selected_plan}</b> | Email: <code>{email}</code> ကို မှတ်သားထားပါသည်။\n\n"
        f"ကျေးဇူးပြု၍ <b>ငွေလွှဲပြေစာ (Screenshot/Photo)</b> ကို ပို့ပေးပါ-"
    )

@bot.message_handler(
    content_types=['photo'],
    func=lambda msg: msg.chat.type == "private"
    and user_states.get(msg.from_user.id, {}).get("step") == "WAITING_SLIP"
)
def handle_user_slip(message):
    user_id = message.from_user.id
    if is_banned(user_id):
        user_states.pop(user_id, None)
        return

    state = user_states[user_id]
    email = state["email"]
    selected_plan = state.get("selected_plan", "PRO")
    photo_id = message.photo[-1].file_id

    req_id = uuid.uuid4().hex[:10]
    pending_requests[req_id] = {
        "user_id": user_id,
        "email": email,
        "selected_plan": selected_plan,
        "name": message.from_user.full_name,
        "username": message.from_user.username or "none"
    }

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Approve PRO", callback_data=f"app_PRO_{req_id}"),
        types.InlineKeyboardButton("🌟 Approve VIP", callback_data=f"app_VIP_{req_id}"),
        types.InlineKeyboardButton("❌ ငွေမလုံလောက်", callback_data=f"rej_insuf_{req_id}"),
        types.InlineKeyboardButton("🚫 Spam/Fake", callback_data=f"rej_spam_{req_id}")
    )

    plan_badge = "👑 PRO" if selected_plan == "PRO" else "⚡ VIP"
    now_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
    caption = (
        f"📩 <b>ငွေလွှဲစလစ် အသစ်ရောက်ရှိပါသည်</b>\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"• ဝယ်ယူသည့် Plan: <b>{plan_badge} ({selected_plan})</b>\n"
        f"• User: {message.from_user.full_name} (@{message.from_user.username or 'none'})\n"
        f"• Telegram ID: <code>{user_id}</code>\n"
        f"• App Email: <code>{email}</code>\n"
        f"• Time: <code>{now_str}</code>"
    )

    if ADMIN_GROUP_ID != 0:
        bot.send_photo(ADMIN_GROUP_ID, photo_id, caption=caption, reply_markup=markup)
        bot.reply_to(
            message,
            f"✅ သင့် <b>{selected_plan} Plan</b> ငွေလွှဲစလစ်ကို Admin ထံ တင်ပြထားပါပြီ။ စစ်ဆေးပြီးပါက Bot မှတစ်ဆင့် အကြောင်းကြားပေးပါမည်။"
        )
    else:
        bot.reply_to(message, "⚠️ Admin Group ID မသတ်မှတ်ရသေးပါ။ Owner ထံ ဆက်သွယ်ပါ။")

    user_states.pop(user_id, None)

# ==================== ADMIN ACTIONS CALLBACK ====================
@bot.callback_query_handler(func=lambda call: call.data.startswith(("app_", "rej_")))
def handle_admin_callback(call):
    parts = call.data.split("_")
    if len(parts) < 3:
        bot.answer_callback_query(call.id, "Invalid action", show_alert=True)
        return

    action = parts[0]
    sub_type = parts[1]
    req_id = "_".join(parts[2:])

    if action == "app" and not has_admin_perm(call.from_user.id, "can_approve"):
        bot.answer_callback_query(call.id, "🚫 Approve လုပ်ပိုင်ခွင့် မရှိပါ။", show_alert=True)
        return

    if action == "rej" and sub_type == "insuf" and not has_admin_perm(call.from_user.id, "can_reject"):
        bot.answer_callback_query(call.id, "🚫 Reject လုပ်ပိုင်ခွင့် မရှိပါ။", show_alert=True)
        return

    if action == "rej" and sub_type == "spam" and not has_admin_perm(call.from_user.id, "can_ban_spam"):
        bot.answer_callback_query(call.id, "🚫 Spam/Ban လုပ်ပိုင်ခွင့် မရှိပါ။", show_alert=True)
        return

    req_data = pending_requests.get(req_id)
    if not req_data:
        bot.answer_callback_query(call.id, "Request expired or already processed.", show_alert=True)
        return

    uid = req_data["user_id"]
    email = req_data["email"]
    admin_tag = f"@{call.from_user.username}" if call.from_user.username else call.from_user.full_name
    plan_notice = bot_data["notifications"].get("plan_update_msg", DEFAULT_DATA["notifications"]["plan_update_msg"])

    if action == "app":
        plan = sub_type
        bot.answer_callback_query(call.id, f"Updating {plan} in App...")

        res = call_subscription_webhook(email=email, plan=plan, duration_days=30)
        if res["success"]:
            expiry = res["expiry"]
            pending_requests.pop(req_id, None)
            bot.edit_message_caption(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                caption=f"{call.message.caption}\n\n✅ <b>APPROVED ({plan}) by {admin_tag}</b>\nExpiry: <code>{expiry}</code>",
                reply_markup=None
            )
            try:
                bot.send_message(
                    uid,
                    f"🎉 <b>ဂုဏ်ယူပါသည်!</b>\n\n{plan_notice}\n\nသင့်အကောင့် (<code>{email}</code>) ကို <b>{plan} Plan</b> အဖြစ် အတည်ပြုဖွင့်လှစ်ပေးလိုက်ပါပြီ။\nသက်တမ်း: <code>{expiry}</code> ထိ အသုံးပြုနိုင်ပါသည်။"
                )
            except Exception:
                pass
        else:
            bot.send_message(call.message.chat.id, f"⚠️ Webhook Error: <code>{res.get('error')}</code>")

    elif action == "rej":
        pending_requests.pop(req_id, None)
        if sub_type == "insuf":
            bot.edit_message_caption(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                caption=f"{call.message.caption}\n\n❌ <b>REJECTED (ငွေမလုံလောက်) by {admin_tag}</b>",
                reply_markup=None
            )
            try:
                bot.send_message(uid, "❌ သင်ပေးပို့သော ငွေလွှဲစလစ်သည် ပမာဏမလုံလောက်ပါ သို့မဟုတ် မှားယွင်းနေပါသည်။ Support သို့ ဆက်သွယ်ပါ။")
            except Exception:
                pass
        elif sub_type == "spam":
            if uid not in bot_data["banned_users"]:
                bot_data["banned_users"].append(uid)
                save_data(bot_data)
            bot.edit_message_caption(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                caption=f"{call.message.caption}\n\n🚫 <b>USER BANNED (Spam/Fake) by {admin_tag}</b>",
                reply_markup=None
    )
            
