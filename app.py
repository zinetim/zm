import os
import re
from datetime import datetime, timedelta
from functools import wraps

from flask import (Flask, Response, abort, flash, g, jsonify, redirect,
                   render_template, request, session, url_for)
from flask_sqlalchemy import SQLAlchemy
from jinja2 import DictLoader
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
    SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", "sqlite:///app.db").replace("postgres://", "postgresql://", 1),
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER")),
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
)
db = SQLAlchemy(app)

test_users = db.Table(
    "test_users",
    db.Column("test_id", db.Integer, db.ForeignKey("tests.id"), primary_key=True),
    db.Column("user_id", db.Integer, db.ForeignKey("users.id"), primary_key=True),
)


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    pw = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    active = db.Column(db.Boolean, default=True)
    created = db.Column(db.DateTime, default=datetime.utcnow)


class Lesson(db.Model):
    __tablename__ = "lessons"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, default="")
    youtube_id = db.Column(db.String(20), default="")
    created = db.Column(db.DateTime, default=datetime.utcnow)


class Test(db.Model):
    __tablename__ = "tests"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default="")
    public = db.Column(db.Boolean, default=True)
    created = db.Column(db.DateTime, default=datetime.utcnow)
    questions = db.relationship("Question", cascade="all, delete-orphan", order_by="Question.id")
    assigned = db.relationship("User", secondary=test_users)


class Question(db.Model):
    __tablename__ = "questions"
    id = db.Column(db.Integer, primary_key=True)
    test_id = db.Column(db.Integer, db.ForeignKey("tests.id"), nullable=False)
    text = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=False)
    correct = db.Column(db.Integer, nullable=False)


class Attempt(db.Model):
    __tablename__ = "attempts"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    test_id = db.Column(db.Integer, db.ForeignKey("tests.id"), nullable=False)
    score = db.Column(db.Integer, default=0)
    total = db.Column(db.Integer, default=0)
    created = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship("User")
    test = db.relationship("Test", backref=db.backref("attempts", cascade="all, delete-orphan"))


# ---------- helpers ----------
def yt_id(url):
    m = re.search(r"(?:v=|youtu\.be/|embed/|shorts/)([\w-]{11})", url or "")
    return m.group(1) if m else ""


def current():
    uid = session.get("uid")
    return db.session.get(User, uid) if uid else None


def login_required(f):
    @wraps(f)
    def wrap(*a, **k):
        u = current()
        if not u or not u.active:
            session.clear()
            return redirect(url_for("login"))
        g.user = u
        return f(*a, **k)
    return wrap


def admin_required(f):
    @wraps(f)
    @login_required
    def wrap(*a, **k):
        if not g.user.is_admin:
            abort(403)
        return f(*a, **k)
    return wrap


def can_take(t):
    return g.user.is_admin or t.public or g.user in t.assigned


def score_pct(score, total):
    return round(score / total * 100) if total else 0


def leaderboard():
    d = {}
    for a in Attempt.query.all():
        x = d.setdefault(a.user_id, {"name": a.user.name, "s": 0.0, "n": 0})
        x["s"] += score_pct(a.score, a.total)
        x["n"] += 1
    rows = [{"name": x["name"], "avg": round(x["s"] / x["n"]), "n": x["n"]} for x in d.values()]
    return sorted(rows, key=lambda r: (-r["avg"], -r["n"]))


def monthly():
    m = {}
    for a in Attempt.query.all():
        x = m.setdefault(a.created.strftime("%Y-%m"), {"n": 0, "s": 0.0, "u": set()})
        x["n"] += 1
        x["s"] += score_pct(a.score, a.total)
        x["u"].add(a.user_id)
    return [{"m": k, "n": x["n"], "u": len(x["u"]), "avg": round(x["s"] / x["n"])}
            for k, x in sorted(m.items())][-12:]


@app.context_processor
def inject_user():
    return {"me": g.get("user")}


