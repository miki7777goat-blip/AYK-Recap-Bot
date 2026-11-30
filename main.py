import os
import re
import json
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timezone
import requests
import telebot
from telebot import types

# ================= ENVIRONMENT VARIABLES =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "0"))
SUPPORT_TOPIC_ID = int(os.getenv("SUPPORT_TOPIC_ID", "148"))
ADMIN_CHAT_ID = int(os.getenv("ADMIN_CHAT_ID", "99"
def _get_admin_chat_id() -> int:
    return ADMIN_CHAT_ID or ADMIN_GROUP_ID                              
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
PORT = int(os.getenv("PORT", "10000"))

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

DEFAULT_DATA = {
    "settings": {
        "kpay_phone": "09xxxxxxxxx",
        "kpay_name": "Owner Name",
        "wave_phone": "09xxxxxxxxx",
        "wave_name": "Owner Name",
        "payment_note": "ငွေလွှဲပြီးပါက App ထဲတွင် ဖွင့်ထားသော Email နှင့် Screenshot ပို့ရန် လိုအပ်ပါသည်။",
        "pro_price": "3000 Ks / 1 Month",
        "vip_price": "5000 Ks / 1 Month",
        "ref_rate": "250 Ks / ယောက်",
        "pro_ref_target": "12",
        "vip_ref_target": "20",
        "support_username": "boostmmowner",
        "support_topic_id": SUPPORT_TOPIC_ID,
    },
    "notifications": {
        "welcome_msg": "🎉 မင်္ဂလာပါ {full_name}!\nAYK Recap Bot မှ ကြိုဆိုပါသည်။",
        "buy_plan_msg": "🛒 ဝယ်ယူလိုသော Plan ကို ရွေးချယ်ပါ။",
        "support_prompt": "📩 မေးလိုသည်များ သို့မဟုတ် အကူအညီ လိုအပ်ပါက ဤ Chat ထဲတွင် စာရိုက်ပို့ပါ။",
        "plan_update_msg": "🚀 ဂုဏ်ယူပါတယ် သင့် Plan Update ဖြစ်သွားပါပြီ App သင့်",
        "policy_msg": "📜 ဝန်ဆောင်မှု စည်းမျဉ်းစည်းကမ်းများကို လိုက်နာပါ။",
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

def load_from_supabase() -> dict | None:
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

bot_data = load_data()
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
def call_subscription_webhook(email: str, plan: str, duration_days: int = 30) -> dict:
    if not WEBHOOK_URL:
        return {"success": False, "error": "WEBHOOK_URL not set"}
    headers = {"Content-Type": "application/json"}
    if WEBHOOK_SECRET:
        headers["X-Webhook-Secret"] = WEBHOOK_SECRET
    payload = {
        "email": email.strip().lower(),
        "plan": plan.strip().upper(),
        "status": "ACTIVE",
        "durationDays": duration_days,
    }
    try:
        resp = requests.post(WEBHOOK_URL, headers=headers, json=payload, timeout=15)
        if resp.status_code in (200, 201):
            try:
                return resp.json()
            except Exception:
                return {"success": True}
        return {"success": False, "error": f"HTTP {resp.status_code}: {resp.text}"}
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

def build_owner_panel_text() -> str:
    st = bot_data.get("settings", {})
    known_cnt = len(bot_data.get("known_users", {}))
    banned_cnt = len(bot_data.get("banned_users", []))
    admin_cnt = len(bot_data.get("admin_config", {}).get("admins", {}))
    supa_status = "🟢 Connected" if supabase_enabled() else "🔴 Disconnected"
    tid = st.get("support_topic_id", 0)
    tid_text = str(tid) if tid else "Default"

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
        f"• Support: @{st.get('support_username', '')}\n"
        f"• Support Topic ID: <code>{tid_text}</code>\n\n"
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
@bot.message_handler(commands=["start"])
def handle_start(message):
    if message.chat.type != "private":
        return
    uid = message.from_user.id
    if uid in bot_data.get("banned_users", []):
        bot.reply_to(message, "🚫 သင့်အကောင့်ကို ပိတ်ပင်ထားပါသည်။")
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

    tpl = bot_data.get("notifications", {}).get("welcome_msg", DEFAULT_DATA["notifications"]["welcome_msg"])
    text = tpl.replace("{full_name}", u.get("name", "User")).replace("{user_id}", str(uid))
    bot.send_message(message.chat.id, text, reply_markup=main_menu_keyboard(uid))

@bot.message_handler(commands=["cancel"])
def handle_cancel(message):
    _user_states.pop(message.from_user.id, None)
    bot.reply_to(message, "✅ လက်ရှိလုပ်ဆောင်ချက်ကို ပယ်ဖျက်လိုက်ပါပြီ။", reply_markup=main_menu_keyboard(message.from_user.id))

@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text == "👤 Profile")
def handle_profile(message):
    uid = message.from_user.id
    if uid in bot_data.get("banned_users", []):
        return
    u = register_or_update_user(message.from_user)
    exp = u.get("expires_at") or "—"
    email = u.get("email") or "—"
    bot.send_message(
        message.chat.id,
        f"{em('gem')} <b>Profile Info</b>\n"
        f"• Name: {u.get('name', '')}\n"
        f"• Telegram ID: <code>{uid}</code>\n"
        f"• Plan: <b>{u.get('plan', 'FREE')}</b>\n"
        f"• Expires: <code>{exp}</code>\n"
        f"• App Email: <code>{email}</code>",
    )

@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text == "🎁 Referral")
def handle_referral(message):
    uid = message.from_user.id
    if uid in bot_data.get("banned_users", []):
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
    if uid in bot_data.get("banned_users", []):
        return
    register_or_update_user(message.from_user)
    st = bot_data.get("settings", {})
    msg_text = bot_data.get("notifications", {}).get("buy_plan_msg", DEFAULT_DATA["notifications"]["buy_plan_msg"])
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(f"{em('pro')} Pro Plan — {st.get('pro_price', '')}", callback_data="choose_plan_PRO"),
        types.InlineKeyboardButton(f"{em('vip')} VIP Plan — {st.get('vip_price', '')}", callback_data="choose_plan_VIP"),
    )
    bot.send_message(message.chat.id, msg_text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("choose_plan_"))
def handle_choose_plan(call):
    uid = call.from_user.id
    plan = call.data.replace("choose_plan_", "", 1)
    st = bot_data.get("settings", {})
    _user_states[uid] = {"step": "WAITING_EMAIL", "plan": plan}
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        f"✅ Selected Plan: <b>{plan}</b>\n"
        f"• {em('kpay')} KPay: <code>{st.get('kpay_phone', '')}</code> ({st.get('kpay_name', '')})\n"
        f"• {em('wave')} Wave: <code>{st.get('wave_phone', '')}</code> ({st.get('wave_name', '')})\n"
        f"• Note: {st.get('payment_note', '')}\n\n"
        f"ကျေးဇူးပြု၍ App တွင် အသုံးပြုထားသော <b>Email</b> ကို ရိုက်ပို့ပါ။",
    )

