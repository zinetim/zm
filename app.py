import os
import re
from datetime import datetime, timedelta
from functools import wraps
import io
import uuid
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from flask import (Flask, Response, abort, flash, g, jsonify, redirect,
                   render_template, request, session, url_for)
from flask_sqlalchemy import SQLAlchemy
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


TRAINER = "Zülfüqar Mayilov"
MONTHS = ["Yanvar", "Fevral", "Mart", "Aprel", "May", "İyun", "İyul", "Avqust", "Sentyabr", "Oktyabr", "Noyabr", "Dekabr"]


class Certificate(db.Model):
    __tablename__ = "certificates"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    month = db.Column(db.String(7), nullable=False)
    rank = db.Column(db.Integer, nullable=False)
    avg = db.Column(db.Integer, default=0)
    code = db.Column(db.String(12), unique=True, default=lambda: uuid.uuid4().hex[:12].upper())
    kind = db.Column(db.String(20), default="monthly")
    title = db.Column(db.String(200), default="")
    note = db.Column(db.Text, default="")
    created = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship("User")


class Notification(db.Model):
    __tablename__ = "notifications"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    kind = db.Column(db.String(20), default="info")
    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, default="")
    read = db.Column(db.Boolean, default=False)
    created = db.Column(db.DateTime, default=datetime.utcnow)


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


def month_ranking(m):
    d = {}
    for a in Attempt.query.all():
        if a.created.strftime("%Y-%m") != m:
            continue
        x = d.setdefault(a.user_id, {"uid": a.user_id, "name": a.user.name, "s": 0.0, "n": 0})
        x["s"] += score_pct(a.score, a.total)
        x["n"] += 1
    rows = [{"uid": x["uid"], "name": x["name"], "avg": round(x["s"] / x["n"]), "n": x["n"]} for x in d.values()]
    return sorted(rows, key=lambda r: (-r["avg"], -r["n"]))[:3]


def award_monthly():
    # Bitmiş hər ay üçün ilk 3 nəfərə avtomatik sertifikat verilir (hər ay bir dəfə).
    cur = datetime.utcnow().strftime("%Y-%m")
    months = {a.created.strftime("%Y-%m") for a in Attempt.query.all()}
    added = False
    for m in sorted(months):
        if m >= cur or Certificate.query.filter_by(month=m).first():
            continue
        for i, r in enumerate(month_ranking(m), 1):
            title = f"{MONTHS[int(m[5:]) - 1]} {m[:4]} · {i}-ci yer"
            db.session.add(Certificate(user_id=r["uid"], month=m, rank=i, avg=r["avg"], kind="monthly", title=title))
            notify(r["uid"], "Aylıq sertifikat", f"{title}. Sertifikatınız hazırdır!", "certificate")
            added = True
    if added:
        db.session.commit()


