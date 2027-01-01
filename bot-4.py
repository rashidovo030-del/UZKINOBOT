# ============================================================
#  KODLI KINO BOT
#  Kutubxona: pyTelegramBotAPI >= 4.31 (rangli tugmalar uchun)
#  O'rnatish: pip install -U "pyTelegramBotAPI>=4.31"
#  Ishga tushirish: python bot.py
# ============================================================
import functools
import html
import logging
import os
import re
import sqlite3
import sys
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import date, datetime

import telebot
from telebot import types

import admin  # admin panel (admin.py)
import user   # foydalanuvchi bo'limlari (user.py)

# ================= ASOSIY SOZLAMALAR =================
# Render: Environment bo'limida TOKEN o'zgaruvchisini qo'shing
TOKEN = os.environ.get("TOKEN", "BOT_TOKENINGIZNI_SHU_YERGA_YOZING")
ADMIN_ID = 8792326397

DB_FAYL = "kodli_kino.db"
MAX_KANAL = 20
MUDDAT_KUN = 30                      # VIP/PREMIUM muddati
NARXLAR = {"vip": 50, "premium": 100}  # Telegram Stars (admin o'zgartira oladi)
REF_BALL = 10                        # havola orqali taklif uchun
QOSHISH_BALL = 5                     # guruhga qo'shgan har bir odam uchun
KUNLIK_BALL = 2
BALL_VIP = 100                       # ball evaziga VIP
LIMIT = {"user": 6, "vip": 12, "premium": 25}  # 10 soniyadagi so'rovlar

DARAJA = {"user": 0, "vip": 1, "premium": 2, "admin": 3}
KOD_QOLIP = re.compile(r"^[A-Za-z0-9_-]{1,20}$")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler("bot.log", encoding="utf-8"), logging.StreamHandler()],
)
bot = telebot.TeleBot(TOKEN, parse_mode="HTML")

# ================= MA'LUMOTLAR BAZASI =================
db = sqlite3.connect(DB_FAYL, check_same_thread=False)
db.row_factory = sqlite3.Row
qulf = threading.Lock()


def sql(query, args=()):
    """Bitta SQL so'rovini xavfsiz bajaradi."""
    with qulf:
        rows = db.execute(query, args).fetchall()
        db.commit()
        return rows


def bitta(query, args=()):
    """Birinchi qatorni qaytaradi yoki None."""
    rows = sql(query, args)
    return rows[0] if rows else None