@bot.message_handler(
    func=lambda m: m.chat.type == "private" and _user_states.get(m.from_user.id, {}).get("step") == "WAITING_EMAIL",
    content_types=["text"],
)
def handle_user_email(message):
    uid = message.from_user.id
    email = (message.text or "").strip().lower()
    if "@" not in email or "." not in email:
        bot.reply_to(message, "❌ မှန်ကန်သော Email လိပ်စာ ရိုက်ထည့်ပါ။")
        return
    prev = _user_states.get(uid, {})
    _user_states[uid] = {
        "step": "WAITING_SLIP",
        "plan": prev.get("plan", "PRO"),
        "email": email,
    }
    bot.send_message(message.chat.id, f"✅ Email: <code>{email}</code>\nယခု ငွေလွှဲ <b>Screenshot ဓာတ်ပုံ</b> ပို့ပေးပါ။")

@bot.message_handler(
    func=lambda m: m.chat.type == "private" and _user_states.get(m.from_user.id, {}).get("step") == "WAITING_SLIP",
    content_types=["photo"],
)
def handle_user_slip(message):
    uid = message.from_user.id
    state = _user_states.pop(uid, {})
    plan = state.get("plan", "PRO")
    email = state.get("email", "")
    photo_id = message.photo[-1].file_id
    u = register_or_update_user(message.from_user)

    caption = (
        f"🧾 <b>New Payment Slip</b>\n"
        f"• User: {u.get('name')} (@{u.get('username')})\n"
        f"• User ID: <code>{uid}</code>\n"
        f"• Plan: <b>{plan}</b>\n"
        f"• Email: <code>{email}</code>"
    )
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Approve", callback_data=f"slip_app_{uid}_{plan}"),
        types.InlineKeyboardButton("❌ Reject", callback_data=f"slip_rej_{uid}_{plan}"),
    )
    if ADMIN_GROUP_ID:
        kwargs = {"caption": caption, "reply_markup": markup}
        if SUPPORT_TOPIC_ID:
            kwargs["message_thread_id"] = SUPPORT_TOPIC_ID
        bot.send_photo(ADMIN_GROUP_ID, photo_id, **kwargs)
    bot.reply_to(message, "✅ ငွေလွှဲ Screenshot ကို Admin ထံ ပို့ပြီးပါပြီ။ အတည်ပြုချက်ကို စောင့်ဆိုင်းပေးပါ။")
