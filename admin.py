# ============================================================  
#  KODLI KINO BOT - ADMIN PANEL  
#  bot.py bilan bitta papkada tursin. Ishga tushirish: python bot.py  
# ============================================================  
import logging  
import time  
  
  
def ulash(modul):  
    """bot.py dagi funksiya va sozlamalarni shu faylga ulaydi."""  
    globals().update({k: v for k, v in vars(modul).items()  
                      if not k.startswith("__") and k not in globals()})  
  
  
def admin_menyu():  
    return inline(  
        [tugma("🎬 Kino qo'shish", "a:qosh", rang="success"), tugma("🗑 Kino o'chirish", "a:ochir", rang="danger")],  
        [tugma("👥 Userlar soni", "a:soni"), tugma("📊 Statistika", "a:stat")],  
        [tugma("👑 Status berish/olish", "a:status"), tugma("🎁 Ball berish", "a:ball", rang="success")],  
        [tugma("📢 Broadcast", "a:xabar"), tugma("📣 Reklama matni", "a:reklama")],  
        [tugma("➕ Kanal qo'shish", "a:kqosh", rang="success"), tugma("➖ Kanallar", "a:kanallar", rang="danger")],  
        [tugma("💰 VIP narxi", "a:nvip"), tugma("💰 PREMIUM narxi", "a:npremium")],  
    )  
  
  
# ================= ADMIN BOSQICHLARI =================  
def admin_bosqich(m, h):  
    """Admin yuborgan ma'lumotni joriy bosqichga qarab qabul qiladi."""  
    cid, uid, nom = m.chat.id, m.from_user.id, h["nom"]  
    matn = (m.text or "").strip()  
  
    def sora(s, kb=None):  
        bot.send_message(cid, s, reply_markup=kb or BEKOR())  
  
    def tamom(s):  
        holatlar.pop(uid, None)  
        bot.send_message(cid, s, reply_markup=admin_menyu())  
  
    if nom == "xabar":  
        holatlar.pop(uid, None)  
        ok = xato = 0  
        for u in sql("SELECT id FROM users"):  
            try:  
                bot.copy_message(u["id"], cid, m.message_id)  
                ok += 1  
            except Exception as e:  
                xato += 1  
                logging.warning("Broadcast %s: %s", u["id"], e)  
            time.sleep(0.05)  
        tamom(f"📢 Yuborildi: {ok}\n❌ Yetmadi: {xato}")  
  
    elif nom == "video":  
        fayl = m.video or m.document  
        if not fayl:  
            return sora("🎬 Video yoki fayl yuboring.")  
        h.update(nom="kod", file_id=fayl.file_id, turi=m.content_type)  
        sora("🔢 Kino kodini yozing (masalan 101):")  
    elif not matn:  
        sora("✍️ Matn yuboring.")  
    elif nom == "kod":  
        if not KOD_QOLIP.match(matn):  
            return sora("❌ Kod: 1-20 ta harf yoki raqam, bo'sh joysiz.")  
        if bitta("SELECT 1 FROM kinolar WHERE kod=?", (matn,)):  
            return sora("❌ Bu kod band. Boshqasini yozing.")  
        h.update(nom="knom", kod=matn)  
        sora("🎬 Kino nomini yozing:")  
    elif nom == "knom":  
        h.update(nom="kkat", knom=matn[:100])  
        sora("📂 Kategoriyasini yozing:")  
    elif nom == "kkat":  
        h.update(nom="tavsif", kat=matn[:40])  
        sora("📝 Tavsifini yozing:")  
    elif nom == "tavsif":  
        h.update(nom="daraja", tavsif=matn[:600])  
        sora("👑 Kim ko'ra oladi?", inline(  
            [tugma("🎬 Hamma", "d:user"), tugma("💎 VIP", "d:vip", rang="success"),  
             tugma("👑 PREMIUM", "d:premium", rang="danger")]))  
    elif nom == "daraja":  
        sora("👆 Yuqoridagi tugmalardan birini bosing.")  
    elif nom == "ochir":  
        if not bitta("SELECT 1 FROM kinolar WHERE kod=?", (matn,)):  
            return sora("❌ Bunday kod yo'q.")  
        sql("DELETE FROM kinolar WHERE kod=?", (matn,))  
        sql("DELETE FROM baholar WHERE kod=?", (matn,))  
        tamom("🗑 Kino o'chirildi.")  
    elif nom in ("status", "ball"):  
        qism = matn.split()  
        kerak = 1 if nom == "status" else 2  
        if len(qism) != kerak or not all(x.isdigit() and len(x) < 16 for x in qism):  
            return sora("❌ Format noto'g'ri.")  
        nishon = int(qism[0])  
        if not bitta("SELECT 1 FROM users WHERE id=?", (nishon,)):  
            return sora("❌ Bu foydalanuvchi botga kirmagan.")  
        if nom == "ball":  
            sql("UPDATE users SET ball=ball+? WHERE id=?", (int(qism[1]), nishon))  
            return tamom("🎁 Ball berildi.")  
        tamom(f"👤 {nishon}: {status(nishon).upper()}")  
        bot.send_message(cid, "Yangi statusni tanlang:", reply_markup=inline(  
            [tugma("💎 VIP", f"s:vip:{nishon}", rang="success"),  
             tugma("👑 PREMIUM", f"s:premium:{nishon}")],  
            [tugma("❌ Olib tashlash", f"s:user:{nishon}", rang="danger")]))  
    elif nom == "reklama":  
        sozla("reklama", "" if matn == "-" else matn[:1000])  
        tamom("📣 Reklama saqlandi.")  
    elif nom == "kanal":  
        qism = matn.split()  
        if len(qism) != 2 or not qism[1].startswith("https://t.me/"):  
            return sora("Format: <code>@kanal https://t.me/kanal</code>")  
        if bitta("SELECT COUNT(*) c FROM kanallar")["c"] >= MAX_KANAL:  
            return tamom(f"❌ Maksimal {MAX_KANAL} ta kanal.")  
        try:  
            azo = bot.get_chat_member(qism[0], bot.get_me().id)  
            if azo.status not in ("administrator", "creator"):  
                return sora("❌ Avval botni kanalga admin qiling.")  
        except Exception as e:  
            logging.warning("Kanal qo'shish: %s", e)  
            return sora("❌ Kanal topilmadi yoki bot admin emas.")  
        sql("INSERT OR REPLACE INTO kanallar VALUES(?,?)", (qism[0], qism[1]))  
        tamom("✅ Kanal qo'shildi.")  
    elif nom in ("nvip", "npremium"):  
        if not matn.isdigit() or not 1 <= int(matn) <= 10000:  
            return sora("❌ 1 dan 10000 gacha son yozing.")  
        sozla(f"narx_{nom[1:]}", int(matn))  
        tamom("💰 Narx saqlandi.")  
  
  
