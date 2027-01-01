# ============================================================
#  KODLI KINO BOT - FOYDALANUVCHI BO'LIMLARI
#  bot.py va admin.py bilan bitta papkada tursin
# ============================================================
import html
from datetime import date, datetime

from telebot import types


def ulash(modul):
    """bot.py dagi funksiya va sozlamalarni shu faylga ulaydi."""
    globals().update({k: v for k, v in vars(modul).items()
                      if not k.startswith("__") and k not in globals()})


def pastki_menyu(uid):
    """Reply klaviatura."""
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)

    def t(matn, rang="primary"):
        return types.KeyboardButton(matn, style=rang)

    kb.row(t("🔎 Qidiruv"), t("📂 Kategoriyalar"))
    kb.row(t("🔥 Mashhur", "danger"), t("🆕 So'nggi", "success"))
    kb.row(t("👤 Profil"), t("💎 VIP / PREMIUM", "success"))
    kb.row(t("🎁 Kunlik bonus", "success"), t("👥 Referal"))
    if uid == ADMIN_ID:
        kb.row(t("⚙️ Admin panel", "danger"))
    return kb


def asosiy_inline():
    return inline(
        [tugma("🔎 Qidiruv", "m:qidiruv"), tugma("📂 Kategoriyalar", "m:kat")],
        [tugma("🔥 Mashhur", "m:mashhur", rang="danger"), tugma("🆕 So'nggi", "m:songgi", rang="success")],
        [tugma("👤 Profil", "m:profil"), tugma("💎 VIP / PREMIUM", "m:vip", rang="success")],
    )


def royxat(cid, rows, sarlavha):
    if not rows:
        bot.send_message(cid, "😔 Hech narsa topilmadi.")
        return
    belgi = {"user": "🎬", "vip": "💎", "premium": "👑"}
    qatorlar = [[tugma(f"{belgi[r['daraja']]} {r['kod']} — {r['nom'][:40]}", f"k:{r['kod']}")]
                for r in rows]
    bot.send_message(cid, f"<b>{html.escape(sarlavha)}</b>", reply_markup=inline(*qatorlar))


def kino_yubor(cid, uid, kod):
    """Kodga biriktirilgan kinoni yuboradi."""
    k = bitta("SELECT * FROM kinolar WHERE kod=?", (kod,))
    if not k:
        bot.send_message(cid, "❌ <b>Bunday kodli kino topilmadi.</b>")
        return
    st = status(uid)
    if DARAJA[st] < DARAJA[k["daraja"]]:
        bot.send_message(cid, f"🔐 Bu kino faqat <b>{k['daraja'].upper()}</b> uchun.",
                         reply_markup=inline([tugma("💎 Sotib olish", "m:vip", rang="success")]))
        return
    r = bitta("SELECT AVG(baho) a, COUNT(*) c FROM baholar WHERE kod=?", (kod,))
    reyting = f"{r['a']:.1f} ({r['c']} ovoz)" if r["c"] else "hali yo'q"
    izoh = (f"🎬 <b>{html.escape(k['nom'])}</b>\n"
            f"📂 {html.escape(k['kategoriya'])}\n"
            f"📝 {html.escape(k['tavsif'])}\n\n"
            f"🔢 Kod: <code>{kod}</code>\n👁 {k['korildi'] + 1}   ⭐ {reyting}")
    kb = inline([tugma(f"{i}⭐", f"b:{i}:{kod}") for i in range(1, 6)])
    yubor = bot.send_video if k["turi"] == "video" else bot.send_document
    # Oddiy foydalanuvchi uzata va saqlay olmaydi
    yubor(cid, k["file_id"], caption=izoh, reply_markup=kb, protect_content=st == "user")
    sql("UPDATE kinolar SET korildi=korildi+1 WHERE kod=?", (kod,))
    reklama = sozlama("reklama")
    if st == "user" and reklama:
        bot.send_message(cid, f"📣 {html.escape(reklama)}")


def bolim(cid, uid, nom):
    if nom == "qidiruv":
        holatlar[uid] = {"nom": "qidiruv"}
        bot.send_message(cid, "🔎 Kino nomini yozing:", reply_markup=BEKOR())
    elif nom == "kat":
        rows = sql("SELECT kategoriya, MIN(kod) kod FROM kinolar GROUP BY kategoriya")
        if not rows:
            bot.send_message(cid, "📂 Hozircha kategoriya yo'q.")
            return
        bot.send_message(cid, "📂 <b>Kategoriyani tanlang:</b>", reply_markup=inline(
            *[[tugma(r["kategoriya"], f"c:{r['kod']}")] for r in rows]))
    elif nom == "mashhur":
        royxat(cid, sql("SELECT * FROM kinolar ORDER BY korildi DESC LIMIT 10"), "🔥 Eng mashhur")
    elif nom == "songgi":
        royxat(cid, sql("SELECT * FROM kinolar ORDER BY qoshilgan DESC LIMIT 10"), "🆕 So'nggi qo'shilgan")
    elif nom == "profil":
        st = status(uid)
        u = bitta("SELECT ball, muddat FROM users WHERE id=?", (uid,))
        muddat = (f"\n⏳ Muddat: {datetime.fromtimestamp(u['muddat']):%d.%m.%Y}"
                  if u["muddat"] else "")
        bot.send_message(cid, f"👤 <b>Profil</b>\n🆔 <code>{uid}</code>\n"
                              f"👑 Status: <b>{st.upper()}</b>{muddat}\n💰 Ball: {u['ball']}")
    elif nom == "vip":
        bot.send_message(cid, (
            f"💎 <b>VIP — {narx('vip')} ⭐ / {MUDDAT_KUN} kun</b>\n"
            "• reklamasiz\n• saqlash va uzatish\n• VIP kinolar\n\n"
            f"👑 <b>PREMIUM — {narx('premium')} ⭐ / {MUDDAT_KUN} kun</b>\n"
            "• VIPdagi hammasi\n• PREMIUM kinolar\n• tezkor: so'rov limiti yuqori"),
            reply_markup=inline(
                [tugma("💎 VIP sotib olish", "sot:vip", rang="success")],
                [tugma("👑 PREMIUM sotib olish", "sot:premium", rang="danger")],
                [tugma(f"🎁 {BALL_VIP} ballga VIP", "ballvip")]))


MENYU = {"🔎 Qidiruv": "qidiruv", "📂 Kategoriyalar": "kat", "🔥 Mashhur": "mashhur",
         "🆕 So'nggi": "songgi", "👤 Profil": "profil", "💎 VIP / PREMIUM": "vip"}


def salomlash(cid, uid, ism):
    bot.send_message(cid, f"👋 Salom, <b>{html.escape(ism)}</b>!", reply_markup=pastki_menyu(uid))
    bot.send_message(cid, "🎬 <b>KODLI KINO BOT</b>\n\nKino kodini yuboring (masalan: <code>101</code>)",
                     reply_markup=asosiy_inline())


def kunlik_bonus(cid, uid):
    bugun = date.today().isoformat()
    if bitta("SELECT bonus_kun FROM users WHERE id=?", (uid,))["bonus_kun"] == bugun:
        bot.send_message(cid, "⏳ Bugungi bonus olingan. Ertaga keling!")
        return
    sql("UPDATE users SET ball=ball+?, bonus_kun=? WHERE id=?", (KUNLIK_BALL, bugun, uid))
    bot.send_message(cid, f"🎁 +{KUNLIK_BALL} ball!")