@bot.callback_query_handler(func=lambda call: call.data.startswith("slip_app_") or call.data.startswith("slip_rej_"))
def handle_slip_decision(call):
    uid_actor = call.from_user.id
    parts = call.data.split("_")
    action = parts[1]
    target_uid = int(parts[2])
    plan = parts[3] if len(parts) > 3 else "PRO"

    perm_needed = "can_approve" if action == "app" else "can_reject"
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

        wh_res = {"success": True}
        if user_info.get("email"):
            wh_res = call_subscription_webhook(user_info["email"], plan, 30)

        wh_note = "" if wh_res.get("success") else f"\n⚠️ Webhook note: {wh_res.get('error', '')}"
        bot.edit_message_caption(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            caption=(call.message.caption or "") + f"\n\n✅ <b>APPROVED</b> by <code>{uid_actor}</code>{wh_note}",
        )
        try:
            bot.send_message(target_uid, f"🎉 သင့် <b>{plan}</b> Plan ကို Admin မှ အတည်ပြုပေးလိုက်ပါပြီ။")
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
            bot.send_message(target_uid, "❌ သင့် ငွေလွှဲ Slip ကို Admin မှ ပယ်ချလိုက်ပါသည်။ ပြန်လည်စစ်ဆေးပြီး ထပ်ပို့ပေးပါ။")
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
def _forward_case_to_owner_topic(target_uid: int, actor_id: int, note_text: str = "", user_msg_text: str = ""):
    u = bot_data.get("known_users", {}).get(str(target_uid), {})
    u_name = u.get("name", "User")
    u_user = f"@{u['username']}" if u.get("username") else "—"
    u_plan = u.get("plan", "FREE")

    user_msg_block = f"\n• <b>User Message:</b>\n<blockquote>{user_msg_text}</blockquote>" if user_msg_text else ""
    note_line = f"\n• Admin Note: {note_text}" if note_text else ""

    text = (
        f"🚨 <b>Escalated to Owner</b>\n"
        f"• User: {u_name} ({u_user})\n"
        f"• User ID: <code>{target_uid}</code>\n"
        f"• Plan: <b>{u_plan}</b>\n"
        f"• Escalated by: <code>{actor_id}</code>{note_line}{user_msg_block}\n\n"
        f"<i>ဤ message ကို Reply လုပ်ပြီး စာ/ပုံ/ဗီဒီယို/ဖိုင် ပို့ပါက User ဆီ တိုက်ရိုက်ရောက်ပါမည်။</i>"
    )
    kwargs = {}
    if OWNER_ESCALATION_TOPIC_ID:
        kwargs["message_thread_id"] = OWNER_ESCALATION_TOPIC_ID
    sent = bot.send_message(OWNER_ESCALATION_CHAT_ID, text, **kwargs)
    bot_data.setdefault("owner_case_map", {})[str(sent.message_id)] = target_uid
    save_data(bot_data, immediate_supabase=True)
    return sent
