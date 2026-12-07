"""
SAKURA NIHONGO - Aplikasi Bimbel Bahasa Jepang (Django, satu file)
=================================================================
Jalankan dari terminal VS Code:
    pip install django
    python sakura_nihongo.py runserver

Buka: http://127.0.0.1:8000

Akun admin awal:
    username: admin
    password: admin12345

Fitur:
- 3 role: admin, pengelola materi, pengguna.
- Pengunjung dapat membaca materi dan mengerjakan latihan tanpa login.
- Latihan pilihan ganda dengan timer dan nilai otomatis.
- Admin mengelola akun/role, materi, latihan, dan soal.
- Pengelola materi dapat menambah, mengubah, dan menghapus materi.
- Database SQLite dibuat otomatis di folder yang sama.

Catatan:
Ini prototipe pembelajaran/lokal. Untuk produksi, aktifkan CSRF, gunakan SECRET_KEY
rahasia, validasi lebih ketat, dan jangan memakai akun/password contoh.
"""

import os
import sys
import sqlite3
from datetime import datetime
from functools import wraps
from html import escape

from django.conf import settings

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.environ.get("SAKURA_DB_PATH", os.path.join(BASE_DIR, "sakura_nihongo.sqlite3"))

if not settings.configured:
    settings.configure(
        DEBUG=os.environ.get("DJANGO_DEBUG", "False").lower() == "true",
        SECRET_KEY=os.environ.get("DJANGO_SECRET_KEY", "kunci-rahasia-ganti-saat-deploy"),
        ROOT_URLCONF=__name__,
        ALLOWED_HOSTS=[h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",") if h.strip()],
        MIDDLEWARE=[
            "django.middleware.security.SecurityMiddleware",
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.middleware.common.CommonMiddleware",
        ],
        INSTALLED_APPS=["django.contrib.contenttypes", "django.contrib.sessions"],
        TEMPLATES=[{
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "APP_DIRS": False,
            "OPTIONS": {"context_processors": [
                "django.template.context_processors.request",
            ]},
        }],
        SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies",
        USE_TZ=True,
        TIME_ZONE="Asia/Jakarta",
        DEFAULT_CHARSET="utf-8",
    )

import django
django.setup()

from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import path
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.hashers import make_password, check_password


# ----------------------------- DATABASE ---------------------------------

