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

# ================= ENVIRONMENT VARIABLES =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or "0")

ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "0") or "0")
OWNER_TOPIC_ID = int(os.getenv("OWNER_TOPIC_ID", "0") or "0")
ADMIN_CHAT_ID = int(os.getenv("ADMIN_CHAT_ID", "0") or "0")

WEBHOOK_URL = os.getenv(
    "WEBHOOK_URL",
    "https://aykrecaptool.lovable.app/api/public/subscription/update",
).strip()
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

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is missing!")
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
    "link_account_prompt": "Link / Change Email Prompt",
    "link_account_success": "Link / Change Email Success",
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
        "link_account_prompt": "🔗 <b>Link / Change App Account</b>\n\nသင့် App ထဲတွင် အသုံးပြုထားသော <b>Email</b> လိပ်စာကို ရိုက်ထည့်ပေးပါ:\n(ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)",
        "link_account_success": "✅ App Account (<code>{email}</code>) ကို သင့် Profile ထဲတွင် အမြဲတမ်း သိမ်းဆည်းပြီးပါပြီ။",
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
def is_valid_email(val: str) -> bool:
    v = (val or "").strip().lower()
    if "@" not in v or " " in v:
        return False
    parts = v.split("@")
    return len(parts) == 2 and bool(parts[0]) and "." in parts[1]


def supabase_enabled() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY and SUPABASE_TABLE)


def _merge_with_defaults(loaded: dict) -> dict:
    merged = json.loads(json.dumps(DEFAULT_DATA))
    if not isinstance(loaded, dict):
        return merged
    for k, v in loaded.items():
        if k in ("settings", "notifications", "admin_config") and isinstance(v, dict):
            merged[k].update(v)
        else:
            merged[k] = v
    return merged


def _write_local_file(data: dict):
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Local file write error: {e}")


def sync_to_supabase_now(data: dict) -> bool:
    if not supabase_enabled():
        return False
    endpoint = f"{SUPABASE_URL}/rest/v1/{SUPABASE_TABLE}?on_conflict=id"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }
    payload = {
        "id": SUPABASE_ROW_ID,
        "data": data,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=10)
        if resp.status_code in (200, 201, 204):
            return True
        print(f"Supabase sync failed ({resp.status_code}): {resp.text}")
        return False
    except Exception as e:
        print(f"Supabase sync exception: {e}")
        return False


def load_from_supabase() -> Optional[dict]:
    if not supabase_enabled():
        return None
    endpoint = f"{SUPABASE_URL}/rest/v1/{SUPABASE_TABLE}?id=eq.{SUPABASE_ROW_ID}&select=data"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
    }
    try:
        resp = requests.get(endpoint, headers=headers, timeout=10)
        if resp.status_code == 200:
            rows = resp.json()
            if isinstance(rows, list) and rows and isinstance(rows[0].get("data"), dict):
                return rows[0]["data"]
    except Exception as e:
        print(f"Supabase load error: {e}")
    return None


def load_data() -> dict:
    with _data_lock:
        supa_data = load_from_supabase()
        if isinstance(supa_data, dict):
            merged = _merge_with_defaults(supa_data)
            _write_local_file(merged)
            return merged
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                return _merge_with_defaults(raw)
            except Exception as e:
                print(f"Local load error: {e}")
        return json.loads(json.dumps(DEFAULT_DATA))


def save_data(data: dict, immediate_supabase: bool = True):
    with _data_lock:
        _write_local_file(data)
        if immediate_supabase and supabase_enabled():
            sync_to_supabase_now(data)


def get_notification_text(key: str, **kwargs) -> str:
    nf = bot_data.get("notifications", {})
    default_tpl = DEFAULT_DATA["notifications"].get(key, "")
    tpl = nf.get(key, default_tpl)
    if not isinstance(tpl, str):
        tpl = str(default_tpl)
    for k, v in kwargs.items():
        tpl = tpl.replace(f"{{{k}}}", str(v))
    return tpl


bot_data = load_data()
save_data(bot_data, immediate_supabase=True)
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
def call_subscription_webhook_by_email(
    email: str,
    plan: str,
    duration_days: int = 30,
    status: Optional[str] = None,
) -> dict:
    """App Email ရှိမှသာ Email ဖြင့် Webhook ပို့သည်။ telegramId fallback မသုံးပါ။"""
    cleaned_email = (email or "").strip().lower()
    if not is_valid_email(cleaned_email):
        return {"success": False, "error": "App Email မရှိသေးပါ (Not Linked)"}

    if not WEBHOOK_URL:
        return {"success": False, "error": "WEBHOOK_URL not set"}

    plan_upper = str(plan).strip().upper()
    if plan_upper not in ("FREE", "PRO", "VIP"):
        return {"success": False, "error": f"Invalid plan: {plan_upper}"}

    resolved_status = (status or ("ACTIVE" if plan_upper != "FREE" else "EXPIRED")).strip().upper()
    if resolved_status not in ("ACTIVE", "EXPIRED"):
        resolved_status = "ACTIVE"

    payload = {
        "email": cleaned_email,
        "plan": plan_upper,
        "status": resolved_status,
        "startDate": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "durationDays": int(duration_days),
    }

    headers = {"Content-Type": "application/json"}
    if WEBHOOK_SECRET:
        headers["X-Webhook-Secret"] = WEBHOOK_SECRET

    try:
        resp = requests.post(WEBHOOK_URL, headers=headers, json=payload, timeout=15)
        print(f"[Webhook Status] {resp.status_code} | Payload: {payload}")
        print(f"[Webhook Response] {resp.text}")
        try:
            data = resp.json()
        except Exception:
            data = {}

        if resp.status_code in (200, 201) and data.get("ok", True):
            return {"success": True, "data": data, "email": cleaned_email}

        err_msg = data.get("error") or resp.text or f"HTTP {resp.status_code}"
        return {"success": False, "error": f"HTTP {resp.status_code}: {err_msg}", "data": data}
    except Exception as e:
        return {"success": False, "error": str(e)}


def check_admin_permission(user_id: int, perm_key: str) -> bool:
    if user_id == OWNER_ID:
        return True
    uid_str = str(user_id)
    adm_cfg = bot_data.get("admin_config", {})
    admins = adm_cfg.get("admins", {})
    if uid_str not in admins:
        return False
    adm = admins[uid_str]
    if isinstance(adm, dict):
        return bool(adm.get(perm_key, adm_cfg.get("global_permissions", {}).get(perm_key, False)))
    return False


def is_user_banned(user_id: int) -> bool:
    return int(user_id) in bot_data.get("banned_users", [])


def register_or_update_user(tg_user) -> dict:
    uid = tg_user.id
    uid_str = str(uid)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    full_name = f"{tg_user.first_name or ''} {tg_user.last_name or ''}".strip() or "User"
    username = tg_user.username or ""

    known = bot_data.setdefault("known_users", {})
    if uid_str not in known or not isinstance(known[uid_str], dict):
        known[uid_str] = {
            "id": uid,
            "name": full_name,
            "username": username,
            "plan": "FREE",
            "expires_at": "",
            "email": "",
            "last_seen": now_str,
        }
    else:
        u = known[uid_str]
        u["name"] = full_name
        u["username"] = username
        u["last_seen"] = now_str
        u.setdefault("plan", "FREE")
        u.setdefault("expires_at", "")
        u.setdefault("email", "")

    save_data(bot_data, immediate_supabase=True)
    return known[uid_str]


def set_user_linked_email(uid: int, tg_user, email_val: str) -> dict:
    u_rec = register_or_update_user(tg_user)
    u_rec["email"] = email_val.strip().lower()
    save_data(bot_data, immediate_supabase=True)
    return u_rec


def _format_user_label(uid_str: str) -> str:
    u = bot_data.get("known_users", {}).get(str(uid_str), {})
    name = u.get("name") or "User"
    uname = f"@{u['username']}" if u.get("username") else "—"
    return f"{name} ({uname}) [<code>{uid_str}</code>]"


def build_profile_view(uid: int, u: dict) -> tuple[str, types.InlineKeyboardMarkup]:
    exp = u.get("expires_at") or "—"
    linked_email = (u.get("email") or "").strip().lower()
    email_display = f"<code>{linked_email}</code>" if is_valid_email(linked_email) else "<i>မရှိသေးပါ (Not Linked)</i>"
    btn_label = "🔄 Change Email" if is_valid_email(linked_email) else "🔗 Link App Account"

    text = (
        f"{em('gem')} <b>Profile Info</b>\n"
        f"• Name: {u.get('name', '')}\n"
        f"• Telegram ID: <code>{uid}</code>\n"
        f"• Plan: <b>{u.get('plan', 'FREE')}</b>\n"
        f"• Expires: <code>{exp}</code>\n"
        f"• App Email: {email_display}"
    )
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton(btn_label, callback_data="link_account"))
    return text, markup