def _send_media_or_text_to_user(target_uid: int, message, prefix_label: str = "Reply", caption_override: str | None = None):
    ctype = message.content_type
    if ctype == "photo":
        pid = message.photo[-1].file_id
        cap = caption_override if caption_override is not None else (message.caption or None)
        bot.send_photo(target_uid, pid, caption=cap)
        return "ပုံ"
    if ctype == "video":
        vid = message.video.file_id
        cap = caption_override if caption_override is not None else (message.caption or None)
        bot.send_video(target_uid, vid, caption=cap)
        return "ဗီဒီယို"
    if ctype == "document":
        did = message.document.file_id
        cap = caption_override if caption_override is not None else (message.caption or None)
        bot.send_document(target_uid, did, caption=cap)
        return "ဖိုင်"
    txt = caption_override if caption_override is not None else (message.text or "")
    bot.send_message(target_uid, f"💬 <b>{prefix_label}:</b>\n{txt}")
    return "စာ"


def _forward_case_to_owner_topic(target_uid: int, actor_id: int, note_text: str = "", user_msg_text: str = ""):
    u = bot_data.get("known_users", {}).get(str(target_uid), {})
    u_name = u.get("name", "User")
    u_user = f"@{u['username']}" if u.get("username") else "—"
    u_plan = u.get("plan", "FREE")

    user_msg_block = f"\n• <b>User Message:</b>\n<blockquote>{user_msg_text}</blockquote>" if user_msg_text else ""
    note_line = f"\n• Admin Note: {note_text}" if note_text else ""

    text = (
        f"🚨 <b>Escalated to Owner</b>\n"
        f"• User: {u_name} ({u_user})\n"
        f"• User ID: <code>{target_uid}</code>\n"
        f"• Plan: <b>{u_plan}</b>\n"
        f"• Escalated by: <code>{actor_id}</code>{note_line}{user_msg_block}\n\n"
        f"<i>ဤ message ကို Reply လုပ်ပြီး စာ/ပုံ/ဗီဒီယို/ဖိုင် ပို့ပါက User ဆီ တိုက်ရိုက်ရောက်ပါမည်။</i>"
    )
    kwargs = {}
    if OWNER_ESCALATION_TOPIC_ID:
        kwargs["message_thread_id"] = OWNER_ESCALATION_TOPIC_ID
    sent = bot.send_message(OWNER_ESCALATION_CHAT_ID, text, **kwargs)
    bot_data.setdefault("owner_case_map", {})[str(sent.message_id)] = target_uid
    save_data(bot_data, immediate_supabase=True)
    return sent


@bot.message_handler(commands=["escalate", "owner"])
def handle_escalate_cmd(message):
    actor_id = message.from_user.id
    if actor_id != OWNER_ID and not check_admin_permission(actor_id, "can_reply_support"):
        bot.reply_to(message, "❌ ခွင့်ပြုချက် မရှိပါ။")
        return

    target_uid = None
    user_msg_text = ""

    if message.reply_to_message:
        rep = message.reply_to_message
        rep_id = str(rep.message_id)
        target_uid = bot_data.get("support_map", {}).get(rep_id) or bot_data.get("owner_case_map", {}).get(rep_id)
        user_msg_text = (rep.text or rep.caption or "").strip()

    parts = (message.text or "").split(maxsplit=2)
    note = ""
    if not target_uid and len(parts) >= 2 and parts[1].isdigit():
        target_uid = int(parts[1])
        note = parts[2].strip() if len(parts) > 2 else ""
    elif len(parts) >= 2 and not parts[1].isdigit():
        note = " ".join(parts[1:]).strip()

    if not target_uid:
        bot.reply_to(
            message,
            "အသုံးပြုပုံ: User message ကို Reply လုပ်ပြီး <code>/escalate</code> (သို့) <code>/escalate user_id note</code> ရိုက်ပါ။",
        )
        return

    _forward_case_to_owner_topic(int(target_uid), actor_id, note, user_msg_text)
    bot.reply_to(message, f"✅ User <code>{target_uid}</code> ကိစ္စကို Owner Chat ထဲ လွှဲပေးပြီးပါပြီ။")


