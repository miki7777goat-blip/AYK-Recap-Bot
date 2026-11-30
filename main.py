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
def call_subscription_webhook(email: str, plan: str, duration_days: int = 30):
    """App Backend သို့ Webhook ပို့၍ Plan ဖွင့်ပေးခြင်း"""
    if not WEBHOOK_SECRET:
        return {"success": False, "error": "WEBHOOK_SECRET is not configured"}

    headers = {
        "Content-Type": "application/json",
        "X-Webhook-Secret": WEBHOOK_SECRET,
    }
    approval_time = datetime.now(timezone.utc).isoformat()
    payload = {
        "email": email.strip().lower(),
        "plan": plan.upper(),
        "status": "ACTIVE",
        "startDate": approval_time,
        "durationDays": duration_days
    }

    try:
        res = requests.post(WEBHOOK_URL, headers=headers, json=payload, timeout=20)
        data = res.json()
        if res.status_code == 200 and data.get("ok"):
            return {"success": True, "data": data}
        return {"success": False, "error": data.get("error", f"HTTP {res.status_code}")}
    except Exception as e:
        return {"success": False, "error": str(e)}


def check_admin_permission(user_id: int, perm_key: str) -> bool:
    if user_id == OWNER_ID:
        return True
    uid_str = str(user_id)
    admins = bot_data.get("admin_config", {}).get("admins", {})
    global_perms = bot_data.get("admin_config", {}).get("global_permissions", {})
    if uid_str in admins:
        return bool(admins[uid_str].get(perm_key, True))
    return bool(global_perms.get(perm_key, False))


def register_or_update_user(tg_user: types.User) -> dict:
    uid = tg_user.id
    uid_str = str(uid)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    full_name = f"{tg_user.first_name or ''} {tg_user.last_name or ''}".strip() or "User"

    with _data_lock:
        u = bot_data["known_users"].get(uid_str)
        if not isinstance(u, dict):
            u = {
                "id": uid,
                "name": tg_user.first_name or full_name,
                "full_name": full_name,
                "username": tg_user.username or "",
                "plan": "FREE",
                "expires_at": "",
                "email": "",
                "last_seen": now_str,
            }
            bot_data["known_users"][uid_str] = u
        else:
            u["name"] = tg_user.first_name or u.get("name", full_name)
            u["full_name"] = full_name
            u["username"] = tg_user.username or ""
            u["last_seen"] = now_str

        save_data(bot_data, immediate_supabase=False)
        return u


def main_menu_keyboard(user_id: int):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("👤 Profile"),
        types.KeyboardButton("💎 Buy Plan"),
        types.KeyboardButton("👥 Referral"),
        types.KeyboardButton("💬 Chat with Admin"),
        types.KeyboardButton("💬 Support"),
        types.KeyboardButton("📜 Policy")
    )
    if user_id == OWNER_ID:
        markup.add(types.KeyboardButton("⚙️ Owner Menu"))
    return markup