def main_menu_keyboard(user_id: int) -> types.ReplyKeyboardMarkup:
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("👤 Profile"),
        types.KeyboardButton(f"{em('gem')} Buy Plan"),
        types.KeyboardButton("🎁 Referral"),
        types.KeyboardButton("💬 Chat with Admin"),
        types.KeyboardButton("📩 Support"),
        types.KeyboardButton("📜 Policy"),
    )
    if user_id == OWNER_ID:
        markup.add(types.KeyboardButton("⚙️ Owner Menu"))
    return markup


def single_admin_perm_keyboard(aid_str: str, adm: dict) -> types.InlineKeyboardMarkup:
    markup = types.InlineKeyboardMarkup(row_width=1)
    perms = [
        ("can_approve", "Approve"),
        ("can_reject", "Reject"),
        ("can_ban_spam", "Spam/Ban"),
        ("can_reply_support", "Support Reply"),
    ]
    for key, label in perms:
        status = "✅ ON" if adm.get(key, False) else "❌ OFF"
        markup.add(
            types.InlineKeyboardButton(
                f"{label}: {status}",
                callback_data=f"adm_toggle_{key}_{aid_str}",
            )
        )
    markup.add(types.InlineKeyboardButton("🔙 Back", callback_data="adm_menu"))
    return markup


def notification_mgmt_keyboard() -> types.InlineKeyboardMarkup:
    markup = types.InlineKeyboardMarkup(row_width=2)
    for key, label in NOTIFICATION_LABELS.items():
        markup.add(types.InlineKeyboardButton(f"✏️ {label}", callback_data=f"notif_edit_{key}"))
    markup.add(
        types.InlineKeyboardButton("🔄 Reset Defaults", callback_data="notif_reset_all"),
        types.InlineKeyboardButton("🔙 Owner Menu", callback_data="back_owner_panel"),
    )
    return markup


def build_notification_summary_text() -> str:
    nf = bot_data.get("notifications", {})
    lines = ["🔔 <b>Bot Notification Management</b>\n<i>အောက်ပါ ခလုတ်များမှ Message တစ်ခုချင်းစီကို Edit လုပ်နိုင်ပါသည်:</i>\n"]
    for key, label in NOTIFICATION_LABELS.items():
        val = nf.get(key, DEFAULT_DATA["notifications"].get(key, ""))
        lines.append(f"• <b>{label}</b> (<code>{key}</code>):\n  <code>{val}</code>")
    return "\n".join(lines)


def build_owner_panel_text() -> str:
    st = bot_data.get("settings", {})
    known_cnt = len(bot_data.get("known_users", {}))
    banned_cnt = len(bot_data.get("banned_users", []))
    admin_cnt = len(bot_data.get("admin_config", {}).get("admins", {}))
    supa_status = "🟢 Connected" if supabase_enabled() else "🔴 Disconnected"
    owner_tid = OWNER_TOPIC_ID or "Default"
    admin_tid = ADMIN_CHAT_ID or "Default"

    return (
        "⚙️ <b>Owner Control Panel</b>\n"
        f"• Supabase Sync ({SUPABASE_TABLE}): <b>{supa_status}</b>\n"
        f"• {em('kpay')} KPay: <code>{st.get('kpay_phone', '')}</code> ({st.get('kpay_name', '')})\n"
        f"• {em('wave')} Wave: <code>{st.get('wave_phone', '')}</code> ({st.get('wave_name', '')})\n"
        f"• Pay Note: {st.get('payment_note', '')}\n"
        f"• {em('pro')} Pro Price: <b>{st.get('pro_price', '')}</b>\n"
        f"• {em('vip')} VIP Price: <b>{st.get('vip_price', '')}</b>\n"
        f"• Ref Rate: <b>{st.get('ref_rate', '')}</b>\n"
        f"• Pro Ref Target: <b>{st.get('pro_ref_target', '12')}</b> ယောက် | VIP Ref Target: <b>{st.get('vip_ref_target', '20')}</b> ယောက်\n"
        f"• Support / Owner: @{st.get('support_username', 'boostmmowner')}\n"
        f"• Owner Topic ID: <code>{owner_tid}</code> | Admin Chat Topic ID: <code>{admin_tid}</code>\n\n"
        f"👥 Users: <b>{known_cnt}</b> | 🚫 Banned: <b>{banned_cnt}</b> | 👮 Admins: <b>{admin_cnt}</b>"
    )


def owner_panel_keyboard() -> types.InlineKeyboardMarkup:
    st = bot_data.get("settings", {})
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton(f"{em('kpay')} Edit KPay", callback_data="edit_kpay"),
        types.InlineKeyboardButton(f"{em('wave')} Edit Wave", callback_data="edit_wave"),
        types.InlineKeyboardButton("📝 Edit Pay Note", callback_data="edit_pay_note"),
        types.InlineKeyboardButton(f"{em('pro')} Edit Pro Price", callback_data="edit_pro_price"),
        types.InlineKeyboardButton(f"{em('vip')} Edit VIP Price", callback_data="edit_vip_price"),
        types.InlineKeyboardButton(f"🎯 Ref Rate ({st.get('ref_rate', '')})", callback_data="edit_ref_rate"),
        types.InlineKeyboardButton(
            f"🏆 Pro/VIP Ref ({st.get('pro_ref_target', '12')}/{st.get('vip_ref_target', '20')})",
            callback_data="edit_ref_targets",
        ),
        types.InlineKeyboardButton("👥 User Control", callback_data="uc_menu"),
        types.InlineKeyboardButton("🔔 Notification Mgmt", callback_data="notif_menu"),
        types.InlineKeyboardButton("👮 Admin Control", callback_data="adm_menu"),
        types.InlineKeyboardButton("📢 Send Broadcast", callback_data="broadcast_start"),
        types.InlineKeyboardButton("🛠 Edit Support", callback_data="edit_support"),
        types.InlineKeyboardButton("🔄 Sync Supabase", callback_data="sync_supa_now"),
        types.InlineKeyboardButton("👁 View Settings", callback_data="view_settings"),
    )
    return markup


def _build_user_info_for_plan_step(uid_str: str) -> str:
    u_rec = bot_data.get("known_users", {}).get(uid_str, {})
    name = u_rec.get("name") or "User"
    uname = f"@{u_rec['username']}" if u_rec.get("username") else "—"
    cur_plan = u_rec.get("plan") or "FREE"
    exp = u_rec.get("expires_at") or "—"
    email_val = (u_rec.get("email") or "").strip().lower()
    email_txt = f"<code>{email_val}</code>" if is_valid_email(email_val) else "<i>မရှိသေးပါ (Not Linked)</i>"
    last_seen = u_rec.get("last_seen") or "—"

    return (
        f"👤 <b>User အချက်အလက်</b>\n"
        f"• Name: {name} ({uname})\n"
        f"• Telegram ID: <code>{uid_str}</code>\n"
        f"• Current Plan: <b>{cur_plan}</b>\n"
        f"• Expires: <code>{exp}</code>\n"
        f"• App Email: {email_txt}\n"
        f"• Last Seen: <code>{last_seen}</code>\n\n"
        f"ပြောင်းလဲလိုသော Plan ကို ရွေးပါ သို့မဟုတ် ရိုက်ပို့ပါ (<code>FREE</code> / <code>PRO</code> / <code>VIP</code>):\n"
        f"<i>(ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)</i>"
    )


def _plan_select_keyboard(uid_str: str) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=3)
    kb.add(
        types.InlineKeyboardButton("FREE", callback_data=f"uc_pickplan_{uid_str}_FREE"),
        types.InlineKeyboardButton("PRO", callback_data=f"uc_pickplan_{uid_str}_PRO"),
        types.InlineKeyboardButton("VIP", callback_data=f"uc_pickplan_{uid_str}_VIP"),
    )
    return kb