@bot.message_handler(
    func=lambda m: (
        m.chat.id == OWNER_ESCALATION_CHAT_ID
        and getattr(m, "message_thread_id", None) == OWNER_ESCALATION_TOPIC_ID
        and m.reply_to_message is not None
        and not (m.text or m.caption or "").startswith("/")
    ),
    content_types=["text", "photo", "video", "document"],
)
def handle_owner_topic_reply_to_user(message):
    if message.from_user.id != OWNER_ID and not check_admin_permission(message.from_user.id, "can_reply_support"):
        return
    rep_id = str(message.reply_to_message.message_id)
    target_uid = bot_data.get("owner_case_map", {}).get(rep_id) or bot_data.get("support_map", {}).get(rep_id)
    if not target_uid:
        return

    raw_cap = None if message.content_type == "text" else (message.caption or None)
    try:
        kind = _send_media_or_text_to_user(int(target_uid), message, prefix_label="Owner Reply", caption_override=raw_cap)
        bot.reply_to(message, f"✅ User <code>{target_uid}</code> ဆီ {kind} ပြန်ပို့ပြီးပါပြီ။")
    except Exception as e:
        bot.reply_to(message, f"❌ ပို့မရပါ: <code>{e}</code>")


@bot.message_handler(
    func=lambda m: (
        ADMIN_CHAT_ID != 0
        and m.chat.id == ADMIN_CHAT_ID
        and not (
            m.chat.id == OWNER_ESCALATION_CHAT_ID
            and getattr(m, "message_thread_id", None) == OWNER_ESCALATION_TOPIC_ID
        )
        and m.reply_to_message is not None
        and not (m.text or m.caption or "").startswith("/")
    ),
    content_types=["text", "photo", "video", "document"],
)
def handle_admin_chat_reply_to_user(message):
    if not check_admin_permission(message.from_user.id, "can_reply_support"):
        return
    replied_id = str(message.reply_to_message.message_id)
    target_uid = bot_data.get("support_map", {}).get(replied_id)
    if not target_uid:
        return

    raw_cap = None if message.content_type == "text" else (message.caption or None)
    try:
        kind = _send_admin_media_or_text_to_user(int(target_uid), message, caption_override=raw_cap)
        bot.reply_to(message, f"✅ User <code>{target_uid}</code> ထံ {kind} ပြန်ပို့ပြီးပါပြီ။")
    except Exception as e:
        bot.reply_to(message, f"❌ ပို့မရပါ: <code>{e}</code>")


@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text == "💬 Chat with Admin")
def handle_chat_with_admin(message):
    uid = message.from_user.id
    if uid in bot_data.get("banned_users", []):
        return
    register_or_update_user(message.from_user)
    _user_states[uid] = {"step": "WAITING_SUPPORT", "target_channel": "admin"}
    prompt = bot_data.get("notifications", {}).get("support_prompt", DEFAULT_DATA["notifications"]["support_prompt"])
    bot.send_message(message.chat.id, prompt)


@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text == "📩 Support")
def handle_support_prompt(message):
    uid = message.from_user.id
    if uid in bot_data.get("banned_users", []):
        return
    register_or_update_user(message.from_user)
    _user_states[uid] = {"step": "WAITING_SUPPORT", "target_channel": "owner"}

    sup_user = (bot_data.get("settings", {}).get("support_username") or "mikef07").lstrip("@")
    prompt = bot_data.get("notifications", {}).get("support_prompt", DEFAULT_DATA["notifications"]["support_prompt"])

    text = (
        f"📩 <b>Support & Owner Contact</b>\n"
        f"• Support Username: <b>@{sup_user}</b>\n\n"
        f"သင့်မေးခွန်း သို့မဟုတ် အကူအညီလိုအပ်ချက်များကို ဤ Chat ထဲတွင် စာရိုက်ပို့ပါ။ "
        f"ပို့လိုက်သော မက်ဆေ့ချ်များသည် Group ရှိ <b>Owner Chat</b> ထဲသို့ တိုက်ရိုက်ရောက်ရှိသွားမည်ဖြစ်ပြီး "
        f"Owner မှ ဤ Chat ထဲမှတစ်ဆင့် တိုက်ရိုက်ပြန်လည်ဖြေကြားပေးပါမည်။\n\n"
        f"{prompt}"
    )
    bot.send_message(message.chat.id, text)


