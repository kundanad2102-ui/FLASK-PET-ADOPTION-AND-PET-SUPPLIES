from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_file
import mysql.connector
import random
import smtplib
import bcrypt
from email.message import EmailMessage
import os
from werkzeug.utils import secure_filename
import razorpay
import hmac
import hashlib
from xhtml2pdf import pisa
from io import BytesIO


app = Flask(__name__)
app.secret_key = "your_secret_key"

RAZORPAY_KEY_ID = "rzp_test_T92SnQWMbz3gER"
RAZORPAY_KEY_SECRET = "12iu0RuAafF5MD7zBfKlSOZK"

client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.config["UPLOAD_FOLDER"] = os.path.join(BASE_DIR, "static", "images")
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}


# ---------------- DATABASE CONNECTION ---------------- #
conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="root",
    database="pet_adoption_supplies"
)

cursor = conn.cursor(buffered=True)


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


# ---------------- GENERATING OTP ---------------- #
def send_otp(email, otp):
    sender_email = "kundanad2102@gmail.com"
    sender_pass = "qxxe cihp iitm bcmm"

    msg = EmailMessage()
    msg["Subject"] = "Admin Registration OTP"
    msg["From"] = sender_email
    msg["To"] = email

    msg.set_content(f"""
Hello Admin,

Your OTP for Admin Registration is: {otp}

Please do not share this OTP with anyone.

Regards,
Pet Adoption & Supplies Team
""")

    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(sender_email, sender_pass)
        server.send_message(msg)


@app.route("/")
def home():
    return redirect("/user_login")


# ---------------- ADMIN SIGNUP ---------------- #
@app.route("/admin_signup", methods=["GET", "POST"])
def admin_signup():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]

        cursor.execute("SELECT * FROM admin WHERE email=%s", (email,))
        if cursor.fetchone():
            flash("Email already registered")
            return redirect("/admin_signup")

        otp = random.randint(1000, 9999)
        session["otp"] = otp
        session["name"] = name
        session["email"] = email
        session["password"] = password

        send_otp(email, otp)
        flash("OTP sent successfully")
        return redirect("/verify_otp")

    return render_template("admin_signup.html")


# ---------------- VERIFY OTP ---------------- #
@app.route("/verify_otp", methods=["GET", "POST"])
def verify_otp():
    if request.method == "POST":
        entered_otp = request.form["otp"]

        if int(entered_otp) == session.get("otp"):
            name = session.get("name")
            email = session.get("email")
            password = session.get("password")

            hashed_password = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())

            cursor.execute(
                "INSERT INTO admin (name, email, password) VALUES (%s, %s, %s)",
                (name, email, hashed_password.decode("utf-8"))
            )
            conn.commit()

            session.pop("otp", None)
            session.pop("name", None)
            session.pop("email", None)
            session.pop("password", None)

            flash("Registration successful")
            return redirect("/admin_login")

        flash("Invalid OTP")

    return render_template("verify_otp.html")