# ---------- auth ----------
@app.route("/")
def index():
    return redirect(url_for("dashboard") if current() else url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = User.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
        if u and u.active and check_password_hash(u.pw, request.form.get("password", "")):
            session.clear()
            session.permanent = True
            session["uid"] = u.id
            return redirect(url_for("admin") if u.is_admin else url_for("dashboard"))
        flash("Email və ya şifrə səhvdir, ya da hesab deaktivdir.")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- user area ----------
@app.route("/dashboard")
@login_required
def dashboard():
    lessons = Lesson.query.order_by(Lesson.id).all()
    tests = [t for t in Test.query.order_by(Test.id).all() if can_take(t)]
    my = Attempt.query.filter_by(user_id=g.user.id).order_by(Attempt.created.desc()).limit(10).all()
    return render_template("dashboard.html", lessons=lessons, tests=tests, my=my, board=leaderboard()[:10])


@app.route("/lessons/<int:lid>")
@login_required
def lesson(lid):
    return render_template("lesson.html", l=db.get_or_404(Lesson, lid))


@app.route("/api/video/<int:lid>")
@login_required
def video(lid):
    # Video linki səhifənin HTML-inə yazılmır, yalnız bu endpoint üzərindən pleyer üçün verilir.
    l = db.get_or_404(Lesson, lid)
    if not l.youtube_id:
        abort(404)
    r = jsonify(src=f"https://www.youtube-nocookie.com/embed/{l.youtube_id}?rel=0&modestbranding=1&playsinline=1&iv_load_policy=3")
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/tests/<int:tid>", methods=["GET", "POST"])
@login_required
def take_test(tid):
    t = db.get_or_404(Test, tid)
    if not can_take(t):
        abort(403)
    if request.method == "POST":
        score = sum(1 for q in t.questions if request.form.get(f"q{q.id}", type=int) == q.correct)
        a = Attempt(user_id=g.user.id, test_id=t.id, score=score, total=len(t.questions))
        db.session.add(a)
        db.session.commit()
        return redirect(url_for("result", aid=a.id))
    return render_template("test.html", t=t)


@app.route("/results/<int:aid>")
@login_required
def result(aid):
    a = db.get_or_404(Attempt, aid)
    if a.user_id != g.user.id and not g.user.is_admin:
        abort(403)
    return render_template("result.html", a=a, pct=score_pct(a.score, a.total))


# ---------- admin: overview & reports ----------
@app.route("/admin")
@admin_required
def admin():
    stats = dict(users=User.query.count(), lessons=Lesson.query.count(),
                 tests=Test.query.count(), attempts=Attempt.query.count())
    rows = monthly()
    mx = max([r["n"] for r in rows] or [1])
    return render_template("admin.html", stats=stats, rows=rows, mx=mx)


@app.route("/admin/report.csv")
@admin_required
def report_csv():
    lines = ["Ay,Cəhd,Aktiv istifadəçi,Orta bal (%)"]
    lines += [f"{r['m']},{r['n']},{r['u']},{r['avg']}" for r in monthly()]
    return Response("\ufeff" + "\n".join(lines), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=aylik_hesabat.csv"})


# ---------- admin: users ----------
@app.route("/admin/users")
@admin_required
def users():
    return render_template("users.html", users=User.query.order_by(User.id).all())


@app.route("/admin/users/new", methods=["GET", "POST"], endpoint="user_new")
@app.route("/admin/users/<int:uid>", methods=["GET", "POST"], endpoint="user_edit")
@admin_required
def user_form(uid=None):
    u = db.get_or_404(User, uid) if uid else None
    if request.method == "POST":
        f = request.form
        email = f.get("email", "").strip().lower()
        clash = User.query.filter_by(email=email).first()
        if not email or (clash and clash != u):
            flash("Email boşdur və ya artıq mövcuddur.")
            return redirect(request.url)
        if u is None:
            if not f.get("password"):
                flash("Yeni istifadəçi üçün şifrə lazımdır.")
                return redirect(request.url)
            u = User()
            db.session.add(u)
        u.name = f.get("name", "").strip() or email
        u.email = email
        u.active = bool(f.get("active"))
        u.is_admin = bool(f.get("is_admin")) or (u.id == g.user.id)
        if f.get("password"):
            u.pw = generate_password_hash(f["password"])
        db.session.commit()
        flash("Yadda saxlanıldı.")
        return redirect(url_for("users"))
    return render_template("user_form.html", u=u)


@app.route("/admin/users/<int:uid>/delete", methods=["POST"])
@admin_required
def user_delete(uid):
    u = db.get_or_404(User, uid)
    if u.id != g.user.id:
        db.session.execute(test_users.delete().where(test_users.c.user_id == u.id))
        Attempt.query.filter_by(user_id=u.id).delete()
        db.session.delete(u)
        db.session.commit()
    return redirect(url_for("users"))


# ---------- admin: lessons ----------
@app.route("/admin/lessons")
@admin_required
def lessons_admin():
    return render_template("lessons_admin.html", lessons=Lesson.query.order_by(Lesson.id).all())


@app.route("/admin/lessons/new", methods=["GET", "POST"], endpoint="lesson_new")
@app.route("/admin/lessons/<int:lid>", methods=["GET", "POST"], endpoint="lesson_edit")
@admin_required
def lesson_form(lid=None):
    l = db.get_or_404(Lesson, lid) if lid else Lesson()
    if request.method == "POST":
        f = request.form
        vid = f.get("video", "").strip()
        l.title = f.get("title", "").strip() or "Dərs"
        l.content = f.get("content", "")
        l.youtube_id = yt_id(vid)
        if vid and not l.youtube_id:
            flash("YouTube linki tanınmadı, video əlavə olunmadı.")
        db.session.add(l)
        db.session.commit()
        flash("Dərs yadda saxlanıldı.")
        return redirect(url_for("lessons_admin"))
    return render_template("lesson_form.html", l=l)


@app.route("/admin/lessons/<int:lid>/delete", methods=["POST"])
@admin_required
def lesson_delete(lid):
    db.session.delete(db.get_or_404(Lesson, lid))
    db.session.commit()
    return redirect(url_for("lessons_admin"))


# ---------- admin: tests ----------
@app.route("/admin/tests")
@admin_required
def tests_admin():
    return render_template("tests_admin.html", tests=Test.query.order_by(Test.id.desc()).all())


@app.route("/admin/tests/new", methods=["GET", "POST"], endpoint="test_new")
@app.route("/admin/tests/<int:tid>", methods=["GET", "POST"], endpoint="test_edit")
@admin_required
def test_form(tid=None):
    t = db.get_or_404(Test, tid) if tid else Test()
    if request.method == "POST":
        f = request.form
        t.title = f.get("title", "").strip() or "Test"
        t.description = f.get("description", "")
        t.public = bool(f.get("public"))
        ids = [int(x) for x in f.getlist("assign") if x.isdigit()]
        t.assigned = User.query.filter(User.id.in_(ids)).all() if ids else []
        t.questions = []
        for i in range(10):
            text = f.get(f"q{i}", "").strip()
            opts = [f.get(f"o{i}_{j}", "").strip() for j in range(4)]
            keep = [j for j, o in enumerate(opts) if o]
            c = f.get(f"c{i}", type=int)
            if text and len(keep) >= 2 and c in keep:
                t.questions.append(Question(text=text, options=[opts[j] for j in keep], correct=keep.index(c)))
        db.session.add(t)
        db.session.commit()
        flash(f"Test saxlanıldı: {len(t.questions)} sual.")
        return redirect(url_for("tests_admin"))
    users_list = User.query.filter_by(is_admin=False).order_by(User.name).all()
    return render_template("test_form.html", t=t, qs=list(t.questions), users=users_list)


@app.route("/admin/tests/<int:tid>/delete", methods=["POST"])
@admin_required
def test_delete(tid):
    db.session.delete(db.get_or_404(Test, tid))
    db.session.commit()
    return redirect(url_for("tests_admin"))


# ---------- templates ----------
T = {
"base.html": """<!doctype html><html lang="az"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{% block title %}Kurikulum{% endblock %} · Təlim</title>
<style>
:root{--p:#4f46e5;--p2:#7c3aed;--bg:#f4f6fb;--t:#1e293b;--m:#64748b;--bad:#dc2626}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--t);-webkit-user-select:none;user-select:none}
header{background:linear-gradient(120deg,var(--p),var(--p2));color:#fff;padding:14px 24px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px}
header .logo{font-size:20px;font-weight:700;color:#fff;text-decoration:none}
nav a{color:#fff;text-decoration:none;margin-left:16px;opacity:.9;font-weight:500}
nav a:hover{opacity:1;text-decoration:underline}
main{max-width:1100px;margin:28px auto;padding:0 20px}
h1{font-size:26px;margin:0 0 16px} h2{font-size:18px;margin:0 0 12px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px}
.card{background:#fff;border-radius:16px;padding:22px;box-shadow:0 4px 18px rgba(15,23,42,.06);margin-bottom:18px;color:var(--t);text-decoration:none;display:block}
.btn{display:inline-block;background:var(--p);color:#fff;border:0;padding:10px 18px;border-radius:10px;text-decoration:none;cursor:pointer;font-size:15px;font-family:inherit}
.btn.gh{background:#e2e8f0;color:var(--t)} .btn.bad{background:var(--bad)} .btn.sm{padding:6px 12px;font-size:13px}
input[type=text],input[type=email],input[type=password],textarea{width:100%;padding:10px 12px;border:1px solid #cbd5e1;border-radius:10px;font:inherit;margin:4px 0 14px;background:#fff}
label{font-size:14px;color:var(--m)}
table{width:100%;border-collapse:collapse} th,td{padding:10px;border-bottom:1px solid #e2e8f0;text-align:left;font-size:15px;vertical-align:middle}
.flash{background:#eef2ff;border-left:4px solid var(--p);padding:12px 16px;border-radius:10px;margin-bottom:16px}
.badge{padding:3px 10px;border-radius:99px;font-size:12px;background:#e0e7ff;color:var(--p)}
.num{font-size:32px;font-weight:700;color:var(--p)}
.bars{display:flex;align-items:flex-end;gap:12px;height:200px;padding:24px 0 26px;border-bottom:1px solid #e2e8f0}
.bar{flex:1;background:linear-gradient(var(--p2),var(--p));border-radius:8px 8px 0 0;min-height:4px;position:relative}
.bar b{position:absolute;top:-20px;width:100%;text-align:center;font-size:12px}
.bar small{position:absolute;bottom:-22px;width:100%;text-align:center;font-size:11px;color:var(--m)}
.video{position:relative;padding-top:56.25%;border-radius:16px;overflow:hidden;background:#000}
.video iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.pre{white-space:pre-line;line-height:1.75}
.opt{display:block;padding:12px 14px;border:1px solid #cbd5e1;border-radius:10px;margin:8px 0;cursor:pointer;color:var(--t);font-size:16px}
.opt:hover{border-color:var(--p);background:#f8faff}
.opt input{margin-right:8px}
.qrow{border:1px dashed #cbd5e1;border-radius:12px;padding:14px;margin-bottom:14px;background:#fff}
.login{max-width:400px;margin:60px auto}
.wm{position:fixed;inset:-20%;pointer-events:none;opacity:.07;transform:rotate(-22deg);display:flex;flex-wrap:wrap;align-content:flex-start;gap:70px 90px;font-size:15px;z-index:50;overflow:hidden}
body.blank main{visibility:hidden}
@media print{body{display:none!important}}
</style></head>
<body>
<header><a class="logo" href="/">📚 Kurikulum</a>
<nav>{% if me %}{% if me.is_admin %}<a href="{{ url_for('admin') }}">Admin panel</a>{% endif %}<a href="{{ url_for('dashboard') }}">Əsas səhifə</a><a href="{{ url_for('logout') }}">Çıxış</a>{% else %}<a href="{{ url_for('login') }}">Giriş</a>{% endif %}</nav></header>
<main>
{% for m in get_flashed_messages() %}<div class="flash">{{ m }}</div>{% endfor %}
{% block body %}{% endblock %}
</main>
{% if me %}<div class="wm">{% for _ in range(40) %}<span>{{ me.email }}</span>{% endfor %}</div>{% endif %}
<script>
document.addEventListener('contextmenu',e=>e.preventDefault());
document.addEventListener('copy',e=>e.preventDefault());
document.addEventListener('keydown',e=>{const k=e.key.toLowerCase();
 if(e.key==='PrintScreen'||(e.ctrlKey&&['s','p','u'].includes(k))||(e.metaKey&&e.shiftKey)){e.preventDefault();document.body.classList.add('blank');setTimeout(()=>document.body.classList.remove('blank'),1500);}});
document.addEventListener('visibilitychange',()=>document.body.classList.toggle('blank',document.hidden));
</script></body></html>""",

"login.html": """{% extends "base.html" %}{% block title %}Giriş{% endblock %}{% block body %}
<div class="card login"><h1>Giriş</h1>
<form method="post"><label>Email</label><input type="email" name="email" required autofocus>
<label>Şifrə</label><input type="password" name="password" required>
<button class="btn" style="width:100%">Daxil ol</button></form>
<p style="color:var(--m);font-size:13px;margin-top:16px">Hesablar yalnız admin tərəfindən yaradılır.</p></div>
{% endblock %}""",

"dashboard.html": """{% extends "base.html" %}{% block body %}
<h1>Salam, {{ me.name }} 👋</h1>
<div class="grid">
<div class="card"><h2>📘 Dərslər</h2>{% for l in lessons %}<p><a href="{{ url_for('lesson', lid=l.id) }}">{{ l.title }}</a> {% if l.youtube_id %}<span class="badge">🎬 Video</span>{% endif %}</p>{% else %}<p style="color:var(--m)">Hələ dərs yoxdur.</p>{% endfor %}</div>
<div class="card"><h2>📝 Testlər</h2>{% for t in tests %}<p><b>{{ t.title }}</b> <span class="badge">{{ t.questions|length }} sual</span> <a class="btn sm" href="{{ url_for('take_test', tid=t.id) }}">Başla</a></p>{% else %}<p style="color:var(--m)">Sizə açıq test yoxdur.</p>{% endfor %}</div>
<div class="card"><h2>🏆 Reytinq (TOP 10)</h2><table>{% for r in board %}<tr><td>{{ loop.index }}</td><td>{{ r.name }}</td><td>{{ r.avg }}%</td><td>{{ r.n }} cəhd</td></tr>{% else %}<tr><td>Hələ nəticə yoxdur</td></tr>{% endfor %}</table></div>
</div>
<div class="card"><h2>Mənim nəticələrim</h2><table>{% for a in my %}<tr><td>{{ a.test.title }}</td><td>{{ a.score }}/{{ a.total }}</td><td>{{ a.created.strftime('%d.%m.%Y') }}</td><td><a href="{{ url_for('result', aid=a.id) }}">Bax</a></td></tr>{% else %}<tr><td>Hələ test həll etməmisiniz</td></tr>{% endfor %}</table></div>
{% endblock %}""",

"lesson.html": """{% extends "base.html" %}{% block title %}{{ l.title }}{% endblock %}{% block body %}
<p><a href="{{ url_for('dashboard') }}">← Geri</a></p>
<h1>{{ l.title }}</h1>
{% if l.youtube_id %}<div class="video" id="player" data-src="{{ url_for('video', lid=l.id) }}"></div>{% endif %}
<div class="card" style="margin-top:18px"><div class="pre">{{ l.content }}</div></div>
<script>
const p=document.getElementById('player');
if(p) fetch(p.dataset.src,{cache:'no-store'}).then(r=>r.ok?r.json():null).then(d=>{if(d&&d.src)p.innerHTML='<iframe src="'+d.src+'" allow="encrypted-media; picture-in-picture" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>';}).catch(()=>{});
</script>{% endblock %}""",

"test.html": """{% extends "base.html" %}{% block title %}{{ t.title }}{% endblock %}{% block body %}
<h1>{{ t.title }}</h1><p style="color:var(--m)">{{ t.description }}</p>
<form method="post">
{% for q in t.questions %}<div class="card"><h2>{{ loop.index }}. {{ q.text }}</h2>
{% for o in q.options %}<label class="opt"><input type="radio" name="q{{ q.id }}" value="{{ loop.index0 }}" required>{{ o }}</label>{% endfor %}</div>{% endfor %}
{% if t.questions %}<button class="btn">Testi təqdim et</button>{% else %}<p>Bu testdə hələ sual yoxdur.</p>{% endif %}
</form>{% endblock %}""",

"result.html": """{% extends "base.html" %}{% block title %}Nəticə{% endblock %}{% block body %}
<div class="card" style="text-align:center;padding:40px">
<h1>{{ a.test.title }}</h1>
<div class="num" style="font-size:56px">{{ a.score }} / {{ a.total }}</div>
<p style="font-size:20px">Nəticə: <b>{{ pct }}%</b></p>
<p>{% if pct>=80 %}🌟 Əla!{% elif pct>=50 %}👍 Yaxşı, davam edin!{% else %}💪 Təkrar edin, mütləq alınacaq.{% endif %}</p>
<a class="btn" href="{{ url_for('dashboard') }}">Əsas səhifə</a></div>
{% endblock %}""",

"admin.html": """{% extends "base.html" %}{% block title %}Admin{% endblock %}{% block body %}
<h1>Admin panel</h1>
<div class="grid">
<div class="card"><div class="num">{{ stats.users }}</div>İstifadəçi</div>
<div class="card"><div class="num">{{ stats.lessons }}</div>Dərs</div>
<div class="card"><div class="num">{{ stats.tests }}</div>Test</div>
<div class="card"><div class="num">{{ stats.attempts }}</div>Həll edilən cəhd</div>
</div>
<div class="card"><div style="display:flex;justify-content:space-between;align-items:center"><h2>Aylıq statistika</h2><a class="btn sm" href="{{ url_for('report_csv') }}">CSV yüklə</a></div>
<div class="bars">{% for r in rows %}<div class="bar" style="height:{{ (r.n*100//mx) or 2 }}%"><b>{{ r.n }}</b><small>{{ r.m }}</small></div>{% else %}<p>Məlumat yoxdur</p>{% endfor %}</div>
<table style="margin-top:30px"><tr><th>Ay</th><th>Cəhd</th><th>Aktiv istifadəçi</th><th>Orta bal</th></tr>
{% for r in rows|reverse %}<tr><td>{{ r.m }}</td><td>{{ r.n }}</td><td>{{ r.u }}</td><td>{{ r.avg }}%</td></tr>{% endfor %}</table></div>
<div class="grid">
<a class="card" href="{{ url_for('users') }}"><h2>👥 İstifadəçilər</h2>Yeni istifadəçi yarat, redaktə et, deaktiv et</a>
<a class="card" href="{{ url_for('lessons_admin') }}"><h2>📘 Dərslər</h2>Dərs və YouTube video əlavə et</a>
<a class="card" href="{{ url_for('tests_admin') }}"><h2>📝 Testlər</h2>Test yarat, redaktə et, ümumi və ya fərdi təyin et</a>
</div>
{% endblock %}""",

"users.html": """{% extends "base.html" %}{% block title %}İstifadəçilər{% endblock %}{% block body %}
<div style="display:flex;justify-content:space-between;align-items:center"><h1>İstifadəçilər</h1><a class="btn" href="{{ url_for('user_new') }}">+ Yeni istifadəçi</a></div>
<div class="card"><table><tr><th>Ad</th><th>Email</th><th>Rol</th><th>Status</th><th></th></tr>
{% for u in users %}<tr><td>{{ u.name }}</td><td>{{ u.email }}</td><td>{{ 'Admin' if u.is_admin else 'İstifadəçi' }}</td>
<td>{% if u.active %}<span class="badge">Aktiv</span>{% else %}<span class="badge" style="background:#fee2e2;color:var(--bad)">Deaktiv</span>{% endif %}</td>
<td style="white-space:nowrap"><a class="btn gh sm" href="{{ url_for('user_edit', uid=u.id) }}">Redaktə</a>
{% if u.id != me.id %}<form method="post" action="{{ url_for('user_delete', uid=u.id) }}" style="display:inline" onsubmit="return confirm('Silinsin?')"><button class="btn bad sm">Sil</button></form>{% endif %}</td></tr>{% endfor %}
</table></div>{% endblock %}""",

"user_form.html": """{% extends "base.html" %}{% block title %}İstifadəçi{% endblock %}{% block body %}
<h1>{{ 'Redaktə: ' ~ u.name if u else 'Yeni istifadəçi' }}</h1>
<div class="card"><form method="post">
<label>Ad soyad</label><input type="text" name="name" value="{{ u.name if u else '' }}" required>
<label>Email (giriş üçün)</label><input type="email" name="email" value="{{ u.email if u else '' }}" required>
<label>{{ 'Yeni şifrə (boş qalsa dəyişməz)' if u else 'Şifrə' }}</label><input type="password" name="password" {{ '' if u else 'required' }}>
<label><input type="checkbox" name="active" value="1" {{ 'checked' if not u or u.active }}> Aktiv</label><br>
<label><input type="checkbox" name="is_admin" value="1" {{ 'checked' if u and u.is_admin }}> Admin</label>
<p><button class="btn">Yadda saxla</button> <a class="btn gh" href="{{ url_for('users') }}">Geri</a></p>
</form></div>{% endblock %}""",

"lessons_admin.html": """{% extends "base.html" %}{% block title %}Dərslər{% endblock %}{% block body %}
<div style="display:flex;justify-content:space-between;align-items:center"><h1>Dərslər</h1><a class="btn" href="{{ url_for('lesson_new') }}">+ Yeni dərs</a></div>
<div class="card"><table><tr><th>Başlıq</th><th>Video</th><th></th></tr>
{% for l in lessons %}<tr><td>{{ l.title }}</td><td>{{ '✅' if l.youtube_id else '—' }}</td>
<td style="white-space:nowrap"><a class="btn gh sm" href="{{ url_for('lesson_edit', lid=l.id) }}">Redaktə</a>
<form method="post" action="{{ url_for('lesson_delete', lid=l.id) }}" style="display:inline" onsubmit="return confirm('Silinsin?')"><button class="btn bad sm">Sil</button></form></td></tr>
{% else %}<tr><td>Dərs yoxdur</td></tr>{% endfor %}
</table></div>{% endblock %}""",

"lesson_form.html": """{% extends "base.html" %}{% block title %}Dərs{% endblock %}{% block body %}
<h1>{{ 'Dərsi redaktə et' if l.id else 'Yeni dərs' }}</h1>
<div class="card"><form method="post">
<label>Başlıq</label><input type="text" name="title" value="{{ l.title or '' }}" required>
<label>YouTube linki (boş qalsa video olmayacaq). Link istifadəçilərə göstərilmir, yalnız pleyer görünür.</label>
<input type="text" name="video" value="{{ 'https://youtu.be/' ~ l.youtube_id if l.youtube_id else '' }}" placeholder="https://www.youtube.com/watch?v=...">
<label>Məzmun</label><textarea name="content" rows="12">{{ l.content or '' }}</textarea>
<p><button class="btn">Yadda saxla</button> <a class="btn gh" href="{{ url_for('lessons_admin') }}">Geri</a></p>
</form></div>{% endblock %}""",

"tests_admin.html": """{% extends "base.html" %}{% block title %}Testlər{% endblock %}{% block body %}
<div style="display:flex;justify-content:space-between;align-items:center"><h1>Testlər</h1><a class="btn" href="{{ url_for('test_new') }}">+ Yeni test</a></div>
<div class="card"><table><tr><th>Test</th><th>Sual</th><th>Görünüş</th><th>Cəhd</th><th></th></tr>
{% for t in tests %}<tr><td>{{ t.title }}</td><td>{{ t.questions|length }}</td>
<td>{% if t.public %}<span class="badge">Ümumi</span>{% else %}<span class="badge">Fərdi ({{ t.assigned|length }})</span>{% endif %}</td>
<td>{{ t.attempts|length }}</td>
<td style="white-space:nowrap"><a class="btn gh sm" href="{{ url_for('test_edit', tid=t.id) }}">Redaktə</a>
<form method="post" action="{{ url_for('test_delete', tid=t.id) }}" style="display:inline" onsubmit="return confirm('Silinsin?')"><button class="btn bad sm">Sil</button></form></td></tr>
{% else %}<tr><td>Test yoxdur</td></tr>{% endfor %}</table></div>{% endblock %}""",

"test_form.html": """{% extends "base.html" %}{% block title %}Test{% endblock %}{% block body %}
<h1>{{ 'Testi redaktə et' if t.id else 'Yeni test' }}</h1>
<form method="post"><div class="card">
<label>Başlıq</label><input type="text" name="title" value="{{ t.title or '' }}" required>
<label>Təsvir</label><textarea name="description" rows="2">{{ t.description or '' }}</textarea>
<label><input type="checkbox" name="public" value="1" {{ 'checked' if t.public or not t.id }}> Ümumi (bütün istifadəçilərə görünsün)</label>
<h2 style="margin-top:14px">Fərdi təyin (ümumi deyilsə, yalnız seçilənlər görəcək)</h2>
<div class="grid">{% for u in users %}<label class="opt" style="margin:0"><input type="checkbox" name="assign" value="{{ u.id }}" {{ 'checked' if u in t.assigned }}> {{ u.name }} <small>({{ u.email }})</small></label>{% else %}<p>İstifadəçi yoxdur</p>{% endfor %}</div>
</div>
{% for i in range(10) %}{% set q = qs[i] if i < qs|length else none %}
<div class="qrow"><b>Sual {{ i+1 }}</b>
<input type="text" name="q{{ i }}" placeholder="Sual mətni (boşdursa, bu sual atılır)" value="{{ q.text if q else '' }}">
{% for j in range(4) %}<div style="display:flex;gap:8px;align-items:center"><input type="radio" name="c{{ i }}" value="{{ j }}" title="Düzgün cavab" {{ 'checked' if q and q.correct == j }}><input type="text" name="o{{ i }}_{{ j }}" placeholder="Variant {{ j+1 }}" value="{{ q.options[j] if q and q.options|length > j else '' }}"></div>{% endfor %}
</div>{% endfor %}
<button class="btn">Yadda saxla</button> <a class="btn gh" href="{{ url_for('tests_admin') }}">Geri</a>
</form>{% endblock %}""",
}

app.jinja_loader = DictLoader(T)

with app.app_context():
    db.create_all()
    if not User.query.filter_by(is_admin=True).first():
        db.session.add(User(
            name="Admin",
            email=os.environ.get("ADMIN_EMAIL", "admin@kurikulum.az").strip().lower(),
            pw=generate_password_hash(os.environ.get("ADMIN_PASSWORD", "admin12345")),
            is_admin=True,
        ))
        db.session.commit()

if __name__ == "__main__":
    app.run(debug=True)