@bot.message_handler(
    func=lambda m: m.chat.type == "private" and _user_states.get(m.from_user.id, {}).get("step") == "WAITING_SUPPORT",
    content_types=["text", "photo", "video", "document"],
)
def handle_user_support_message(message):
    uid = message.from_user.id
    state_obj = _user_states.pop(uid, {})
    target_channel = state_obj.get("target_channel", "admin")
    u = register_or_update_user(message.from_user)

    msg_body = (message.text or message.caption or "[Media]").strip()
    u_name = u.get("name", "User")
    u_user = f"@{u['username']}" if u.get("username") else "—"

    if target_channel == "owner":
        fwd = (
            f"🚨 <b>Direct Support to Owner</b>\n"
            f"• Name: {u_name} ({u_user})\n"
            f"• User ID: <code>{uid}</code>\n"
            f"• Plan: <b>{u.get('plan', 'FREE')}</b>\n"
            f"• Message:\n<blockquote>{msg_body}</blockquote>\n\n"
            f"<i>ဤ message ကို Reply လုပ်ပြီး စာ/ပုံ/ဗီဒီယို ပို့ပါက User ဆီ တိုက်ရိုက်ရောက်ပါမည်။</i>"
        )
        kwargs = {}
        if OWNER_ESCALATION_TOPIC_ID:
            kwargs["message_thread_id"] = OWNER_ESCALATION_TOPIC_ID
        sent = bot.send_message(OWNER_ESCALATION_CHAT_ID, fwd, **kwargs)
        if message.content_type == "photo":
            bot.send_photo(OWNER_ESCALATION_CHAT_ID, message.photo[-1].file_id, caption=message.caption or None, **kwargs)
        elif message.content_type == "video":
            bot.send_video(OWNER_ESCALATION_CHAT_ID, message.video.file_id, caption=message.caption or None, **kwargs)
        elif message.content_type == "document":
            bot.send_document(OWNER_ESCALATION_CHAT_ID, message.document.file_id, caption=message.caption or None, **kwargs)

        bot_data.setdefault("owner_case_map", {})[str(sent.message_id)] = uid
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, "✅ သင့်မက်ဆေ့ချ်ကို Owner ထံ ပို့ပြီးပါပြီ။ ပြန်ကြားချက်ကို စောင့်ဆိုင်းပေးပါ။")
        return

    fwd = (
        f"💬 <b>Admin Chat Message</b>\n"
        f"• Name: {u_name} ({u_user})\n"
        f"• User ID: <code>{uid}</code>\n"
        f"• Message:\n<blockquote>{msg_body}</blockquote>\n\n"
        f"<i>ဤ message ကို Reply လုပ်ပြီး စာ/ပုံ/ဗီဒီယို/ဖိုင် ပို့ပါက User ဆီ တိုက်ရိုက်ရောက်ပါမည်။</i>\n"
        f"<i>မနိုင်ပါက ဤ message ကို Reply လုပ်ပြီး <code>/escalate</code> ရိုက်၍ Owner ထံ လွှဲပေးနိုင်ပါသည်။</i>"
    )
    if ADMIN_CHAT_ID:
        kwargs = {}
        if SUPPORT_TOPIC_ID:
            kwargs["message_thread_id"] = SUPPORT_TOPIC_ID
        sent = bot.send_message(ADMIN_CHAT_ID, fwd, **kwargs)
        if message.content_type == "photo":
            bot.send_photo(ADMIN_CHAT_ID, message.photo[-1].file_id, caption=message.caption or None, **kwargs)
        elif message.content_type == "video":
            bot.send_video(ADMIN_CHAT_ID, message.video.file_id, caption=message.caption or None, **kwargs)
        elif message.content_type == "document":
            bot.send_document(ADMIN_CHAT_ID, message.document.file_id, caption=message.caption or None, **kwargs)

        bot_data.setdefault("support_map", {})[str(sent.message_id)] = uid
        save_data(bot_data, immediate_supabase=True)

    bot.reply_to(message, "✅ သင့်မက်ဆေ့ချ်ကို Admin ထံ ပို့ပြီးပါပြီ။")
    
