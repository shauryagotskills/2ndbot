#!/usr/bin/env python3
"""
Aadhaar PDF + Num→Info Telegram Bot  ·  Owner: @wthqt
pip install -U "aiogram>=3.20" aiohttp aiosqlite

ENV:
  BOT_TOKEN      - bot token from @BotFather
  ADMIN_IDS      - comma separated numeric ids
  API_BASE       - default https://vaultxpanel.tech/aadhaar
  API_KEY        - default JOIN_@numinfobymahesh
  N2I_BASE       - default https://dimpiiix-num-info.vercel.app
  N2I_KEY        - default dimpiiix
  WELCOME_IMG    - welcome photo URL
  PREMIUM_EMOJI  - 1 (default) animated tg-emoji + colored buttons, 0 = plain fallback
  DB_PATH        - default bot.db  (set to /data/bot.db on Railway)

FIRST-START CAPTCHA (settings key: captcha, default on):
  New users must solve a one-time math challenge before anything else.
  Admins skip it. Existing users are grandfathered as verified.

DAILY FREE QUOTA (per user, UTC day, then 1 credit each):
  Aadhaar PDF  → 2/day   (settings key: daily_dl)
  Num → Info   → 10/day  (settings key: daily_num)
"""

import asyncio
import csv
import html
import io
import json
import logging
import os
import secrets
import time
from datetime import datetime, timezone

import aiohttp
import aiosqlite
from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatMemberStatus, ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import BaseFilter, Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BotCommand,
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    MessageOriginChannel,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("aadhaar-bot")

# ─────────────────────────── CONFIG ───────────────────────────
BOT_TOKEN = os.getenv("BOT_TOKEN", "9057674307:AAFQwxCNCIu1HdNYxF2MGm7cKGqfaN5Yp-s")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "6271039736,8825548539").split(",") if x.strip().isdigit()}
DEFAULT_API_BASE = os.getenv("API_BASE", "https://vaultxpanel.tech/aadhaar")
DEFAULT_API_KEY = os.getenv("API_KEY", "JOIN_@numinfobymahesh")
DEFAULT_N2I_BASE = os.getenv("N2I_BASE", "https://dimpiiix-num-info.vercel.app")
DEFAULT_N2I_KEY = os.getenv("N2I_KEY", "dimpiiix")
WELCOME_IMG = os.getenv(
    "WELCOME_IMG",
    "https://raw.githubusercontent.com/shauryagotskills/try/blob/main/6147899566154519536.jpg")
DB_PATH = os.getenv("DB_PATH", "bot.db")
PREMIUM = os.getenv("PREMIUM_EMOJI", "1") == "1"

COOLDOWN_SEC = 3
LAST_SEEN_SEC = 300
CAPTCHA_REFRESH_SEC = 2
_changed = {}   # uid -> monotonic ts (cooldown)
_seen = {}      # uid -> monotonic ts (last_seen write throttle)
_cap = {}       # uid -> monotonic ts (captcha refresh throttle)

DEFAULTS = {
    "start_credits": "2",
    "ref_threshold": "4",
    "ref_reward": "1",
    "support": "@wthqt",
    "force_join": "1",
    "maintenance": "0",
    "admin_free": "1",
    "captcha": "1",
    "api_base": DEFAULT_API_BASE,
    "api_key": DEFAULT_API_KEY,
    "n2i_base": DEFAULT_N2I_BASE,
    "n2i_key": DEFAULT_N2I_KEY,
    "daily_dl": "2",
    "daily_num": "10",
}

# stale n2i hosts we silently upgrade on boot
OLD_N2I_BASES = (
    "",
    "https://anon-num-info.vercel.app",
    "https://anon-num-info.vercel.app/",
    "https://v2numm-production.up.railway.app",
    "https://v2numm-production.up.railway.app/",
)

DIV = "<code>─────────────────────────</code>"

# ─────────────────────────── PREMIUM EMOJI ───────────────────────────
# name: (fallback glyph, custom_emoji_id)  — swap ids freely with your own pack
EMOJI = {
    "comet":     ("☄️", "5224607267797606837"),
    "shield":    ("🛡", "5251203410396458957"),
    "cat":       ("🐈", "6284833697300488129"),
    "kiss":      ("😽", "6204032821158223301"),
    "rocket":    ("🚀", "5361930420361378687"),
    "download":  ("📥", "5386367538735104399"),
    "profile":   ("👤", "5879770735999717115"),
    "gift":      ("🎁", "5361649430715972984"),
    "card":      ("💳", "5927169041595634481"),
    "help":      ("❓", "5436113877181941026"),
    "chart":     ("📊", "5231200819986047254"),
    "users":     ("👥", "5942877472163892475"),
    "logs":      ("📜", "5877597667231534929"),
    "mega":      ("📢", "5291895124559671372"),
    "save":      ("💾", "5300960529211231605"),
    "link":      ("🔗", "5271604874419647061"),
    "gear":      ("⚙️", "5301153991718112914"),
    "trophy":    ("🏆", "5345892905103932200"),
    "plus":      ("➕", "5397916757333654639"),
    "ban":       ("🚫", "5260293700088511294"),
    "mail":      ("✉️", "5253742260054409879"),
    "refresh":   ("♻️", "5375338737028841420"),
    "check":     ("✅", "5206607081334906820"),
    "cross":     ("❌", "5210952531676504517"),
    "warn":      ("⚠️", "5447644880824181073"),
    "star":      ("⭐", "5438496463044752972"),
    "fire":      ("🔥", "5424972470023104089"),
    "robot":     ("🤖", "5465277190453085073"),
    "key":       ("🔑", "6005570495603282482"),
    "id":        ("🆔", "5298506092840522637"),
    "cal":       ("📅", "5413879192267805083"),
    "lock":      ("🔐", "5296369303661067030"),
    "clock":     ("🕐", "5330157467781312171"),
    "hourglass": ("⏳", "5429455831764584284"),
    "sand":      ("⌛", "5215654533023180016"),
    "sparkle":   ("✨", "5217818964612108191"),
    "doc":       ("📄", "5409348534346483057"),
    "file":      ("📎", "5300983593185611753"),
    "coin":      ("💰", "5226506442206384501"),
    "crown":     ("👑", "5348306023889254367"),
    "bell":      ("🔔", "5458603043203327669"),
    "trash":     ("🗑", "5879896690210639947"),
    "back":      ("↩️", "5875082500023258804"),
    "info":      ("ℹ️", "5323442290708985472"),
    "bolt":      ("⚡", "5220195537520711716"),
    "party":     ("🎉", "5201730588351945766"),
    "search":    ("🔎", "5874960879434338403"),
}

FRAMES = ["hourglass", "clock", "sand", "refresh"]


def e(name: str) -> str:
    """Inline animated premium emoji (falls back to the plain glyph)."""
    fb, cid = EMOJI[name]
    return f'<tg-emoji emoji-id="{cid}">{fb}</tg-emoji>' if PREMIUM else fb


def btn(text, *, cb=None, url=None, emoji=None, style=None) -> InlineKeyboardButton:
    """Button with optional premium icon + colour (primary / success / danger)."""
    icon, label = None, text
    if emoji in EMOJI:
        fb, cid = EMOJI[emoji]
        if PREMIUM and cid:
            icon = cid
        else:
            label = f"{fb} {text}"
    kw = {"text": label}
    if icon:
        kw["icon_custom_emoji_id"] = icon
    if style:
        kw["style"] = style
    if cb is not None:
        kw["callback_data"] = cb
    elif url is not None:
        kw["url"] = url
    return InlineKeyboardButton(**kw)


router = Router()
admin_router = Router()
api_session: aiohttp.ClientSession | None = None


def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


class IsAdmin(BaseFilter):
    async def __call__(self, event) -> bool:
        u = getattr(event, "from_user", None)
        return bool(u and is_admin(u.id))


admin_router.message.filter(IsAdmin())
admin_router.callback_query.filter(IsAdmin())


def on_cooldown(uid: int) -> bool:
    now = time.monotonic()
    if now - _changed.get(uid, 0) < COOLDOWN_SEC:
        return True
    _changed[uid] = now
    return False


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