def select_plan_inline_keyboard():
    st = bot_data["settings"]
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(f"{NORMAL_EMOJIS['pro']} Buy PRO Plan ({st.get('pro_price')})", callback_data="select_plan_PRO"),
        types.InlineKeyboardButton(f"{NORMAL_EMOJIS['vip']} Buy VIP Plan ({st.get('vip_price')})", callback_data="select_plan_VIP"),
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
        types.InlineKeyboardButton("🔄 Sync Supabase", callback_data="owner_sync_supa"),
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
    supa_status = "🟢 Connected" if supabase_enabled() else "⚪ Local JSON Only"
    return (
        "⚙️ <b>Owner Control Panel</b>\n"
        "━━━━━━━━━━━━━━━━━━━\n"
        f"• Supabase Sync: <b>{supa_status}</b>\n"
        f"• KPay: <code>{st.get('kpay_phone')}</code> ({st.get('kpay_name')})\n"
        f"• Wave: <code>{st.get('wave_phone')}</code> ({st.get('wave_name')})\n"
        f"• Pay Note: {st.get('payment_note')}\n"
        f"• Pro Price: {st.get('pro_price')}\n"
        f"• VIP Price: {st.get('vip_price')}\n"
        f"• Ref Rate: {st.get('ref_rate')}\n"
        f"• Pro Ref Target: {st.get('pro_ref_target')} | VIP Ref Target: {st.get('vip_ref_target')}\n"
        f"• Support: @{st.get('support_username')}\n"
        f"• Support Topic ID: <code>{get_support_thread_id() or 'Default'}</code>\n"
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
@bot.message_handler(commands=['start'])
def handle_start(message):
    if message.chat.type != "private":
        return
    user_id = message.from_user.id
    if user_id in bot_data.get("banned_users", []):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return

    register_or_update_user(message.from_user)

    args = (message.text or "").split()
    if len(args) > 1 and args[1].startswith("ref_"):
        referrer = args[1].replace("ref_", "")
        with _data_lock:
            if str(user_id) not in bot_data["referrals"] and referrer != str(user_id):
                bot_data["referrals"][str(user_id)] = referrer
                save_data(bot_data, immediate_supabase=True)

    full_name = f"{message.from_user.first_name or ''} {message.from_user.last_name or ''}".strip() or "User"
    tpl = bot_data["notifications"].get("welcome_msg", DEFAULT_DATA["notifications"]["welcome_msg"])
    welcome_text = tpl.format(
        first_name=message.from_user.first_name or "User",
        full_name=full_name,
        username=f"@{message.from_user.username}" if message.from_user.username else "none",
        user_id=user_id,
    )
    bot.send_message(message.chat.id, f"{em('app_icon')} {welcome_text}", reply_markup=main_menu_keyboard(user_id))


@bot.message_handler(commands=['cancel'])
def handle_cancel(message):
    if message.chat.type != "private":
        return
    user_states.pop(message.from_user.id, None)
    bot.send_message(message.chat.id, "✅ ပယ်ဖျက်ပြီးပါပြီ။", reply_markup=main_menu_keyboard(message.from_user.id))


@bot.message_handler(commands=['settopic'])
def handle_settopic(message):
    if message.chat.id != ADMIN_GROUP_ID or message.from_user.id != OWNER_ID:
        return
    topic_id = int(message.message_thread_id or 0)
    update_setting_and_sync("support_topic_id", topic_id)
    bot.reply_to(message, f"✅ Support Topic ID ကို <code>{topic_id}</code> အဖြစ် သတ်မှတ်ပြီး Supabase တွင် Update လုပ်ပြီးပါပြီ။")


@bot.message_handler(commands=['ban'])
def handle_group_ban_cmd(message):
    if message.chat.id != ADMIN_GROUP_ID:
        return
    if not check_admin_permission(message.from_user.id, "can_ban_spam"):
        bot.reply_to(message, "❌ Ban ခွင့်ပြုချက် မရှိပါ။")
        return

    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "အသုံးပြုပုံ: <code>/ban USER_ID</code>")
        return

    target_uid = int(parts[1])
    if target_uid == OWNER_ID:
        bot.reply_to(message, "⚠️ Owner ID ကို Ban လုပ်၍ မရပါ။")
        return

    with _data_lock:
        if target_uid not in bot_data["banned_users"]:
            bot_data["banned_users"].append(target_uid)
            save_data(bot_data, immediate_supabase=True)

    bot.reply_to(message, f"🚫 User <code>{target_uid}</code> ကို Ban စာရင်းထဲ ထည့်သွင်းပြီး Supabase တွင် Update လုပ်ပြီးပါပြီ။")


@bot.message_handler(commands=['unban'])
def handle_group_unban_cmd(message):
    if message.chat.id != ADMIN_GROUP_ID:
        return
    if not check_admin_permission(message.from_user.id, "can_ban_spam"):
        bot.reply_to(message, "❌ Unban ခွင့်ပြုချက် မရှိပါ။")
        return

    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "အသုံးပြုပုံ: <code>/unban USER_ID</code>")
        return

    target_uid = int(parts[1])
    with _data_lock:
        if target_uid in bot_data["banned_users"]:
            bot_data["banned_users"] = [x for x in bot_data["banned_users"] if x != target_uid]
            save_data(bot_data, immediate_supabase=True)

    bot.reply_to(message, f"✅ User <code>{target_uid}</code> ကို Ban စာရင်းမှ ဖယ်ရှားပြီး Supabase တွင် Update လုပ်ပြီးပါပြီ။")