@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID)
def handle_owner_callbacks(call):
    data = call.data
    st = bot_data.setdefault("settings", {})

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
        "edit_support": ("SET_SUPPORT", "Support Username (@ မပါ) ကို ရိုက်ပို့ပါ:"),
        "broadcast_start": ("SET_BROADCAST", "Users အားလုံးထံ ပို့မည့် Broadcast စာကို ရိုက်ပို့ပါ:"),
    }

    if data in edit_prompts:
        step_name, prompt_text = edit_prompts[data]
        _user_states[OWNER_ID] = {"step": step_name}
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, prompt_text)
        return

    if data == "adm_menu":
        admins = bot_data.get("admin_config", {}).get("admins", {})
        lines = ["👮 <b>Admin List</b>"]
        if not admins:
            lines.append("Admin မရှိသေးပါ။")
        else:
            for aid, info in admins.items():
                lines.append(f"• <code>{aid}</code>")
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
        bot.send_message(call.message.chat.id, "ထည့်မည့် Admin ၏ Telegram User ID ကို ရိုက်ပို့ပါ:")
        return

    if data == "adm_remove":
        _user_states[OWNER_ID] = {"step": "ADM_REMOVE"}
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "ဖယ်ရှားမည့် Admin ၏ Telegram User ID ကို ရိုက်ပို့ပါ:")
        return

    if data.startswith("adm_perms_"):
        aid_str = data.replace("adm_perms_", "", 1)
        adm = bot_data.get("admin_config", {}).get("admins", {}).get(aid_str, {})
        bot.answer_callback_query(call.id)
        bot.edit_message_text(
            f"🔧 Permissions for <code>{aid_str}</code>:",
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
        bot.answer_callback_query(call.id, "Updated")
        bot.edit_message_reply_markup(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=single_admin_perm_keyboard(aid_str, adm),
        )
        return

    if data == "uc_menu":
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            "👥 <b>User Control</b>\n• <code>/ban user_id</code>\n• <code>/unban user_id</code>",
        )
        return

    if data == "notif_menu":
        nf = bot_data.get("notifications", {})
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            f"🔔 <b>Notifications</b>\n"
            f"• Welcome: {nf.get('welcome_msg', '')}\n"
            f"• Buy Plan: {nf.get('buy_plan_msg', '')}\n"
            f"• Policy: {nf.get('policy_msg', '')}",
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
        bot.reply_to(message, "✅ Support Username ကို Supabase ထဲသို့ သိမ်းဆည်းပြီးပါပြီ။")

    elif step == "ADM_ADD" and text.isdigit():
        admins = bot_data.setdefault("admin_config", {}).setdefault("admins", {})
        admins[text] = {"can_approve": True, "can_reject": True, "can_ban_spam": False, "can_reply_support": True}
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, f"✅ Admin <code>{text}</code> ကို ထည့်ပြီးပါပြီ။")

    elif step == "ADM_REMOVE" and text.isdigit():
        admins = bot_data.setdefault("admin_config", {}).setdefault("admins", {})
        admins.pop(text, None)
        save_data(bot_data, immediate_supabase=True)
        bot.reply_to(message, f"✅ Admin <code>{text}</code> ကို ဖယ်ရှားပြီးပါပြီ။")

    elif step == "SET_BROADCAST":
        sent_ok = 0
        for uid_str in list(bot_data.get("known_users", {}).keys()):
            try:
                bot.send_message(int(uid_str), f"📢 <b>Announcement</b>\n\n{text}")
                sent_ok += 1
            except Exception:
                pass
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
                            