# ─────────────────────────── DB ───────────────────────────
async def q(sql: str, params=(), fetch=None):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(sql, params)
        out = None
        if fetch == "one":
            out = await cur.fetchone()
        elif fetch == "all":
            out = await cur.fetchall()
        await db.commit()
        return out


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA busy_timeout=5000")
        await db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, username TEXT, name TEXT,
            credits INTEGER DEFAULT 0, ref_by INTEGER, ref_count INTEGER DEFAULT 0,
            downloads INTEGER DEFAULT 0, banned INTEGER DEFAULT 0,
            created_at TEXT, last_seen TEXT,
            day TEXT, dl_today INTEGER DEFAULT 0, num_today INTEGER DEFAULT 0,
            n2i INTEGER DEFAULT 0, verified INTEGER DEFAULT 0, captcha TEXT,
            captcha_at TEXT);
        CREATE TABLE IF NOT EXISTS channels(
            chat_id INTEGER PRIMARY KEY, title TEXT, link TEXT, active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS refs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, ref_by INTEGER, user_id INTEGER,
            created_at TEXT, paid INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS logs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, action TEXT,
            detail TEXT, created_at TEXT);
        """)
        for k, v in DEFAULTS.items():
            await db.execute("INSERT OR IGNORE INTO settings(k,v) VALUES(?,?)", (k, v))
        # migrate older databases; grandfathered columns mark old rows as done
        for ddl, grandfather in (
            ("ALTER TABLE users ADD COLUMN day TEXT", None),
            ("ALTER TABLE users ADD COLUMN dl_today INTEGER DEFAULT 0", None),
            ("ALTER TABLE users ADD COLUMN num_today INTEGER DEFAULT 0", None),
            ("ALTER TABLE users ADD COLUMN n2i INTEGER DEFAULT 0", None),
            ("ALTER TABLE users ADD COLUMN verified INTEGER DEFAULT 0",
             "UPDATE users SET verified=1"),
            ("ALTER TABLE users ADD COLUMN captcha TEXT", None),
            ("ALTER TABLE users ADD COLUMN captcha_at TEXT", None),
        ):
            try:
                await db.execute(ddl)
                if grandfather:
                    await db.execute(grandfather)
            except Exception:
                pass
        # upgrade any stale num-info host to the current one
        for old in OLD_N2I_BASES:
            await db.execute("UPDATE settings SET v=? WHERE k='n2i_base' AND v=?",
                             (DEFAULT_N2I_BASE, old))
        await db.commit()


async def setting(key: str) -> str:
    row = await q("SELECT v FROM settings WHERE k=?", (key,), fetch="one")
    return row["v"] if row else DEFAULTS.get(key, "")


async def setting_int(key: str) -> int:
    try:
        return int(await setting(key))
    except (TypeError, ValueError):
        try:
            return int(DEFAULTS.get(key, 0))
        except (TypeError, ValueError):
            return 0


async def set_setting(key: str, value: str):
    await q("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
            (key, value))


async def get_user(uid: int):
    return await q("SELECT * FROM users WHERE id=?", (uid,), fetch="one")


async def ensure_user(u):
    row = await get_user(u.id)
    now = now_iso()
    if not row:
        start = await setting_int("start_credits")
        await q("INSERT INTO users(id,username,name,credits,created_at,last_seen) VALUES(?,?,?,?,?,?)",
                (u.id, u.username, u.full_name, start, now, now))
        return await get_user(u.id), True
    if time.monotonic() - _seen.get(u.id, 0) > LAST_SEEN_SEC:
        _seen[u.id] = time.monotonic()
        await q("UPDATE users SET username=?, name=?, last_seen=? WHERE id=?",
                (u.username, u.full_name, now, u.id))
    return await get_user(u.id), False


async def add_credits(uid: int, amount: int):
    await q("UPDATE users SET credits=MAX(0, credits+?) WHERE id=?", (amount, uid))


async def log_action(uid: int, action: str, detail: str = ""):
    await q("INSERT INTO logs(user_id,action,detail,created_at) VALUES(?,?,?,?)",
            (uid, action, detail[:400], now_iso()))


# ─────────────────────────── DAILY QUOTA ───────────────────────────
async def reset_day(uid: int):
    await q("UPDATE users SET day=?, dl_today=0, num_today=0 WHERE id=? AND (day IS NULL OR day<>?)",
            (today(), uid, today()))


async def daily_left(uid: int, field: str, limit: int) -> int:
    row = await get_user(uid)
    if not row or (row["day"] or "") != today():
        return limit
    return max(0, limit - (row[field] or 0))


async def remaining_units(uid: int, field: str, limit: int) -> int:
    row = await get_user(uid)
    if not row:
        return 0
    return await daily_left(uid, field, limit) + (row["credits"] or 0)


async def take_unit(uid: int, field: str, limit: int) -> bool | None:
    """Consume one unit: True = used free daily slot, False = charged 1 credit,
    None = nothing left."""
    await reset_day(uid)
    row = await get_user(uid)
    if (row[field] or 0) < limit:
        await q(f"UPDATE users SET {field}={field}+1 WHERE id=?", (uid,))
        return True
    if (row["credits"] or 0) > 0:
        await add_credits(uid, -1)
        return False
    return None


async def refund_unit(uid: int, free_slot: bool, field: str):
    if free_slot:
        await q(f"UPDATE users SET {field}=MAX(0, {field}-1) WHERE id=?", (uid,))
    else:
        await add_credits(uid, 1)


# ─────────────────────────── CAPTCHA ───────────────────────────
async def captcha_prompt(uid: int):
    a, b = secrets.randbelow(8) + 2, secrets.randbelow(8) + 2
    if secrets.randbelow(2):
        question, answer = f"{a} + {b}", a + b
    else:
        hi, lo = max(a, b), min(a, b)
        question, answer = f"{hi} − {lo}", hi - lo

    options = {answer}
    while len(options) < 4:
        options.add(max(1, answer + secrets.randbelow(9) - 4))
    options = list(options)
    secrets.SystemRandom().shuffle(options)

    await q("UPDATE users SET captcha=?, captcha_at=? WHERE id=?",
            (str(answer), now_iso(), uid))

    b_ = InlineKeyboardBuilder_()
    b_.row(*[btn(str(o), cb=f"cap|{o}", style="primary") for o in options])
    b_.row(btn("New question", cb="capr", emoji="refresh"))
    txt = (f"{e('lock')} <b>VERIFICATION</b>\n{DIV}\n"
           f"Prove you're human to unlock the bot:\n\n"
           f"<b>{question} = ?</b>\n{DIV}\n"
           f"<i>One-time step, takes a second.</i>")
    return txt, b_.build()


async def send_welcome(bot: Bot, chat_id: int, uid: int, name: str):
    await reset_day(uid)
    row = await get_user(uid)
    dl_free = await daily_left(uid, "dl_today", await setting_int("daily_dl"))
    num_free = await daily_left(uid, "num_today", await setting_int("daily_num"))
    caption = (
        f"{e('comet')} <b>AADHAAR VAULT</b>\n{DIV}\n"
        f"Welcome, <b>{html.escape(name)}</b>\n"
        f"{e('coin')} Credits: <b>{row['credits']}</b>\n"
        f"{e('download')} Aadhaar free today: <b>{dl_free}</b>\n"
        f"{e('search')} Num info free today: <b>{num_free}</b>\n{DIV}\n"
        f"<i>Fast, private Aadhaar PDF & number lookup.</i>")
    try:
        sent = await bot.send_photo(
            chat_id, WELCOME_IMG,
            caption=f"{e('hourglass')} <b>Initializing secure session…</b>",
            reply_markup=menu_kb(uid))
        await asyncio.sleep(0.9)
        await bot.edit_message_caption(
            chat_id=chat_id, message_id=sent.message_id,
            caption=caption, reply_markup=menu_kb(uid))
    except Exception as ex:
        log.warning("welcome photo failed: %s", ex)
        await bot.send_message(chat_id, caption, reply_markup=menu_kb(uid))


@router.callback_query(F.data.startswith("cap|"))
async def cb_captcha(cb: CallbackQuery, bot: Bot, db_user):
    if db_user["verified"]:
        return await cb.answer("✅ Already verified.")
    picked = cb.data.split("|", 1)[1]
    stored = db_user["captcha"]
    if not stored:
        return await cb.answer("⌛ Challenge expired — press New question.", show_alert=True)
    if picked != stored:
        return await cb.answer("❌ Wrong answer. Try again.", show_alert=True)

    await q("UPDATE users SET verified=1, captcha=NULL WHERE id=?", (cb.from_user.id,))
    await log_action(cb.from_user.id, "captcha_ok")
    await cb.answer("✅ Verified.")
    try:
        await cb.message.delete()
    except Exception:
        pass
    await send_welcome(bot, cb.message.chat.id, cb.from_user.id, cb.from_user.full_name)


@router.callback_query(F.data == "capr")
async def cb_captcha_refresh(cb: CallbackQuery, db_user):
    if db_user["verified"]:
        return await cb.answer("✅ Already verified.")
    now = time.monotonic()
    if now - _cap.get(cb.from_user.id, 0) < CAPTCHA_REFRESH_SEC:
        return await cb.answer("⏳ Wait a moment.")
    _cap[cb.from_user.id] = now
    txt, kb = await captcha_prompt(cb.from_user.id)
    try:
        await cb.message.edit_text(txt, reply_markup=kb)
    except TelegramBadRequest:
        pass
    await cb.answer()


# ─────────────────────────── API ───────────────────────────
async def api_post(path: str, payload: dict):
    base = (await setting("api_base")).rstrip("/")
    headers = {"Content-Type": "application/json", "accept": "application/json",
               "X-API-Key": await setting("api_key")}
    try:
        async with api_session.post(base + path, json=payload, headers=headers) as r:
            body = await r.read()
            # sniff magic bytes: the panel sometimes mislabels PDFs as JSON
            if body.startswith(b"%PDF"):
                return r.status, body
            if "json" in (r.content_type or ""):
                try:
                    return r.status, json.loads(body)
                except ValueError:
                    return r.status, {"detail": body[:300].decode(errors="replace")}
            return r.status, body
    except Exception as ex:
        return 0, {"detail": f"Request failed: {ex}"}


async def api_n2i(number: str):
    base = (await setting("n2i_base")).rstrip("/")
    key = (await setting("n2i_key")).strip()
    url = f"{base}/search/number"
    params = {"number": number, "key": key}
    try:
        async with api_session.get(url, params=params,
                                   headers={"accept": "application/json"}) as r:
            body = await r.read()
            try:
                return r.status, json.loads(body)
            except ValueError:
                return r.status, body[:400].decode(errors="replace")
    except Exception as ex:
        return 0, {"detail": f"Request failed: {ex}"}


def err_text(res) -> str:
    msg = ""
    if isinstance(res, dict):
        for k in ("message", "msg", "detail", "error", "reason"):
            if res.get(k):
                msg = str(res[k])
                break
        if not msg:
            msg = json.dumps(res, ensure_ascii=False)
    elif isinstance(res, bytes):
        msg = res[:300].decode(errors="replace")
    else:
        msg = str(res)
    return html.escape(msg[:300])


# ─────────────────────────── NUM → INFO RENDER ───────────────────────────
def pretty_key(k: str) -> str:
    k = str(k).replace("_", " ").replace("-", " ").strip()
    return (k[:1].upper() + k[1:]) if k else "Value"


def flatten(obj, label: str = "", depth: int = 0) -> list[str]:
    out: list[str] = []
    if depth > 3:
        raw = json.dumps(obj, ensure_ascii=False) if not isinstance(obj, str) else obj
        out.append(f"<b>{html.escape(label or 'Value')}</b>: <code>{html.escape(raw[:180])}</code>")
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            lab = f"{label} · {pretty_key(k)}" if label else pretty_key(k)
            out += flatten(v, lab, depth + 1)
    elif isinstance(obj, list):
        for i, v in enumerate(obj, 1):
            lab = f"{label} {i}" if label else f"#{i}"
            out += flatten(v, lab, depth + 1)
    else:
        val = "—" if obj in (None, "", {}) else obj
        out.append(f"<b>{html.escape(label or 'Value')}</b>: {html.escape(str(val))}")
    return out


FIELD_MAP = (
    ("num",    "Number",            "📱", True),
    ("name",   "Name",              "👤", False),
    ("fname",  "Father / Husband",  "👨", False),
    ("aadhar", "Aadhaar",           "🆔", True),
    ("circle", "Circle",            "📡", False),
    ("alt",    "Alternate Number",  "☎️", True),
    ("email",  "Email",             "✉️", True),
)
ADDR_MAX = 240
OWNER_KEYS = {"dev", "join", "developer", "status", "success"}


def group_aadhaar(raw: str) -> str:
    d = "".join(ch for ch in str(raw) if ch.isdigit())
    if len(d) == 12:
        return f"{d[:4]} {d[4:8]} {d[8:]}"
    return str(raw)


def clean_address(raw: str) -> str:
    """Addresses arrive as `S/O X!!house!area!city!state!pin` — split, dedupe, tidy."""
    parts = [" ".join(p.split()) for p in str(raw).split("!")]
    seen, keep = set(), []
    for p in parts:
        if not p:
            continue
        key = p.lower()
        if key in seen:
            continue
        seen.add(key)
        keep.append(p.title() if p.isupper() else p)
    pin = ""
    if keep and keep[-1].isdigit() and len(keep[-1]) == 6:
        pin = keep.pop()
    out = ", ".join(keep)
    if pin:
        out += f" — {pin}"
    return out[:ADDR_MAX] or "—"


def extract_records(payload):
    """Normalise the payload into (records, meta, note).

    Only `result[]` is used — owner branding (Dev / Join) is discarded."""
    if not isinstance(payload, dict):
        return [], {}, ""

    note = ""
    status = str(payload.get("status") or "").strip().lower()
    if status and status not in ("success", "ok", "true"):
        note = str(payload.get("message") or payload.get("msg") or "Lookup unsuccessful.")
    if not note:
        for k in ("message", "msg", "detail", "error"):
            if payload.get(k):
                note = str(payload[k])
                break

    data = payload.get("result")
    if data is None:
        data = payload.get("data")
    if data is None:
        node = payload.get("response")
        if isinstance(node, dict):
            data = node.get("data") or node.get("result")
        elif isinstance(node, list):
            data = node
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        data = []

    records, seen = [], set()
    for item in data:
        if not isinstance(item, dict):
            continue
        key = json.dumps(item, sort_keys=True, default=str)
        if key in seen:
            continue
        seen.add(key)
        records.append(item)
    return records, {"status": status}, note


def render_record(rec: dict, idx: int) -> str:
    lines = []
    if idx:
        lines.append(f"<b>┌ RECORD {idx}</b>")
    used = set()
    for key, label, icon, mono in FIELD_MAP:
        val = rec.get(key)
        if val in (None, "", "-", "NA", "null"):
            continue
        used.add(key)
        text = group_aadhaar(val) if key == "aadhar" else str(val)
        shown = f"<code>{html.escape(text)}</code>" if mono else html.escape(text)
        lines.append(f"{icon} <b>{label}</b>\n{shown}")
    if rec.get("address"):
        used.add("address")
        lines.append(f"🏠 <b>Address</b>\n{html.escape(clean_address(rec['address']))}")
    for k, v in rec.items():
        if k in used or k == "address" or k.lower() in OWNER_KEYS:
            continue
        if v in (None, "", {}, [], "null"):
            continue
        lines.append(f"• <b>{html.escape(pretty_key(k))}</b>: {html.escape(str(v))}")
    return "\n".join(lines) or "<i>—</i>"


def render_info(number: str, payload) -> str:
    records, meta, note = extract_records(payload)
    head = (f"{e('search')} <b>NUMBER INFO</b>\n{DIV}\n"
            f"{e('file')} <code>{html.escape(number)}</code>\n")
    if note:
        head += f"{e('warn')} {html.escape(note)}\n"
    head += DIV + "\n"

    if not records:
        return head + "<i>No fields returned.</i>"

    multi = len(records) > 1
    blocks = [render_record(r, i if multi else 0) for i, r in enumerate(records, 1)]
    body = f"\n{DIV}\n".join(blocks)
    if multi:
        body = (f"{e('users')} <b>{len(records)} matching records</b>"
                f"\n{DIV}\n" + body)
    return (head + body)[:3900]


# ─────────────────────────── UI HELPERS ───────────────────────────
class Loader:
    def __init__(self, bot: Bot, chat_id: int, text: str):
        self.bot, self.chat_id, self.text = bot, chat_id, text
        self.msg: Message | None = None
        self.task: asyncio.Task | None = None
        self.stop = asyncio.Event()

    async def __aenter__(self):
        self.msg = await self.bot.send_message(
            self.chat_id, f"{e(FRAMES[0])} <b>{self.text}</b>", parse_mode=ParseMode.HTML)
        self.task = asyncio.create_task(self._spin())
        return self

    async def _spin(self):
        i = 1
        while not self.stop.is_set():
            await asyncio.sleep(0.65)
            if self.stop.is_set():
                break
            try:
                await self.bot.edit_message_text(
                    f"{e(FRAMES[i % len(FRAMES)])} <b>{self.text}</b>",
                    chat_id=self.chat_id, message_id=self.msg.message_id,
                    parse_mode=ParseMode.HTML)
                i += 1
            except Exception:
                pass

    async def finish(self, text: str, markup=None):
        self.stop.set()
        if self.task:
            try:
                await self.task
            except Exception:
                pass
        try:
            await self.bot.edit_message_text(
                text, chat_id=self.chat_id, message_id=self.msg.message_id,
                parse_mode=ParseMode.HTML, disable_web_page_preview=True, reply_markup=markup)
        except Exception:
            pass

    async def __aexit__(self, *a):
        self.stop.set()
        if self.task:
            try:
                await self.task
            except Exception:
                pass


class InlineKeyboardBuilder_:
    def __init__(self):
        self.rows = []

    def row(self, *btns):
        self.rows.append(list(btns))
        return self

    def build(self):
        return InlineKeyboardMarkup(inline_keyboard=self.rows)


async def missing_channels(bot: Bot, uid: int):
    rows = await q("SELECT chat_id FROM channels WHERE active=1", fetch="all")
    missing = []
    for r in rows:
        try:
            m = await bot.get_chat_member(r["chat_id"], uid)
            if m.status in (ChatMemberStatus.LEFT, ChatMemberStatus.KICKED):
                missing.append(r["chat_id"])
        except Exception as ex:
            # don't lock everyone out if the bot lost access to a channel
            log.warning("get_chat_member failed for %s: %s", r["chat_id"], ex)
    return missing


async def join_kb(bot: Bot, uid: int):
    rows = await q("SELECT chat_id,title,link FROM channels WHERE active=1", fetch="all")
    miss = set(await missing_channels(bot, uid))
    b = InlineKeyboardBuilder_()
    for r in rows:
        if r["chat_id"] in miss:
            b.row(btn(r["title"], url=r["link"], emoji="mega", style="primary"))
    b.row(btn("Joined / Verify", cb="chk", emoji="check", style="success"))
    return b.build()


def menu_kb(uid: int):
    b = InlineKeyboardBuilder_()
    b.row(btn("Download Aadhaar PDF", cb="dl", emoji="download", style="success"))
    b.row(
        btn("Num to Info", cb="n2i", emoji="search", style="primary"),
        btn("Profile", cb="prof", emoji="cat", style="primary"),
    )
    b.row(
        btn("Refer & Earn", cb="ref", emoji="kiss", style="primary"),
        btn("Buy Credits", cb="buy", emoji="card", style="primary"),
    )
    b.row(btn("Help", cb="help", emoji="help"))
    if is_admin(uid):
        b.row(btn("Admin Panel", cb="adm", emoji="gear", style="danger"))
    return b.build()


def channels_kb(rows):
    b = InlineKeyboardBuilder_()
    for r in rows:
        on = bool(r["active"])
        b.row(btn(f"{'🟢' if on else '🔴'} {r['title']}", cb=f"cht|{r['chat_id']}",
                  emoji="bell", style="success" if on else "danger"))
    b.row(btn("Add Channel", cb="cha", emoji="plus", style="primary"))
    return b.build()


# ─────────────────────────── STATES ───────────────────────────
class Flow(StatesGroup):
    mobile = State()
    otp1 = State()
    otp2 = State()
    number = State()


class Admin(StatesGroup):
    add_channel = State()
    broadcast = State()
    find_user = State()
    give_credits = State()
    set_value = State()
    msg_user = State()
    broadcast_all_credits = State()


# ─────────────────────────── MIDDLEWARE ───────────────────────────
class Gate(BaseMiddleware):
    async def __call__(self, handler, event, data):
        bot: Bot = data["bot"]
        user = getattr(event, "from_user", None)
        if not user:
            return await handler(event, data)

        row, _ = await ensure_user(user)
        data["db_user"] = row

        if row["banned"] and not is_admin(user.id):
            txt = (f"{e('ban')} <b>Access Denied</b>\n" + DIV +
                   "\nYour account is banned.\nContact: " + html.escape(await setting("support")))
            if isinstance(event, CallbackQuery):
                await event.answer("🚫 You are banned.", show_alert=True)
                return
            return await event.answer(txt)

        if (await setting("maintenance")) == "1" and not is_admin(user.id):
            txt = (f"{e('robot')} <b>Under Maintenance</b>\n" + DIV +
                   "\nWe'll be back shortly.\nSupport: " + html.escape(await setting("support")))
            if isinstance(event, CallbackQuery):
                await event.answer("🚧 Maintenance mode active.", show_alert=True)
                return
            return await event.answer(txt)

        if (await setting("captcha")) == "1" and not row["verified"] and not is_admin(user.id):
            cb_data = event.data if isinstance(event, CallbackQuery) else None
            bypass = bool(cb_data) and (cb_data.startswith("cap|") or cb_data == "capr")
            if not bypass:
                txt, kb = await captcha_prompt(user.id)
                if isinstance(event, CallbackQuery):
                    await event.message.answer(txt, reply_markup=kb)
                    await event.answer()
                    return
                return await event.answer(txt, reply_markup=kb)

        if (await setting("force_join")) == "1" and not is_admin(user.id):
            miss = await missing_channels(bot, user.id)
            if miss:
                if isinstance(event, CallbackQuery) and event.data == "chk":
                    return await handler(event, data)
                txt = (f"{e('lock')} <b>Join Required</b>\n" + DIV +
                       "\nJoin the channel(s) below to unlock the bot, then press <b>Verify</b>.")
                kb = await join_kb(bot, user.id)
                if isinstance(event, CallbackQuery):
                    try:
                        await event.message.edit_text(txt, reply_markup=kb,
                                                      disable_web_page_preview=True)
                    except TelegramBadRequest:
                        await event.message.answer(txt, reply_markup=kb)
                    await event.answer()
                    return
                return await event.answer(txt, reply_markup=kb)

        return await handler(event, data)


# ─────────────────────────── /start ───────────────────────────
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, bot: Bot, command: CommandObject, db_user):
    await state.clear()
    uid = message.from_user.id

    if command.args and command.args.startswith("ref_") and not db_user["ref_by"]:
        try:
            ref_id = int(command.args[4:])
        except ValueError:
            ref_id = 0
        if ref_id and ref_id != uid and await get_user(ref_id):
            await q("UPDATE users SET ref_by=? WHERE id=?", (ref_id, uid))
            await q("INSERT INTO refs(ref_by,user_id,created_at) VALUES(?,?,?)",
                    (ref_id, uid, now_iso()))
            await q("UPDATE users SET ref_count=ref_count+1 WHERE id=?", (ref_id,))
            cnt = (await get_user(ref_id))["ref_count"]
            thr = await setting_int("ref_threshold")
            rwd = await setting_int("ref_reward")
            if thr > 0 and cnt % thr == 0:
                await add_credits(ref_id, rwd)
                await q("UPDATE refs SET paid=1 WHERE ref_by=? AND paid=0", (ref_id,))
                try:
                    await bot.send_message(
                        ref_id,
                        f"{e('party')} <b>Referral Reward</b>\n{DIV}\n"
                        f"You reached <b>{cnt}</b> referrals.\n"
                        f"{e('coin')} <b>+{rwd} credit(s)</b> added.")
                except Exception:
                    pass
            try:
                await bot.send_message(ref_id, f"{e('cat')} <b>New Referral</b>\n{DIV}\n"
                                               f"{html.escape(message.from_user.full_name)} joined.")
            except Exception:
                pass

    await send_welcome(bot, message.chat.id, uid, message.from_user.full_name)


@router.callback_query(F.data == "chk")
async def cb_chk(cb: CallbackQuery, bot: Bot, db_user):
    miss = await missing_channels(bot, cb.from_user.id)
    if miss:
        return await cb.answer("❌ You haven't joined all channels yet.", show_alert=True)
    await cb.answer("✅ Verified.")
    try:
        await cb.message.delete()
    except Exception:
        pass
    await cb.message.answer(
        f"{e('check')} <b>Verified</b>\n{DIV}\n{e('coin')} Credits: <b>{db_user['credits']}</b>",
        reply_markup=menu_kb(cb.from_user.id))


@router.callback_query(F.data == "noop")
async def cb_noop(cb: CallbackQuery):
    await cb.answer()


# ─────────────────────────── PROFILE / REF / HELP / BUY ───────────────────────────
@router.callback_query(F.data == "prof")
async def cb_profile(cb: CallbackQuery, bot: Bot, db_user):
    me = await bot.get_me()
    dl_free = await daily_left(db_user["id"], "dl_today", await setting_int("daily_dl"))
    num_free = await daily_left(db_user["id"], "num_today", await setting_int("daily_num"))
    await cb.message.answer(
        f"{e('cat')} <b>PROFILE</b>\n{DIV}\n"
        f"{e('id')} ID: <code>{db_user['id']}</code>\n"
        f"{e('coin')} Credits: <b>{db_user['credits']}</b>\n"
        f"{e('download')} PDF free left today: <b>{dl_free}</b>\n"
        f"{e('search')} Num info free left today: <b>{num_free}</b>\n"
        f"{e('download')} PDFs total: <b>{db_user['downloads']}</b>\n"
        f"{e('search')} Lookups total: <b>{db_user['n2i']}</b>\n"
        f"{e('gift')} Referrals: <b>{db_user['ref_count']}</b>\n"
        f"{e('cal')} Joined: {(db_user['created_at'] or '')[:10]}\n{DIV}\n"
        f"{e('link')} <code>https://t.me/{me.username}?start=ref_{db_user['id']}</code>")
    await cb.answer()


@router.callback_query(F.data == "ref")
async def cb_ref(cb: CallbackQuery, bot: Bot, db_user):
    me = await bot.get_me()
    thr = await setting_int("ref_threshold")
    rwd = await setting_int("ref_reward")
    link = f"https://t.me/{me.username}?start=ref_{db_user['id']}"
    nxt = (thr - (db_user["ref_count"] % thr)) if thr > 0 else 0
    await cb.message.answer(
        f"{e('kiss')} <b>REFER & EARN</b>\n{DIV}\n"
        f"Invite <b>{thr}</b> friends → get <b>{rwd} free credit(s)</b>.\n\n"
        f"{e('users')} Your referrals: <b>{db_user['ref_count']}</b>\n"
        f"{e('bolt')} Next reward in: <b>{nxt}</b>\n{DIV}\n"
        f"{e('link')} Your link:\n<code>{link}</code>")
    await cb.answer()


@router.callback_query(F.data == "buy")
async def cb_buy(cb: CallbackQuery):
    sup_raw = (await setting("support")).strip()
    sup = html.escape(sup_raw)
    b = InlineKeyboardBuilder_()
    b.row(btn("Contact Admin", url=f"https://t.me/{sup_raw.lstrip('@')}",
              emoji="mail", style="primary"))
    await cb.message.answer(
        f"{e('card')} <b>BUY CREDITS</b>\n{DIV}\n"
        f"Tap below and message the admin to top up your balance.\n\n"
        f"{e('profile')} <b\> \n @wthqt developer \n @firebasegod owner </b>", reply_markup=b.build())
    await cb.answer()


@router.callback_query(F.data == "help")
async def cb_help(cb: CallbackQuery):
    sup = html.escape(await setting("support"))
    dl = await setting_int("daily_dl")
    num = await setting_int("daily_num")
    await cb.message.answer(
        f"{e('help')} <b>HELP</b>\n{DIV}\n"
        f"<b>Aadhaar PDF</b> — free <b>{dl}/day</b>\n"
        f"1️⃣ Press <b>Download</b>\n"
        f"2️⃣ Send your 10-digit mobile number\n"
        f"3️⃣ Enter the <b>EID OTP</b>\n"
        f"4️⃣ Enter the <b>Download OTP</b>\n"
        f"5️⃣ Receive your PDF\n\n"
        f"<b>Num to Info</b> — free <b>{num}/day</b>\n"
        f"1️⃣ Press <b>Num to Info</b>\n"
        f"2️⃣ Send any 10-digit number\n"
        f"3️⃣ Get the owner/operator details\n{DIV}\n"
        f"{e('warn')} Past the free quota it costs <b>1 credit</b> per run. "
        f"Failed runs are refunded.\nSupport:\n @wthqt developer \n @firebasegod owner")
    await cb.answer()


# ─────────────────────────── DOWNLOAD FLOW ───────────────────────────
CANCEL_KB = InlineKeyboardMarkup(inline_keyboard=[[
    btn("Cancel", cb="cancel", emoji="cross", style="danger")]])


@router.callback_query(F.data == "dl")
async def cb_download(cb: CallbackQuery, state: FSMContext, db_user):
    if on_cooldown(cb.from_user.id):
        return await cb.answer("⏳ Slow down a second.", show_alert=False)
    free = is_admin(cb.from_user.id) and await setting("admin_free") == "1"
    if not free:
        left = await remaining_units(cb.from_user.id, "dl_today", await setting_int("daily_dl"))
        if left <= 0:
            await cb.answer("❌ Daily limit reached and no credits left.", show_alert=True)
            return
    await state.clear()
    await state.set_state(Flow.mobile)
    await state.update_data(charged=False, qfield="dl_today")
    await cb.message.answer(
        f"{e('file')} <b>STEP 1 / 3</b>\n{DIV}\nSend your <b>10-digit mobile number</b>.",
        reply_markup=CANCEL_KB)
    await cb.answer()


@router.message(Flow.mobile, F.text)
async def step_mobile(message: Message, state: FSMContext, bot: Bot, db_user):
    mobile = message.text.strip()
    if not mobile.isdigit() or len(mobile) != 10:
        return await message.answer(f"{e('cross')} Invalid number. Send exactly 10 digits.")

    free = is_admin(message.from_user.id) and await setting("admin_free") == "1"
    if not free:
        slot = await take_unit(message.from_user.id, "dl_today", await setting_int("daily_dl"))
        if slot is None:
            await state.clear()
            return await message.answer(
                f"{e('cross')} Daily limit reached and no credits left.",
                reply_markup=menu_kb(message.from_user.id))
        charged = slot is False
    else:
        charged = False
    await state.update_data(charged=charged, mobile=mobile)

    async with Loader(bot, message.chat.id, "Initializing Phase 1") as ld:
        status, data = await api_post("/api/v1/init-phase1", {"mobile_number": mobile})
        pid = data.get("process_id") if isinstance(data, dict) else None
        if not pid:
            if not free:
                await refund_unit(message.from_user.id, not charged, "dl_today")
            await state.clear()
            return await ld.finish(
                f"{e('cross')} <b>Failed</b>\n{DIV}\n{err_text(data)}\n\n"
                f"{e('refresh') + ' Refunded.' if not free else ''}",
                menu_kb(message.from_user.id))
        await state.update_data(process_id=pid)
        await state.set_state(Flow.otp1)
        await ld.finish(f"{e('check')} <b>OTP sent</b>\n{DIV}\n"
                        f"{e('file')} {mobile}\n\n<b>STEP 2 / 3</b> — send the <b>EID OTP</b>.",
                        CANCEL_KB)


@router.message(Flow.otp1, F.text)
async def step_otp1(message: Message, state: FSMContext, bot: Bot, db_user):
    otp = message.text.strip()
    if not otp.isdigit() or len(otp) < 4:
        return await message.answer(f"{e('cross')} Invalid OTP.")
    data = await state.get_data()
    pid = data.get("process_id")
    if not pid:
        await state.clear()
        if not is_admin(message.from_user.id):
            await refund_unit(message.from_user.id, not data.get("charged"), "dl_today")
        return await message.answer(f"{e('hourglass')} Session expired. Start again.",
                                    reply_markup=menu_kb(message.from_user.id))
    try:
        await message.delete()
    except Exception:
        pass

    async with Loader(bot, message.chat.id, "Verifying EID OTP") as ld:
        status, res = await api_post("/api/v1/verify-phase1",
                                     {"process_id": pid, "otp1": otp})
        if not isinstance(res, dict) or "original_name" not in res:
            if not is_admin(message.from_user.id):
                await refund_unit(message.from_user.id, not data.get("charged"), "dl_today")
            await state.clear()
            return await ld.finish(
                f"{e('cross')} <b>Verification failed</b>\n{DIV}\n{err_text(res)}\n\n"
                f"{e('refresh')} Refunded.",
                menu_kb(message.from_user.id))
        await state.update_data(name=res["original_name"], eid=res.get("eid_number", "-"))
        await state.set_state(Flow.otp2)
        await ld.finish(
            f"{e('check')} <b>Target locked</b>\n{DIV}\n"
            f"{e('profile')} {html.escape(res['original_name'])}\n"
            f"{e('id')} {html.escape(str(res.get('eid_number', '-')))}"
            f"\n\n<b>STEP 3 / 3</b> — send the <b>Download OTP</b>.",
            CANCEL_KB)


@router.message(Flow.otp2, F.text)
async def step_otp2(message: Message, state: FSMContext, bot: Bot, db_user):
    otp = message.text.strip()
    if not otp.isdigit() or len(otp) < 4:
        return await message.answer(f"{e('cross')} Invalid OTP.")
    data = await state.get_data()
    try:
        await message.delete()
    except Exception:
        pass

    async with Loader(bot, message.chat.id, "Fetching PDF from source") as ld:
        status, res = await api_post("/api/v1/verify-phase2",
                                     {"process_id": data.get("process_id"), "otp2": otp})

        content = res if isinstance(res, bytes) else None
        if content is not None and not content.startswith(b"%PDF"):
            content = None  # HTML error page wearing a PDF content-type

        if not content:
            if not is_admin(message.from_user.id):
                await refund_unit(message.from_user.id, not data.get("charged"), "dl_today")
            await state.clear()
            return await ld.finish(
                f"{e('cross')} <b>Download failed</b>\n{DIV}\n{err_text(res)}\n\n"
                f"{e('refresh') + ' Refunded.' if not is_admin(message.from_user.id) else ''}",
                menu_kb(message.from_user.id))

        safe = "".join(c for c in data.get("name", "Aadhaar") if c.isalnum()) or "Aadhaar"
        await state.clear()
        try:
            await bot.send_document(
                message.chat.id, BufferedInputFile(content, filename=f"{safe}_Aadhaar.pdf"),
                caption=f"{e('check')} <b>PDF delivered</b>\n{DIV}\n"
                        f"{e('profile')} {html.escape(data.get('name', '-'))}\n"
                        f"{e('id')} {html.escape(str(data.get('eid', '-')))}",
                reply_markup=menu_kb(message.from_user.id))
            await q("UPDATE users SET downloads=downloads+1 WHERE id=?", (message.from_user.id,))
            await log_action(message.from_user.id, "download_ok", data.get("name", ""))
            await ld.finish(f"{e('check')} <b>Completed</b>\n{e('warn')} Keep the file secure.")
        except Exception as ex:
            await ld.finish(f"{e('warn')} PDF received but upload failed: {html.escape(str(ex))}")


# ─────────────────────────── NUM → INFO FLOW ───────────────────────────
async def start_n2i(uid: int, bot: Bot, chat_id: int, answer=None):
    free = is_admin(uid) and await setting("admin_free") == "1"
    if not free:
        left = await remaining_units(uid, "num_today", await setting_int("daily_num"))
        if left <= 0:
            if answer:
                await answer("❌ Daily limit reached and no credits left.", show_alert=True)
            return False
    await bot.send_message(
        chat_id,
        f"{e('search')} <b>NUM TO INFO</b>\n{DIV}\n"
        f"Send any <b>10-digit mobile number</b> to look up.",
        reply_markup=CANCEL_KB)
    return True


@router.callback_query(F.data == "n2i")
async def cb_n2i(cb: CallbackQuery, state: FSMContext, bot: Bot):
    if on_cooldown(cb.from_user.id):
        return await cb.answer("⏳ Slow down a second.")
    await state.clear()
    if not await start_n2i(cb.from_user.id, bot, cb.message.chat.id, cb.answer):
        return
    await state.set_state(Flow.number)
    await state.update_data(charged=False, qfield="num_today")
    await cb.answer()


@router.message(Command("num"))
async def cmd_num(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    if not await start_n2i(message.from_user.id, bot, message.chat.id):
        return
    await state.set_state(Flow.number)
    await state.update_data(charged=False, qfield="num_today")


@router.message(Flow.number, F.text)
async def step_number(message: Message, state: FSMContext, bot: Bot):
    number = message.text.strip()
    if not number.isdigit() or len(number) != 10:
        return await message.answer(f"{e('cross')} Invalid number. Send exactly 10 digits.")

    free = is_admin(message.from_user.id) and await setting("admin_free") == "1"
    charged = False
    if not free:
        slot = await take_unit(message.from_user.id, "num_today", await setting_int("daily_num"))
        if slot is None:
            await state.clear()
            return await message.answer(
                f"{e('cross')} Daily limit reached and no credits left.",
                reply_markup=menu_kb(message.from_user.id))
        charged = slot is False
    await state.update_data(charged=charged)
    try:
        await message.delete()
    except Exception:
        pass

    async with Loader(bot, message.chat.id, "Querying operator database") as ld:
        status, payload = await api_n2i(number)
        records, meta, _note = extract_records(payload)

        failed = (not records) or meta.get("status") not in ("success", "ok", "true", "") \
            or (status >= 400 and status != 0)
        if failed:
            if not free:
                await refund_unit(message.from_user.id, not charged, "num_today")
            await state.clear()
            return await ld.finish(
                f"{e('warn')} <b>Lookup failed</b>\n{DIV}\n{err_text(payload)}\n\n"
                f"{e('refresh') + ' Refunded.' if not free else ''}",
                menu_kb(message.from_user.id))

        await q("UPDATE users SET n2i=n2i+1 WHERE id=?", (message.from_user.id,))
        await log_action(message.from_user.id, "n2i_ok", number)
        await state.clear()
        left = await daily_left(message.from_user.id, "num_today", await setting_int("daily_num"))
        await ld.finish(
            render_info(number, payload) + f"\n{DIV}\n{e('bolt')} Free left today: <b>{left}</b>",
            menu_kb(message.from_user.id))


@router.callback_query(F.data == "cancel")
async def cb_cancel(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    refunded = False
    if data.get("qfield") and data.get("charged") is not None \
            and not is_admin(cb.from_user.id):
        await refund_unit(cb.from_user.id, not data.get("charged"), data["qfield"])
        refunded = True
    await state.clear()
    await cb.message.answer(
        f"{e('cross')} Cancelled." + (f" {e('refresh')} Refunded." if refunded else ""),
        reply_markup=menu_kb(cb.from_user.id))
    await cb.answer()


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    data = await state.get_data()
    refunded = False
    if data.get("qfield") and data.get("charged") is not None \
            and not is_admin(message.from_user.id):
        await refund_unit(message.from_user.id, not data.get("charged"), data["qfield"])
        refunded = True
    await state.clear()
    await message.answer(
        f"{e('cross')} Cancelled." + (f" {e('refresh')} Refunded." if refunded else ""),
        reply_markup=menu_kb(message.from_user.id))


@router.message(Command("id"))
async def cmd_id(message: Message):
    await message.answer(f"{e('id')} <code>{message.from_user.id}</code>")


# ─────────────────────────── ADMIN PANEL ───────────────────────────
def admin_kb():
    b = InlineKeyboardBuilder_()
    b.row(btn("Statistics", cb="a_stats", emoji="chart", style="primary"))
    b.row(btn("Users", cb="a_users", emoji="users", style="primary"),
          btn("Logs", cb="a_logs", emoji="logs", style="primary"))
    b.row(btn("Broadcast", cb="a_bc", emoji="mega", style="success"),
          btn("Export CSV", cb="a_export", emoji="save", style="primary"))
    b.row(btn("Channels", cb="a_ch", emoji="link", style="primary"),
          btn("Settings", cb="a_set", emoji="gear", style="primary"))
    b.row(btn("Top Referrers", cb="a_top", emoji="trophy", style="primary"),
          btn("Credits to All", cb="a_allcred", emoji="coin", style="success"))
    return b.build()


@admin_router.callback_query(F.data == "adm")
async def cb_admin(cb: CallbackQuery):
    await cb.message.answer(f"{e('gear')} <b>ADMIN PANEL</b>\n{DIV}", reply_markup=admin_kb())
    await cb.answer()


@admin_router.callback_query(F.data == "a_stats")
async def a_stats(cb: CallbackQuery):
    users = (await q("SELECT COUNT(*) c FROM users", fetch="one"))["c"]
    verified = (await q("SELECT COUNT(*) c FROM users WHERE verified=1", fetch="one"))["c"]
    banned = (await q("SELECT COUNT(*) c FROM users WHERE banned=1", fetch="one"))["c"]
    creds = (await q("SELECT COALESCE(SUM(credits),0) c FROM users", fetch="one"))["c"]
    dl = (await q("SELECT COALESCE(SUM(downloads),0) c FROM users", fetch="one"))["c"]
    n2i = (await q("SELECT COALESCE(SUM(n2i),0) c FROM users", fetch="one"))["c"]
    refs = (await q("SELECT COUNT(*) c FROM refs", fetch="one"))["c"]
    chans = (await q("SELECT COUNT(*) c FROM channels", fetch="one"))["c"]
    day = (await q("SELECT COUNT(*) c FROM users WHERE created_at>=?", (today(),),
                   fetch="one"))["c"]
    await cb.message.answer(
        f"{e('chart')} <b>STATISTICS</b>\n{DIV}\n"
        f"{e('users')} Users: <b>{users}</b>  (new today: {day})\n"
        f"{e('check')} Verified: <b>{verified}</b>\n"
        f"{e('ban')} Banned: <b>{banned}</b>\n"
        f"{e('coin')} Credits in circulation: <b>{creds}</b>\n"
        f"{e('download')} PDFs: <b>{dl}</b>\n"
        f"{e('search')} Num lookups: <b>{n2i}</b>\n"
        f"{e('gift')} Referrals: <b>{refs}</b>\n"
        f"{e('link')} Channels: <b>{chans}</b>")
    await cb.answer()


@admin_router.callback_query(F.data == "a_top")
async def a_top(cb: CallbackQuery):
    rows = await q("SELECT id,name,ref_count FROM users ORDER BY ref_count DESC LIMIT 10",
                   fetch="all")
    txt = "\n".join(f"{i+1}. {html.escape(r['name'] or '')} — <b>{r['ref_count']}</b>"
                    for i, r in enumerate(rows)) or "No data."
    await cb.message.answer(f"{e('trophy')} <b>TOP REFERRERS</b>\n{DIV}\n{txt}")
    await cb.answer()


@admin_router.callback_query(F.data == "a_logs")
async def a_logs(cb: CallbackQuery):
    rows = await q("SELECT * FROM logs ORDER BY id DESC LIMIT 40", fetch="all")
    txt = "\n".join(f"<code>{(r['created_at'] or '')[11:19]}</code> {r['user_id']} · "
                    f"{r['action']} · {html.escape(r['detail'] or '')}" for r in rows) or "Empty."
    await cb.message.answer(f"{e('logs')} <b>RECENT LOGS</b>\n{DIV}\n{txt}")
    await cb.answer()


@admin_router.callback_query(F.data == "a_export")
async def a_export(cb: CallbackQuery):
    rows = await q("SELECT id,username,name,credits,ref_by,ref_count,downloads,n2i,banned,"
                   "verified,created_at FROM users", fetch="all")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "username", "name", "credits", "ref_by", "ref_count", "downloads", "n2i",
                "banned", "verified", "created_at"])
    for r in rows:
        w.writerow([r[k] for k in r.keys()])
    await cb.message.answer_document(
        BufferedInputFile(buf.getvalue().encode(), filename="users.csv"))
    await cb.answer()


@admin_router.callback_query(F.data == "a_users")
async def a_users(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Admin.find_user)
    await cb.message.answer(f"{e('search')} Send a <b>user ID</b> or <b>@username</b>.")
    await cb.answer()


@admin_router.message(Admin.find_user, F.text)
async def a_find(message: Message, state: FSMContext):
    needle = message.text.strip().lstrip("@")
    if needle.isdigit():
        row = await get_user(int(needle))
    else:
        row = await q("SELECT * FROM users WHERE lower(username)=?", (needle.lower(),),
                      fetch="one")
    await state.clear()
    if not row:
        return await message.answer(f"{e('cross')} Not found.", reply_markup=admin_kb())
    b = InlineKeyboardBuilder_()
    b.row(btn("+1", cb=f"uc|{row['id']}|1", emoji="plus", style="success"),
          btn("+10", cb=f"uc|{row['id']}|10", emoji="plus", style="success"),
          btn("-1", cb=f"uc|{row['id']}|-1", emoji="cross", style="danger"))
    b.row(btn("Ban/Unban", cb=f"ub|{row['id']}", emoji="ban", style="danger"),
          btn("Message", cb=f"um|{row['id']}", emoji="mail", style="primary"))
    b.row(btn("Verify/Unverify", cb=f"uv|{row['id']}", emoji="shield", style="primary"),
          btn("Reset refs", cb=f"ur|{row['id']}", emoji="refresh", style="primary"))
    await message.answer(
        f"{e('profile')} <b>USER</b>\n{DIV}\n{e('id')} <code>{row['id']}</code>\n"
        f"Name: {html.escape(row['name'] or '-')}\nUsername: @{row['username'] or '-'}\n"
        f"{e('coin')} Credits: <b>{row['credits']}</b>\n"
        f"{e('download')} PDFs: {row['downloads']}\n"
        f"{e('search')} Lookups: {row['n2i']}\n"
        f"{e('gift')} Refs: {row['ref_count']}\n"
        f"{e('shield')} Verified: {bool(row['verified'])}\n"
        f"{e('ban')} Banned: {bool(row['banned'])}\n"
        f"{e('cal')} {(row['created_at'] or '')[:19]}", reply_markup=b.build())


@admin_router.callback_query(F.data.startswith("uc|"))
async def a_credit(cb: CallbackQuery):
    _, uid, amt = cb.data.split("|")
    await add_credits(int(uid), int(amt))
    row = await get_user(int(uid))
    await cb.answer(f"Balance: {row['credits']}")


@admin_router.callback_query(F.data.startswith("ub|"))
async def a_ban(cb: CallbackQuery):
    uid = int(cb.data.split("|")[1])
    row = await get_user(uid)
    await q("UPDATE users SET banned=? WHERE id=?", (0 if row["banned"] else 1, uid))
    await cb.answer("Unbanned." if row["banned"] else "Banned.")


@admin_router.callback_query(F.data.startswith("uv|"))
async def a_verify(cb: CallbackQuery):
    uid = int(cb.data.split("|")[1])
    row = await get_user(uid)
    await q("UPDATE users SET verified=?, captcha=NULL WHERE id=?",
            (0 if row["verified"] else 1, uid))
    await cb.answer("Unverified." if row["verified"] else "Verified.")


@admin_router.callback_query(F.data.startswith("ur|"))
async def a_reset_refs(cb: CallbackQuery):
    uid = int(cb.data.split("|")[1])
    await q("UPDATE users SET ref_count=0, ref_by=NULL WHERE id=?", (uid,))
    await cb.answer("Referrals reset.")


@admin_router.callback_query(F.data.startswith("um|"))
async def a_msg(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Admin.msg_user)
    await state.update_data(target=int(cb.data.split("|")[1]))
    await cb.message.answer(f"{e('mail')} Send the message to deliver (text or any media).")
    await cb.answer()


@admin_router.message(Admin.msg_user)
async def a_msg_send(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await state.clear()
    target = data["target"]
    try:
        await message.copy_to(target)
        await message.answer(f"{e('check')} Delivered.", reply_markup=admin_kb())
    except TelegramBadRequest:
        try:
            await bot.send_message(target, message.html_text or "📎 Media message")
            await message.answer(f"{e('check')} Delivered as text.", reply_markup=admin_kb())
        except Exception as ex:
            await message.answer(f"{e('cross')} {ex}", reply_markup=admin_kb())
    except Exception as ex:
        await message.answer(f"{e('cross')} {ex}", reply_markup=admin_kb())


@admin_router.callback_query(F.data == "a_allcred")
async def a_allcred(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Admin.broadcast_all_credits)
    await cb.message.answer(f"{e('coin')} Send the number of credits to add to <b>every</b> user.")
    await cb.answer()


@admin_router.message(Admin.broadcast_all_credits, F.text)
async def a_allcred_apply(message: Message, state: FSMContext):
    raw = message.text.strip()
    if not raw.lstrip("-").isdigit():
        return await message.answer(f"{e('cross')} Send a number.")
    n = int(raw)
    await q("UPDATE users SET credits=MAX(0, credits+?)", (n,))
    await state.clear()
    await message.answer(f"{e('check')} {n} credits applied to all users.",
                         reply_markup=admin_kb())


@admin_router.callback_query(F.data == "a_bc")
async def a_bc(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Admin.broadcast)
    await cb.message.answer(f"{e('mega')} Send the message to broadcast (text/media/copyable).")
    await cb.answer()


@admin_router.message(Admin.broadcast)
async def a_bc_send(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    rows = await q("SELECT id FROM users WHERE banned=0", fetch="all")
    ok = fail = 0
    status = await message.answer(f"{e('mega')} Broadcasting to {len(rows)} users…")
    for i, r in enumerate(rows, 1):
        try:
            await message.copy_to(r["id"])
            ok += 1
        except TelegramBadRequest:
            try:
                await bot.send_message(r["id"], message.html_text or "📎 Media message")
                ok += 1
            except Exception:
                fail += 1
        except Exception:
            fail += 1
        if i % 25 == 0:
            try:
                await status.edit_text(f"{e('mega')} {i}/{len(rows)} · ✅ {ok} · ❌ {fail}")
            except Exception:
                pass
        await asyncio.sleep(0.05)
    await status.edit_text(f"{e('check')} Broadcast done\nDelivered: {ok}\nFailed: {fail}",
                           reply_markup=admin_kb())


# ───────── channels ─────────
@admin_router.callback_query(F.data == "a_ch")
async def a_ch(cb: CallbackQuery):
    rows = await q("SELECT * FROM channels", fetch="all")
    await cb.message.answer(f"{e('link')} <b>CHANNELS</b>\n{DIV}\nTap to toggle.",
                            reply_markup=channels_kb(rows))
    await cb.answer()


@admin_router.callback_query(F.data.startswith("cht|"))
async def a_ch_toggle(cb: CallbackQuery):
    cid = int(cb.data.split("|")[1])
    row = await q("SELECT * FROM channels WHERE chat_id=?", (cid,), fetch="one")
    if not row:
        return await cb.answer("Gone.", show_alert=True)
    await q("UPDATE channels SET active=? WHERE chat_id=?", (0 if row["active"] else 1, cid))
    rows = await q("SELECT * FROM channels", fetch="all")
    try:
        await cb.message.edit_text(f"{e('link')} <b>CHANNELS</b>\n{DIV}\nTap to toggle.",
                                   reply_markup=channels_kb(rows))
    except Exception:
        pass
    await cb.answer("Disabled." if row["active"] else "Enabled.")


@admin_router.callback_query(F.data == "cha")
async def a_ch_add(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Admin.add_channel)
    await cb.message.answer(f"{e('plus')} Send the channel <b>@username</b>, numeric ID, or "
                            "forward a message from it.\nThe bot must be an admin there.")
    await cb.answer()


@admin_router.message(Admin.add_channel)
async def a_ch_add_apply(message: Message, state: FSMContext, bot: Bot):
    target = None
    if isinstance(message.forward_origin, MessageOriginChannel):
        target = message.forward_origin.chat.id
    elif message.text:
        target = message.text.strip()
    if not target:
        return await message.answer(f"{e('cross')} Could not read the channel.")
    try:
        chat = await bot.get_chat(target)
        me = await bot.get_me()
        member = await bot.get_chat_member(chat.id, me.id)
        if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR):
            return await message.answer(f"{e('cross')} Promote the bot to admin there first.")
        link = chat.invite_link or (f"https://t.me/{chat.username}" if chat.username else None)
        if not link:
            inv = await bot.create_chat_invite_link(chat.id)
            link = inv.invite_link
        await q("INSERT OR REPLACE INTO channels(chat_id,title,link,active) VALUES(?,?,?,1)",
                (chat.id, chat.title, link))
        await state.clear()
        await message.answer(f"{e('check')} Added <b>{html.escape(chat.title)}</b>.",
                             reply_markup=admin_kb())
    except Exception as ex:
        await message.answer(f"{e('cross')} {ex}")


# ───────── settings ─────────
SETTING_KEYS = {
    "start_credits": "Start credits",
    "daily_dl": "Free PDFs per day",
    "daily_num": "Free lookups per day",
    "ref_threshold": "Referrals per reward",
    "ref_reward": "Credits per reward",
    "support": "Support contact",
    "api_base": "API base URL",
    "api_key": "API key",
    "n2i_base": "Num-info base URL",
    "n2i_key": "Num-info API key",
}
NUMERIC_KEYS = {"start_credits", "ref_threshold", "ref_reward", "daily_dl", "daily_num"}


@admin_router.callback_query(F.data == "a_set")
async def a_set(cb: CallbackQuery):
    fj = await setting("force_join")
    mt = await setting("maintenance")
    af = await setting("admin_free")
    cp = await setting("captcha")
    b = InlineKeyboardBuilder_()
    for k, label in SETTING_KEYS.items():
        b.row(btn(f"{label}: {await setting(k)}", cb=f"sv|{k}", emoji="gear"))
    b.row(btn(f"{'🟢' if fj == '1' else '🔴'} Force Join", cb="stg|force_join",
              emoji="lock", style="success" if fj == "1" else "danger"),
          btn(f"{'🟢' if mt == '1' else '🔴'} Maintenance", cb="stg|maintenance",
              emoji="robot", style="success" if mt == "1" else "danger"))
    b.row(btn(f"{'🟢' if cp == '1' else '🔴'} Captcha", cb="stg|captcha",
              emoji="shield", style="success" if cp == "1" else "danger"),
          btn(f"{'🟢' if af == '1' else '🔴'} Admin Free", cb="stg|admin_free",
              emoji="crown", style="success" if af == "1" else "danger"))
    await cb.message.answer(f"{e('gear')} <b>SETTINGS</b>\n{DIV}", reply_markup=b.build())
    await cb.answer()


@admin_router.callback_query(F.data.startswith("stg|"))
async def a_toggle_setting(cb: CallbackQuery):
    k = cb.data.split("|")[1]
    cur = await setting(k)
    await set_setting(k, "0" if cur == "1" else "1")
    await cb.answer(f"{k} → {'OFF' if cur == '1' else 'ON'}")


@admin_router.callback_query(F.data.startswith("sv|"))
async def a_set_value(cb: CallbackQuery, state: FSMContext):
    k = cb.data.split("|")[1]
    await state.set_state(Admin.set_value)
    await state.update_data(key=k)
    await cb.message.answer(f"{e('gear')} Send the new value for <b>{k}</b>.")
    await cb.answer()


@admin_router.message(Admin.set_value, F.text)
async def a_set_apply(message: Message, state: FSMContext):
    data = await state.get_data()
    key = data["key"]
    val = message.text.strip()
    if key in NUMERIC_KEYS and not val.lstrip("-").isdigit():
        return await message.answer(f"{e('cross')} Send a number.")
    if key not in NUMERIC_KEYS and not val:
        return await message.answer(f"{e('cross')} Value cannot be empty.")
    await set_setting(key, val)
    await state.clear()
    await message.answer(f"{e('check')} <b>{key}</b> updated.", reply_markup=admin_kb())


# ─────────────────────────── BOOTSTRAP ───────────────────────────
async def on_startup(bot: Bot):
    global api_session
    api_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90))
    await init_db()
    await bot.set_my_commands([
        BotCommand(command="start", description="🏠 Main menu"),
        BotCommand(command="num", description="🔎 Num to info lookup"),
        BotCommand(command="cancel", description="❌ Cancel current flow"),
        BotCommand(command="id", description="🆔 Show my ID"),
    ])
    log.info("Bot online — admins: %s", ADMIN_IDS)


async def on_shutdown(bot: Bot):
    if api_session:
        await api_session.close()


async def main():
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    gate = Gate()
    dp.message.outer_middleware(gate)
    dp.callback_query.outer_middleware(gate)
    dp.include_router(admin_router)
    dp.include_router(router)
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    while True:
        try:
            asyncio.run(main())
        except (KeyboardInterrupt, SystemExit):
            print("Stopped.")
            break
        except Exception:
            log.exception("Polling crashed — restarting in 5s")
            time.sleep(5)
