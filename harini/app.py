from flask import Flask, render_template, request, redirect, session, flash
import pickle
import numpy as np
import sqlite3
import os

app = Flask(__name__)
app.secret_key = "nexabank_secret_2024"

def init_db():
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        email TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS admins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        gender TEXT,
        married TEXT,
        dependents TEXT,
        education TEXT,
        self_employed TEXT,
        applicant_income INTEGER,
        coapplicant_income INTEGER,
        loan_amount INTEGER,
        loan_term INTEGER,
        credit_history INTEGER,
        property_area TEXT,
        loan_purpose TEXT,
        ml_prediction TEXT DEFAULT 'Pending',
        status TEXT DEFAULT 'Pending',
        applied_date TEXT DEFAULT (datetime('now','localtime'))
    )""")
    try:
        c.execute("INSERT INTO admins (username, password) VALUES (?, ?)", ("admin", "admin123"))
    except:
        pass
    conn.commit()
    conn.close()

init_db()

try:
    model = pickle.load(open("loan_model.pkl", "rb"))
    scaler = pickle.load(open("scaler.pkl", "rb"))
    MODEL_LOADED = True
    print("Model loaded OK")
except Exception as e:
    model = None
    scaler = None
    MODEL_LOADED = False
    print(f"Model not loaded: {e}")

def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn

# ✅ FIX: Convert sqlite3.Row objects to plain dicts for JSON serialization
def rows_to_list(rows):
    return [dict(row) for row in rows]

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        email = request.form.get("email", "").strip()
        conn = get_db()
        try:
            conn.execute("INSERT INTO users (username, password, email) VALUES (?, ?, ?)", (username, password, email))
            conn.commit()
            flash("Account created! Please login.", "success")
            return redirect("/login")
        except:
            flash("Username already exists!", "error")
        finally:
            conn.close()
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if "user" in session:
        return redirect("/user_dashboard")
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username=? AND password=?", (username, password)).fetchone()
        conn.close()
        if user:
            session["user"] = username
            return redirect("/user_dashboard")
        flash("Invalid username or password!", "error")
    return render_template("login.html")

@app.route("/user_dashboard")
def user_dashboard():
    if "user" not in session:
        return redirect("/login")
    conn = get_db()
    raw = conn.execute("SELECT * FROM applications WHERE username=? ORDER BY id DESC", (session["user"],)).fetchall()
    conn.close()
    # ✅ Convert Row to dict so tojson works in template
    apps = rows_to_list(raw)
    return render_template("user_dashboard.html", username=session["user"], applications=apps)

@app.route("/apply", methods=["GET", "POST"])
def apply():
    if "user" not in session:
        return redirect("/login")
    if request.method == "POST":
        try:
            gender         = request.form.get("gender", "Male")
            married        = request.form.get("married", "No")
            dependents     = request.form.get("dependents", "0")
            education      = request.form.get("education", "Graduate")
            self_employed  = request.form.get("self_employed", "No")
            app_income     = int(request.form.get("applicant_income", 0))
            coapp_income   = int(request.form.get("coapplicant_income", 0))
            loan_amount    = int(request.form.get("loan_amount", 0))
            loan_term      = int(request.form.get("loan_term", 360))
            credit_history = int(request.form.get("credit_history", 1))
            property_area  = request.form.get("property_area", "Urban")
            loan_purpose   = request.form.get("loan_purpose", "Personal")

            ml_result = "Pending"
            if MODEL_LOADED:
                gender_enc     = 1 if gender == "Male" else 0
                married_enc    = 1 if married == "Yes" else 0
                dep_map        = {"0": 0, "1": 1, "2": 2, "3+": 3}
                dependents_enc = dep_map.get(dependents, 0)
                education_enc  = 0 if education == "Graduate" else 1
                self_emp_enc   = 1 if self_employed == "Yes" else 0
                prop_map       = {"Rural": 0, "Semiurban": 1, "Urban": 2}
                property_enc   = prop_map.get(property_area, 2)

                features = np.array([[gender_enc, married_enc, dependents_enc, education_enc,
                                      self_emp_enc, app_income, coapp_income, loan_amount,
                                      loan_term, credit_history, property_enc]])
                features_sc = scaler.transform(features)
                pred = model.predict(features_sc)[0]
                ml_result = "Approved" if pred == 1 else "Rejected"

            # Bank status = ML prediction result directly
            bank_status = ml_result  # "Approved" or "Rejected" automatically

            conn = get_db()
            conn.execute("""INSERT INTO applications
                (username, gender, married, dependents, education, self_employed,
                 applicant_income, coapplicant_income, loan_amount, loan_term,
                 credit_history, property_area, loan_purpose, ml_prediction, status)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (session["user"], gender, married, dependents, education, self_employed,
                 app_income, coapp_income, loan_amount, loan_term,
                 credit_history, property_area, loan_purpose, ml_result, bank_status))
            conn.commit()
            conn.close()
            flash(f"Application submitted! ML Prediction: {ml_result}", "success")
            return redirect("/user_dashboard")
        except Exception as e:
            flash(f"Error: {str(e)}", "error")
    return render_template("apply.html", username=session["user"])

@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect("/login")

@app.route("/admin_login", methods=["GET", "POST"])
def admin_login():
    if "admin" in session:
        return redirect("/admin_dashboard")
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        conn = get_db()
        admin = conn.execute("SELECT * FROM admins WHERE username=? AND password=?", (username, password)).fetchone()
        conn.close()
        if admin:
            session["admin"] = username
            return redirect("/admin_dashboard")
        flash("Invalid admin credentials!", "error")
    return render_template("admin_login.html")

@app.route("/admin_dashboard")
def admin_dashboard():
    if "admin" not in session:
        return redirect("/admin_login")
    conn = get_db()
    raw = conn.execute("SELECT * FROM applications ORDER BY id DESC").fetchall()
    conn.close()
    # ✅ Convert Row to dict so tojson works in template
    apps = rows_to_list(raw)
    total    = len(apps)
    approved = sum(1 for a in apps if a["status"] == "Approved")
    rejected = sum(1 for a in apps if a["status"] == "Rejected")
    pending  = sum(1 for a in apps if a["status"] == "Pending")
    stats = {"total": total, "approved": approved, "rejected": rejected, "pending": pending}
    return render_template("admin_dashboard.html", applications=apps, stats=stats, model_loaded=MODEL_LOADED)

@app.route("/approve/<int:app_id>")
def approve(app_id):
    if "admin" not in session:
        return redirect("/admin_login")
    conn = get_db()
    conn.execute("UPDATE applications SET status='Approved' WHERE id=?", (app_id,))
    conn.commit()
    conn.close()
    flash("Application Approved!", "success")
    return redirect("/admin_dashboard")

@app.route("/reject/<int:app_id>")
def reject(app_id):
    if "admin" not in session:
        return redirect("/admin_login")
    conn = get_db()
    conn.execute("UPDATE applications SET status='Rejected' WHERE id=?", (app_id,))
    conn.commit()
    conn.close()
    flash("Application Rejected!", "error")
    return redirect("/admin_dashboard")

@app.route("/admin_logout")
def admin_logout():
    session.pop("admin", None)
    return redirect("/admin_login")

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)