def motivation(score, total):
    pct = score_pct(score, total)
    if total and score == total:
        return f"Mükəmməl! {total} sualın hamısına doğru cavab verdiniz. Bu ayın ulduzusunuz!"
    if pct >= 80:
        return f"Əla nəticə! {total} sualın {score}-na doğru cavab verdiniz. Zirvəyə çox yaxınsınız."
    if pct >= 60:
        return f"Yaxşı irəliləyiş! {total} sualın {score}-na doğru cavab verdiniz. Bir az da çalışın."
    return "Hər cəhd bir addımdır. Dərsləri yenidən izləyin və növbəti dəfə daha yüksək nəticə alın!"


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
    award_monthly()
    lessons = Lesson.query.order_by(Lesson.id).all()
    tests = [t for t in Test.query.order_by(Test.id).all() if can_take(t)]
    mine = Attempt.query.filter_by(user_id=g.user.id).order_by(Attempt.created.desc()).all()
    done = {a.test_id: a.id for a in mine}
    prev = datetime.utcnow().replace(day=1) - timedelta(days=1)
    certs = Certificate.query.filter_by(user_id=g.user.id).order_by(Certificate.id.desc()).all()
    cert_rows = [{"id": c.id, "rank": c.rank, "label": c.title or c.month} for c in certs]
    return render_template("index.html", lessons=lessons, tests=tests, my=mine[:10], done=done,
                           board=leaderboard()[:10], winners=month_ranking(prev.strftime("%Y-%m")),
                           last_month_name=f"{MONTHS[prev.month - 1]} {prev.year}", cert_rows=cert_rows)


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
    r = jsonify(src=f"https://www.youtube-nocookie.com/embed/{l.youtube_id}?enablejsapi=1&controls=0&rel=0&modestbranding=1&playsinline=1&iv_load_policy=3&disablekb=1")
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/tests/<int:tid>", methods=["GET", "POST"])
@login_required
def take_test(tid):
    t = db.get_or_404(Test, tid)
    if not can_take(t):
        abort(403)
    prev = Attempt.query.filter_by(user_id=g.user.id, test_id=t.id).first()
    if prev and not g.user.is_admin:
        flash("Bu testi yalnız bir dəfə həll etmək olar. Nəticənizə baxa bilərsiniz.")
        return redirect(url_for("result", aid=prev.id))
    if request.method == "POST":
        if not t.questions:
            flash("Bu testdə hələ sual yoxdur.")
            return redirect(url_for("dashboard"))
        score = sum(1 for q in t.questions if request.form.get(f"q{q.id}", type=int) == q.correct)
        a = Attempt(user_id=g.user.id, test_id=t.id, score=score, total=len(t.questions))
        db.session.add(a)
        db.session.commit()
        pct = score_pct(score, len(t.questions))
        notify(g.user.id, f"«{t.title}» tamamlandı", motivation(score, len(t.questions)),
               "success" if pct >= 80 else "info")
        return redirect(url_for("result", aid=a.id))
    return render_template("test.html", t=t)


@app.route("/results/<int:aid>")
@login_required
def result(aid):
    a = db.get_or_404(Attempt, aid)
    if a.user_id != g.user.id and not g.user.is_admin:
        abort(403)
    return render_template("result.html", a=a, pct=score_pct(a.score, a.total), msg=motivation(a.score, a.total))


# ---------- admin: overview & reports ----------
@app.route("/admin")
@admin_required
def admin():
    stats = dict(users=User.query.count(), lessons=Lesson.query.count(),
                 tests=Test.query.count(), attempts=Attempt.query.count())
    rows = monthly()
    mx = max([r["n"] for r in rows] or [1])
    return render_template("admin/dashboard.html", stats=stats, rows=rows, mx=mx)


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
    return render_template("admin/users.html", users=User.query.order_by(User.id).all())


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
        u.active = bool(f.get("active")) or (u is not None and u.id == g.user.id)
        u.is_admin = bool(f.get("is_admin")) or (u.id == g.user.id)
        if f.get("password"):
            u.pw = generate_password_hash(f["password"])
        db.session.commit()
        flash("Yadda saxlanıldı.")
        return redirect(url_for("users"))
    return render_template("admin/user_form.html", u=u)


@app.route("/admin/users/<int:uid>/delete", methods=["POST"])
@admin_required
def user_delete(uid):
    u = db.get_or_404(User, uid)
    if u.id != g.user.id:
        db.session.execute(test_users.delete().where(test_users.c.user_id == u.id))
        Attempt.query.filter_by(user_id=u.id).delete()
        Certificate.query.filter_by(user_id=u.id).delete()
        Notification.query.filter_by(user_id=u.id).delete()
        db.session.delete(u)
        db.session.commit()
    return redirect(url_for("users"))