@bot.message_handler(
    func=lambda msg: msg.chat.id == ADMIN_GROUP_ID
    and isinstance(msg.text, str)
    and re.match(r"^/\d{5,}\s+.+", msg.text.strip(), flags=re.DOTALL)
)
def handle_slash_userid_reply(message):
    if message.from_user and message.from_user.is_bot:
        return
    if not check_admin_permission(message.from_user.id, "can_reply_support"):
        bot.reply_to(message, "❌ Support Reply ခွင့်ပြုချက် မရှိပါ။")
        return

    match = re.match(r"^/(\d{5,})\s+(.+)$", message.text.strip(), flags=re.DOTALL)
    if not match:
        return

    target_uid = int(match.group(1))
    reply_text = match.group(2).strip()
    try:
        bot.send_message(target_uid, f"💬 <b>Admin မှ ပြန်ကြားချက်:</b>\n{reply_text}")
        bot.reply_to(message, f"✅ User <code>{target_uid}</code> ထံ ပြန်ပို့ ပြီးပါပြီ။")
    except Exception as e:
        bot.reply_to(message, f"⚠️ ပို့မရပါ: {e}")


@bot.message_handler(func=lambda msg: msg.text == "👤 Profile")
def handle_profile(message):
    uid = message.from_user.id
    if uid in bot_data.get("banned_users", []):
        return
    u = register_or_update_user(message.from_user)
    txt = (
        f"{em('gem')} <b>သင့် Profile အချက်အလက်</b>\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"• Telegram ID: <code>{uid}</code>\n"
        f"• Name: {message.from_user.full_name}\n"
        f"• Username: @{message.from_user.username or 'မရှိပါ'}\n"
        f"• Plan: <b>{u.get('plan', 'FREE')}</b>\n"
        f"• Email: <code>{u.get('email') or '—'}</code>\n\n"
        f"<i>မှတ်ချက် - Web App ပေါ်တွင် Plan အခြေအနေကို စစ်ဆေးနိုင်ပါသည်။</i>"
    )
    bot.send_message(message.chat.id, txt)


@bot.message_handler(func=lambda msg: msg.text in ("💬 Support", "💬 Chat with Admin"))
def handle_support(message):
    uid = message.from_user.id
    if uid in bot_data.get("banned_users", []):
        return
    register_or_update_user(message.from_user)
    support_user = bot_data["settings"].get("support_username", "mikef07")
    prompt = bot_data["notifications"].get("support_prompt", DEFAULT_DATA["notifications"]["support_prompt"])
    user_states[uid] = {"step": "SUPPORT_CHAT"}
    bot.send_message(
        message.chat.id,
        f"💬 {prompt}\n\n(Support: @{support_user})"
    )


@bot.message_handler(func=lambda msg: msg.text == "📜 Policy")
def handle_policy(message):
    if message.from_user.id in bot_data.get("banned_users", []):
        return
    policy_txt = bot_data["notifications"].get("policy_msg", DEFAULT_DATA["notifications"]["policy_msg"])
    bot.send_message(message.chat.id, policy_txt)


@bot.message_handler(func=lambda msg: msg.text == "👥 Referral")
def handle_referral(message):
    uid = message.from_user.id
    if uid in bot_data.get("banned_users", []):
        return
    st = bot_data["settings"]
    ref_count = sum(1 for _, ref_id in bot_data.get("referrals", {}).items() if str(ref_id) == str(uid))
    bot_info = bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{uid}"
    bot.send_message(
        message.chat.id,
        f"👥 <b>သင့် Referral Link:</b>\n\n<code>{ref_link}</code>\n\n"
        f"• Referral Rate: <b>{st.get('ref_rate')}</b>\n"
        f"• PRO Target: <b>{st.get('pro_ref_target')}</b> | VIP Target: <b>{st.get('vip_ref_target')}</b>\n"
        f"• ဖိတ်ခေါ်ပြီးသူ အရေအတွက်: <b>{ref_count}</b> ယောက်\n\n"
        "မိတ်ဆွေများကို မျှဝေ၍ ဖိတ်ခေါ်နိုင်ပါသည်။"
    )