def _apply_owner_user_plan(uid_str: str, plan_upper: str) -> str:
    target_uid_int = int(uid_str)
    u_rec = bot_data.setdefault("known_users", {}).setdefault(
        uid_str,
        {"id": target_uid_int, "name": "User", "username": "", "plan": "FREE", "expires_at": "", "email": ""},
    )
    u_rec["plan"] = plan_upper
    u_rec["expires_at"] = "—" if plan_upper == "FREE" else "30 Days Active"
    save_data(bot_data, immediate_supabase=True)

    linked_email = (u_rec.get("email") or "").strip().lower()
    if is_valid_email(linked_email):
        wh_res = call_subscription_webhook_by_email(
            linked_email,
            plan_upper,
            duration_days=0 if plan_upper == "FREE" else 30,
        )
        if wh_res.get("success"):
            wh_line = f"\n🌐 App Webhook: <b>Updated ({linked_email})</b>"
        else:
            wh_line = f"\n⚠️ App Webhook မရပါ ({linked_email}): <code>{wh_res.get('error', '')}</code>"
    else:
        wh_line = "\n⚠️ App Email မရှိသေးပါ (Webhook မပို့ပါ)"

    try:
        bot.send_message(target_uid_int, get_notification_text("plan_update_msg", plan=plan_upper))
    except Exception:
        pass

    return f"✅ {_format_user_label(uid_str)} ၏ Plan ကို <b>{plan_upper}</b> သို့ ပြောင်းပြီးပါပြီ။{wh_line}"
def _extract_uid_from_message(msg: Optional[types.Message]) -> Optional[int]:
    if not msg:
        return None
    blob = f"{msg.text or ''}\n{msg.caption or ''}"
    m = _USER_ID_PATTERN.search(blob)
    if m:
        return int(m.group(1))
    return None


def _send_to_user(target_uid: int, message: types.Message, prefix: str = "Reply") -> str:
    ctype = message.content_type
    txt = (message.text or message.caption or "").strip()
    header = f"📩 <b>{prefix}:</b>"

    if ctype == "text":
        bot.send_message(target_uid, f"{header}\n{txt}" if txt else header)
        return "text"

    if ctype in ("photo", "video", "document", "audio", "voice", "animation"):
        cap = f"{header}\n{txt}" if txt else header
        try:
            bot.copy_message(
                chat_id=target_uid,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
                caption=cap,
                parse_mode="HTML",
            )
        except Exception:
            if ctype == "photo":
                bot.send_photo(target_uid, message.photo[-1].file_id, caption=cap)
            elif ctype == "video":
                bot.send_video(target_uid, message.video.file_id, caption=cap)
            elif ctype == "document":
                bot.send_document(target_uid, message.document.file_id, caption=cap)
            elif ctype == "audio":
                bot.send_audio(target_uid, message.audio.file_id, caption=cap)
            elif ctype == "voice":
                bot.send_voice(target_uid, message.voice.file_id, caption=cap)
            elif ctype == "animation":
                bot.send_animation(target_uid, message.animation.file_id, caption=cap)
        return ctype

    if ctype == "sticker":
        bot.send_message(target_uid, header)
        bot.send_sticker(target_uid, message.sticker.file_id)
        return "sticker"

    bot.send_message(target_uid, header)
    bot.copy_message(chat_id=target_uid, from_chat_id=message.chat.id, message_id=message.message_id)
    return ctype


def _send_user_item_to_topic(
    target_uid: int,
    message: types.Message,
    dest_chat_id: int,
    topic_id: int,
    title_label: str,
    map_name: str = "support_map",
):
    u = bot_data.get("known_users", {}).get(str(target_uid), {})
    tg_u = message.from_user
    u_name = u.get("name") or (f"{tg_u.first_name or ''} {tg_u.last_name or ''}".strip() if tg_u else "User") or "User"
    raw_user = u.get("username") or (tg_u.username if tg_u else "")
    u_user = f"@{raw_user}" if raw_user else "—"
    u_plan = u.get("plan", "FREE")

    header_text = (
        f"{title_label}\n"
        f"📋 <b>အကြောင်းအရာ:</b>\n"
        f"• Name: {u_name} ({u_user})\n"
        f"• User ID: <code>{target_uid}</code>\n"
        f"• Plan: <b>{u_plan}</b>"
    )

    send_kwargs = {"parse_mode": "HTML"}
    if topic_id and int(topic_id) != 0:
        send_kwargs["message_thread_id"] = int(topic_id)

    ctype = message.content_type
    raw_txt = (message.text or message.caption or "").strip()

    if ctype == "text":
        msg_section = (
            f"\n━━━━━━━━━━━━━━\n"
            f"💬 <b>User Massage:</b>\n"
            f"<blockquote>{raw_txt}</blockquote>"
            if raw_txt
            else f"\n━━━━━━━━━━━━━━\n💬 <b>User Massage:</b> <i>(စာသားမပါပါ)</i>"
        )
        sent = bot.send_message(int(dest_chat_id), f"{header_text}{msg_section}", **send_kwargs)
        with _data_lock:
            bot_data.setdefault(map_name, {})[str(sent.message_id)] = target_uid
        save_data(bot_data, immediate_supabase=True)
        return sent, sent

    combined_cap = (
        f"{header_text}\n"
        f"━━━━━━━━━━━━━━\n"
        f"💬 <b>User Massage:</b>\n"
        f"<blockquote>{raw_txt}</blockquote>"
        if raw_txt
        else f"{header_text}\n━━━━━━━━━━━━━━\n💬 <b>User Massage:</b> <i>(Media File ပေးပို့ထားပါသည်)</i>"
    )
    copy_kwargs = {
        "chat_id": int(dest_chat_id),
        "from_chat_id": message.chat.id,
        "message_id": message.message_id,
    }
    if topic_id and int(topic_id) != 0:
        copy_kwargs["message_thread_id"] = int(topic_id)

    if ctype in ("photo", "video", "document", "audio", "voice", "animation"):
        try:
            copied = bot.copy_message(**copy_kwargs, caption=combined_cap, parse_mode="HTML")
            with _data_lock:
                bot_data.setdefault(map_name, {})[str(copied.message_id)] = target_uid
            save_data(bot_data, immediate_supabase=True)
            return copied, copied
        except Exception:
            pass

    try:
        copied = bot.copy_message(**copy_kwargs)
    except Exception:
        copied = bot.forward_message(**copy_kwargs)

    info_sent = bot.send_message(int(dest_chat_id), combined_cap, **send_kwargs)
    with _data_lock:
        target_map = bot_data.setdefault(map_name, {})
        target_map[str(copied.message_id)] = target_uid
        target_map[str(info_sent.message_id)] = target_uid
    save_data(bot_data, immediate_supabase=True)
    return copied, info_sent


def _forward_to_owner_topic(
    target_uid: int,
    actor_id: int,
    note_text: str = "",
    user_msg_text: str = "",
    source_message: Optional[types.Message] = None,
):
    if not ADMIN_GROUP_ID or int(ADMIN_GROUP_ID) == 0:
        return None

    u = bot_data.get("known_users", {}).get(str(target_uid), {})
    src_u = source_message.from_user if source_message else None
    u_name = u.get("name") or (f"{src_u.first_name or ''} {src_u.last_name or ''}".strip() if src_u else "User") or "User"
    raw_user = u.get("username") or (src_u.username if src_u else "")
    u_user = f"@{raw_user}" if raw_user else "—"
    u_plan = u.get("plan", "FREE")

    user_block = f"\n• <b>User Message:</b> <blockquote>{user_msg_text}</blockquote>" if user_msg_text else ""
    note_block = f"\n📝 <b>Admin မှာကြားချက်:</b> <blockquote>{note_text}</blockquote>" if note_text else ""

    text = (
        f"🚨 <b>Escalated to Owner</b>\n"
        f"• <b>User:</b> {u_name} ({u_user})\n"
        f"• <b>User ID:</b> <code>{target_uid}</code>\n"
        f"• <b>Plan:</b> <b>{u_plan}</b>\n"
        f"• <b>Escalated by:</b> <code>{actor_id}</code>"
        f"{note_block}{user_block}\n"
        f"<i>ဤ message ကို Reply လုပ်ပြီး စာ/ပုံ/ဖိုင်/media ပို့ပါက User ဆီ ရောက်ပါမည်။</i>"
    )

    kwargs = {"parse_mode": "HTML"}
    if OWNER_TOPIC_ID and int(OWNER_TOPIC_ID) != 0:
        kwargs["message_thread_id"] = int(OWNER_TOPIC_ID)

    copied_media = None
    if source_message is not None and source_message.content_type != "text":
        copy_kwargs = {
            "chat_id": int(ADMIN_GROUP_ID),
            "from_chat_id": source_message.chat.id,
            "message_id": source_message.message_id,
        }
        if OWNER_TOPIC_ID and int(OWNER_TOPIC_ID) != 0:
            copy_kwargs["message_thread_id"] = int(OWNER_TOPIC_ID)
        try:
            copied_media = bot.copy_message(**copy_kwargs)
        except Exception:
            copied_media = None

    sent = bot.send_message(int(ADMIN_GROUP_ID), text, **kwargs)
    with _data_lock:
        case_map = bot_data.setdefault("owner_case_map", {})
        case_map[str(sent.message_id)] = target_uid
        if copied_media is not None:
            case_map[str(copied_media.message_id)] = target_uid
    save_data(bot_data, immediate_supabase=True)
    return sent
