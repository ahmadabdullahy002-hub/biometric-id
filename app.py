import os
import secrets
import sqlite3
from datetime import datetime, date
from functools import wraps
from pathlib import Path

from flask import Flask, render_template, request, redirect, url_for, flash, session, abort, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import qrcode

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "instance" / "ccuk.db"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
QR_DIR = BASE_DIR / "static" / "qrcodes"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
DEPARTMENTS = [
    "Pharmacy",
    "Computer Science",
    "Allied Health",
    "Management and Social Science",
]

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("CCUK_SECRET_KEY", "replace-this-development-secret-key")
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = str(UPLOAD_DIR)

for folder in (DB_PATH.parent, UPLOAD_DIR, QR_DIR):
    folder.mkdir(parents=True, exist_ok=True)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'officer')),
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            reg_number TEXT NOT NULL UNIQUE,
            level TEXT NOT NULL,
            photo_filename TEXT NOT NULL,
            department TEXT NOT NULL,
            programme TEXT NOT NULL,
            phone TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending'
                CHECK(status IN ('Pending', 'Approved', 'Rejected')),
            admin_note TEXT,
            submitted_at TEXT NOT NULL,
            reviewed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS id_cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id INTEGER NOT NULL REFERENCES applications(id),
            qr_token TEXT NOT NULL UNIQUE,
            issued_at TEXT NOT NULL,
            expiry_date TEXT,
            card_status TEXT NOT NULL DEFAULT 'Active'
                CHECK(card_status IN ('Active', 'Revoked', 'Expired')),
            UNIQUE(application_id, qr_token)
        );

        CREATE TABLE IF NOT EXISTS verification_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scanned_value TEXT NOT NULL,
            result TEXT NOT NULL,
            card_id INTEGER REFERENCES id_cards(id),
            officer_id INTEGER REFERENCES users(id),
            verified_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS access_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id INTEGER REFERENCES applications(id),
            card_id INTEGER REFERENCES id_cards(id),
            direction TEXT NOT NULL CHECK(direction IN ('Entry', 'Exit')),
            result TEXT NOT NULL,
            gate_name TEXT NOT NULL DEFAULT 'Main Gate',
            officer_id INTEGER REFERENCES users(id),
            recorded_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sos_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id INTEGER REFERENCES applications(id),
            student_name TEXT NOT NULL,
            reg_number TEXT NOT NULL,
            phone TEXT NOT NULL,
            location TEXT NOT NULL,
            message TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Open' CHECK(status IN ('Open', 'Acknowledged', 'Resolved')),
            created_at TEXT NOT NULL,
            acknowledged_by INTEGER REFERENCES users(id),
            acknowledged_at TEXT
        );
        """)

        # Development bootstrap account. Change these credentials before deployment.
        username = os.environ.get("CCUK_ADMIN_USERNAME", "admin")
        password = os.environ.get("CCUK_ADMIN_PASSWORD", "ChangeMe123!")
        existing = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if not existing:
            db.execute(
                "INSERT INTO users (username, password_hash, full_name, role, created_at) VALUES (?, ?, ?, 'admin', ?)",
                (username, generate_password_hash(password), "CCUK System Administrator", datetime.now().isoformat(timespec="seconds"))
            )


def login_required(role=None):
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return decorator


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def make_qr(token):
    image = qrcode.make(token)
    filename = f"{token}.png"
    image.save(QR_DIR / filename)
    return filename


@app.context_processor
def inject_globals():
    return {"departments": DEPARTMENTS, "current_year": date.today().year}


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        reg_number = request.form.get("reg_number", "").strip().upper()
        level = request.form.get("level", "").strip()
        department = request.form.get("department", "").strip()
        programme = request.form.get("programme", "").strip()
        phone = request.form.get("phone", "").strip()
        photo = request.files.get("photo")

        if not all([full_name, reg_number, level, department, programme, phone, photo]):
            flash("Please complete every field and upload a passport photograph.", "danger")
            return render_template("register.html")

        if department not in DEPARTMENTS:
            flash("Please select a valid department.", "danger")
            return render_template("register.html")

        if level not in {"100", "200", "300", "400", "500", "600"}:
            flash("Please select a valid level.", "danger")
            return render_template("register.html")

        if not allowed_file(photo.filename):
            flash("Photo must be PNG, JPG, JPEG or WEBP.", "danger")
            return render_template("register.html")

        safe_name = secure_filename(photo.filename)
        extension = safe_name.rsplit(".", 1)[1].lower()
        photo_filename = f"{secrets.token_hex(12)}.{extension}"
        photo.save(UPLOAD_DIR / photo_filename)

        try:
            with get_db() as db:
                db.execute("""
                    INSERT INTO applications
                    (full_name, reg_number, level, photo_filename, department, programme, phone, submitted_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (full_name, reg_number, level, photo_filename, department, programme, phone,
                      datetime.now().isoformat(timespec="seconds")))
            flash("Application submitted. Keep your registration number and phone number to check its status.", "success")
            return redirect(url_for("application_status"))
        except sqlite3.IntegrityError:
            (UPLOAD_DIR / photo_filename).unlink(missing_ok=True)
            flash("That registration number already has an application. Please contact the university administrator.", "danger")

    return render_template("register.html")