@bot.message_handler(func=lambda msg: msg.text == "💎 Buy Plan")
def handle_buy_plan(message):
    if message.from_user.id in bot_data.get("banned_users", []):
        return
    register_or_update_user(message.from_user)
    st = bot_data["settings"]
    buy_header = bot_data["notifications"].get("buy_plan_msg", DEFAULT_DATA["notifications"]["buy_plan_msg"])
    msg_text = (
        f"{em('gem')} <b>Plan များ ဝယ်ယူရန် ငွေလွှဲအကောင့်များ</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>{buy_header}</i>\n\n"
        f"{em('pro')} <b>Pro Plan:</b> {st.get('pro_price')}\n"
        f"{em('vip')} <b>VIP Plan:</b> {st.get('vip_price')}\n\n"
        f"{em('kpay')} <b>KPay:</b>\n"
        f"• နံပါတ်: <code>{st.get('kpay_phone')}</code>\n"
        f"• အမည်: {st.get('kpay_name')}\n\n"
        f"{em('wave')} <b>WavePay:</b>\n"
        f"• နံပါတ်: <code>{st.get('wave_phone')}</code>\n"
        f"• အမည်: {st.get('wave_name')}\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📝 {st.get('payment_note')}\n\n"
        "ငွေလွှဲပြီးပါက App ထဲတွင် ဖွင့်ထားသော <b>သင့်အကောင့် Email</b> ကို အောက်တွင် ရိုက်ထည့်ပေးပါ-"
    )
    user_states[message.from_user.id] = {"step": "WAITING_EMAIL"}
    bot.send_message(message.chat.id, msg_text, reply_markup=select_plan_inline_keyboard())


@bot.callback_query_handler(func=lambda call: call.data.startswith("select_plan_"))
def handle_select_plan_callback(call):
    uid = call.from_user.id
    if uid in bot_data.get("banned_users", []):
        bot.answer_callback_query(call.id, "Banned", show_alert=True)
        return
    if call.data == "select_plan_CANCEL":
        user_states.pop(uid, None)
        bot.answer_callback_query(call.id, "Cancelled")
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        return

    chosen = "PRO" if call.data == "select_plan_PRO" else "VIP"
    state = user_states.get(uid, {"step": "WAITING_EMAIL"})
    state["preferred_plan"] = chosen
    state["step"] = "WAITING_EMAIL"
    user_states[uid] = state
    bot.answer_callback_query(call.id, f"{chosen} noted")
    bot.send_message(
        call.message.chat.id,
        f"✅ <b>{chosen} Plan</b> အတွက် မှတ်သားထားပါသည်။\n\nApp ထဲတွင် ဖွင့်ထားသော <b>သင့်အကောင့် Email</b> ကို ရိုက်ထည့်ပေးပါ-"
    )


@bot.message_handler(func=lambda msg: user_states.get(msg.from_user.id, {}).get("step") == "WAITING_EMAIL")
def handle_user_email(message):
    email = (message.text or "").strip()
    if "@" not in email or "." not in email:
        bot.reply_to(message, "❌ အီးမေးလ်ပုံစံ မှားယွင်းနေပါသည်။ သေချာစွာ ပြန်လည်ရိုက်ထည့်ပေးပါ:")
        return

    prev_plan = user_states.get(message.from_user.id, {}).get("preferred_plan")
    user_states[message.from_user.id] = {
        "step": "WAITING_SLIP",
        "email": email,
        "preferred_plan": prev_plan,
    }
    bot.send_message(
        message.chat.id,
        f"✅ အီးမေးလ် <code>{email}</code> ကို မှတ်သားထားပါသည်။\n\nကျေးဇူးပြု၍ <b>ငွေလွှဲပြေစာ (Screenshot/Photo)</b> ကို ပို့ပေးပါ-"
    )