@bot.message_handler(commands=["start"])
def handle_start(message):
    if message.chat.type != "private":
        return
    uid = message.from_user.id
    if is_user_banned(uid):
        bot.reply_to(message, get_notification_text("banned_msg"))
        return

    u = register_or_update_user(message.from_user)
    args = message.text.split()
    if len(args) > 1 and args[1].startswith("ref_"):
        ref_id_str = args[1].replace("ref_", "", 1).strip()
        if ref_id_str.isdigit() and int(ref_id_str) != uid:
            refs = bot_data.setdefault("referrals", {})
            ref_list = refs.setdefault(ref_id_str, [])
            if uid not in ref_list:
                ref_list.append(uid)
                save_data(bot_data, immediate_supabase=True)

    text = get_notification_text("welcome_msg", full_name=u.get("name", "User"), user_id=str(uid))
    bot.send_message(message.chat.id, text, reply_markup=main_menu_keyboard(uid))


@bot.message_handler(commands=["linkemail", "changeemail"])
def handle_link_email_cmd(message):
    if message.chat.type != "private":
        return
    uid = message.from_user.id
    if is_user_banned(uid):
        bot.reply_to(message, get_notification_text("banned_msg"))
        return
    register_or_update_user(message.from_user)
    _user_states[uid] = {"step": "USER_LINK_EMAIL"}
    bot.send_message(message.chat.id, get_notification_text("link_account_prompt"))


@bot.message_handler(commands=["cancel"])
def handle_cancel(message):
    _user_states.pop(message.from_user.id, None)
    bot.reply_to(
        message,
        "✅ လက်ရှိလုပ်ဆောင်ချက်ကို ပယ်ဖျက်လိုက်ပါပြီ။",
        reply_markup=main_menu_keyboard(message.from_user.id),
    )


@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text == "👤 Profile")
def handle_profile(message):
    uid = message.from_user.id
    if is_user_banned(uid):
        bot.reply_to(message, get_notification_text("banned_msg"))
        return
    u = register_or_update_user(message.from_user)
    text, markup = build_profile_view(uid, u)
    bot.send_message(message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data in ("link_account", "change_email", "open_profile"))
def handle_profile_link_callbacks(call):
    uid = call.from_user.id
    if is_user_banned(uid):
        bot.answer_callback_query(call.id, get_notification_text("banned_msg"), show_alert=True)
        return
    u = register_or_update_user(call.from_user)
    bot.answer_callback_query(call.id)

    if call.data == "open_profile":
        _user_states.pop(uid, None)
        text, markup = build_profile_view(uid, u)
        bot.edit_message_text(
            text,
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=markup,
        )
        return

    _user_states[uid] = {"step": "USER_LINK_EMAIL"}
    back_kb = types.InlineKeyboardMarkup().add(
        types.InlineKeyboardButton("⬅️ Back to Profile", callback_data="open_profile")
    )
    bot.edit_message_text(
        get_notification_text("link_account_prompt"),
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        reply_markup=back_kb,
    )


@bot.message_handler(
    func=lambda m: m.chat.type == "private" and _user_states.get(m.from_user.id, {}).get("step") == "USER_LINK_EMAIL",
    content_types=["text"],
)
def handle_user_link_email_input(message):
    uid = message.from_user.id
    if is_user_banned(uid):
        _user_states.pop(uid, None)
        bot.reply_to(message, get_notification_text("banned_msg"))
        return
    email_val = (message.text or "").strip().lower()
    if not is_valid_email(email_val):
        bot.reply_to(
            message,
            "❌ မှန်ကန်သော Email လိပ်စာ ထည့်သွင်းပါ (ဥပမာ: <code>user@example.com</code>) သို့မဟုတ် /cancel နှိပ်ပါ။",
        )
        return

    set_user_linked_email(uid, message.from_user, email_val)
    state_obj = _user_states.pop(uid, {})
    next_plan = state_obj.get("next_plan")

    bot.send_message(
        message.chat.id,
        get_notification_text("link_account_success", email=email_val),
        reply_markup=main_menu_keyboard(uid),
    )

    if next_plan:
        st = bot_data.get("settings", {})
        _user_states[uid] = {"step": "WAITING_SLIP", "plan": next_plan, "email": email_val}
        bot.send_message(
            message.chat.id,
            f"✅ Selected Plan: <b>{next_plan}</b>\n"
            f"• Linked Email: <code>{email_val}</code>\n"
            f"• {em('kpay')} KPay: <code>{st.get('kpay_phone', '')}</code> ({st.get('kpay_name', '')})\n"
            f"• {em('wave')} Wave: <code>{st.get('wave_phone', '')}</code> ({st.get('wave_name', '')})\n"
            f"• Note: {st.get('payment_note', '')}\n\n"
            f"ယခု ငွေလွှဲ <b>Screenshot ဓာတ်ပုံ</b> ပို့ပေးပါ။ (ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)",
        )


@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text == "🎁 Referral")
def handle_referral(message):
    uid = message.from_user.id
    if is_user_banned(uid):
        bot.reply_to(message, get_notification_text("banned_msg"))
        return
    register_or_update_user(message.from_user)
    st = bot_data.get("settings", {})
    ref_count = len(bot_data.get("referrals", {}).get(str(uid), []))
    bot_info = bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{uid}"
    bot.send_message(
        message.chat.id,
        f"🎁 <b>သင့် Referral Link</b>\n"
        f"• Invited Count: <b>{ref_count}</b> ယောက်\n"
        f"• Referral Rate: <b>{st.get('ref_rate', '250 Ks / ယောက်')}</b>\n"
        f"• Pro Target: <b>{st.get('pro_ref_target', '12')}</b> ယောက် | VIP Target: <b>{st.get('vip_ref_target', '20')}</b> ယောက်\n"
        f"• Link: <code>{ref_link}</code>",
        )
@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text == f"{em('gem')} Buy Plan")
def handle_buy_plan(message):
    uid = message.from_user.id
    if is_user_banned(uid):
        bot.reply_to(message, get_notification_text("banned_msg"))
        return
    u = register_or_update_user(message.from_user)
    st = bot_data.get("settings", {})
    msg_text = get_notification_text("buy_plan_msg")
    linked_email = (u.get("email") or "").strip().lower()
    email_line = f"\n🔗 Linked Email: <code>{linked_email}</code>" if is_valid_email(linked_email) else "\n🔗 Linked Email: <i>Not Linked</i>"

    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(f"{em('pro')} Pro Plan — {st.get('pro_price', '')}", callback_data="choose_plan_PRO"),
        types.InlineKeyboardButton(f"{em('vip')} VIP Plan — {st.get('vip_price', '')}", callback_data="choose_plan_VIP"),
    )
    bot.send_message(message.chat.id, f"{msg_text}{email_line}", reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("choose_plan_"))
def handle_choose_plan(call):
    uid = call.from_user.id
    if is_user_banned(uid):
        bot.answer_callback_query(call.id, get_notification_text("banned_msg"), show_alert=True)
        return
    plan = call.data.replace("choose_plan_", "", 1)
    st = bot_data.get("settings", {})
    u = register_or_update_user(call.from_user)
    saved_email = (u.get("email") or "").strip().lower()
    bot.answer_callback_query(call.id)

    pay_info = (
        f"✅ Selected Plan: <b>{plan}</b>\n"
        f"• {em('kpay')} KPay: <code>{st.get('kpay_phone', '')}</code> ({st.get('kpay_name', '')})\n"
        f"• {em('wave')} Wave: <code>{st.get('wave_phone', '')}</code> ({st.get('wave_name', '')})\n"
        f"• Note: {st.get('payment_note', '')}\n\n"
    )

    if is_valid_email(saved_email):
        _user_states[uid] = {"step": "WAITING_SLIP", "plan": plan, "email": saved_email}
        kb = types.InlineKeyboardMarkup().add(
            types.InlineKeyboardButton("✏️ Change Email", callback_data=f"buy_change_email_{plan}")
        )
        bot.send_message(
            call.message.chat.id,
            f"{pay_info}📧 ချိတ်ဆက်ထားသော Email: <code>{saved_email}</code>\n"
            f"ယခု ငွေလွှဲ <b>Screenshot ဓာတ်ပုံ</b> ပို့ပေးပါ (Email ပြောင်းလိုပါက အောက်ပါခလုတ်နှိပ်ပါ)။",
            reply_markup=kb,
        )
    else:
        _user_states[uid] = {"step": "WAITING_EMAIL", "plan": plan}
        bot.send_message(
            call.message.chat.id,
            f"{pay_info}ကျေးဇူးပြု၍ App တွင် အသုံးပြုထားသော <b>Email</b> ကို ရိုက်ပို့ပါ။ (ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)",
        )


