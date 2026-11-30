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