@bot.message_handler(content_types=['photo'], func=lambda msg: user_states.get(msg.from_user.id, {}).get("step") == "WAITING_SLIP")
def handle_user_slip(message):
    user_id = message.from_user.id
    email = user_states[user_id]["email"]
    photo_id = message.photo[-1].file_id

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Approve PRO", callback_data=f"app_PRO_{user_id}_{email}"),
        types.InlineKeyboardButton("🌟 Approve VIP", callback_data=f"app_VIP_{user_id}_{email}"),
        types.InlineKeyboardButton("❌ ငွေမလုံလောက်", callback_data=f"rej_insuf_{user_id}"),
        types.InlineKeyboardButton("🚫 Spam/Fake", callback_data=f"rej_spam_{user_id}")
    )

    caption = (
        f"📩 <b>ငွေလွှဲစလစ် အသစ်ရောက်ရှိပါသည်</b>\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"• User: {message.from_user.full_name} (@{message.from_user.username or 'none'})\n"
        f"• Telegram ID: <code>{user_id}</code>\n"
        f"• App Email: <code>{email}</code>\n"
        f"• Time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}\n\n"
        "Reply to this message to message the user."
    )

    if ADMIN_GROUP_ID != 0:
        sent = send_photo_to_admin_group(photo_id, caption, reply_markup=markup, use_support_topic=True)
        with _data_lock:
            bot_data["support_map"][str(sent.message_id)] = user_id
            save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, "✅ သင့်ငွေလွှဲစလစ်ကို Admin ထံ တင်ပြထားပါပြီ။ စစ်ဆေးပြီးပါက Bot မှတစ်ဆင့် အကြောင်းကြားပေးပါမည်။")
    else:
        bot.reply_to(message, "⚠️ Admin Group ID မသတ်မှတ်ရသေးပါ။ Owner ထံ ဆက်သွယ်ပါ။")

    user_states.pop(user_id, None)


@bot.callback_query_handler(func=lambda call: call.data.startswith(("app_", "rej_")))
def handle_admin_callback(call):
    actor_id = call.from_user.id
    data = call.data.split("_")
    action = data[0]

    if action == "app":
        if not check_admin_permission(actor_id, "can_approve"):
            bot.answer_callback_query(call.id, "❌ Approve ခွင့်ပြုချက် မရှိပါ။", show_alert=True)
            return

        plan = data[1]
        uid = int(data[2])
        email = "_".join(data[3:])

        bot.answer_callback_query(call.id, f"Updating {plan} in App...")
        days = int(bot_data.get("settings", {}).get("duration_days", 30) or 30)
        res = call_subscription_webhook(email=email, plan=plan, duration_days=days)

        if res["success"]:
            expiry = res["data"].get("expiryDate", f"{days} Days")
            with _data_lock:
                u_rec = bot_data["known_users"].setdefault(str(uid), {"id": uid})
                u_rec["plan"] = plan
                u_rec["expires_at"] = expiry
                u_rec["email"] = email
                save_data(bot_data, immediate_supabase=True)

            bot.edit_message_caption(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                caption=f"{call.message.caption}\n\n✅ <b>APPROVED ({plan}) by @{call.from_user.username or actor_id}</b>\nExpiry: {expiry}",
                reply_markup=None
            )
            tpl = bot_data["notifications"].get("plan_update_msg", DEFAULT_DATA["notifications"]["plan_update_msg"])
            try:
                user_msg = tpl.format(email=email, plan=plan, expires_at=expiry)
            except Exception:
                user_msg = (
                    f"🎉 <b>ဂုဏ်ယူပါသည်!</b>\n\nသင့်အကောင့် (<code>{email}</code>) ကို <b>{plan} Plan</b> အဖြစ် အောင်မြင်စွာ အတည်ပြုဖွင့်လှစ်ပေးလိုက်ပါပြီ။\n"
                    f"သက်တမ်း: <code>{expiry}</code> ထိ အသုံးပြုနိုင်ပါသည်။"
                )
            try:
                bot.send_message(uid, user_msg)
            except Exception:
                pass
        else:
            bot.send_message(call.message.chat.id, f"⚠️ Webhook Error: {res.get('error')}")

    elif action == "rej":
        if not check_admin_permission(actor_id, "can_reject"):
            bot.answer_callback_query(call.id, "❌ Reject ခွင့်ပြုချက် မရှိပါ။", show_alert=True)
            return

        reason = data[1]
        uid = int(data[2])

        if reason == "insuf":
            bot.edit_message_caption(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                caption=f"{call.message.caption}\n\n❌ <b>REJECTED (ငွေမလုံလောက်) by @{call.from_user.username or actor_id}</b>",
                reply_markup=None
            )
            try:
                bot.send_message(uid, "❌ သင်ပေးပို့သော ငွေလွှဲစလစ်သည် ပမာဏမလုံလောက်ပါ သို့မဟုတ် မှားယွင်းနေပါသည်။ Support သို့ ဆက်သွယ်ပါ။")
            except Exception:
                pass
        elif reason == "spam":
            if not check_admin_permission(actor_id, "can_ban_spam"):
                bot.answer_callback_query(call.id, "❌ Ban ခွင့်ပြုချက် မရှိပါ။", show_alert=True)
                return
            with _data_lock:
                if uid != OWNER_ID and uid not in bot_data["banned_users"]:
                    bot_data["banned_users"].append(uid)
                    save_data(bot_data, immediate_supabase=True)
            bot.edit_message_caption(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                caption=f"{call.message.caption}\n\n🚫 <b>USER BANNED (Spam/Fake) by @{call.from_user.username or actor_id}</b>",
                reply_markup=None
            )