@bot.callback_query_handler(func=lambda call: call.data.startswith("buy_change_email_"))
def handle_buy_change_email(call):
    uid = call.from_user.id
    plan = call.data.replace("buy_change_email_", "", 1)
    _user_states[uid] = {"step": "USER_LINK_EMAIL", "next_plan": plan}
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, get_notification_text("link_account_prompt"))


@bot.message_handler(
    func=lambda m: m.chat.type == "private" and _user_states.get(m.from_user.id, {}).get("step") == "WAITING_EMAIL",
    content_types=["text"],
)
def handle_user_email(message):
    uid = message.from_user.id
    if is_user_banned(uid):
        _user_states.pop(uid, None)
        bot.reply_to(message, get_notification_text("banned_msg"))
        return
    email = (message.text or "").strip().lower()
    if not is_valid_email(email):
        bot.reply_to(message, "❌ မှန်ကန်သော Email လိပ်စာ ရိုက်ထည့်ပါ။ (ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)")
        return
    u_rec = set_user_linked_email(uid, message.from_user, email)
    prev = _user_states.get(uid, {})
    _user_states[uid] = {
        "step": "WAITING_SLIP",
        "plan": prev.get("plan", "PRO"),
        "email": u_rec["email"],
    }
    bot.send_message(
        message.chat.id,
        f"✅ Email: <code>{email}</code> (Profile ထဲတွင် သိမ်းဆည်းပြီးပါပြီ)\nယခု ငွေလွှဲ <b>Screenshot ဓာတ်ပုံ</b> ပို့ပေးပါ။ (ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)",
    )


@bot.message_handler(
    func=lambda m: m.chat.type == "private" and _user_states.get(m.from_user.id, {}).get("step") == "WAITING_SLIP",
    content_types=["photo"],
)
def handle_user_slip(message):
    uid = message.from_user.id
    if is_user_banned(uid):
        _user_states.pop(uid, None)
        bot.reply_to(message, get_notification_text("banned_msg"))
        return
    state = _user_states.pop(uid, {})
    plan = state.get("plan", "PRO")
    u = register_or_update_user(message.from_user)
    email = (state.get("email") or u.get("email") or "").strip().lower()
    if is_valid_email(email) and email != u.get("email"):
        u["email"] = email
        save_data(bot_data, immediate_supabase=True)

    if not ADMIN_GROUP_ID:
        bot.send_message(
            message.chat.id,
            "❌ ADMIN_GROUP_ID မသတ်မှတ်ရသေးသဖြင့် Slip ပို့မရပါ။ Admin ကို ဆက်သွယ်ပါ။",
            reply_markup=main_menu_keyboard(uid),
        )
        return

    photo_id = message.photo[-1].file_id
    caption = (
        f"🧾 <b>New Payment Slip</b>\n"
        f"• User: {u.get('name')} (@{u.get('username')})\n"
        f"• User ID: <code>{uid}</code>\n"
        f"• Plan: <b>{plan}</b>\n"
        f"• Email: <code>{email or '—'}</code>"
    )
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Approve", callback_data=f"slip_app_{uid}_{plan}"),
        types.InlineKeyboardButton("❌ Reject", callback_data=f"slip_rej_{uid}_{plan}"),
        types.InlineKeyboardButton("⚠️ ငွေမလုံလောက်ပါ", callback_data=f"slip_low_{uid}_{plan}"),
        types.InlineKeyboardButton("🚫 Spam/Ban", callback_data=f"slip_ban_{uid}_{plan}"),
    )
    try:
        kwargs = {"caption": caption, "reply_markup": markup}
        if OWNER_TOPIC_ID:
            kwargs["message_thread_id"] = int(OWNER_TOPIC_ID)
        bot.send_photo(int(ADMIN_GROUP_ID), photo_id, **kwargs)
        bot.send_message(
            message.chat.id,
            get_notification_text("slip_submitted_msg", plan=plan, email=email),
            reply_markup=main_menu_keyboard(uid),
        )
    except Exception as e:
        bot.send_message(
            message.chat.id,
            f"❌ Slip ပို့ရာတွင် Error တက်ပါသည်: <code>{e}</code>",
            reply_markup=main_menu_keyboard(uid),
        )


@bot.callback_query_handler(
    func=lambda call: call.data.startswith(("slip_app_", "slip_rej_", "slip_low_", "slip_ban_"))
)
def handle_slip_decision(call):
    uid_actor = call.from_user.id
    parts = call.data.split("_")
    action = parts[1]
    target_uid = int(parts[2])
    plan = (parts[3] if len(parts) > 3 else "PRO").strip().upper()

    perm_needed = "can_approve" if action == "app" else ("can_ban_spam" if action == "ban" else "can_reject")
    if not check_admin_permission(uid_actor, perm_needed):
        bot.answer_callback_query(call.id, "❌ ခွင့်ပြုချက် မရှိပါ။", show_alert=True)
        return

    target_str = str(target_uid)
    user_info = bot_data.setdefault("known_users", {}).setdefault(
        target_str,
        {"id": target_uid, "name": "User", "username": "", "plan": "FREE", "expires_at": "", "email": ""},
    )

    if action == "app":
        user_info["plan"] = plan
        user_info["expires_at"] = "30 Days Active"
        save_data(bot_data, immediate_supabase=True)

        linked_email = (user_info.get("email") or "").strip().lower()
        if is_valid_email(linked_email):
            wh_res = call_subscription_webhook_by_email(linked_email, plan, 30)
            if wh_res.get("success"):
                wh_note = f"\n🌐 App Webhook: <b>Updated ({linked_email})</b>"
            else:
                wh_note = f"\n⚠️ App Webhook မရပါ ({linked_email}): <code>{wh_res.get('error', '')}</code>"
        else:
            wh_note = "\n⚠️ App Email မရှိသေးပါ (Webhook မပို့ပါ)"

        bot.edit_message_caption(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            caption=(call.message.caption or "") + f"\n\n✅ <b>APPROVED</b> by <code>{uid_actor}</code>{wh_note}",
        )
        try:
            bot.send_message(target_uid, get_notification_text("slip_approved_msg", plan=plan))
        except Exception:
            pass

    elif action == "low":
        save_data(bot_data, immediate_supabase=True)
        bot.edit_message_caption(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            caption=(call.message.caption or "") + f"\n\n⚠️ <b>INSUFFICIENT AMOUNT</b> by <code>{uid_actor}</code>",
        )
        try:
            bot.send_message(target_uid, get_notification_text("slip_low_msg", plan=plan))
        except Exception:
            pass

    elif action == "ban":
        if target_uid == OWNER_ID:
            bot.answer_callback_query(call.id, "⚠️ Owner ကို Ban လို့မရပါ။", show_alert=True)
            return
        banned = bot_data.setdefault("banned_users", [])
        if target_uid not in banned:
            banned.append(target_uid)
        save_data(bot_data, immediate_supabase=True)
        bot.edit_message_caption(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            caption=(call.message.caption or "") + f"\n\n🚫 <b>SPAM / BANNED</b> by <code>{uid_actor}</code>",
        )
        try:
            bot.send_message(target_uid, get_notification_text("banned_msg"))
        except Exception:
            pass

    else:
        save_data(bot_data, immediate_supabase=True)
        bot.edit_message_caption(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            caption=(call.message.caption or "") + f"\n\n❌ <b>REJECTED</b> by <code>{uid_actor}</code>",
        )
        try:
            bot.send_message(target_uid, get_notification_text("slip_rejected_msg", plan=plan))
        except Exception:
            pass

    bot.answer_callback_query(call.id, "Done")
