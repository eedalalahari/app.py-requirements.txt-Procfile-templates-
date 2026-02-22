import sqlite3
import re
from collections import Counter
from flask import Flask, render_template, request, redirect, url_for, session, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from io import BytesIO

app = Flask(__name__)
app.secret_key = "secretkey123"

# ---------------- DATABASE ----------------
def init_db():
    conn = sqlite3.connect("app.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE,
            password TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_email TEXT,
            user_text TEXT,
            ai_response TEXT
        )
    """)

    conn.commit()
    conn.close()

init_db()

# ---------------- SUMMARIZER ----------------
def summarize_text(text, length="medium"):
    sentences = re.split(r'(?<=[.!?]) +', text)
    words = re.findall(r'\w+', text.lower())

    stop_words = {"the","is","in","and","to","of","a","that","it","on","for","as"}
    filtered = [w for w in words if w not in stop_words]

    freq = Counter(filtered)
    scores = {}

    for sentence in sentences:
        for word in freq:
            if word in sentence.lower():
                scores[sentence] = scores.get(sentence, 0) + freq[word]

    if not scores:
        return text[:150]

    if length == "short":
        count = 1
    elif length == "long":
        count = 4
    else:
        count = 2

    best = sorted(scores, key=scores.get, reverse=True)[:count]
    return " ".join(best)

# ---------------- ROUTES ----------------

@app.route("/")
def home():
    return redirect(url_for("login"))

@app.route("/login", methods=["GET","POST"])
def login():
    error = ""

    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = sqlite3.connect("app.db")
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM users WHERE email=?", (email,))
        user = cursor.fetchone()

        if user:
            if check_password_hash(user[2], password):
                session["user"] = email
                return redirect(url_for("dashboard"))
            else:
                error = "Wrong Password"
        else:
            hashed = generate_password_hash(password)
            cursor.execute("INSERT INTO users (email,password) VALUES (?,?)",(email,hashed))
            conn.commit()
            session["user"] = email
            return redirect(url_for("dashboard"))

        conn.close()

    return render_template("login.html", error=error)

@app.route("/dashboard", methods=["GET","POST"])
def dashboard():
    if "user" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("app.db")
    cursor = conn.cursor()

    if request.method == "POST":
        text = request.form.get("text","")
        length = request.form.get("length","medium")
        file = request.files.get("file")

        if file and file.filename.endswith(".txt"):
            text = file.read().decode("utf-8")

        if text:
            summary = summarize_text(text, length)
            cursor.execute("INSERT INTO chats (user_email,user_text,ai_response) VALUES (?,?,?)",
                           (session["user"], text, summary))
            conn.commit()

    cursor.execute("SELECT id,user_text,ai_response FROM chats WHERE user_email=? ORDER BY id DESC",
                   (session["user"],))
    chats = cursor.fetchall()

    conn.close()
    return render_template("dashboard.html", chats=chats, user=session["user"])

# ✅ CLEAR CHAT ROUTE (IMPORTANT)
@app.route("/clear_chat")
def clear_chat():
    if "user" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("app.db")
    cursor = conn.cursor()
    cursor.execute("DELETE FROM chats WHERE user_email=?", (session["user"],))
    conn.commit()
    conn.close()

    return redirect(url_for("dashboard"))

@app.route("/download/<int:chat_id>")
def download(chat_id):
    conn = sqlite3.connect("app.db")
    cursor = conn.cursor()
    cursor.execute("SELECT ai_response FROM chats WHERE id=?", (chat_id,))
    result = cursor.fetchone()
    conn.close()

    if not result:
        return "No Data"

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer)
    elements = []
    styles = getSampleStyleSheet()

    elements.append(Paragraph("Automatic Text Summary", styles["Heading1"]))
    elements.append(Spacer(1,0.5*inch))
    elements.append(Paragraph(result[0], styles["Normal"]))

    doc.build(elements)
    buffer.seek(0)

    return send_file(buffer, as_attachment=True,
                     download_name="summary.pdf",
                     mimetype="application/pdf")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

if __name__ == "__main__":
    app.run(debug=True)