@bot.message_handler(
    func=lambda msg: msg.chat.id == ADMIN_GROUP_ID
    and msg.reply_to_message is not None
    and not (isinstance(msg.text, str) and re.match(r"^/\d{5,}\s+", msg.text.strip())),
    content_types=["text", "photo"]
)
def handle_admin_group_reply(message):
    if message.from_user and message.from_user.is_bot:
        return
    if not check_admin_permission(message.from_user.id, "can_reply_support"):
        bot.reply_to(message, "❌ Support Reply ခွင့်ပြုချက် မရှိပါ။")
        return

    target_uid = bot_data.get("support_map", {}).get(str(message.reply_to_message.message_id))
    if not target_uid:
        return

    try:
        if message.content_type == "text":
            bot.send_message(int(target_uid), f"💬 <b>Admin မှ ပြန်ကြားချက်:</b>\n{message.text}")
        elif message.content_type == "photo":
            bot.send_photo(
                int(target_uid),
                message.photo[-1].file_id,
                caption=f"💬 <b>Admin မှ ပြန်ကြားချက်:</b>\n{message.caption or ''}"
            )
        bot.reply_to(message, "✅ User ထံ ပြန်ပို့ ပြီးပါပြီ။")
    except Exception as e:
        bot.reply_to(message, f"⚠️ ပို့မရပါ: {e}")


@bot.message_handler(
    content_types=["text"],
    func=lambda msg: msg.chat.type == "private"
    and msg.from_user.id != OWNER_ID
    and user_states.get(msg.from_user.id, {}).get("step") not in ("WAITING_EMAIL", "WAITING_SLIP")
    and not (msg.text or "").startswith("/")
    and msg.text not in ("👤 Profile", "💎 Buy Plan", "👥 Referral", "💬 Chat with Admin", "💬 Support", "📜 Policy", "⚙️ Owner Menu")
)
def handle_user_support_message(message):
    uid = message.from_user.id
    if uid in bot_data.get("banned_users", []):
        return
    register_or_update_user(message.from_user)
    uname = f"@{message.from_user.username}" if message.from_user.username else "none"

    fwd = send_to_admin_group(
        f"❓ <b>User မေးခွန်း / စကားပြောမှု</b>\n"
        "━━━━━━━━━━━━━━━━━━━\n"
        f"• Name: {message.from_user.first_name} ({uname})\n"
        f"• UserID: <code>{uid}</code>\n"
        f"• Message: {message.text}",
        use_support_topic=True,
    )
    with _data_lock:
        bot_data["support_map"][str(fwd.message_id)] = uid
        save_data(bot_data, immediate_supabase=True)
    user_states.pop(uid, None)
    bot.send_message(message.chat.id, "✅ မက်ဆေ့ချ်ကို Admin ထံ ပို့ပြီးပါပြီ။")
        