@bot.message_handler(commands=["ban"])
def handle_ban_cmd(message):
    if not check_admin_permission(message.from_user.id, "can_ban_spam"):
        bot.reply_to(message, "❌ ခွင့်ပြုချက် မရှိပါ။")
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "အသုံးပြုပုံ: <code>/ban user_id</code>")
        return
    target_id = int(parts[1])
    if target_id == OWNER_ID:
        bot.reply_to(message, "⚠️ Owner ကို Ban လို့မရပါ။")
        return
    banned = bot_data.setdefault("banned_users", [])
    if target_id not in banned:
        banned.append(target_id)
        save_data(bot_data, immediate_supabase=True)
    bot.reply_to(message, f"🚫 User <code>{target_id}</code> ကို Ban လိုက်ပါပြီ။")


@bot.message_handler(commands=["unban"])
def handle_unban_cmd(message):
    if not check_admin_permission(message.from_user.id, "can_ban_spam"):
        bot.reply_to(message, "❌ ခွင့်ပြုချက် မရှိပါ။")
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "အသုံးပြုပုံ: <code>/unban user_id</code>")
        return
    target_id = int(parts[1])
    banned = bot_data.setdefault("banned_users", [])
    if target_id in banned:
        banned.remove(target_id)
        save_data(bot_data, immediate_supabase=True)
    bot.reply_to(message, f"✅ User <code>{target_id}</code> ကို Unban လိုက်ပါပြီ။")


@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text in ("📩 Support", "💬 Chat with Admin"))
def handle_support_menu(message):
    uid = message.from_user.id
    if is_user_banned(uid):
        bot.reply_to(message, get_notification_text("banned_msg"))
        return
    register_or_update_user(message.from_user)

    if message.text == "📩 Support":
        _user_states[uid] = {"step": "WAITING_SUPPORT", "route": "support"}
        owner_user = (bot_data.get("settings", {}).get("support_username") or "boostmmowner").lstrip("@")
        bot.send_message(
            message.chat.id,
            f"📩 <b>Support & Owner Contact</b>\n"
            f"• Owner: <b>@{owner_user}</b>\n\n"
            f"စာ၊ ပုံ၊ ဗီဒီယို၊ ဖိုင်၊ voice၊ sticker အစရှိသည်တို့ကို ဤ Chat ထဲတွင် ပို့နိုင်ပါသည်။\n"
            f"<i>ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ။</i>",
        )
    else:
        _user_states[uid] = {"step": "WAITING_SUPPORT", "route": "admin_chat"}
        bot.send_message(
            message.chat.id,
            f"💬 <b>Chat with Admin</b>\n\n{get_notification_text('support_prompt')}\n\n"
            f"<i>ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ။</i>",
        )


@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text == "📜 Policy")
def handle_policy(message):
    if is_user_banned(message.from_user.id):
        bot.reply_to(message, get_notification_text("banned_msg"))
        return
    bot.send_message(message.chat.id, get_notification_text("policy_msg"))


@bot.message_handler(
    func=lambda m: m.chat.type == "private" and _user_states.get(m.from_user.id, {}).get("step") == "WAITING_SUPPORT",
    content_types=["text", "photo", "video", "document", "audio", "voice", "animation", "sticker", "video_note", "location", "contact"],
)
def handle_user_support_message(message):
    uid = message.from_user.id
    if is_user_banned(uid):
        _user_states.pop(uid, None)
        bot.reply_to(message, get_notification_text("banned_msg"))
        return
    route = _user_states.get(uid, {}).get("route", "admin_chat")
    register_or_update_user(message.from_user)

    if not ADMIN_GROUP_ID or int(ADMIN_GROUP_ID) == 0:
        _user_states.pop(uid, None)
        bot.send_message(message.chat.id, "❌ ADMIN_GROUP_ID မသတ်မှတ်ရသေးပါ။")
        return

    try:
        if route == "support":
            _send_user_item_to_topic(
                target_uid=uid,
                message=message,
                dest_chat_id=int(ADMIN_GROUP_ID),
                topic_id=int(OWNER_TOPIC_ID or 0),
                title_label="📩 <b>Support / Owner Contact</b>",
                map_name="owner_case_map",
            )
            _user_states.pop(uid, None)
            bot.send_message(message.chat.id, "✅ Owner Topic သို့ ပို့ပြီးပါပြီ။")
        else:
            _send_user_item_to_topic(
                target_uid=uid,
                message=message,
                dest_chat_id=int(ADMIN_GROUP_ID),
                topic_id=int(ADMIN_CHAT_ID or 0),
                title_label="💬 <b>Chat with Admin</b>",
                map_name="support_map",
            )
            _user_states.pop(uid, None)
            bot.send_message(message.chat.id, "✅ Admin Topic သို့ ပို့ပြီးပါပြီ။")
    except Exception as e:
        _user_states.pop(uid, None)
        bot.send_message(message.chat.id, f"❌ ပို့ရာတွင် Error တက်ပါသည်: <code>{e}</code>")


@bot.message_handler(commands=["escalate", "owner"])
def handle_escalate(message):
    actor_id = message.from_user.id
    if actor_id != OWNER_ID and not check_admin_permission(actor_id, "can_reply_support"):
        bot.reply_to(message, "❌ ခွင့်ပြုချက် မရှိပါ။")
        return

    target_uid = None
    user_msg_text = ""
    source_msg = None

    if message.reply_to_message:
        rep = message.reply_to_message
        source_msg = rep
        rep_id = str(rep.message_id)
        mapped = bot_data.get("support_map", {}).get(rep_id) or bot_data.get("owner_case_map", {}).get(rep_id)
        target_uid = int(mapped) if mapped is not None else _extract_uid_from_message(rep)
        user_msg_text = (rep.text or rep.caption or "").strip()

    parts = (message.text or "").split(maxsplit=1)
    arg_str = parts[1].strip() if len(parts) >= 2 else ""
    note = ""

    if not target_uid:
        if arg_str:
            id_and_note = arg_str.split(maxsplit=1)
            if id_and_note[0].isdigit():
                target_uid = int(id_and_note[0])
                note = id_and_note[1].strip() if len(id_and_note) >= 2 else ""
    else:
        note = arg_str

    if not target_uid:
        bot.reply_to(
            message,
            "⚠️ Message ကို Reply လုပ်ပြီး <code>/escalate</code> (သို့မဟုတ် <code>/escalate မှာကြားချက်</code>) ရိုက်ပါ\n"
            "သို့မဟုတ် <code>/escalate &lt;user_id&gt; [မှာကြားချက်]</code> ရိုက်ပါ။",
        )
        return

    sent = _forward_to_owner_topic(
        target_uid=target_uid,
        actor_id=actor_id,
        note_text=note,
        user_msg_text=user_msg_text,
        source_message=source_msg,
    )
    if sent:
        status_msg = "မှာကြားချက်နှင့်အတူ " if note else ""
        bot.reply_to(message, f"✅ User <code>{target_uid}</code> ကို {status_msg}Owner Topic ထံ လွှဲပြီးပါပြီ။")
    else:
        bot.reply_to(message, "❌ ADMIN_GROUP_ID မသတ်မှတ်ရသေးပါ။")


@bot.message_handler(
    func=lambda m: (
        m.reply_to_message is not None
        and (m.from_user.id == OWNER_ID or check_admin_permission(m.from_user.id, "can_reply_support"))
    ),
    content_types=["text", "photo", "video", "document", "audio", "voice", "animation", "sticker"],
)
def handle_admin_or_owner_reply(message):
    rep = message.reply_to_message
    rep_id = str(rep.message_id)

    owner_uid = bot_data.get("owner_case_map", {}).get(rep_id)
    if owner_uid is not None:
        try:
            kind = _send_to_user(int(owner_uid), message, prefix="Owner Reply")
            bot.reply_to(message, f"✅ User <code>{owner_uid}</code> ဆီ ({kind}) ပြန်ပို့ပြီးပါပြီ။")
        except Exception as e:
            bot.reply_to(message, f"❌ Error: <code>{e}</code>")
        return

    sup_uid = bot_data.get("support_map", {}).get(rep_id)
    if sup_uid is not None:
        try:
            kind = _send_to_user(int(sup_uid), message, prefix="Admin Reply")
            bot.reply_to(message, f"✅ User <code>{sup_uid}</code> ဆီ ({kind}) ပြန်ပို့ပြီးပါပြီ။")
        except Exception as e:
            bot.reply_to(message, f"❌ Error: <code>{e}</code>")
        return

    fallback_uid = _extract_uid_from_message(rep)
    if fallback_uid is not None:
        try:
            kind = _send_to_user(fallback_uid, message, prefix="Reply")
            bot.reply_to(message, f"✅ User <code>{fallback_uid}</code> ဆီ ({kind}) ပြန်ပို့ပြီးပါပြီ။")
        except Exception as e:
            bot.reply_to(message, f"❌ Error: <code>{e}</code>")