def connect():
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def init_db():
    with connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'pengguna'
        );
        CREATE TABLE IF NOT EXISTS materials(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            level TEXT NOT NULL,
            body TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS quizzes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            minutes INTEGER NOT NULL DEFAULT 5,
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS questions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quiz_id INTEGER NOT NULL,
            question TEXT NOT NULL,
            a TEXT NOT NULL, b TEXT NOT NULL, c TEXT NOT NULL, d TEXT NOT NULL,
            answer TEXT NOT NULL,
            FOREIGN KEY(quiz_id) REFERENCES quizzes(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS results(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quiz_title TEXT NOT NULL,
            participant TEXT NOT NULL,
            score INTEGER NOT NULL,
            correct INTEGER NOT NULL,
            total INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );
        """)
        if not con.execute("SELECT id FROM users WHERE username='admin'").fetchone():
            con.execute(
                "INSERT INTO users(username,password,name,role) VALUES(?,?,?,?)",
                ("admin", make_password("admin12345"), "Administrator", "admin")
            )
        if not con.execute("SELECT id FROM materials LIMIT 1").fetchone():
            con.executemany(
                "INSERT INTO materials(title,category,level,body) VALUES(?,?,?,?)",
                [
                    ("Salam dalam Bahasa Jepang", "Kosakata", "Pemula",
                     "Ohayou gozaimasu (おはようございます) = Selamat pagi\\nKonnichiwa (こんにちは) = Halo/selamat siang\\nKonbanwa (こんばんは) = Selamat malam\\nArigatou (ありがとう) = Terima kasih\\nSayounara (さようなら) = Sampai jumpa"),
                    ("Angka 1 sampai 10", "Kosakata", "Pemula",
                     "1 Ichi (いち)\\n2 Ni (に)\\n3 San (さん)\\n4 Yon (よん)\\n5 Go (ご)\\n6 Roku (ろく)\\n7 Nana (なな)\\n8 Hachi (はち)\\n9 Kyuu (きゅう)\\n10 Juu (じゅう)"),
                    ("Perkenalan sederhana", "Percakapan", "Pemula",
                     "Watashi wa ... desu (わたしは ... です) = Saya ...\\nHajimemashite (はじめまして) = Salam kenal\\nYoroshiku onegaishimasu (よろしくおねがいします) = Senang berkenalan dengan Anda")
                ]
            )
        if not con.execute("SELECT id FROM quizzes LIMIT 1").fetchone():
            quiz_id = con.execute(
                "INSERT INTO quizzes(title,description,minutes) VALUES(?,?,?)",
                ("Latihan Dasar Nihongo", "Latihan kosakata dan salam bahasa Jepang.", 3)
            ).lastrowid
            con.executemany(
                """INSERT INTO questions(quiz_id,question,a,b,c,d,answer)
                   VALUES(?,?,?,?,?,?,?)""",
                [
                    (quiz_id, "Apa arti Konnichiwa?", "Selamat pagi", "Halo/selamat siang", "Selamat malam", "Terima kasih", "b"),
                    (quiz_id, "Bahasa Jepang angka 3 adalah ...", "Ichi", "Ni", "San", "Go", "c"),
                    (quiz_id, "Apa arti Arigatou?", "Maaf", "Terima kasih", "Sampai jumpa", "Selamat pagi", "b"),
                    (quiz_id, "Bahasa Jepang angka 1 adalah ...", "Ichi", "Yon", "San", "Ni", "a"),
                    (quiz_id, "Apa arti Ohayou gozaimasu?", "Selamat malam", "Terima kasih", "Selamat pagi", "Permisi", "c"),
                ]
            )


init_db()


def seed_extra_learning_content():
    """Tambahkan materi dan latihan contoh secara aman tanpa menggandakan data."""
    extra_materials = [
        ("Mengenal Huruf Hiragana", "Hiragana", "Pemula",
         "Hiragana adalah salah satu huruf dasar bahasa Jepang.\n\nVokal: あ (a), い (i), う (u), え (e), お (o).\nBaris K: か (ka), き (ki), く (ku), け (ke), こ (ko).\nBaris S: さ (sa), し (shi), す (su), せ (se), そ (so).\n\nContoh kata: あさ (asa) = pagi; いえ (ie) = rumah; ねこ (neko) = kucing.\nTips: baca huruf dengan suara lantang dan tulis berulang kali."),
        ("Mengenal Huruf Katakana", "Katakana", "Pemula",
         "Katakana sering digunakan untuk menulis kata serapan, nama asing, dan bunyi tertentu.\n\nVokal: ア (a), イ (i), ウ (u), エ (e), オ (o).\nBaris K: カ (ka), キ (ki), ク (ku), ケ (ke), コ (ko).\n\nContoh: コーヒー (koohii) = kopi; テレビ (terebi) = televisi; パン (pan) = roti.\nTips: bandingkan bentuk Katakana dengan Hiragana agar tidak tertukar."),
        ("Kosakata Sehari-hari", "Kosakata", "Pemula",
         "おはようございます (ohayou gozaimasu) = selamat pagi\nこんにちは (konnichiwa) = halo / selamat siang\nこんばんは (konbanwa) = selamat malam\nありがとう (arigatou) = terima kasih\nすみません (sumimasen) = permisi / maaf\nはい (hai) = ya\nいいえ (iie) = tidak\nみず (mizu) = air\nほん (hon) = buku\nともだち (tomodachi) = teman"),
        ("Perkenalan Diri Sederhana", "Percakapan", "Pemula",
         "Pola kalimat: わたしは [nama] です。\nWatashi wa [nama] desu. = Saya [nama].\n\nはじめまして (Hajimemashite) = Salam kenal.\nよろしくおねがいします (Yoroshiku onegaishimasu) = Senang berkenalan dengan Anda.\n\nContoh:\nA: はじめまして。\nB: わたしはリナです。\nA: よろしくおねがいします。\n\nCatatan: partikel は dibaca 'wa' ketika berfungsi sebagai penanda topik."),
        ("Angka 1 sampai 10", "Kosakata", "Pemula",
         "1 いち (ichi)\n2 に (ni)\n3 さん (san)\n4 よん (yon)\n5 ご (go)\n6 ろく (roku)\n7 なな (nana)\n8 はち (hachi)\n9 きゅう (kyuu)\n10 じゅう (juu)\n\nLatih dengan menyebut angka secara berurutan dan acak."),
        ("Kanji Dasar", "Kanji", "Pemula",
         "Kanji adalah karakter yang digunakan dalam tulisan bahasa Jepang. Berikut beberapa kanji dasar:\n\n日 (hi / nichi) = matahari / hari\n月 (tsuki / getsu) = bulan\n山 (yama) = gunung\n川 (kawa) = sungai\n人 (hito / jin) = orang\n水 (mizu) = air\n火 (hi) = api\n木 (ki) = pohon\n\nSatu kanji dapat memiliki lebih dari satu cara baca sesuai konteks."),
        ("Pola Kalimat dan Partikel Dasar", "Tata Bahasa", "Pemula",
         "は (wa): menandai topik pembicaraan. Contoh: わたしは学生です。= Saya adalah pelajar.\n\nの (no): menunjukkan kepemilikan atau hubungan. Contoh: わたしの本 = buku saya.\n\nを (o): menandai objek. Contoh: みずをのみます。= Minum air.\n\nです (desu): bentuk sopan yang sering digunakan di akhir kalimat nominal."),
    ]
    with connect() as con:
        for title, category, level, body in extra_materials:
            exists = con.execute("SELECT 1 FROM materials WHERE title=?", (title,)).fetchone()
            if not exists:
                con.execute("INSERT INTO materials(title,category,level,body) VALUES(?,?,?,?)",
                            (title, category, level, body))

        extra_quizzes = [
            ("Latihan Hiragana dan Katakana", "Uji kemampuan mengenali huruf dasar Jepang.", 5, [
                ("Huruf い dibaca ...", "a", "i", "u", "e", "b"),
                ("Huruf か dibaca ...", "ka", "ki", "ku", "ke", "a"),
                ("Manakah huruf Katakana untuk bunyi 'a'?", "あ", "ア", "い", "イ", "b"),
                ("Hiragana biasanya digunakan untuk ...", "Kata asli dan unsur tata bahasa Jepang", "Semua angka", "Nama negara saja", "Kata bahasa Inggris saja", "a"),
                ("Katakana sering digunakan untuk ...", "Kata serapan asing", "Partikel saja", "Angka saja", "Tanda baca saja", "a"),
            ]),
            ("Latihan Kosakata dan Angka", "Uji kosakata harian dan angka 1 sampai 10.", 5, [
                ("Apa arti ありがとう (arigatou)?", "Maaf", "Terima kasih", "Selamat malam", "Sampai jumpa", "b"),
                ("Bahasa Jepang angka 5 adalah ...", "Yon", "San", "Go", "Roku", "c"),
                ("Apa arti みず (mizu)?", "Buku", "Air", "Rumah", "Teman", "b"),
                ("こんにちは (konnichiwa) berarti ...", "Selamat pagi", "Selamat malam", "Halo / selamat siang", "Terima kasih", "c"),
                ("Bahasa Jepang angka 10 adalah ...", "Juu", "Ichi", "Hachi", "Kyuu", "a"),
            ]),
            ("Latihan Perkenalan dan Tata Bahasa", "Latihan ungkapan perkenalan dan partikel sederhana.", 5, [
                ("Watashi wa Rina desu berarti ...", "Saya Rina", "Nama kamu Rina", "Dia teman Rina", "Selamat pagi Rina", "a"),
                ("Hajimemashite digunakan saat ...", "Berpamitan", "Berkenalan", "Makan", "Meminta maaf", "b"),
                ("Partikel は ketika menjadi penanda topik dibaca ...", "ha", "hi", "wa", "wo", "c"),
                ("Arti わたしの本 (watashi no hon) adalah ...", "Buku teman", "Buku saya", "Buku baru", "Buku sekolah", "b"),
                ("Yoroshiku onegaishimasu biasa diucapkan dalam konteks ...", "Perkenalan", "Menghitung", "Memesan makanan", "Menanyakan waktu", "a"),
            ]),
        ]
        for title, description, minutes, questions in extra_quizzes:
            quiz = con.execute("SELECT id FROM quizzes WHERE title=?", (title,)).fetchone()
            if quiz:
                quiz_id = quiz["id"]
            else:
                quiz_id = con.execute(
                    "INSERT INTO quizzes(title,description,minutes,active) VALUES(?,?,?,1)",
                    (title, description, minutes)
                ).lastrowid
            if con.execute("SELECT COUNT(*) FROM questions WHERE quiz_id=?", (quiz_id,)).fetchone()[0] == 0:
                con.executemany(
                    "INSERT INTO questions(quiz_id,question,a,b,c,d,answer) VALUES(?,?,?,?,?,?,?)",
                    [(quiz_id, *q) for q in questions]
                )


seed_extra_learning_content()


# ------------------------------- UI --------------------------------------

STYLE = """
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@400;500;600;700;800;900&family=Noto+Sans+JP:wght@400;500;700;900&display=swap');
:root{--pink:#e76aa6;--deep:#b93d79;--rose:#f7a8c9;--pale:#fff0f7;--ink:#563348;--muted:#907889;--line:#f3d6e5;--white:#fff;--shadow:0 18px 45px rgba(177,68,119,.11)}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:radial-gradient(circle at 8% 20%,#ffeaf3 0,transparent 24%),radial-gradient(circle at 92% 48%,#fff0f7 0,transparent 23%),#fffafd;color:var(--ink);font-family:Nunito,'Noto Sans JP',Arial,sans-serif;font-size:15px}
a{color:var(--deep)}
header{position:relative;isolation:isolate;overflow:hidden;background:linear-gradient(118deg,#bf4b83 0%,#df6da5 50%,#f19ac0 100%);color:white;padding:19px max(calc((100% - 1120px)/2),24px) 17px;box-shadow:0 8px 25px #a83f741c}
header:before,header:after{content:'✿';position:absolute;color:#fff;opacity:.12;z-index:-1;font-size:150px;line-height:1}
header:before{right:9%;top:-48px;transform:rotate(-15deg)}header:after{right:34%;bottom:-92px;font-size:190px}
.brand{font-size:28px;font-weight:900;letter-spacing:1px;text-shadow:0 2px 8px #7a285322;position:relative;z-index:2}
.sub{font-size:13px;opacity:.95;letter-spacing:.3px;margin-top:2px;position:relative;z-index:2}
nav{display:flex;gap:9px;flex-wrap:wrap;margin-top:16px;position:relative;z-index:2}
nav a{color:#fff;text-decoration:none;padding:8px 15px;border-radius:30px;background:#ffffff20;border:1px solid #ffffff26;font-size:13px;font-weight:800;transition:.2s}
nav a:hover{background:#fff;color:var(--deep);transform:translateY(-2px)}
main{max-width:1120px;margin:35px auto 70px;padding:0 22px;min-height:65vh}
.hero,.panel,.card{background:white;border:1px solid var(--line);border-radius:24px;padding:24px;margin-bottom:20px;box-shadow:var(--shadow)}
.hero{background:linear-gradient(115deg,#fff 0%,#fff4f9 48%,#ffe1ef 100%);padding:0;position:relative;overflow:hidden;border:1px solid #f6d1e3;min-height:360px}
.hero:after{content:'🌸';position:absolute;right:38%;top:28px;font-size:23px;opacity:.5;animation:petalFloat 5s ease-in-out infinite}
.hero-grid{display:grid;grid-template-columns:1.15fr .85fr;align-items:center;gap:20px;padding:42px 48px;min-height:360px;position:relative;z-index:1}
.hero-copy{max-width:610px}.hero-kicker{display:inline-flex;align-items:center;gap:7px;background:#ffe4f0;color:#a83c70;border:1px solid #f8c9df;border-radius:30px;padding:7px 13px;font-size:12px;font-weight:900;letter-spacing:.4px}
.hero-title{font-size:clamp(31px,4vw,48px);line-height:1.13;letter-spacing:-1px;margin:17px 0 14px;color:#63364e;font-weight:900}
.hero-title span{color:var(--deep)}.hero-description{font-size:16px;line-height:1.8;color:#806579;max-width:570px;margin:0 0 22px}
.hero-actions{display:flex;gap:11px;flex-wrap:wrap}.hero-art{min-height:260px;display:flex;align-items:center;justify-content:center;position:relative}
.art-circle{width:250px;height:250px;border-radius:50%;background:linear-gradient(145deg,#ffd5e8,#f6a9ca);box-shadow:inset -12px -15px 30px #ca65942a,0 20px 35px #bd5c8b22;display:flex;align-items:center;justify-content:center;position:relative;transform:rotate(-5deg)}
.art-circle:before{content:'🌸';position:absolute;font-size:42px;top:12px;right:17px;transform:rotate(17deg)}.art-jp{font-family:'Noto Sans JP',sans-serif;font-size:76px;font-weight:900;color:#fff;text-shadow:0 5px 15px #a33c702c;letter-spacing:8px}
.art-caption{position:absolute;bottom:24px;left:50%;transform:translateX(-50%);white-space:nowrap;background:#fff;color:#a64074;padding:8px 17px;border-radius:30px;font-size:12px;font-weight:900;box-shadow:0 8px 18px #ad47771c}
.floating-note{position:absolute;background:#fff;border:1px solid #f8d2e4;border-radius:15px;padding:10px 13px;box-shadow:0 12px 25px #b34b7a20;font-size:12px;font-weight:900;color:#8b4569;animation:petalFloat 4s ease-in-out infinite}
.note-one{left:0;top:35px}.note-two{right:-4px;bottom:35px;animation-delay:1s}
.btn,button{display:inline-flex;align-items:center;justify-content:center;gap:7px;background:linear-gradient(135deg,#e979ad,#ce4d8c);color:white;border:0;border-radius:13px;padding:12px 19px;text-decoration:none;font:800 14px Nunito,Arial,sans-serif;cursor:pointer;box-shadow:0 7px 16px #d75b9630;transition:transform .2s,box-shadow .2s,background .2s}
.btn:hover,button:hover{background:linear-gradient(135deg,#d75d99,#b83c79);transform:translateY(-2px);box-shadow:0 10px 20px #d75b9642}
.btn.soft{background:#fff;color:#a84175;border:1px solid #f0bfd5;box-shadow:none}.btn.soft:hover{background:#fff0f7}.btn.danger{background:#b94a68}.btn.small{padding:8px 12px;font-size:12px}
.section-intro{display:flex;justify-content:space-between;align-items:end;gap:15px;margin:38px 2px 17px}.section-intro h2{margin:0;color:#743c5a;font-size:25px}.section-intro p{margin:5px 0 0;color:var(--muted);font-size:13px}
.stats-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:20px 0 34px}.stat-item{display:flex;align-items:center;gap:13px;background:#fff;border:1px solid var(--line);border-radius:18px;padding:16px 18px;box-shadow:0 8px 22px #b84b7910}.stat-icon{width:44px;height:44px;flex:0 0 44px;border-radius:14px;background:#ffe7f1;display:grid;place-items:center;font-size:22px}.stat-number{font-size:20px;font-weight:900;color:#a43d70;line-height:1.1}.stat-label{font-size:12px;color:var(--muted);font-weight:700;margin-top:4px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(225px,1fr));gap:17px}.card{transition:transform .22s,box-shadow .22s}.card:hover{transform:translateY(-5px);box-shadow:0 18px 35px #b84b7920}.feature{font-size:31px;width:58px;height:58px;display:grid;place-items:center;background:#fff0f7;border-radius:18px;margin-bottom:14px}.card h3{margin:0 0 8px;font-size:18px;color:#713b59}.card p{color:#907889;line-height:1.7;margin:0 0 12px}
.path-card{background:linear-gradient(145deg,#fff,#fff4f9);border:1px solid var(--line);border-radius:21px;padding:20px;min-height:180px;box-shadow:0 8px 24px #b84b7910}.path-symbol{font-family:'Noto Sans JP',sans-serif;font-size:30px;font-weight:900;color:#d75d99;background:#ffe6f1;border-radius:15px;width:58px;height:58px;display:grid;place-items:center;margin-bottom:14px}.path-card h3{margin:0 0 7px;color:#743c5a}.path-card p{margin:0 0 14px;font-size:13px;color:var(--muted);line-height:1.7}
.cta-panel{background:linear-gradient(110deg,#b8477e,#e67bab);border-radius:24px;padding:26px 30px;color:#fff;display:flex;align-items:center;justify-content:space-between;gap:20px;margin-top:35px;box-shadow:0 16px 32px #bd548522}.cta-panel h2{margin:0 0 6px;color:#fff}.cta-panel p{margin:0;color:#fffdfd;font-size:13px}.cta-panel .btn{background:#fff;color:#a43d70;box-shadow:none;white-space:nowrap}
h1,h2,h3{line-height:1.3}h2{color:var(--deep);margin-top:0}h3{margin-top:0}p{line-height:1.75}.muted{color:var(--muted);font-size:13px}
.panel{padding:26px}.panel h2{font-size:23px}.tag{display:inline-block;background:#ffe5f0;color:#a53e70;border-radius:30px;padding:5px 11px;font-size:11px;font-weight:900;letter-spacing:.2px}
input,textarea,select{width:100%;border:1px solid #efc6d9;border-radius:12px;padding:12px 13px;margin:6px 0 15px;font:14px Nunito,Arial,sans-serif;color:var(--ink);background:#fff;outline:none;transition:border .2s,box-shadow .2s}
input:focus,textarea:focus,select:focus{border-color:#df76a8;box-shadow:0 0 0 3px #fce4ef}label{font-size:13px;font-weight:800;display:block}
.sakura{position:absolute;right:5%;top:-8px;font-size:36px;opacity:.62;animation:fall 8s linear infinite;pointer-events:none}.sakura:nth-child(2){right:22%;animation-delay:2.5s;font-size:24px}.sakura:nth-child(3){right:45%;animation-delay:5s;font-size:30px}
@keyframes fall{0%{transform:translateY(-55px) rotate(0);opacity:0}15%{opacity:.7}100%{transform:translateY(360px) rotate(320deg);opacity:0}}@keyframes petalFloat{0%,100%{translate:0 0}50%{translate:0 -9px}}
.question{padding:17px;background:#fff7fb;border:1px solid #f7dfeb;border-radius:15px;margin:13px 0}.option{display:block;font-weight:600;margin:9px 0}.option input{width:auto;margin:0 8px 0 0}
table{border-collapse:collapse;width:100%;font-size:13px;background:#fff;border-radius:14px;overflow:hidden}td,th{text-align:left;padding:12px;border-bottom:1px solid #f3dce7}th{background:#fff0f7;color:#913d69;font-weight:900}.actions{display:flex;gap:7px;flex-wrap:wrap}.timer{font-size:25px;font-weight:900;color:#c33f7b}
footer{text-align:center;color:#a68b99;font-size:12px;padding:28px 15px;background:#fff5fa;border-top:1px solid #f8e2ec}
@media(max-width:760px){header{padding:17px 18px}.brand{font-size:23px}main{margin:22px auto 48px;padding:0 14px}.hero-grid{grid-template-columns:1fr;padding:30px 24px;gap:8px}.hero-art{min-height:225px}.art-circle{width:205px;height:205px}.art-jp{font-size:62px}.note-one{left:2%;top:16px}.note-two{right:2%;bottom:20px}.hero-title{font-size:34px}.stats-grid{grid-template-columns:1fr}.section-intro{display:block}.cta-panel{display:block;padding:24px}.cta-panel .btn{margin-top:15px}.panel{padding:20px}}
@media(max-width:430px){.hero-title{font-size:29px}.hero-description{font-size:14px}.hero-grid{padding:25px 19px}.art-circle{width:180px;height:180px}.art-jp{font-size:54px}.floating-note{font-size:10px;padding:8px 10px}nav a{padding:7px 11px;font-size:12px}}

/* Extra sakura atmosphere and gentle motion */
header{position:sticky;top:0;z-index:1000;backdrop-filter:blur(12px);animation:headerDrop .7s ease both}
.brand{animation:brandGlow 3.5s ease-in-out infinite}
.hero-title{animation:fadeUp .8s ease both}
.hero-art .art-circle{animation:slowTurn 9s ease-in-out infinite}
.hero-art .art-jp{animation:softPulse 3s ease-in-out infinite}
.hero,.panel,.card,.path-card,.stat-item{transition:transform .28s ease,box-shadow .28s ease,border-color .28s ease}
.card:hover,.path-card:hover,.stat-item:hover{transform:translateY(-6px);box-shadow:0 20px 38px #b84b7926;border-color:#edb2ce}
.btn,button,nav a{transition:all .25s ease}
.btn:active,button:active{transform:scale(.97)}
body:before,body:after{content:'✿';position:fixed;z-index:-1;pointer-events:none;color:#e98ab5;opacity:.13;font-size:115px;animation:backgroundDrift 14s ease-in-out infinite}
body:before{left:-28px;top:35%;transform:rotate(-18deg)}
body:after{right:-24px;bottom:7%;font-size:145px;animation-delay:3s}
@keyframes headerDrop{from{transform:translateY(-18px);opacity:.5}to{transform:translateY(0);opacity:1}}
@keyframes brandGlow{0%,100%{text-shadow:0 2px 8px #7a285322}50%{text-shadow:0 3px 18px #fff9}}
@keyframes fadeUp{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:translateY(0)}}
@keyframes slowTurn{0%,100%{transform:rotate(-5deg) translateY(0)}50%{transform:rotate(2deg) translateY(-8px)}}
@keyframes softPulse{0%,100%{transform:scale(1)}50%{transform:scale(1.06)}}
@keyframes backgroundDrift{0%,100%{translate:0 0;rotate:0deg}50%{translate:12px -18px;rotate:12deg}}
@media(max-width:600px){
  body{font-size:14px}
  header{padding:14px 13px 12px}
  .brand{font-size:21px;letter-spacing:.3px}
  .sub{font-size:11px}
  nav{gap:6px;margin-top:12px}
  nav a{padding:8px 10px;font-size:11px}
  main{padding:0 11px;margin:16px auto 35px}
  .hero,.panel,.card{border-radius:17px}
  .panel,.card{padding:17px}
  .grid{grid-template-columns:1fr;gap:12px}
  .stats-grid{grid-template-columns:1fr;gap:10px}
  .question{padding:13px;margin:10px 0}
  .option{padding:8px 4px;line-height:1.5}
  input,textarea,select{font-size:16px;min-height:44px}
  .btn,button{min-height:43px;padding:11px 14px}
  table{display:block;overflow-x:auto;white-space:nowrap}
  .timer{font-size:22px}
}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{animation-duration:.01ms!important;animation-iteration-count:1!important;scroll-behavior:auto!important;transition-duration:.01ms!important}}
"""


def safe(value):
    return escape(str(value or ""))


def page(title, body, user=None):
    links = [
        ("Beranda", "/"), ("Materi", "/materi/"), ("Latihan", "/latihan/")
    ]
    if user:
        links.append(("Dashboard", "/dashboard/"))
        links.append(("Keluar", "/logout/"))
    else:
        links.extend([("Masuk", "/login/"), ("Daftar", "/daftar/")])
    nav = "".join(f'<a href="{url}">{label}</a>' for label, url in links)
    html = f"""<!doctype html><html lang="id"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{safe(title)} - Sakura Nihongo</title><style>{STYLE}</style></head><body>
    <header><div class="sakura">🌸</div><div class="sakura">🌸</div><div class="sakura">🌸</div>
    <div class="brand">🌸 SAKURA NIHONGO</div><div class="sub">Bimbingan belajar bahasa Jepang · 日本語を学ぼう</div>
    <nav>{nav}</nav></header><main>{body}</main>
    <footer>© Sakura Nihongo · Ganbatte kudasai! 🌸 Semangat belajar!</footer></body></html>"""
    return HttpResponse(html)


def get_user(request):
    uid = request.session.get("uid")
    if not uid:
        return None
    with connect() as con:
        row = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return dict(row) if row else None


def login_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not get_user(request):
            return redirect("/login/")
        return view(request, *args, **kwargs)
    return wrapper


def roles_required(*roles):
    def deco(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            user = get_user(request)
            if not user:
                return redirect("/login/")
            if user["role"] not in roles:
                return page("Akses ditolak", '<section class="panel"><h2>Akses ditolak</h2><p>Akun Anda tidak memiliki izin untuk membuka halaman ini.</p><a class="btn" href="/">Kembali</a></section>', user)
            return view(request, *args, **kwargs)
        return wrapper
    return deco


# -------------------------------- PAGES -----------------------------------

def home(request):
    user = get_user(request)
    with connect() as con:
        material_count = con.execute("SELECT COUNT(*) FROM materials").fetchone()[0]
        quiz_count = con.execute("SELECT COUNT(*) FROM quizzes WHERE active=1").fetchone()[0]

    body = f"""
    <section class="hero">
      <div class="hero-grid">
        <div class="hero-copy">
          <span class="hero-kicker">🌸 はじめまして · HAJIMEMASHITE</span>
          <h1 class="hero-title">Temukan serunya<br>belajar <span>Bahasa Jepang!</span></h1>
          <p class="hero-description">Mulai dari mengenal huruf Hiragana dan Katakana, menambah kosakata, hingga berlatih percakapan. Belajar santai, bertahap, dan bisa kamu akses kapan saja.</p>
          <div class="hero-actions">
            <a class="btn" href="/materi/">📚 Mulai Belajar</a>
            <a class="btn soft" href="/latihan/">⏱️ Coba Latihan</a>
          </div>
        </div>
        <div class="hero-art" aria-label="Ilustrasi belajar bahasa Jepang">
          <div class="floating-note note-one">あ い う え お</div>
          <div class="art-circle"><div class="art-jp">日本語</div><div class="art-caption">Nihongo · Bahasa Jepang</div></div>
          <div class="floating-note note-two">がんばって! ✨</div>
        </div>
      </div>
    </section>

    <div class="stats-grid">
      <div class="stat-item"><div class="stat-icon">📖</div><div><div class="stat-number">{material_count}+</div><div class="stat-label">Materi pembelajaran</div></div></div>
      <div class="stat-item"><div class="stat-icon">✏️</div><div><div class="stat-number">{quiz_count}</div><div class="stat-label">Latihan tersedia</div></div></div>
      <div class="stat-item"><div class="stat-icon">🌷</div><div><div class="stat-number">Fleksibel</div><div class="stat-label">Belajar sesuai waktumu</div></div></div>
    </div>

    <div class="section-intro"><div><h2>Mulai dari dasar</h2><p>Pilih materi yang ingin kamu pelajari hari ini.</p></div><a class="btn soft small" href="/materi/">Lihat semua materi →</a></div>
    <div class="grid">
      <article class="path-card"><div class="path-symbol">あ</div><h3>Hiragana</h3><p>Kenali huruf dasar Jepang dan cara membacanya.</p><a class="btn soft small" href="/materi/">Pelajari →</a></article>
      <article class="path-card"><div class="path-symbol">カ</div><h3>Katakana</h3><p>Belajar huruf untuk nama dan kata serapan asing.</p><a class="btn soft small" href="/materi/">Pelajari →</a></article>
      <article class="path-card"><div class="path-symbol">語</div><h3>Kosakata</h3><p>Tambah kata-kata sederhana untuk percakapan sehari-hari.</p><a class="btn soft small" href="/materi/">Pelajari →</a></article>
      <article class="path-card"><div class="path-symbol">会</div><h3>Percakapan</h3><p>Berlatih ungkapan dan kalimat sederhana dalam bahasa Jepang.</p><a class="btn soft small" href="/materi/">Pelajari →</a></article>
    </div>

    <div class="section-intro"><div><h2>Belajar jadi lebih menyenangkan</h2><p>Fitur yang membantu proses belajarmu lebih terarah.</p></div></div>
    <div class="grid">
      <article class="card"><div class="feature">📚</div><h3>Materi Terstruktur</h3><p>Materi dikelompokkan berdasarkan kategori dan tingkat kemampuan agar mudah dipelajari.</p></article>
      <article class="card"><div class="feature">⏱️</div><h3>Latihan Berwaktu</h3><p>Kerjakan soal pilihan ganda dengan timer dan lihat nilai secara otomatis setelah selesai.</p></article>
      <article class="card"><div class="feature">🌸</div><h3>Belajar Fleksibel</h3><p>Pengunjung dapat membaca materi dan mencoba latihan tanpa harus membuat akun terlebih dahulu.</p></article>
    </div>

    <section class="cta-panel"><div><h2>Siap mulai perjalanan Nihongo-mu?</h2><p>Satu langkah kecil setiap hari bisa membawamu semakin dekat dengan tujuan.</p></div><a class="btn" href="/daftar/">Buat Akun Gratis →</a></section>
    """
    if user:
        body += f'<section class="panel" style="margin-top:22px"><b>こんにちは, {safe(user["name"])}!</b><p>Role akun: <span class="tag">{safe(user["role"])}</span></p><a class="btn" href="/dashboard/">Buka Dashboard →</a></section>'
    return page("Beranda", body, user)


@csrf_exempt
def register(request):
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        if not name or not username or len(password) < 6:
            return page("Daftar", '<div class="panel"><h2>Data belum lengkap</h2><p>Password minimal 6 karakter.</p><a class="btn" href="/daftar/">Kembali</a></div>')
        try:
            with connect() as con:
                con.execute("INSERT INTO users(username,password,name,role) VALUES(?,?,?,?)",
                            (username, make_password(password), name, "pengguna"))
            return redirect("/login/")
        except sqlite3.IntegrityError:
            return page("Daftar", '<div class="panel"><p>Username sudah digunakan.</p><a href="/daftar/">Coba lagi</a></div>')
    body = """<section class="panel"><h2>🌷 Buat Akun Pengguna</h2>
    <form method="post"><label>Nama lengkap</label><input name="name" required>
    <label>Username</label><input name="username" required>
    <label>Password (minimal 6 karakter)</label><input type="password" name="password" minlength="6" required>
    <button>Daftar Sekarang</button></form><p class="muted">Pendaftaran umum otomatis menjadi role pengguna.</p></section>"""
    return page("Daftar", body)


@csrf_exempt
def login(request):
    if request.method == "POST":
        with connect() as con:
            row = con.execute("SELECT * FROM users WHERE username=?", (request.POST.get("username", ""),)).fetchone()
        if row and check_password(request.POST.get("password", ""), row["password"]):
            request.session["uid"] = row["id"]
            return redirect("/dashboard/")
        return page("Masuk", '<div class="panel"><p>Username atau password salah.</p><a href="/login/">Coba lagi</a></div>')
    body = """<section class="panel"><h2>Masuk ke Sakura Nihongo</h2>
    <form method="post"><label>Username</label><input name="username" required>
    <label>Password</label><input type="password" name="password" required>
    <button>Masuk</button></form><p class="muted">Belum punya akun? <a href="/daftar/">Daftar di sini</a></p></section>"""
    return page("Masuk", body)


def logout(request):
    request.session.flush()
    return redirect("/")


def material_list(request):
    with connect() as con:
        rows = con.execute("SELECT * FROM materials ORDER BY id DESC").fetchall()
    body = '<h2>📚 Materi Bahasa Jepang</h2><div class="grid">'
    for m in rows:
        body += f"""<article class="card"><span class="tag">{safe(m['category'])} · {safe(m['level'])}</span>
        <h3>{safe(m['title'])}</h3><a class="btn soft" href="/materi/{m['id']}/">Baca Materi</a></article>"""
    body += "</div>" if rows else '<p class="panel">Belum ada materi.</p>'
    return page("Materi", body, get_user(request))


def material_detail(request, mid):
    with connect() as con:
        m = con.execute("SELECT * FROM materials WHERE id=?", (mid,)).fetchone()
    if not m:
        return page("Tidak ditemukan", '<div class="panel">Materi tidak ditemukan.</div>', get_user(request))
    text = safe(m["body"]).replace("\n", "<br>")
    body = f"""<section class="panel"><span class="tag">{safe(m['category'])} · {safe(m['level'])}</span>
    <h2>{safe(m['title'])}</h2><p style="line-height:2">{text}</p>
    <a class="btn soft" href="/materi/">Kembali ke Materi</a></section>"""
    return page(m["title"], body, get_user(request))


def quiz_list(request):
    with connect() as con:
        rows = con.execute("SELECT * FROM quizzes WHERE active=1 ORDER BY id DESC").fetchall()
    body = '<h2>⏱️ Pilih Latihan</h2><p>Semua latihan di halaman ini bisa dikerjakan tanpa login.</p><div class="grid">'
    for q in rows:
        body += f"""<section class="card"><span class="tag">{q['minutes']} menit</span>
        <h3>{safe(q['title'])}</h3><p>{safe(q['description'])}</p>
        <a class="btn" href="/latihan/{q['id']}/">Mulai Latihan</a></section>"""
    body += "</div>" if rows else '<p class="panel">Belum ada latihan aktif.</p>'
    return page("Latihan", body, get_user(request))


@csrf_exempt
def take_quiz(request, qid):
    with connect() as con:
        quiz = con.execute("SELECT * FROM quizzes WHERE id=? AND active=1", (qid,)).fetchone()
        questions = con.execute("SELECT * FROM questions WHERE quiz_id=?", (qid,)).fetchall()
    if not quiz:
        return page("Latihan tidak tersedia", '<div class="panel">Latihan tidak tersedia.</div>', get_user(request))
    if not questions:
        return page("Soal kosong", '<div class="panel">Belum ada soal untuk latihan ini.</div>', get_user(request))
    if request.method == "POST":
        correct = sum(1 for q in questions if request.POST.get(f"q{q['id']}") == q["answer"])
        participant = request.POST.get("participant", "").strip() or "Pengunjung"
        score = round(correct / len(questions) * 100)
        with connect() as con:
            con.execute("""INSERT INTO results(quiz_title,participant,score,correct,total,created_at)
                VALUES(?,?,?,?,?,?)""",
                (quiz["title"], participant, score, correct, len(questions), datetime.now().strftime("%d-%m-%Y %H:%M")))
        body = f"""<section class="panel"><h2>🎉 Latihan Selesai!</h2><p>Nama: {safe(participant)}</p>
        <div style="font-size:52px;font-weight:800;color:#d95796">{score}<small style="font-size:20px">/100</small></div>
        <p>Jawaban benar: {correct} dari {len(questions)} soal.</p>
        <a class="btn" href="/latihan/">Coba Latihan Lain</a> <a class="btn soft" href="/materi/">Belajar Lagi</a></section>"""
        return page("Hasil Latihan", body, get_user(request))

    blocks = ""
    for index, q in enumerate(questions, 1):
        blocks += f'<div class="question"><b>{index}. {safe(q["question"])}</b>'
        for key in "abcd":
            blocks += f'<label class="option"><input type="radio" name="q{q["id"]}" value="{key}" required> {key.upper()}. {safe(q[key])}</label>'
        blocks += "</div>"
    body = f"""
    <section class="panel"><span class="tag">Batas waktu {quiz['minutes']} menit</span>
    <h2>{safe(quiz['title'])}</h2><p>{safe(quiz['description'])}</p>
    <p>Waktu tersisa: <span class="timer" id="timer"></span></p>
    <form method="post" id="quizForm"><label>Nama peserta</label><input name="participant" placeholder="Masukkan nama (opsional)">
    {blocks}<button type="submit">Kirim Jawaban</button></form></section>
    <script>
    let seconds = {int(quiz['minutes'])} * 60;
    const timer = document.getElementById('timer');
    const form = document.getElementById('quizForm');
    function tick(){{
      let m = Math.floor(seconds/60), s = seconds%60;
      timer.textContent = String(m).padStart(2,'0') + ':' + String(s).padStart(2,'0');
      if(seconds <= 0){{ clearInterval(clock); alert('Waktu habis! Jawaban akan dikirim.'); form.submit(); }}
      seconds--;
    }}
    tick(); const clock = setInterval(tick,1000);
    form.addEventListener('submit',()=>clearInterval(clock));
    </script>"""
    return page("Mengerjakan Latihan", body, get_user(request))


# ----------------------------- DASHBOARD ---------------------------------

@login_required
def dashboard(request):
    user = get_user(request)
    body = f'<section class="panel"><h2>Dashboard</h2><p>Selamat datang, <b>{safe(user["name"])}</b>.</p><span class="tag">Role: {safe(user["role"])}</span></section>'
    if user["role"] in ("admin", "pengelola"):
        body += '<div class="grid"><section class="card"><h3>📚 Kelola Materi</h3><p>Tambah, edit, dan hapus materi pembelajaran.</p><a class="btn" href="/kelola/materi/">Buka</a></section>'
    if user["role"] == "admin":
        body += '<section class="card"><h3>📝 Kelola Latihan</h3><p>Buat latihan, atur waktu, dan tambah soal.</p><a class="btn" href="/kelola/latihan/">Buka</a></section>'
        body += '<section class="card"><h3>👥 Kelola Pengguna</h3><p>Atur role admin, pengelola materi, dan pengguna.</p><a class="btn" href="/kelola/pengguna/">Buka</a></section>'
        body += '<section class="card"><h3>📊 Hasil Latihan</h3><p>Lihat nilai peserta.</p><a class="btn" href="/hasil/">Buka</a></section></div>'
    elif user["role"] == "pengelola":
        body += "</div>"
    else:
        body += '<section class="card"><h3>Mulai belajar 🌸</h3><p>Pengguna dapat membaca materi dan mengikuti latihan gratis.</p><a class="btn" href="/materi/">Baca Materi</a> <a class="btn soft" href="/latihan/">Latihan</a></section>'
    return page("Dashboard", body, user)


@csrf_exempt
@roles_required("admin", "pengelola")
def manage_materials(request):
    user = get_user(request)
    if request.method == "POST":
        action = request.POST.get("action")
        mid = request.POST.get("id")
        if action == "delete" and mid:
            with connect() as con:
                con.execute("DELETE FROM materials WHERE id=?", (mid,))
            return redirect("/kelola/materi/")
        title = request.POST.get("title", "").strip()
        category = request.POST.get("category", "Kosakata").strip()
        level = request.POST.get("level", "Pemula").strip()
        body_text = request.POST.get("body", "").strip()
        if title and body_text:
            with connect() as con:
                if mid:
                    con.execute("UPDATE materials SET title=?,category=?,level=?,body=? WHERE id=?",
                                (title, category, level, body_text, mid))
                else:
                    con.execute("INSERT INTO materials(title,category,level,body) VALUES(?,?,?,?)",
                                (title, category, level, body_text))
            return redirect("/kelola/materi/")
    edit_id = request.GET.get("edit")
    material = None
    if edit_id:
        with connect() as con:
            material = con.execute("SELECT * FROM materials WHERE id=?", (edit_id,)).fetchone()
    val = dict(material) if material else {}
    body = f"""<section class="panel"><h2>📚 {'Edit' if material else 'Tambah'} Materi</h2>
    <form method="post"><input type="hidden" name="id" value="{safe(val.get('id',''))}">
    <label>Judul materi</label><input name="title" value="{safe(val.get('title',''))}" required>
    <label>Kategori</label><select name="category">"""
    for cat in ["Hiragana", "Katakana", "Kanji", "Kosakata", "Tata Bahasa", "Percakapan"]:
        body += f'<option {"selected" if val.get("category")==cat else ""}>{cat}</option>'
    body += '</select><label>Tingkat</label><select name="level">'
    for level in ["Pemula", "Menengah", "Lanjutan"]:
        body += f'<option {"selected" if val.get("level")==level else ""}>{level}</option>'
    body += f"""</select><label>Isi materi</label><textarea name="body" rows="7" required>{safe(val.get('body',''))}</textarea>
    <button>Simpan Materi</button></form></section><section class="panel"><h2>Daftar Materi</h2><table><tr><th>Judul</th><th>Kategori</th><th>Aksi</th></tr>"""
    with connect() as con:
        rows = con.execute("SELECT * FROM materials ORDER BY id DESC").fetchall()
    for m in rows:
        body += f"""<tr><td>{safe(m['title'])}</td><td>{safe(m['category'])}</td><td><div class="actions">
        <a class="btn soft" href="/kelola/materi/?edit={m['id']}">Edit</a>
        <form method="post" onsubmit="return confirm('Hapus materi ini?')"><input type="hidden" name="action" value="delete"><input type="hidden" name="id" value="{m['id']}"><button class="btn danger">Hapus</button></form>
        </div></td></tr>"""
    body += "</table></section>"
    return page("Kelola Materi", body, user)


@csrf_exempt
@roles_required("admin")
def manage_quizzes(request):
    user = get_user(request)
    if request.method == "POST":
        action = request.POST.get("action")
        qid = request.POST.get("id")
        if action == "delete" and qid:
            with connect() as con:
                con.execute("DELETE FROM quizzes WHERE id=?", (qid,))
            return redirect("/kelola/latihan/")
        title = request.POST.get("title", "").strip()
        desc = request.POST.get("description", "").strip()
        minutes = max(1, min(180, int(request.POST.get("minutes", "5") or 5)))
        active = 1 if request.POST.get("active") == "on" else 0
        if title:
            with connect() as con:
                if qid:
                    con.execute("UPDATE quizzes SET title=?,description=?,minutes=?,active=? WHERE id=?",
                                (title, desc, minutes, active, qid))
                else:
                    con.execute("INSERT INTO quizzes(title,description,minutes,active) VALUES(?,?,?,?)",
                                (title, desc, minutes, active))
            return redirect("/kelola/latihan/")
    edit = request.GET.get("edit")
    quiz = None
    if edit:
        with connect() as con:
            quiz = con.execute("SELECT * FROM quizzes WHERE id=?", (edit,)).fetchone()
    v = dict(quiz) if quiz else {}
    body = f"""<section class="panel"><h2>📝 {'Edit' if quiz else 'Buat'} Latihan</h2>
    <form method="post"><input type="hidden" name="id" value="{safe(v.get('id',''))}">
    <label>Nama latihan</label><input name="title" value="{safe(v.get('title',''))}" required>
    <label>Deskripsi</label><textarea name="description">{safe(v.get('description',''))}</textarea>
    <label>Durasi (menit)</label><input type="number" name="minutes" min="1" max="180" value="{safe(v.get('minutes',5))}" required>
    <label><input style="width:auto" type="checkbox" name="active" {'checked' if v.get('active',1) else ''}> Aktif dan dapat diakses publik</label><br><br>
    <button>Simpan Latihan</button></form></section><section class="panel"><h2>Daftar Latihan</h2><table><tr><th>Latihan</th><th>Durasi</th><th>Status</th><th>Aksi</th></tr>"""
    with connect() as con:
        rows = con.execute("SELECT * FROM quizzes ORDER BY id DESC").fetchall()
    for q in rows:
        body += f"""<tr><td>{safe(q['title'])}</td><td>{q['minutes']} menit</td><td>{'Aktif' if q['active'] else 'Nonaktif'}</td>
        <td><div class="actions"><a class="btn soft" href="/kelola/latihan/?edit={q['id']}">Edit</a>
        <a class="btn" href="/kelola/soal/{q['id']}/">Atur Soal</a>
        <form method="post" onsubmit="return confirm('Hapus latihan dan semua soalnya?')"><input type="hidden" name="action" value="delete"><input type="hidden" name="id" value="{q['id']}"><button class="btn danger">Hapus</button></form></div></td></tr>"""
    body += "</table></section>"
    return page("Kelola Latihan", body, user)


@csrf_exempt
@roles_required("admin")
def manage_questions(request, qid):
    user = get_user(request)
    with connect() as con:
        quiz = con.execute("SELECT * FROM quizzes WHERE id=?", (qid,)).fetchone()
    if not quiz:
        return page("Tidak ditemukan", '<div class="panel">Latihan tidak ditemukan.</div>', user)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "delete":
            with connect() as con:
                con.execute("DELETE FROM questions WHERE id=? AND quiz_id=?", (request.POST.get("id"), qid))
            return redirect(f"/kelola/soal/{qid}/")
        question = request.POST.get("question", "").strip()
        opts = [request.POST.get(x, "").strip() for x in "abcd"]
        answer = request.POST.get("answer", "a")
        if question and all(opts) and answer in "abcd":
            with connect() as con:
                con.execute("""INSERT INTO questions(quiz_id,question,a,b,c,d,answer)
                    VALUES(?,?,?,?,?,?,?)""", (qid, question, *opts, answer))
            return redirect(f"/kelola/soal/{qid}/")
    body = f"""<section class="panel"><h2>Tambah Soal: {safe(quiz['title'])}</h2>
    <form method="post"><label>Pertanyaan</label><textarea name="question" required></textarea>"""
    for key in "abcd":
        body += f'<label>Opsi {key.upper()}</label><input name="{key}" required>'
    body += '<label>Jawaban benar</label><select name="answer"><option value="a">A</option><option value="b">B</option><option value="c">C</option><option value="d">D</option></select><button>Tambah Soal</button></form></section>'
    with connect() as con:
        questions = con.execute("SELECT * FROM questions WHERE quiz_id=?", (qid,)).fetchall()
    body += '<section class="panel"><h2>Daftar Soal</h2>'
    for i, q in enumerate(questions, 1):
        body += f"""<div class="question"><b>{i}. {safe(q['question'])}</b>
        <p>A. {safe(q['a'])} · B. {safe(q['b'])} · C. {safe(q['c'])} · D. {safe(q['d'])}</p>
        <p class="muted">Kunci jawaban: {q['answer'].upper()}</p>
        <form method="post" onsubmit="return confirm('Hapus soal?')"><input type="hidden" name="action" value="delete"><input type="hidden" name="id" value="{q['id']}"><button class="btn danger">Hapus Soal</button></form></div>"""
    body += '<a class="btn soft" href="/kelola/latihan/">Kembali</a></section>'
    return page("Kelola Soal", body, user)


@csrf_exempt
@roles_required("admin")
def manage_users(request):
    user = get_user(request)
    if request.method == "POST":
        uid = request.POST.get("id")
        role = request.POST.get("role")
        if role in ("admin", "pengelola", "pengguna") and uid and int(uid) != user["id"]:
            with connect() as con:
                con.execute("UPDATE users SET role=? WHERE id=?", (role, uid))
        return redirect("/kelola/pengguna/")
    with connect() as con:
        rows = con.execute("SELECT id,username,name,role FROM users ORDER BY id").fetchall()
    body = '<section class="panel"><h2>👥 Kelola Pengguna dan Role</h2><p>Admin dapat mengatur hak akses akun.</p><table><tr><th>Nama</th><th>Username</th><th>Role</th><th>Simpan</th></tr>'
    for u in rows:
        body += f"""<tr><td>{safe(u['name'])}</td><td>{safe(u['username'])}</td><td>
        <form method="post"><input type="hidden" name="id" value="{u['id']}"><select name="role">
        <option value="pengguna" {'selected' if u['role']=='pengguna' else ''}>Pengguna</option>
        <option value="pengelola" {'selected' if u['role']=='pengelola' else ''}>Pengelola materi</option>
        <option value="admin" {'selected' if u['role']=='admin' else ''}>Admin</option></select></td>
        <td><button>Simpan</button></form></td></tr>"""
    body += "</table></section>"
    return page("Kelola Pengguna", body, user)


@roles_required("admin")
def results_page(request):
    user = get_user(request)
    with connect() as con:
        rows = con.execute("SELECT * FROM results ORDER BY id DESC LIMIT 100").fetchall()
    body = '<section class="panel"><h2>📊 Hasil Latihan Peserta</h2><table><tr><th>Nama</th><th>Latihan</th><th>Nilai</th><th>Benar</th><th>Waktu</th></tr>'
    for r in rows:
        body += f"<tr><td>{safe(r['participant'])}</td><td>{safe(r['quiz_title'])}</td><td><b>{r['score']}</b></td><td>{r['correct']}/{r['total']}</td><td>{safe(r['created_at'])}</td></tr>"
    body += "</table></section>" if rows else '<p class="panel">Belum ada hasil latihan.</p>'
    return page("Hasil Latihan", body, user)


urlpatterns = [
    path("", home),
    path("daftar/", register),
    path("login/", login),
    path("logout/", logout),
    path("materi/", material_list),
    path("materi/<int:mid>/", material_detail),
    path("latihan/", quiz_list),
    path("latihan/<int:qid>/", take_quiz),
    path("dashboard/", dashboard),
    path("kelola/materi/", manage_materials),
    path("kelola/latihan/", manage_quizzes),
    path("kelola/soal/<int:qid>/", manage_questions),
    path("kelola/pengguna/", manage_users),
    path("hasil/", results_page),
]


if __name__ == "__main__":
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)


# Entry point untuk server hosting (Gunicorn).
from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
