
import os
import sqlite3
from functools import wraps
from flask import (
    Flask, render_template, request, jsonify,
    session, redirect, url_for, abort, send_file
)
from werkzeug.security import check_password_hash, generate_password_hash
import qrcode
from io import BytesIO

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")

DB = "college_fund.db"
COORDINATOR_PASSWORD = os.environ.get("COORDINATOR_PASSWORD", "coord123")

def connect():
    db = sqlite3.connect(os.path.join(os.path.dirname(os.path.abspath(__file__)), DB))
    db.row_factory = sqlite3.Row
    return db

def init_db():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            roll TEXT UNIQUE NOT NULL,
            department TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            fee REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            event_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            paid_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(student_id, event_id),
            FOREIGN KEY(student_id) REFERENCES students(id),
            FOREIGN KEY(event_id) REFERENCES events(id)
        );

        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            message TEXT NOT NULL,
            sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        if db.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0:
            db.executemany(
                "INSERT INTO students(name, roll, department) VALUES(?,?,?)",
                [
                    ("Aarav Kumar", "CS001", "CSE"),
                    ("Diya Sharma", "CS002", "CSE"),
                    ("Rohan Patel", "CS003", "CSE"),
                    ("Meera Nair", "EC001", "ECE"),
                    ("Kabir Singh", "EC002", "ECE"),
                    ("Ananya Rao", "ME001", "MECH"),
                    ("Rahul Das", "IT001", "IT"),
                ]
            )

        if db.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0:
            db.executemany(
                "INSERT INTO events(name, fee) VALUES(?,?)",
                [
                    ("College Cultural Fest", 500),
                    ("Technical Symposium", 300),
                    ("Sports Day", 200),
                ]
            )

def coordinator_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("coordinator"):
            return jsonify({"error": "Coordinator login required"}), 401
        return fn(*args, **kwargs)
    return wrapper

@app.route("/")
def home():
    return render_template("index.html")

@app.get("/api/departments")
def departments():
    with connect() as db:
        rows = db.execute(
            "SELECT DISTINCT department FROM students ORDER BY department"
        ).fetchall()
    return jsonify([r["department"] for r in rows])

@app.get("/api/events")
def events():
    with connect() as db:
        rows = db.execute("SELECT * FROM events ORDER BY id").fetchall()
    return jsonify([dict(r) for r in rows])

@app.post("/api/coordinator-login")
def coordinator_login():
    password = request.json.get("password", "")
    if password == COORDINATOR_PASSWORD:
        session["coordinator"] = True
        return jsonify({"success": True})
    return jsonify({"error": "Incorrect coordinator password"}), 401

@app.post("/api/coordinator-logout")
def coordinator_logout():
    session.pop("coordinator", None)
    return jsonify({"success": True})

@app.get("/api/dashboard")
@coordinator_required
def dashboard_data():
    event_id = request.args.get("event_id", type=int)

    with connect() as db:
        event_rows = db.execute("SELECT * FROM events ORDER BY id").fetchall()

        if not event_id and event_rows:
            event_id = event_rows[0]["id"]

        students = db.execute("""
            SELECT s.id, s.name, s.roll, s.department,
                   p.amount, p.paid_at
            FROM students s
            LEFT JOIN payments p
              ON p.student_id = s.id AND p.event_id = ?
            ORDER BY s.department, s.roll
        """, (event_id,)).fetchall()

        collected = db.execute("""
            SELECT COALESCE(SUM(amount), 0)
            FROM payments WHERE event_id = ?
        """, (event_id,)).fetchone()[0]

        total = len(students)
        paid = sum(1 for s in students if s["amount"] is not None)
        unpaid = total - paid
        percentage = round((paid / total) * 100, 1) if total else 0

        event = db.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()

    return jsonify({
        "event": dict(event) if event else None,
        "events": [dict(e) for e in event_rows],
        "students": [
            {
                "id": s["id"],
                "name": s["name"],
                "roll": s["roll"],
                "department": s["department"],
                "amount": s["amount"],
                "paid": s["amount"] is not None
            } for s in students
        ],
        "total": total,
        "paid": paid,
        "unpaid": unpaid,
        "percentage": percentage,
        "collected": collected
    })

@app.post("/api/reminder")
@coordinator_required
def send_reminder():
    data = request.json
    student_id = data.get("student_id")
    message = data.get("message", "").strip()

    if not message:
        return jsonify({"error": "Please enter a message"}), 400

    with connect() as db:
        student = db.execute(
            "SELECT id FROM students WHERE id = ?", (student_id,)
        ).fetchone()

        if not student:
            return jsonify({"error": "Student not found"}), 404

        db.execute(
            "INSERT INTO reminders(student_id, message) VALUES(?,?)",
            (student_id, message)
        )

    return jsonify({
        "success": True,
        "message": "Reminder saved in the system"
    })

@app.get("/api/student")
def find_student():
    roll = request.args.get("roll", "").strip().upper()
    department = request.args.get("department", "")
    event_id = request.args.get("event_id", type=int)

    with connect() as db:
        student = db.execute("""
            SELECT * FROM students
            WHERE roll = ? AND department = ?
        """, (roll, department)).fetchone()

        if not student:
            return jsonify({"error": "Student not found in this department"}), 404

        payment = db.execute("""
            SELECT * FROM payments
            WHERE student_id = ? AND event_id = ?
        """, (student["id"], event_id)).fetchone()

        event = db.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()

    if not event:
        return jsonify({"error": "Please select a valid event"}), 404

    return jsonify({
        "id": student["id"],
        "name": student["name"],
        "roll": student["roll"],
        "department": student["department"],
        "event": event["name"],
        "fee": event["fee"],
        "paid": payment is not None
    })

@app.post("/api/pay")
def pay():
    data = request.json
    student_id = data.get("student_id")
    event_id = data.get("event_id")

    with connect() as db:
        student = db.execute(
            "SELECT * FROM students WHERE id = ?", (student_id,)
        ).fetchone()
        event = db.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()

        if not student or not event:
            return jsonify({"error": "Invalid student or event"}), 404

        existing = db.execute("""
            SELECT id FROM payments
            WHERE student_id = ? AND event_id = ?
        """, (student_id, event_id)).fetchone()

        if existing:
            return jsonify({"error": "This student has already paid"}), 400

        db.execute("""
            INSERT INTO payments(student_id, event_id, amount)
            VALUES(?,?,?)
        """, (student_id, event_id, event["fee"]))

    return jsonify({
        "success": True,
        "message": "Payment successful! Status is now PAID."
    })

@app.get("/qr/<roll>")
def student_qr(roll):
    with connect() as db:
        student = db.execute(
            "SELECT * FROM students WHERE roll = ?", (roll,)
        ).fetchone()

    if not student:
        abort(404)

    image = qrcode.make(student["roll"])
    output = BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    return send_file(output, mimetype="image/png")

init_db()

if __name__ == "__main__":
    app.run(debug=True)