# ---------------- ADMIN LOGIN ---------------- #
@app.route("/admin_login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        cursor.execute("SELECT * FROM admin WHERE email=%s", (email,))
        admin = cursor.fetchone()

        if admin:
            stored_password = admin[3]
            if isinstance(stored_password, str):
                stored_password = stored_password.encode("utf-8")

            if bcrypt.checkpw(password.encode("utf-8"), stored_password):
                session["admin_id"] = admin[0]
                session["admin_name"] = admin[1]
                session["admin_email"] = admin[2]

                flash("Logged in successfully")
                return redirect("/admin_dashboard")

            flash("Invalid password")
        else:
            flash("Email not registered")

    return render_template("admin_login.html")


# ---------------- ADMIN DASHBOARD ---------------- #
@app.route("/admin_dashboard")
def admin_dashboard():
    if "admin_id" not in session:
        flash("Please login first")
        return redirect("/admin_login")

    return render_template(
        "admin_dashboard.html",
        admin_name=session["admin_name"],
        admin_email=session["admin_email"]
    )


# ---------------- ADMIN PROFILE ---------------- #
@app.route("/admin_profile", methods=["GET", "POST"])
def admin_profile():
    if "admin_id" not in session:
        flash("Please login first")
        return redirect("/admin_login")

    admin_id = session["admin_id"]
    cursor.execute("SELECT * FROM admin WHERE id=%s", (admin_id,))
    admin = cursor.fetchone()

    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        image = request.files.get("image")

        filename = admin[4] if admin and len(admin) > 4 and admin[4] else ""

        if image and image.filename != "" and allowed_file(image.filename):
            filename = secure_filename(image.filename)
            image.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        cursor.execute(
            """
            UPDATE admin
            SET name=%s, email=%s, image=%s
            WHERE id=%s
            """,
            (name, email, filename, admin_id)
        )
        conn.commit()

        session["admin_email"] = email
        session["admin_name"] = name

        flash("Admin profile updated successfully")
        return redirect("/admin_profile")

    return render_template("admin_profile.html", admin=admin)


# ---------------- ADMIN LOGOUT ---------------- #
@app.route("/logout")
def logout():
    session.pop("admin_id", None)
    session.pop("admin_name", None)
    session.pop("admin_email", None)
    flash("Logged out successfully")
    return redirect("/admin_login")


# ---------------- ADD PRODUCT ---------------- #
@app.route("/add_item", methods=["GET", "POST"])
def add_item():
    if "admin_id" not in session:
        flash("Please login first")
        return redirect("/admin_login")

    if request.method == "POST":
        product_name = request.form["product_name"]
        brand_name = request.form["brand_name"]
        model_number = request.form["model_number"]
        description = request.form["description"]
        price = request.form["price"]
        image = request.files.get("image")

        filename = ""

        if image and image.filename != "" and allowed_file(image.filename):
            filename = secure_filename(image.filename)
            image.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        cursor.execute(
            """
            INSERT INTO products
            (product_name, brand_name, model_number, description, price, image)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (product_name, brand_name, model_number, description, price, filename)
        )
        conn.commit()

        flash("Item added successfully")
        return redirect("/add_item")

    return render_template("add_item.html")


# ---------------- ITEM LISTING ---------------- #
@app.route("/item_listing", methods=["GET", "POST"])
def item_listing():
    if "admin_id" not in session:
        flash("Please login first")
        return redirect("/admin_login")

    keyword = ""

    if request.method == "POST":
        keyword = request.form["keyword"]
        search_value = "%" + keyword + "%"
        cursor.execute(
            """
            SELECT id, product_name, brand_name, model_number, description, price, image
            FROM products
            WHERE product_name LIKE %s
               OR brand_name LIKE %s
               OR model_number LIKE %s
               OR description LIKE %s
            """,
            (search_value, search_value, search_value, search_value)
        )
    else:
        cursor.execute(
            """
            SELECT id, product_name, brand_name, model_number, description, price, image
            FROM products
            """
        )

    products = cursor.fetchall()
    return render_template("item_listing.html", products=products, keyword=keyword)


# ---------------- ADMIN VIEW ITEM ---------------- #
@app.route("/view_item/<int:product_id>")
def view_item(product_id):
    if "admin_id" not in session:
        flash("Please login first")
        return redirect("/admin_login")

    cursor.execute(
        """
        SELECT id, product_name, brand_name, model_number, description, price, image
        FROM products
        WHERE id=%s
        """,
        (product_id,)
    )
    product = cursor.fetchone()

    if not product:
        flash("Product not found")
        return redirect("/item_listing")

    return render_template("view_item.html", product=product)


# ---------------- UPDATE ITEM ---------------- #
@app.route("/update_item/<int:product_id>", methods=["GET", "POST"])
def update_item(product_id):
    if "admin_id" not in session:
        flash("Please login first")
        return redirect("/admin_login")

    cursor.execute(
        """
        SELECT id, product_name, brand_name, model_number, description, price, image
        FROM products
        WHERE id=%s
        """,
        (product_id,)
    )
    product = cursor.fetchone()

    if not product:
        flash("Product not found")
        return redirect("/item_listing")

    if request.method == "POST":
        product_name = request.form["product_name"]
        brand_name = request.form["brand_name"]
        model_number = request.form["model_number"]
        description = request.form["description"]
        price = request.form["price"]
        image = request.files.get("image")

        filename = product[6] if product[6] else ""

        if image and image.filename != "" and allowed_file(image.filename):
            filename = secure_filename(image.filename)
            image.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        cursor.execute(
            """
            UPDATE products
            SET product_name=%s,
                brand_name=%s,
                model_number=%s,
                description=%s,
                price=%s,
                image=%s
            WHERE id=%s
            """,
            (product_name, brand_name, model_number, description, price, filename, product_id)
        )
        conn.commit()

        flash("Product updated successfully")
        return redirect("/item_listing")

    return render_template("update_item.html", product=product)


# ---------------- DELETE ITEM ---------------- #
@app.route("/delete_item/<int:product_id>")
def delete_item(product_id):
    if "admin_id" not in session:
        flash("Please login first")
        return redirect("/admin_login")

    cursor.execute("DELETE FROM products WHERE id=%s", (product_id,))
    conn.commit()

    flash("Product deleted successfully")
    return redirect("/item_listing")


# ---------------- USER SIGNUP ---------------- #
@app.route("/user_signup", methods=["GET", "POST"])
def user_signup():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]

        cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
        if cursor.fetchone():
            flash("Email already registered")
            return redirect("/user_signup")

        hashed_password = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())

        cursor.execute(
            """
            INSERT INTO users (name, email, password)
            VALUES (%s, %s, %s)
            """,
            (name, email, hashed_password.decode("utf-8"))
        )
        conn.commit()

        flash("Signup successful")
        return redirect("/user_login")

    return render_template("user_signup.html")


# ---------------- USER LOGIN ---------------- #
@app.route("/user_login", methods=["GET", "POST"])
def user_login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()

        if user:
            stored_password = user[3]
            if isinstance(stored_password, str):
                stored_password = stored_password.encode("utf-8")

            if bcrypt.checkpw(password.encode("utf-8"), stored_password):
                session["user_id"] = user[0]
                session["user_name"] = user[1]
                session["user_email"] = user[2]

                flash("Logged in successfully")
                return redirect("/user_dashboard")

            flash("Invalid password")
        else:
            flash("Email not registered")

    return render_template("user_login.html")


# ---------------- USER LOGOUT ---------------- #
@app.route("/user_logout")
def user_logout():
    session.pop("user_id", None)
    session.pop("user_name", None)
    session.pop("user_email", None)

    flash("Logged out successfully")
    return redirect("/user_login")


# ---------------- USER DASHBOARD ---------------- #
@app.route("/user_dashboard")
def user_dashboard():
    if "user_id" not in session:
        flash("Please login first")
        return redirect("/user_login")

    cursor.execute(
        """
        SELECT id, product_name, brand_name, model_number, description, price, image
        FROM products
        """
    )
    products = cursor.fetchall()

    return render_template("user_dashboard.html", products=products)


# ---------------- USER VIEW ITEM ---------------- #
@app.route("/user_view_item/<int:product_id>")
def user_view_item(product_id):
    if "user_id" not in session:
        flash("Please login first")
        return redirect("/user_login")

    cursor.execute(
        """
        SELECT id, product_name, brand_name, model_number, description, price, image
        FROM products
        WHERE id=%s
        """,
        (product_id,)
    )
    product = cursor.fetchone()

    if not product:
        flash("Item not found")
        return redirect("/user_dashboard")

    return render_template("user_view_item.html", product=product)


# ---------------- USER SEARCH ---------------- #
@app.route("/user_search", methods=["GET", "POST"])
def user_search():
    if "user_id" not in session:
        flash("Please login first")
        return redirect("/user_login")

    if request.method == "POST":
        keyword = request.form["keyword"]
        search_value = "%" + keyword + "%"

        cursor.execute(
            """
            SELECT id, product_name, brand_name, model_number, description, price, image
            FROM products
            WHERE product_name LIKE %s
               OR brand_name LIKE %s
               OR model_number LIKE %s
               OR description LIKE %s
            """,
            (search_value, search_value, search_value, search_value)
        )
    else:
        cursor.execute(
            """
            SELECT id, product_name, brand_name, model_number, description, price, image
            FROM products
            """
        )

    products = cursor.fetchall()
    return render_template("user_search.html", products=products)


# ---------------- ADD TO CART ---------------- #
@app.route("/add_to_cart/<int:product_id>")
def add_to_cart(product_id):
    if "user_id" not in session:
        flash("Please login first")
        return redirect("/user_login")

    cursor.execute(
        """
        SELECT id, product_name, brand_name, model_number, description, price, image
        FROM products
        WHERE id=%s
        """,
        (product_id,)
    )
    product = cursor.fetchone()

    if not product:
        flash("Product not found")
        return redirect("/user_dashboard")

    cart = session.get("cart", [])

    cart.append({
        "id": product[0],
        "name": product[1],
        "brand_name": product[2],
        "model_number": product[3],
        "description": product[4],
        "price": float(product[5]),
        "image": product[6]
    })

    session["cart"] = cart

    flash("Product added to cart successfully")
    return redirect("/user_dashboard")


# ---------------- VIEW CART ---------------- #
@app.route("/view_cart")
def view_cart():
    if "user_id" not in session:
        flash("Please login first")
        return redirect("/user_login")

    cart = session.get("cart", [])
    total = sum(float(item["price"]) for item in cart)

    return render_template("view_cart.html", cart=cart, total=total)


# ---------------- REMOVE FROM CART ---------------- #
@app.route("/remove_from_cart/<int:product_id>")
def remove_cart(product_id):
    if "user_id" not in session:
        flash("Please login first")
        return redirect("/user_login")

    cart = session.get("cart", [])
    cart = [item for item in cart if item["id"] != product_id]
    session["cart"] = cart

    flash("Item removed from cart")
    return redirect("/view_cart")


# ---------------- CHECKOUT ---------------- #
@app.route("/checkout")
def checkout():
    if "user_id" not in session:
        return redirect("/user_login")

    cart = session.get("cart", [])

    if not cart:
        flash("Your cart is empty")
        return redirect("/view_cart")

    total = sum(float(item["price"]) for item in cart)

    order = client.order.create({
        "amount": int(total * 100),
        "currency": "INR",
        "payment_capture": 1
    })

    session["razorpay_order_id"] = order["id"]

    return render_template(
        "checkout.html",
        amount=total,
        order_id=order["id"],
        key_id=RAZORPAY_KEY_ID
    )


# ---------------- VERIFY PAYMENT ---------------- #
@app.route("/verify_payment", methods=["POST"])
def verify_payment():
    if "user_id" not in session:
        return jsonify({"status": "failed", "message": "User not logged in"})

    data = request.get_json()

    razorpay_order_id = data["razorpay_order_id"]
    razorpay_payment_id = data["razorpay_payment_id"]
    razorpay_signature = data["razorpay_signature"]

    generated_signature = hmac.new(
        bytes(RAZORPAY_KEY_SECRET, "utf-8"),
        bytes(razorpay_order_id + "|" + razorpay_payment_id, "utf-8"),
        hashlib.sha256
    ).hexdigest()

    if generated_signature != razorpay_signature:
        return jsonify({"status": "failed"})

    cart = session.get("cart", [])

    if not cart:
        return jsonify({"status": "failed", "message": "Cart is empty"})

    total = sum(float(item["price"]) for item in cart)

    cursor.execute(
        """
        INSERT INTO orders
        (user_id, razorpay_order_id, razorpay_payment_id, total_amount)
        VALUES (%s, %s, %s, %s)
        """,
        (session["user_id"], razorpay_order_id, razorpay_payment_id, total)
    )
    conn.commit()

    order_id = cursor.lastrowid
    session["last_order_id"] = order_id

    cursor.execute(
        """
        INSERT INTO payments
        (user_id, order_id, payment_id, amount, status)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (session["user_id"], order_id, razorpay_payment_id, total, "Success")
    )
    conn.commit()

    for item in cart:
        cursor.execute(
            """
            INSERT INTO order_items
            (order_id, product_id, product_name, price)
            VALUES (%s, %s, %s, %s)
            """,
            (order_id, item["id"], item["name"], item["price"])
        )

    conn.commit()

    session["cart"] = []

    return jsonify({"status": "success"})


# ---------------- PAYMENT SUCCESS ---------------- #
@app.route("/payment_success")
def payment_success():
    if "user_id" not in session:
        return redirect("/user_login")

    return render_template("payment_success.html")


# ---------------- MY ORDERS ---------------- #
@app.route("/my_orders")
def my_orders():
    if "user_id" not in session:
        return redirect("/user_login")

    cursor.execute(
        """
        SELECT *
        FROM orders
        WHERE user_id=%s
        ORDER BY id DESC
        """,
        (session["user_id"],)
    )
    orders = cursor.fetchall()

    return render_template("my_orders.html", orders=orders)


# ---------------- INVOICE ---------------- #
@app.route("/invoice/<int:order_id>")
def invoice(order_id):
    if "user_id" not in session:
        return redirect("/user_login")

    cursor.execute(
        """
        SELECT *
        FROM orders
        WHERE id=%s AND user_id=%s
        """,
        (order_id, session["user_id"])
    )
    order = cursor.fetchone()

    if not order:
        flash("Order not found")
        return redirect("/my_orders")

    cursor.execute(
        """
        SELECT
            oi.id,
            oi.order_id,
            oi.product_id,
            oi.product_name,
            oi.price,
            p.image
        FROM order_items oi
        JOIN products p ON oi.product_id = p.id
        WHERE oi.order_id=%s
        """,
        (order_id,)
    )
    items = cursor.fetchall()

    return render_template("invoice.html", order=order, items=items, pdf_mode=False)


def link_callback(uri, rel):
    if uri.startswith("/static/"):
        return os.path.join(BASE_DIR, uri.replace("/", os.sep).lstrip(os.sep))

    if uri.startswith("static/"):
        return os.path.join(BASE_DIR, uri.replace("/", os.sep))

    return uri


# ---------------- DOWNLOAD INVOICE PDF ---------------- #
@app.route("/download_invoice/<int:order_id>")
def download_invoice(order_id):
    if "user_id" not in session:
        return redirect("/user_login")

    cursor.execute(
        """
        SELECT *
        FROM orders
        WHERE id=%s AND user_id=%s
        """,
        (order_id, session["user_id"])
    )
    order = cursor.fetchone()

    if not order:
        flash("Order not found")
        return redirect("/my_orders")

    cursor.execute(
        """
        SELECT
            oi.id,
            oi.order_id,
            oi.product_id,
            oi.product_name,
            oi.price,
            p.image
        FROM order_items oi
        JOIN products p ON oi.product_id = p.id
        WHERE oi.order_id=%s
        """,
        (order_id,)
    )
    items = cursor.fetchall()

    html = render_template("invoice.html", order=order, items=items, pdf_mode=True)

    pdf = BytesIO()
    pisa_status = pisa.CreatePDF(
        html,
        dest=pdf,
        link_callback=link_callback
    )

    if pisa_status.err:
        return "Error generating PDF"

    pdf.seek(0)

    return send_file(
        pdf,
        download_name=f"invoice_{order_id}.pdf",
        as_attachment=True,
        mimetype="application/pdf"
    )


if __name__ == "__main__":
    app.run(debug=True)