@bot.message_handler(func=lambda m: m.chat.type == "private" and m.from_user.id == OWNER_ID and m.text == "⚙️ Owner Menu")
def handle_owner_menu(message):
    _user_states.pop(OWNER_ID, None)
    bot.send_message(message.chat.id, build_owner_panel_text(), reply_markup=owner_panel_keyboard())


@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID)
def handle_owner_callbacks(call):
    data = call.data

    if data == "back_owner_panel":
        _user_states.pop(OWNER_ID, None)
        bot.answer_callback_query(call.id)
        bot.edit_message_text(
            build_owner_panel_text(),
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=owner_panel_keyboard(),
        )
        return

    if data == "sync_supa_now":
        ok = sync_to_supabase_now(bot_data)
        bot.answer_callback_query(call.id, "✅ Supabase Sync OK" if ok else "❌ Supabase Sync Failed", show_alert=True)
        bot.edit_message_text(
            build_owner_panel_text(),
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=owner_panel_keyboard(),
        )
        return

    if data == "view_settings":
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, build_owner_panel_text())
        return

    edit_prompts = {
        "edit_kpay": ("SET_KPAY", "KPay ဖုန်းနံပါတ်နှင့် အမည်ကို ပို့ပါ (ဥပမာ: 09123456789 | Ko Myo):"),
        "edit_wave": ("SET_WAVE", "Wave ဖုန်းနံပါတ်နှင့် အမည်ကို ပို့ပါ (ဥပမာ: 09123456789 | Ko Myo):"),
        "edit_pay_note": ("SET_PAY_NOTE", "Payment Note အသစ်ကို ရိုက်ပို့ပါ:"),
        "edit_pro_price": ("SET_PRO_PRICE", "Pro Plan ဈေးနှုန်း အသစ်ကို ရိုက်ပို့ပါ (ဥပမာ: 10,000 Ks / 1 Month):"),
        "edit_vip_price": ("SET_VIP_PRICE", "VIP Plan ဈေးနှုန်း အသစ်ကို ရိုက်ပို့ပါ (ဥပမာ: 25,000 Ks / 1 Month):"),
        "edit_ref_rate": ("SET_REF_RATE", "Referral Rate (ကိန်းဂဏန်း/သတ်မှတ်ချက်) ကို ရိုက်ပို့ပါ (ဥပမာ: 250 Ks / ယောက်):"),
        "edit_ref_targets": ("SET_REF_TARGETS", "Pro Ref Target နှင့် VIP Ref Target ကို ရိုက်ပို့ပါ (ဥပမာ: 12 | 20):"),
        "edit_support": ("SET_SUPPORT", "Support / Owner Username (@ မပါ) ကို ရိုက်ပို့ပါ:"),
        "broadcast_start": ("SET_BROADCAST", "Users အားလုံးထံ ပို့မည့် Broadcast စာကို ရိုက်ပို့ပါ:"),
    }

    if data in edit_prompts:
        step_name, prompt_text = edit_prompts[data]
        _user_states[OWNER_ID] = {"step": step_name}
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, f"{prompt_text}\n(ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)")
        return

    if data == "adm_menu":
        admins = bot_data.get("admin_config", {}).get("admins", {})
        lines = ["👮 <b>Admin List</b>"]
        if not admins:
            lines.append("Admin မရှိသေးပါ။")
        else:
            for aid in admins:
                lines.append(f"• {_format_user_label(aid)}")
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton("➕ Add Admin", callback_data="adm_add"),
            types.InlineKeyboardButton("➖ Remove Admin", callback_data="adm_remove"),
        )
        for aid in admins:
            markup.add(types.InlineKeyboardButton(f"🔧 Perms: {aid}", callback_data=f"adm_perms_{aid}"))
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "\n".join(lines), reply_markup=markup)
        return

    if data == "adm_add":
        _user_states[OWNER_ID] = {"step": "ADM_ADD"}
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "ထည့်မည့် Admin ၏ Telegram User ID ကို ရိုက်ပို့ပါ: (ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)")
        return

    if data == "adm_remove":
        _user_states[OWNER_ID] = {"step": "ADM_REMOVE"}
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "ဖယ်ရှားမည့် Admin ၏ Telegram User ID ကို ရိုက်ပို့ပါ: (ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)")
        return

    if data.startswith("adm_perms_"):
        aid_str = data.replace("adm_perms_", "", 1)
        adm = bot_data.get("admin_config", {}).get("admins", {}).get(aid_str, {})
        bot.answer_callback_query(call.id)
        bot.edit_message_text(
            f"🔧 Permissions for {_format_user_label(aid_str)}:",
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=single_admin_perm_keyboard(aid_str, adm),
        )
        return

    if data.startswith("adm_toggle_"):
        rest = data.replace("adm_toggle_", "", 1)
        aid_str = rest.split("_")[-1]
        perm_key = rest[: -(len(aid_str) + 1)]
        adm = bot_data.setdefault("admin_config", {}).setdefault("admins", {}).setdefault(aid_str, {})
        adm[perm_key] = not bool(adm.get(perm_key, False))
        save_data(bot_data, immediate_supabase=True)
        bot.answer_callback_query(call.id, "Updated & Synced")
        bot.edit_message_reply_markup(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=single_admin_perm_keyboard(aid_str, adm),
        )
        return

    if data == "uc_menu":
        known_cnt = len(bot_data.get("known_users", {}))
        banned_list = bot_data.get("banned_users", [])
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("💎 Set User Plan", callback_data="uc_set_plan"),
            types.InlineKeyboardButton("🚫 Ban User", callback_data="uc_ban"),
            types.InlineKeyboardButton("✅ Unban User", callback_data="uc_unban"),
            types.InlineKeyboardButton("📋 Banned List", callback_data="uc_banned_list"),
        )
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            f"👥 <b>User Control</b>\n"
            f"• Known Users: <b>{known_cnt}</b> | Banned Users: <b>{len(banned_list)}</b>\n"
            f"• Commands: <code>/ban user_id</code> , <code>/unban user_id</code>",
            reply_markup=markup,
        )
        return

    if data == "uc_set_plan":
        _user_states[OWNER_ID] = {"step": "UC_ASK_UID"}
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            "🆔 Plan ပြောင်းလိုသော User ၏ <b>Telegram ID</b> ကို ရိုက်ပို့ပါ:\n(ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)",
        )
        return

    if data.startswith("uc_pickplan_"):
        parts = data.split("_")
        if len(parts) >= 4:
            uid_str = parts[2]
            plan_upper = parts[3].upper()
            if uid_str.isdigit() and plan_upper in ("FREE", "PRO", "VIP"):
                _user_states.pop(OWNER_ID, None)
                bot.answer_callback_query(call.id, "Updating...")
                result_msg = _apply_owner_user_plan(uid_str, plan_upper)
                bot.send_message(call.message.chat.id, result_msg)
                return

    if data == "uc_ban":
        _user_states[OWNER_ID] = {"step": "UC_BAN"}
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "Ban လုပ်မည့် User ၏ Telegram User ID ကို ရိုက်ပို့ပါ:\n(ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)")
        return

    if data == "uc_unban":
        _user_states[OWNER_ID] = {"step": "UC_UNBAN"}
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "Unban လုပ်မည့် User ၏ Telegram User ID ကို ရိုက်ပို့ပါ:\n(ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)")
        return

    if data == "uc_banned_list":
        banned_list = bot_data.get("banned_users", [])
        lines = ["🚫 <b>Banned Users</b>"]
        if not banned_list:
            lines.append("Banned ဖြစ်နေသူ မရှိပါ။")
        else:
            for bid in banned_list:
                lines.append(f"• {_format_user_label(str(bid))}")
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "\n".join(lines))
        return

    if data == "notif_menu":
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            build_notification_summary_text(),
            reply_markup=notification_mgmt_keyboard(),
        )
        return

    if data.startswith("notif_edit_"):
        notif_key = data.replace("notif_edit_", "", 1)
        if notif_key not in NOTIFICATION_LABELS:
            bot.answer_callback_query(call.id, "Invalid key", show_alert=True)
            return
        cur_val = get_notification_text(notif_key)
        _user_states[OWNER_ID] = {"step": "EDIT_NOTIF", "notif_key": notif_key}
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            f"✏️ <b>Edit {NOTIFICATION_LABELS[notif_key]}</b> (<code>{notif_key}</code>)\n"
            f"လက်ရှိစာ:\n<code>{cur_val}</code>\n\n"
            f"Message အသစ်ကို ရိုက်ပို့ပါ။ (ပယ်ဖျက်လိုပါက /cancel ရိုက်ပါ)",
        )
        return

    if data == "notif_reset_all":
        bot_data["notifications"] = json.loads(json.dumps(DEFAULT_DATA["notifications"]))
        save_data(bot_data, immediate_supabase=True)
        bot.answer_callback_query(call.id, "✅ Default Notifications Reset & Synced", show_alert=True)
        bot.edit_message_text(
            build_notification_summary_text(),
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=notification_mgmt_keyboard(),
        )
        return

    bot.answer_callback_query(call.id)