@app.route("/application-status", methods=["GET", "POST"])
def application_status():
    application = None
    if request.method == "POST":
        reg_number = request.form.get("reg_number", "").strip().upper()
        phone = request.form.get("phone", "").strip()
        with get_db() as db:
            application = db.execute("""
                SELECT full_name, reg_number, status, admin_note, submitted_at
                FROM applications WHERE reg_number = ? AND phone = ?
            """, (reg_number, phone)).fetchone()
        if not application:
            flash("No matching application was found. Check the details and try again.", "danger")
    return render_template("application_status.html", application=application)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE username = ? AND active = 1", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            session.permanent = True
            return redirect(url_for("admin_dashboard" if user["role"] == "admin" else "scanner"))
        flash("Incorrect username or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("home"))


@app.route("/admin")
@login_required("admin")
def admin_dashboard():
    with get_db() as db:
        stats = {
            "pending": db.execute("SELECT COUNT(*) FROM applications WHERE status='Pending'").fetchone()[0],
            "approved": db.execute("SELECT COUNT(*) FROM applications WHERE status='Approved'").fetchone()[0],
            "rejected": db.execute("SELECT COUNT(*) FROM applications WHERE status='Rejected'").fetchone()[0],
            "cards": db.execute("SELECT COUNT(*) FROM id_cards WHERE card_status='Active'").fetchone()[0],
        }
        recent = db.execute("SELECT * FROM applications ORDER BY submitted_at DESC LIMIT 8").fetchall()
    return render_template("admin_dashboard.html", stats=stats, recent=recent)


@app.route("/admin/applications")
@login_required("admin")
def applications():
    status = request.args.get("status", "All")
    with get_db() as db:
        if status in {"Pending", "Approved", "Rejected"}:
            rows = db.execute("SELECT * FROM applications WHERE status=? ORDER BY submitted_at DESC", (status,)).fetchall()
        else:
            rows = db.execute("SELECT * FROM applications ORDER BY submitted_at DESC").fetchall()
    return render_template("applications.html", applications=rows, selected_status=status)


@app.route("/admin/application/<int:application_id>", methods=["GET", "POST"])
@login_required("admin")
def review_application(application_id):
    with get_db() as db:
        application = db.execute("SELECT * FROM applications WHERE id=?", (application_id,)).fetchone()
        if not application:
            abort(404)

        if request.method == "POST":
            action = request.form.get("action")
            note = request.form.get("admin_note", "").strip()
            if action not in {"approve", "reject"}:
                abort(400)

            new_status = "Approved" if action == "approve" else "Rejected"
            db.execute("UPDATE applications SET status=?, admin_note=?, reviewed_at=? WHERE id=?",
                       (new_status, note, datetime.now().isoformat(timespec="seconds"), application_id))

            if action == "approve":
                existing = db.execute("SELECT id FROM id_cards WHERE application_id=? AND card_status='Active'",
                                       (application_id,)).fetchone()
                if not existing:
                    token = secrets.token_urlsafe(32)
                    make_qr(token)
                    db.execute("INSERT INTO id_cards (application_id, qr_token, issued_at) VALUES (?, ?, ?)",
                               (application_id, token, datetime.now().isoformat(timespec="seconds")))
            flash(f"Application {new_status.lower()} successfully.", "success")
            return redirect(url_for("applications"))

    with get_db() as db:
        card = db.execute("SELECT * FROM id_cards WHERE application_id=? AND card_status='Active' ORDER BY id DESC LIMIT 1",
                          (application_id,)).fetchone()
    return render_template("review_application.html", application=application, card=card)


@app.route("/admin/card/<int:application_id>")
@login_required("admin")
def admin_card(application_id):
    with get_db() as db:
        application = db.execute("SELECT * FROM applications WHERE id=? AND status='Approved'", (application_id,)).fetchone()
        card = db.execute("SELECT * FROM id_cards WHERE application_id=? AND card_status='Active' ORDER BY id DESC LIMIT 1",
                          (application_id,)).fetchone()
    if not application or not card:
        abort(404)
    return render_template("id_card.html", application=application, card=card, admin_view=True)


@app.route("/admin/card/<int:card_id>/revoke", methods=["POST"])
@login_required("admin")
def revoke_card(card_id):
    with get_db() as db:
        db.execute("UPDATE id_cards SET card_status='Revoked' WHERE id=?", (card_id,))
    flash("Card revoked. Its QR token will no longer verify as valid.", "success")
    return redirect(url_for("applications", status="Approved"))


@app.route("/admin/logs")
@login_required("admin")
def logs():
    with get_db() as db:
        rows = db.execute("""
            SELECT verification_logs.*, users.full_name AS officer_name
            FROM verification_logs LEFT JOIN users ON users.id=verification_logs.officer_id
            ORDER BY verified_at DESC LIMIT 200
        """).fetchall()
    return render_template("logs.html", logs=rows)


@app.route("/scanner")
@login_required()
def scanner():
    if session.get("role") not in {"admin", "officer"}:
        abort(403)
    return render_template("scanner.html")


@app.route("/verify", methods=["POST"])
@login_required()
def verify():
    if session.get("role") not in {"admin", "officer"}:
        abort(403)
    token = request.form.get("token", "").strip()
    direction = request.form.get("direction", "Entry")
    gate_name = request.form.get("gate_name", "Main Gate").strip() or "Main Gate"
    if direction not in {"Entry", "Exit"}:
        abort(400)
    if not token:
        flash("No QR token was received.", "danger")
        return redirect(url_for("scanner"))

    with get_db() as db:
        row = db.execute("""
            SELECT id_cards.*, applications.full_name, applications.reg_number,
                   applications.level, applications.department, applications.programme,
                   applications.photo_filename, applications.status AS student_status
            FROM id_cards JOIN applications ON applications.id=id_cards.application_id
            WHERE id_cards.qr_token=?
        """, (token,)).fetchone()

        result = "Invalid"
        if row:
            if row["card_status"] != "Active":
                result = "Invalid"
            elif row["student_status"] != "Approved":
                result = "Inactive"
            elif row["expiry_date"] and row["expiry_date"] < date.today().isoformat():
                result = "Expired"
            else:
                result = "Valid"

        verified_at = datetime.now().isoformat(timespec="seconds")
        db.execute("""
            INSERT INTO verification_logs (scanned_value, result, card_id, officer_id, verified_at)
            VALUES (?, ?, ?, ?, ?)
        """, (token[:255], result, row["id"] if row else None, session["user_id"], verified_at))
        if result == "Valid" and row:
            db.execute("""
                INSERT INTO access_logs
                (application_id, card_id, direction, result, gate_name, officer_id, recorded_at)
                VALUES (?, ?, ?, 'Valid', ?, ?, ?)
            """, (row["application_id"], row["id"], direction, gate_name, session["user_id"], verified_at))

    return render_template("verification_result.html", result=result, student=row,
                           direction=direction, gate_name=gate_name)


@app.route("/admin/access-logs")
@login_required("admin")
def access_logs():
    with get_db() as db:
        rows = db.execute("""SELECT access_logs.*, applications.full_name, applications.reg_number,
            users.full_name AS officer_name FROM access_logs
            LEFT JOIN applications ON applications.id=access_logs.application_id
            LEFT JOIN users ON users.id=access_logs.officer_id
            ORDER BY recorded_at DESC LIMIT 300""").fetchall()
    return render_template("access_logs.html", logs=rows)

@app.route("/sos", methods=["GET", "POST"])
def sos():
    if request.method == "POST":
        reg=request.form.get("reg_number", "").strip().upper(); phone=request.form.get("phone", "").strip()
        location=request.form.get("location", "").strip(); message=request.form.get("message", "").strip()
        if not all([reg, phone, location, message]):
            flash("Complete all SOS fields.", "danger"); return render_template("sos.html")
        with get_db() as db:
            student=db.execute("SELECT id, full_name, reg_number, phone FROM applications WHERE reg_number=? AND phone=? AND status='Approved'", (reg,phone)).fetchone()
            if not student:
                flash("Details did not match an approved student record. Contact campus security directly if urgent.", "danger")
                return render_template("sos.html")
            db.execute("INSERT INTO sos_alerts (application_id,student_name,reg_number,phone,location,message,created_at) VALUES (?,?,?,?,?,?,?)",
                (student['id'],student['full_name'],student['reg_number'],student['phone'],location,message,datetime.now().isoformat(timespec='seconds')))
        flash("SOS alert sent to the campus security dashboard. For immediate danger, contact campus security or emergency services directly too.", "success")
        return redirect(url_for("sos"))
    return render_template("sos.html")

@app.route("/admin/sos")
@login_required("admin")
def sos_alerts():
    with get_db() as db:
        rows=db.execute("SELECT sos_alerts.*, users.full_name AS admin_name FROM sos_alerts LEFT JOIN users ON users.id=sos_alerts.acknowledged_by ORDER BY created_at DESC LIMIT 300").fetchall()
    return render_template("sos_alerts.html", alerts=rows)

@app.route("/admin/sos/<int:alert_id>/status", methods=["POST"])
@login_required("admin")
def update_sos_status(alert_id):
    status=request.form.get("status")
    if status not in {"Acknowledged", "Resolved"}: abort(400)
    with get_db() as db:
        db.execute("UPDATE sos_alerts SET status=?, acknowledged_by=?, acknowledged_at=? WHERE id=?", (status,session['user_id'],datetime.now().isoformat(timespec='seconds'),alert_id))
    flash(f"SOS alert marked {status.lower()}.", "success")
    return redirect(url_for("sos_alerts"))

@app.route("/static/uploads/<path:filename>")
def uploaded_photo(filename):
    return send_from_directory(UPLOAD_DIR, filename)


@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", code=403, message="You do not have permission to access this page."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, message="The page or record could not be found."), 404


@app.errorhandler(413)
def too_large(_error):
    flash("The uploaded file is too large. Maximum size is 4 MB.", "danger")
    return redirect(url_for("register"))


init_db()

if __name__ == "__main__":
    app.run(debug=True)