def baza_yarat():
    """Jadvallarni yaratadi."""
    sql("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, ism TEXT, status TEXT DEFAULT 'user',
        muddat INTEGER DEFAULT 0, ball INTEGER DEFAULT 0,
        ref_by INTEGER, ref_paid INTEGER DEFAULT 0, bonus_kun TEXT)""")
    sql("""CREATE TABLE IF NOT EXISTS kinolar(
        kod TEXT PRIMARY KEY, nom TEXT, kategoriya TEXT, tavsif TEXT,
        daraja TEXT, file_id TEXT, turi TEXT,
        korildi INTEGER DEFAULT 0, qoshilgan REAL)""")
    sql("CREATE TABLE IF NOT EXISTS qoshilganlar(member_id INTEGER PRIMARY KEY, kim INTEGER)")
    sql("CREATE TABLE IF NOT EXISTS kanallar(chat_id TEXT PRIMARY KEY, link TEXT)")
    sql("""CREATE TABLE IF NOT EXISTS baholar(
        user_id INTEGER, kod TEXT, baho INTEGER, PRIMARY KEY(user_id, kod))""")
    sql("CREATE TABLE IF NOT EXISTS sozlama(kalit TEXT PRIMARY KEY, qiymat TEXT)")
    sql("""CREATE TABLE IF NOT EXISTS tolovlar(
        charge_id TEXT PRIMARY KEY, user_id INTEGER, tarif TEXT,
        summa INTEGER, vaqt INTEGER)""")


def sozlama(kalit, standart=""):
    r = bitta("SELECT qiymat FROM sozlama WHERE kalit=?", (kalit,))
    return r["qiymat"] if r else standart


def sozla(kalit, qiymat):
    sql("INSERT OR REPLACE INTO sozlama VALUES(?,?)", (kalit, str(qiymat)))


def narx(tarif):
    return int(sozlama(f"narx_{tarif}", NARXLAR[tarif]))


# ================= YORDAMCHILAR =================
holatlar = {}                    # foydalanuvchi qaysi bosqichda
sorovlar = defaultdict(deque)    # spam himoya


def xavfsiz(func):
    """Har qanday xatoni ushlab, logga yozadi (bot to'xtab qolmaydi)."""
    @functools.wraps(func)
    def ichki(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception:
            logging.exception("Xato: %s", func.__name__)
    return ichki


def status(uid):
    """Foydalanuvchi statusi (muddati tugasa 'user' bo'ladi)."""
    if uid == ADMIN_ID:
        return "admin"
    u = bitta("SELECT status, muddat FROM users WHERE id=?", (uid,))
    if not u:
        return "user"
    if u["muddat"] and u["muddat"] < time.time():
        sql("UPDATE users SET status='user', muddat=0 WHERE id=?", (uid,))
        return "user"
    return u["status"]


def spam(uid):
    if uid == ADMIN_ID:
        return False
    hozir, q = time.time(), sorovlar[uid]
    while q and hozir - q[0] > 10:
        q.popleft()
    if len(q) >= LIMIT[status(uid)]:
        return True
    q.append(hozir)
    return False


def royxatga_ol(user, ref=None):
    """Yangi foydalanuvchini bazaga qo'shadi."""
    if bitta("SELECT id FROM users WHERE id=?", (user.id,)):
        return
    if ref == user.id or (ref and not bitta("SELECT id FROM users WHERE id=?", (ref,))):
        ref = None
    sql("INSERT OR IGNORE INTO users(id, ism, ref_by) VALUES(?,?,?)",
        (user.id, user.first_name, ref))
    logging.info("Yangi foydalanuvchi: %s", user.id)


# ================= RANGLI TUGMALAR =================
def tugma(matn, data=None, url=None, rang="primary"):
    """rang: primary (ko'k), success (yashil), danger (qizil)."""
    return types.InlineKeyboardButton(matn, callback_data=data, url=url, style=rang)


def inline(*qatorlar):
    kb = types.InlineKeyboardMarkup()
    for qator in qatorlar:
        kb.row(*qator)
    return kb


BEKOR = lambda: inline([tugma("❌ Bekor qilish", "bekor", rang="danger")])


# ================= MAJBURIY OBUNA =================
def obuna_bolmagan(uid):
    """Foydalanuvchi obuna bo'lmagan kanallar."""
    if uid == ADMIN_ID:
        return []
    qolgan = []
    for k in sql("SELECT * FROM kanallar"):
        try:
            a = bot.get_chat_member(k["chat_id"], uid)
            azo = a.status in ("creator", "administrator", "member") or (
                a.status == "restricted" and a.is_member)
        except Exception as e:
            logging.error("Kanal tekshirish xatosi %s: %s", k["chat_id"], e)
            azo = False
        if not azo:
            qolgan.append(k)
    return qolgan


def ruxsat(cid, uid):
    qolgan = obuna_bolmagan(uid)
    if qolgan:
        qatorlar = [[tugma(f"📢 {i}-kanalga obuna bo'ling", url=k["link"])]
                    for i, k in enumerate(qolgan, 1)]
        qatorlar.append([tugma("✅ Tekshirish", "tekshir", rang="success")])
        bot.send_message(cid, "🔒 <b>Botdan foydalanish uchun obuna bo'ling:</b>",
                         reply_markup=inline(*qatorlar))
        return False
    referal_tola(uid)
    return True


def referal_tola(uid):
    """Taklif qilingan do'st obuna bo'lgach, bonus beradi."""
    u = bitta("SELECT ref_by, ref_paid FROM users WHERE id=?", (uid,))
    if u and u["ref_by"] and not u["ref_paid"]:
        sql("UPDATE users SET ref_paid=1 WHERE id=?", (uid,))
        sql("UPDATE users SET ball=ball+? WHERE id=?", (REF_BALL, u["ref_by"]))
        try:
            bot.send_message(u["ref_by"], f"🎉 Yangi referal! +{REF_BALL} ball")
        except Exception as e:
            logging.warning("Referal xabari yetmadi: %s", e)






# ================= TO'LOV (TELEGRAM STARS) =================
def sotib_olsa_boladimi(uid, tarif):
    st = status(uid)
    u = bitta("SELECT muddat FROM users WHERE id=?", (uid,))
    if st == "admin" or DARAJA[st] > DARAJA[tarif]:
        return False
    # muddatsiz berilgan statusni qayta sotmaymiz
    return not (st == tarif and u and not u["muddat"])


def status_uzaytir(uid, tarif):
    u = bitta("SELECT muddat FROM users WHERE id=?", (uid,))
    asos = time.time()
    if status(uid) == tarif and u["muddat"]:
        asos = max(asos, u["muddat"])
    sql("UPDATE users SET status=?, muddat=? WHERE id=?",
        (tarif, int(asos + MUDDAT_KUN * 86400), uid))


@bot.pre_checkout_query_handler(func=lambda q: True)
@xavfsiz
def oldindan_tekshir(q):
    tarif, _, summa = q.invoice_payload.partition(":")
    ok = (tarif in NARXLAR and summa == str(narx(tarif)) and q.total_amount == narx(tarif)
          and sotib_olsa_boladimi(q.from_user.id, tarif))
    bot.answer_pre_checkout_query(q.id, ok=ok,
                                  error_message=None if ok else "Hisob eskirgan. Qayta urinib ko'ring.")


@bot.message_handler(content_types=["successful_payment"])
@xavfsiz
def tolov_otdi(m):
    p, uid = m.successful_payment, m.from_user.id
    tarif = p.invoice_payload.split(":")[0]
    royxatga_ol(m.from_user)
    if bitta("SELECT 1 FROM tolovlar WHERE charge_id=?", (p.telegram_payment_charge_id,)):
        return
    sql("INSERT INTO tolovlar VALUES(?,?,?,?,?)",
        (p.telegram_payment_charge_id, uid, tarif, p.total_amount, int(time.time())))
    status_uzaytir(uid, tarif)
    logging.info("To'lov: %s %s %s", uid, tarif, p.telegram_payment_charge_id)
    bot.send_message(m.chat.id, f"🎉 <b>{tarif.upper()} faollashdi!</b>")


# ================= KOMANDALAR =================
@bot.message_handler(commands=["start"], chat_types=["private"])
@xavfsiz
def start(m):
    uid = m.from_user.id
    if spam(uid):
        return
    holatlar.pop(uid, None)
    qism = m.text.split()
    ref = int(qism[1]) if len(qism) > 1 and qism[1].isdigit() else None
    royxatga_ol(m.from_user, ref)
    if ruxsat(m.chat.id, uid):
        user.salomlash(m.chat.id, uid, m.from_user.first_name)


@bot.message_handler(commands=["status"], chat_types=["private"])
@xavfsiz
def mening_statusim(m):
    if spam(m.from_user.id):
        return
    royxatga_ol(m.from_user)
    user.bolim(m.chat.id, m.from_user.id, "profil")


@bot.message_handler(commands=["paysupport"], chat_types=["private"])
@xavfsiz
def tolov_yordam(m):
    bot.send_message(m.chat.id, f"💬 To'lov bo'yicha: <a href='tg://user?id={ADMIN_ID}'>admin</a>")


# ================= GURUHGA ODAM QO'SHISH =================
@bot.message_handler(commands=["guruh"], chat_types=["group", "supergroup"])
@xavfsiz
def guruh_ulash(m):
    """Admin guruh ichida /guruh yozsa, ball shu guruh uchun beriladi."""
    if m.from_user.id != ADMIN_ID:
        return
    sozla("guruh", m.chat.id)
    bot.send_message(m.chat.id, f"✅ Guruh ulandi. Har bir qo'shilgan odam: +{QOSHISH_BALL} ball")


@bot.message_handler(content_types=["new_chat_members"])
@xavfsiz
def odam_qoshildi(m):
    """Qo'shgan odamga ball beradi (har bir a'zo faqat bir marta hisoblanadi)."""
    if str(m.chat.id) != sozlama("guruh") or m.from_user.is_bot:
        return
    kim, soni = m.from_user, 0
    for yangi in m.new_chat_members:
        if yangi.is_bot or yangi.id == kim.id:
            continue
        if bitta("SELECT 1 FROM qoshilganlar WHERE member_id=?", (yangi.id,)):
            continue
        sql("INSERT OR IGNORE INTO qoshilganlar VALUES(?,?)", (yangi.id, kim.id))
        soni += 1
    if not soni:
        return
    royxatga_ol(kim)
    sql("UPDATE users SET ball=ball+? WHERE id=?", (soni * QOSHISH_BALL, kim.id))
    bot.send_message(m.chat.id, f"🎉 {html.escape(kim.first_name)}: +{soni * QOSHISH_BALL} ball!")


# ================= BARCHA XABARLAR =================
@bot.message_handler(content_types=["text", "video", "document", "photo", "audio", "voice", "animation"],
                     chat_types=["private"])
@xavfsiz
def xabar_keldi(m):
    uid, cid = m.from_user.id, m.chat.id
    matn = (m.text or "").strip()
    if spam(uid):
        bot.send_message(cid, "⏳ Sekinroq! Bir necha soniya kuting.")
        return
    royxatga_ol(m.from_user)
    if not ruxsat(cid, uid):
        return
    if matn in user.MENYU:
        holatlar.pop(uid, None)
        return user.bolim(cid, uid, user.MENYU[matn])
    if matn == "🎁 Kunlik bonus":
        holatlar.pop(uid, None)
        return user.kunlik_bonus(cid, uid)
    if matn == "👥 Referal":
        holatlar.pop(uid, None)
        link = f"https://t.me/{bot.get_me().username}?start={uid}"
        soni = bitta("SELECT COUNT(*) c FROM users WHERE ref_by=? AND ref_paid=1", (uid,))["c"]
        bot.send_message(cid, f"👥 Takliflar: {soni}\nHar biri uchun {REF_BALL} ball:\n{link}\n\n"
                              f"➕ Guruhimizga odam qo'shsangiz: har biriga {QOSHISH_BALL} ball\n"
                              f"💎 {BALL_VIP} ball = VIP")
        return
    if matn == "⚙️ Admin panel" and uid == ADMIN_ID:
        holatlar.pop(uid, None)
        bot.send_message(cid, "⚙️ <b>Admin panel</b>", reply_markup=admin.admin_menyu())
        return
    h = holatlar.get(uid)
    if h and h["nom"] == "qidiruv" and matn:
        holatlar.pop(uid, None)
        soz = matn.casefold()
        topildi = [r for r in sql("SELECT * FROM kinolar") if soz in r["nom"].casefold()]
        return user.royxat(cid, topildi[:20], "🔎 Natijalar")
    if h and uid == ADMIN_ID:
        return admin.admin_bosqich(m, h)
    if not matn:
        bot.send_message(cid, "🔢 Kino kodini yozib yuboring.")
        return
    user.kino_yubor(cid, uid, matn)


# ================= INLINE TUGMALAR =================
@bot.callback_query_handler(func=lambda c: True)
@xavfsiz
def tugma_bosildi(c):
    uid, cid, d = c.from_user.id, c.message.chat.id, c.data
    if spam(uid):
        bot.answer_callback_query(c.id, "⏳ Biroz kuting")
        return
    royxatga_ol(c.from_user)
    if not ruxsat(cid, uid):
        bot.answer_callback_query(c.id, "Avval obuna bo'ling")
        return
    javob = None
    tur, _, qiymat = d.partition(":")

    if d == "tekshir":
        user.salomlash(cid, uid, c.from_user.first_name)
    elif d == "bekor":
        holatlar.pop(uid, None)
        javob = "Bekor qilindi"
    elif tur == "m":
        user.bolim(cid, uid, qiymat)
    elif tur == "k":
        user.kino_yubor(cid, uid, qiymat)
    elif tur == "c":
        k = bitta("SELECT kategoriya FROM kinolar WHERE kod=?", (qiymat,))
        if k:
            user.royxat(cid, sql("SELECT * FROM kinolar WHERE kategoriya=? ORDER BY korildi DESC LIMIT 30",
                            (k["kategoriya"],)), k["kategoriya"])
    elif tur == "b":
        baho, kod = qiymat.split(":", 1)
        k = bitta("SELECT daraja FROM kinolar WHERE kod=?", (kod,))
        if k and baho in "12345" and DARAJA[status(uid)] >= DARAJA[k["daraja"]]:
            sql("INSERT OR REPLACE INTO baholar VALUES(?,?,?)", (uid, kod, int(baho)))
            javob = f"Bahoyingiz: {baho}⭐"
    elif tur == "sot":
        if sotib_olsa_boladimi(uid, qiymat):
            bot.send_invoice(
                cid, title=f"{qiymat.upper()} {MUDDAT_KUN} kun",
                description=f"KODLI KINO BOT {qiymat.upper()} statusi",
                invoice_payload=f"{qiymat}:{narx(qiymat)}", provider_token="", currency="XTR",
                prices=[types.LabeledPrice(qiymat.upper(), narx(qiymat))])
        else:
            javob = "Sizda bu status yoki yuqorisi bor"
    elif d == "ballvip":
        ball = bitta("SELECT ball FROM users WHERE id=?", (uid,))["ball"]
        if ball < BALL_VIP:
            javob = f"Ball yetarli emas: {ball}/{BALL_VIP}"
        elif not sotib_olsa_boladimi(uid, "vip"):
            javob = "Sizda bu status yoki yuqorisi bor"
        else:
            sql("UPDATE users SET ball=ball-? WHERE id=?", (BALL_VIP, uid))
            status_uzaytir(uid, "vip")
            javob = "💎 VIP faollashdi!"
    elif uid == ADMIN_ID:
        javob = admin.admin_amal(cid, uid, tur, qiymat)
    bot.answer_callback_query(c.id, javob)


# ================= ISHGA TUSHIRISH =================
class Salom(BaseHTTPRequestHandler):
    """Render Web Service port ochilishini talab qiladi."""
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

    do_HEAD = do_GET

    def log_message(self, *args):
        pass


def veb_server():
    port = int(os.environ.get("PORT", 10000))
    ThreadingHTTPServer(("0.0.0.0", port), Salom).serve_forever()
admin.ulash(sys.modules[__name__])
user.ulash(sys.modules[__name__])
baza_yarat()

if __name__ == "__main__":
    threading.Thread(target=veb_server, daemon=True).start()
    logging.info("KODLI KINO BOT ishga tushdi")
    bot.infinity_polling(skip_pending=False)