@bot.message_handler(
    func=lambda m: m.chat.type == "private" and m.from_user.id == OWNER_ID and OWNER_ID in _user_states,
    content_types=["text"],
)
def handle_owner_input(message):
    st_obj = _user_states.pop(OWNER_ID, {})
    step = st_obj.get("step", "")
    text = (message.text or "").strip()
    st = bot_data.setdefault("settings", {})

    if step == "SET_KPAY":
        if "|" in text:
            ph, nm = [x.strip() for x in text.split("|", 1)]
            st["kpay_phone"], st["kpay_name"] = ph, nm
        else:
            st["kpay_phone"] = text
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, "✅ KPay ဆက်တင်ကို Supabase ထဲသို့ သိမ်းဆည်းပြီးပါပြီ။")

    elif step == "SET_WAVE":
        if "|" in text:
            ph, nm = [x.strip() for x in text.split("|", 1)]
            st["wave_phone"], st["wave_name"] = ph, nm
        else:
            st["wave_phone"] = text
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, "✅ Wave ဆက်တင်ကို Supabase ထဲသို့ သိမ်းဆည်းပြီးပါပြီ။")

    elif step == "SET_PAY_NOTE":
        st["payment_note"] = text
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, "✅ Payment Note ကို Supabase ထဲသို့ သိမ်းဆည်းပြီးပါပြီ။")

    elif step == "SET_PRO_PRICE":
        st["pro_price"] = text
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, "✅ Pro Price ကို Supabase ထဲသို့ သိမ်းဆည်းပြီးပါပြီ။")

    elif step == "SET_VIP_PRICE":
        st["vip_price"] = text
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, "✅ VIP Price ကို Supabase ထဲသို့ သိမ်းဆည်းပြီးပါပြီ။")

    elif step == "SET_REF_RATE":
        st["ref_rate"] = text
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, "✅ Referral Rate ကို Supabase ထဲသို့ သိမ်းဆည်းပြီးပါပြီ။")

    elif step == "SET_REF_TARGETS":
        if "|" in text:
            p_t, v_t = [x.strip() for x in text.split("|", 1)]
            st["pro_ref_target"] = p_t
            st["vip_ref_target"] = v_t
        else:
            st["pro_ref_target"] = text
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, "✅ Pro/VIP Referral Targets ကို Supabase ထဲသို့ သိမ်းဆည်းပြီးပါပြီ။")

    elif step == "SET_SUPPORT":
        st["support_username"] = text.lstrip("@")
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, "✅ Support / Owner Username ကို Supabase ထဲသို့ သိမ်းဆည်းပြီးပါပြီ။")

    elif step == "EDIT_NOTIF":
        notif_key = st_obj.get("notif_key", "")
        if notif_key not in NOTIFICATION_LABELS:
            bot.reply_to(message, "❌ Notification key မှားယွင်းနေပါသည်။")
            return
        bot_data.setdefault("notifications", {})[notif_key] = text
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(
            message,
            f"✅ <b>{NOTIFICATION_LABELS[notif_key]}</b> ကို Update လုပ်ပြီး Supabase ထဲ သိမ်းဆည်းပြီးပါပြီ။",
            reply_markup=notification_mgmt_keyboard(),
        )

    elif step == "ADM_ADD":
        if not text.isdigit():
            bot.reply_to(message, "❌ User ID က ဂဏန်းသီးသန့် ဖြစ်ရပါမည်။ (/cancel ဖြင့် ပယ်ဖျက်နိုင်သည်)")
            return
        admins = bot_data.setdefault("admin_config", {}).setdefault("admins", {})
        admins[text] = {"can_approve": True, "can_reject": True, "can_ban_spam": False, "can_reply_support": True}
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, f"✅ Admin {_format_user_label(text)} ကို ထည့်ပြီးပါပြီ။")

    elif step == "ADM_REMOVE":
        if not text.isdigit():
            bot.reply_to(message, "❌ User ID က ဂဏန်းသီးသန့် ဖြစ်ရပါမည်။ (/cancel ဖြင့် ပယ်ဖျက်နိုင်သည်)")
            return
        admins = bot_data.setdefault("admin_config", {}).setdefault("admins", {})
        admins.pop(text, None)
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, f"✅ Admin <code>{text}</code> ကို ဖယ်ရှားပြီးပါပြီ။")

    elif step == "UC_ASK_UID":
        if not text.isdigit():
            _user_states[OWNER_ID] = {"step": "UC_ASK_UID"}
            bot.reply_to(message, "❌ Telegram User ID က ဂဏန်းသီးသန့် ဖြစ်ရပါမည်။ ထပ်မံရိုက်ပို့ပါ (သို့မဟုတ် /cancel)။")
            return
        uid_str = text
        _user_states[OWNER_ID] = {"step": "UC_SET_PLAN", "target_uid": uid_str}
        bot.send_message(
            message.chat.id,
            _build_user_info_for_plan_step(uid_str),
            reply_markup=_plan_select_keyboard(uid_str),
        )

    elif step == "UC_SET_PLAN":
        uid_str = str(st_obj.get("target_uid") or "").strip()
        plan_upper = text.upper()
        if "|" in text:
            left_part, right_part = [x.strip() for x in text.split("|", 1)]
            if left_part.isdigit():
                uid_str = left_part
            plan_upper = right_part.upper()

        if not uid_str.isdigit() or plan_upper not in ("FREE", "PRO", "VIP"):
            _user_states[OWNER_ID] = {"step": "UC_SET_PLAN", "target_uid": uid_str}
            bot.reply_to(message, "❌ Plan ကို <code>FREE</code> / <code>PRO</code> / <code>VIP</code> ထဲမှ ရွေးပါ သို့မဟုတ် ရိုက်ပို့ပါ။")
            return

        result_msg = _apply_owner_user_plan(uid_str, plan_upper)
        bot.reply_to(message, result_msg)

    elif step == "UC_BAN":
        if not text.isdigit():
            bot.reply_to(message, "❌ User ID က ဂဏန်းသီးသန့် ဖြစ်ရပါမည်။")
            return
        target_id = int(text)
        if target_id == OWNER_ID:
            bot.reply_to(message, "⚠️ Owner ကို Ban လို့မရပါ။")
            return
        banned = bot_data.setdefault("banned_users", [])
        if target_id not in banned:
            banned.append(target_id)
            save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, f"🚫 {_format_user_label(text)} ကို Ban လိုက်ပါပြီ။")

    elif step == "UC_UNBAN":
        if not text.isdigit():
            bot.reply_to(message, "❌ User ID က ဂဏန်းသီးသန့် ဖြစ်ရပါမည်။")
            return
        target_id = int(text)
        banned = bot_data.setdefault("banned_users", [])
        if target_id in banned:
            banned.remove(target_id)
            save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, f"✅ {_format_user_label(text)} ကို Unban လိုက်ပါပြီ။")

    elif step == "SET_BROADCAST":
        sent_ok = 0
        for uid_str in list(bot_data.get("known_users", {}).keys()):
            try:
                bot.send_message(int(uid_str), f"📢 <b>Announcement</b>\n\n{text}")
                sent_ok += 1
            except Exception:
                pass
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, f"✅ Broadcast ကို User <b>{sent_ok}</b> ဦးထံ ပို့ပြီးပါပြီ။")


class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"AYK Bot is alive!")

    def log_message(self, format, *args):
        return


def run_health_server():
    server = HTTPServer(("0.0.0.0", PORT), HealthCheckHandler)
    print(f"Health server started on port {PORT}")
    server.serve_forever()


if __name__ == "__main__":
    threading.Thread(target=run_health_server, daemon=True).start()
    if supabase_enabled():
        print(f"Supabase sync enabled on table: {SUPABASE_TABLE}")
        sync_to_supabase_now(bot_data)
    else:
        print("Supabase env vars not set")
    print("Starting Telegram Bot Polling...")
    bot.infinity_polling(skip_pending=True)
        