def admin_tugma(cid, uid, amal):  
    savollar = {  
        "qosh": ("video", "🎬 Kino videosini yoki faylini yuboring:"),  
        "ochir": ("ochir", "🗑 O'chiriladigan kino kodini yozing:"),  
        "status": ("status", "👤 Foydalanuvchi ID raqamini yozing:"),  
        "ball": ("ball", "🎁 ID va ball yozing: <code>123456 50</code>"),  
        "xabar": ("xabar", "📢 Hammaga yuboriladigan xabarni yuboring:"),  
        "reklama": ("reklama", "📣 Reklama matnini yozing (o'chirish uchun -):"),  
        "kqosh": ("kanal", "➕ Yozing: <code>@kanal https://t.me/kanal</code>\n"  
                           "Yopiq kanal: <code>-100... https://t.me/+...</code>"),  
        "nvip": ("nvip", "💰 VIP narxini Stars'da yozing:"),  
        "npremium": ("npremium", "💰 PREMIUM narxini Stars'da yozing:"),  
    }  
    if amal in savollar:  
        holat, savol = savollar[amal]  
        holatlar[uid] = {"nom": holat}  
        bot.send_message(cid, savol, reply_markup=BEKOR())  
    elif amal == "soni":  
        bot.send_message(cid, f"👥 Foydalanuvchilar: {bitta('SELECT COUNT(*) c FROM users')['c']}")  
    elif amal == "stat":  
        u = bitta("SELECT COUNT(*) c FROM users")["c"]  
        k = bitta("SELECT COUNT(*) c, COALESCE(SUM(korildi),0) s FROM kinolar")  
        t = bitta("SELECT COUNT(*) c, COALESCE(SUM(summa),0) s FROM tolovlar")  
        vip = bitta("SELECT COUNT(*) c FROM users WHERE status!='user' AND (muddat=0 OR muddat>?)",  
                    (time.time(),))["c"]  
        bot.send_message(cid, f"📊 <b>Statistika</b>\n👥 Userlar: {u}\n💎 VIP/PREMIUM: {vip}\n"  
                              f"🎬 Kinolar: {k['c']}\n👁 Ko'rishlar: {k['s']}\n"  
                              f"💰 To'lovlar: {t['c']} ({t['s']} ⭐)")  
    elif amal == "kanallar":  
        rows = sql("SELECT rowid, * FROM kanallar")  
        if not rows:  
            bot.send_message(cid, "📢 Kanal yo'q.")  
            return  
        bot.send_message(cid, "O'chirish uchun bosing:", reply_markup=inline(  
            *[[tugma(f"➖ {r['chat_id']}", f"x:{r['rowid']}", rang="danger")] for r in rows]))  
  
  
def admin_amal(cid, uid, tur, qiymat):  
    """Admin inline tugmalari."""  
    javob = None  
    if tur == "a":  
        admin_tugma(cid, uid, qiymat)  
    elif tur == "d":  
        h = holatlar.get(uid)  
        if h and h["nom"] == "daraja":  
            sql("INSERT INTO kinolar(kod,nom,kategoriya,tavsif,daraja,file_id,turi,qoshilgan) "  
                "VALUES(?,?,?,?,?,?,?,?)",  
                (h["kod"], h["knom"], h["kat"], h["tavsif"], qiymat,  
                 h["file_id"], h["turi"], time.time()))  
            holatlar.pop(uid, None)  
            bot.send_message(cid, f"✅ Saqlandi. Kod: <code>{h['kod']}</code>",  
                             reply_markup=admin_menyu())  
    elif tur == "s":  
        st, nishon = qiymat.split(":")  
        sql("UPDATE users SET status=?, muddat=? WHERE id=?",  
            (st, 0 if st == "user" else int(time.time()) + MUDDAT_KUN * 86400, int(nishon)))  
        javob = f"Status: {st.upper()}"  
    elif tur == "x":  
        sql("DELETE FROM kanallar WHERE rowid=?", (int(qiymat),))  
        javob = "Kanal o'chirildi"  
    return javob  