# ---------- admin: lessons ----------
@app.route("/admin/lessons")
@admin_required
def lessons_admin():
    return render_template("admin/lessons.html", lessons=Lesson.query.order_by(Lesson.id).all())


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
        if lid is None:
            for u in User.query.filter_by(is_admin=False, active=True).all():
                notify(u.id, "Yeni dərs", f"«{l.title}» dərsi əlavə olundu.", "info")
        flash("Dərs yadda saxlanıldı.")
        return redirect(url_for("lessons_admin"))
    return render_template("admin/lesson_form.html", l=l)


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
    return render_template("admin/tests.html", tests=Test.query.order_by(Test.id.desc()).all())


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
        if tid is None:
            targets = User.query.filter_by(is_admin=False, active=True).all() if t.public else list(t.assigned)
            for u in targets:
                notify(u.id, "Yeni test", f"«{t.title}» testi əlavə olundu.", "info")
        flash(f"Test saxlanıldı: {len(t.questions)} sual.")
        return redirect(url_for("tests_admin"))
    users_list = User.query.filter_by(is_admin=False).order_by(User.name).all()
    return render_template("admin/test_form.html", t=t, qs=list(t.questions), users=users_list)


@app.route("/admin/tests/<int:tid>/delete", methods=["POST"])
@admin_required
def test_delete(tid):
    db.session.delete(db.get_or_404(Test, tid))
    db.session.commit()
    return redirect(url_for("tests_admin"))


FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "fonts")
pdfmetrics.registerFont(TTFont("DV", os.path.join(FONT_DIR, "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DV-B", os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf")))


def notify(uid, title, body="", kind="info"):
    db.session.add(Notification(user_id=uid, title=title, body=body, kind=kind))
    db.session.commit()


def migrate():
    # Köhnə verilənlər bazasına yeni sütunları əlavə edir (artıq varsa səssizcə keçir).
    from sqlalchemy import text
    for sql in ("ALTER TABLE certificates ADD COLUMN kind VARCHAR(20) DEFAULT 'monthly'",
                "ALTER TABLE certificates ADD COLUMN title VARCHAR(200) DEFAULT ''",
                "ALTER TABLE certificates ADD COLUMN note TEXT DEFAULT ''"):
        try:
            with db.engine.begin() as conn:
                conn.execute(text(sql))
        except Exception:
            pass


def make_pdf(c):
    buf = io.BytesIO()
    W, H = landscape(A4)
    cv = canvas.Canvas(buf, pagesize=(W, H))
    cv.setTitle(f"Sertifikat {c.code}")
    cv.setAuthor(TRAINER)
    cv.setFillColor(HexColor("#f0fdfa")); cv.rect(0, 0, W, H, stroke=0, fill=1)
    cv.setFillColor(HexColor("#ccfbf1")); cv.circle(0, H, 230, stroke=0, fill=1)
    cv.setFillColor(HexColor("#99f6e4")); cv.circle(W, 0, 170, stroke=0, fill=1)
    cv.setStrokeColor(HexColor("#0d9488")); cv.setLineWidth(6); cv.rect(28, 28, W - 56, H - 56, stroke=1, fill=0)
    cv.setStrokeColor(HexColor("#5eead4")); cv.setLineWidth(1.2); cv.rect(42, 42, W - 84, H - 84, stroke=1, fill=0)
    cv.setFillColor(HexColor("#0d9488")); cv.setFont("DV-B", 13)
    cv.drawCentredString(W / 2, H - 92, "TƏLİM PLATFORMASI · SERTİFİKAT")
    cv.setFillColor(HexColor("#0f172a")); cv.setFont("DV-B", 38)
    cv.drawCentredString(W / 2, H - 150, c.title or "Sertifikat")
    cv.setFillColor(HexColor("#475569")); cv.setFont("DV", 15)
    cv.drawCentredString(W / 2, H - 186, "Bu sertifikat təqdim olunur")
    cv.setFillColor(HexColor("#0d9488")); cv.setFont("DV-B", 34)
    cv.drawCentredString(W / 2, H - 238, c.user.name)
    if c.kind == "monthly":
        month_name = f"{MONTHS[int(c.month[5:]) - 1]} {c.month[:4]}"
        body = f"{month_name} ayında platformanın {c.rank}-ci yeri üzrə ən yüksək orta nəticəni ({c.avg}%) göstərdiyinə görə."
    else:
        body = c.note or "Təlim platformasındakı əla iştirakınıza və çalışqanlığınıza görə."
    cv.setFillColor(HexColor("#334155")); cv.setFont("DV", 14)
    y = H - 280
    for line in simpleSplit(body, "DV", 14, W - 220):
        cv.drawCentredString(W / 2, y, line)
        y -= 22
    cv.setStrokeColor(HexColor("#94a3b8")); cv.setLineWidth(1)
    cv.line(150, 120, 390, 120); cv.line(W - 390, 120, W - 150, 120)
    cv.setFillColor(HexColor("#0f172a")); cv.setFont("DV-B", 13)
    cv.drawCentredString(270, 100, TRAINER)
    cv.drawCentredString(W - 270, 100, c.created.strftime("%d.%m.%Y"))
    cv.setFillColor(HexColor("#64748b")); cv.setFont("DV", 10)
    cv.drawCentredString(270, 86, "Təlimçi")
    cv.drawCentredString(W - 270, 86, "Verilmə tarixi")
    cv.drawCentredString(W / 2, 62, f"Sertifikat kodu: {c.code}")
    cv.showPage()
    cv.save()
    return buf.getvalue()


@app.route("/certificates/<int:cid>")
@login_required
def certificate(cid):
    c = db.get_or_404(Certificate, cid)
    if c.user_id != g.user.id and not g.user.is_admin:
        abort(403)
    resp = Response(make_pdf(c), mimetype="application/pdf")
    disp = "attachment" if request.args.get("dl") else "inline"
    resp.headers["Content-Disposition"] = f'{disp}; filename="sertifikat-{c.code}.pdf"'
    return resp


@app.route("/admin/certificates", methods=["GET", "POST"])
@admin_required
def admin_certificates():
    if request.method == "POST":
        u = db.session.get(User, request.form.get("user_id", type=int) or 0)
        if not u:
            flash("İstifadəçi seçin.")
            return redirect(url_for("admin_certificates"))
        title = request.form.get("title", "").strip() or "Təşəkkür sertifikatı"
        note = request.form.get("note", "").strip()
        c = Certificate(user_id=u.id, month=datetime.utcnow().strftime("%Y-%m"), rank=0, avg=0,
                        kind="manual", title=title, note=note)
        db.session.add(c)
        db.session.commit()
        notify(u.id, "Yeni sertifikat", f"«{title}» sertifikatı sizə təqdim olundu.", "certificate")
        flash(f"{u.name} istifadəçisinə sertifikat göndərildi.")
        return redirect(url_for("admin_certificates"))
    kind = request.args.get("kind", "all")
    q = Certificate.query.order_by(Certificate.id.desc())
    if kind in ("monthly", "manual"):
        q = q.filter_by(kind=kind)
    users_list = User.query.filter_by(is_admin=False).order_by(User.name).all()
    return render_template("admin/certificates.html", certs=q.limit(200).all(), users=users_list, kind=kind)


@app.route("/api/notifications")
@login_required
def api_notifications():
    rows = Notification.query.filter_by(user_id=g.user.id).order_by(Notification.id.desc()).limit(30).all()
    unread = Notification.query.filter_by(user_id=g.user.id, read=False).count()
    return jsonify(unread=unread, items=[
        {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "read": n.read,
         "time": n.created.strftime("%d.%m %H:%M")} for n in rows])


@app.route("/api/notifications/read", methods=["POST"])
@login_required
def api_notifications_read():
    Notification.query.filter_by(user_id=g.user.id, read=False).update({"read": True})
    db.session.commit()
    return jsonify(ok=True)


with app.app_context():
    db.create_all()
    migrate()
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
