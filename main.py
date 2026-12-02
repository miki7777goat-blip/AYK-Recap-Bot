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
    
