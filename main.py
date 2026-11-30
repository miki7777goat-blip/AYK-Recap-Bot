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
        
