
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection
from datetime import date
from flask_mail import Mail, Message
from dotenv import load_dotenv
import os
import mysql.connector
import re
from expiry_reminders import start_expiry_reminder_scheduler


# ==========================================
# 1. FLASK APPLICATION CONFIGURATION
# ==========================================

load_dotenv()

app = Flask(__name__)
app.secret_key = "medicine_expiry_secret_key_2026"


# ==========================================
# 2. EMAIL CONFIGURATION
# ==========================================

app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.getenv('EMAIL_ADDRESS')
app.config['MAIL_PASSWORD'] = os.getenv('EMAIL_PASSWORD')
app.config['MAIL_DEFAULT_SENDER'] = os.getenv('EMAIL_ADDRESS')

mail = Mail(app)


# ==========================================
# 3. SEND EMAIL FUNCTION
# ==========================================

def send_email_notification(recipient, subject, body):

    if not recipient:
        print("Customer email address is missing.")
        return False

    try:
        message = Message(
            subject=subject,
            recipients=[recipient],
            body=body
        )

        mail.send(message)

        print("Email sent successfully to:", recipient)
        return True

    except Exception as error:
        print("Email sending failed:", error)
        return False


# ==========================================
# 4. CREATE DATABASE TABLES
# ==========================================

def create_tables():

    connection = get_db_connection()

    if connection is None:
        print("Database connection failed!")
        return

    cursor = connection.cursor()

    try:

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS medicines (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                medicine_name VARCHAR(150) NOT NULL,
                quantity INT NOT NULL,
                expiry_date DATE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                customer_name VARCHAR(100) NOT NULL,
                mobile_number VARCHAR(15) NOT NULL,
                email VARCHAR(255) NULL,
                sms_consent BOOLEAN DEFAULT FALSE,
                call_consent BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        connection.commit()
        print("Database tables are ready!")

    except mysql.connector.Error as error:
        print("Table creation error:", error)

    finally:
        cursor.close()
        connection.close()


# ==========================================
# 5. HOME PAGE
# ==========================================

@app.route('/')
def home():
    return render_template('index.html')


# ==========================================
# 6. USER REGISTRATION
# ==========================================

@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':

        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        if not username or not email or not password:
            flash("All fields are required!", "error")
            return redirect(url_for('register'))

        hashed_password = generate_password_hash(password)

        connection = get_db_connection()

        if connection is None:
            return "Database connection failed!"

        cursor = connection.cursor()

        try:

            cursor.execute("""
                INSERT INTO users (username, email, password)
                VALUES (%s, %s, %s)
            """, (username, email, hashed_password))

            connection.commit()

            flash(
                "Registration successful! Please login.",
                "success"
            )

            return redirect(url_for('login'))

        except mysql.connector.IntegrityError:

            flash(
                "Email already registered. Please login or use another email.",
                "error"
            )

            return redirect(url_for('register'))

        except mysql.connector.Error as error:

            print("Registration Error:", error)
            flash("Registration failed. Please try again.", "error")

            return redirect(url_for('register'))

        finally:
            cursor.close()
            connection.close()

    return render_template('register.html')


# ==========================================
# 7. USER LOGIN
# ==========================================

@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        connection = get_db_connection()

        if connection is None:
            return "Database connection failed!"

        cursor = connection.cursor(dictionary=True)

        try:

            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

            if (
                user
                and user['role'] == 'user'
                and check_password_hash(user['password'], password)
            ):

                session.clear()
                session['user_id'] = user['id']
                session['username'] = user['username']
                session['role'] = 'user'

                flash("Login successful!", "success")
                return redirect(url_for('dashboard'))

            flash("Invalid email or password.", "error")
            return redirect(url_for('login'))

        except mysql.connector.Error as error:

            print("Login Error:", error)
            flash("Login failed. Please try again.", "error")

            return redirect(url_for('login'))

        finally:
            cursor.close()
            connection.close()

    return render_template('login.html')


# ==========================================
# 8. ADMIN LOGIN
# ==========================================

@app.route('/admin-login', methods=['GET', 'POST'])
def admin_login():

    if request.method == 'POST':

        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        connection = get_db_connection()

        if connection is None:
            return "Database connection failed!"

        cursor = connection.cursor(dictionary=True)

        try:

            cursor.execute("""
                SELECT *
                FROM users
                WHERE email = %s AND role = 'admin'
            """, (email,))

            admin = cursor.fetchone()

            if (
                admin
                and check_password_hash(admin['password'], password)
            ):

                session.clear()
                session['admin_id'] = admin['id']
                session['admin_username'] = admin['username']
                session['role'] = 'admin'

                flash("Admin login successful!", "success")
                return redirect(url_for('admin_dashboard'))

            flash("Invalid admin email or password.", "error")
            return redirect(url_for('admin_login'))

        except mysql.connector.Error as error:

            print("Admin login error:", error)
            flash("Admin login failed. Please try again.", "error")

            return redirect(url_for('admin_login'))

        finally:
            cursor.close()
            connection.close()

    return render_template('admin_login.html')


# ==========================================
# 9. ADMIN DASHBOARD
# ==========================================

@app.route('/admin-dashboard')
def admin_dashboard():

    if (
        'admin_id' not in session
        or session.get('role') != 'admin'
    ):

        flash("Please login as admin first.", "error")
        return redirect(url_for('admin_login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:

        today = date.today()

        cursor.execute("""
            SELECT COUNT(*) AS total_users
            FROM users
            WHERE role = 'user'
        """)
        total_users = cursor.fetchone()['total_users']

        cursor.execute("""
            SELECT COUNT(*) AS total_medicines
            FROM medicines
        """)
        total_medicines = cursor.fetchone()['total_medicines']

        cursor.execute("""
            SELECT COUNT(*) AS total_customers
            FROM customers
        """)
        total_customers = cursor.fetchone()['total_customers']

        cursor.execute("""
            SELECT COUNT(*) AS total_purchases
            FROM purchases
        """)
        total_purchases = cursor.fetchone()['total_purchases']

        cursor.execute("""
            SELECT id, username, email
            FROM users
            WHERE role = 'user'
            ORDER BY id DESC
        """)
        users = cursor.fetchall()

        cursor.execute("""
            SELECT
                m.id,
                u.username,
                u.email,
                m.medicine_name,
                m.quantity,
                m.expiry_date
            FROM medicines m
            JOIN users u ON m.user_id = u.id
            WHERE u.role = 'user'
            ORDER BY m.expiry_date ASC
        """)
        medicines = cursor.fetchall()

        for medicine in medicines:

            days_left = (
                medicine['expiry_date'] - today
            ).days

            medicine['days_left'] = days_left

            if days_left < 0:
                medicine['status'] = 'Expired'

            elif days_left == 0:
                medicine['status'] = 'Expires Today'

            elif days_left <= 7:
                medicine['status'] = 'Urgent'

            elif days_left <= 30:
                medicine['status'] = 'Expiring Soon'

            else:
                medicine['status'] = 'Safe'

        expired_count = sum(
            1 for medicine in medicines
            if medicine['status'] == 'Expired'
        )

        urgent_count = sum(
            1 for medicine in medicines
            if medicine['status'] == 'Urgent'
        )

        safe_count = sum(
            1 for medicine in medicines
            if medicine['status'] == 'Safe'
        )

        cursor.execute("""
            SELECT
                c.id,
                u.username,
                c.customer_name,
                c.mobile_number,
                c.email,
                c.sms_consent,
                c.call_consent,
                c.created_at
            FROM customers c
            JOIN users u ON c.user_id = u.id
            WHERE u.role = 'user'
            ORDER BY c.created_at DESC
        """)
        customer_list = cursor.fetchall()

        cursor.execute("""
            SELECT
                p.id,
                u.username,
                c.customer_name,
                p.medicine_name,
                p.quantity,
                p.purchase_date,
                p.expiry_date
            FROM purchases p
            JOIN users u ON p.user_id = u.id
            LEFT JOIN customers c
                ON p.customer_id = c.id
                AND c.user_id = p.user_id
            WHERE u.role = 'user'
            ORDER BY p.id DESC
        """)

        purchase_list = cursor.fetchall()

        for purchase in purchase_list:

            days_left = (
                purchase['expiry_date'] - today
            ).days

            purchase['days_left'] = days_left

            if days_left < 0:
                purchase['status'] = 'Expired'

            elif days_left == 0:
                purchase['status'] = 'Expires Today'

            elif days_left <= 7:
                purchase['status'] = 'Urgent'

            elif days_left <= 30:
                purchase['status'] = 'Expiring Soon'

            else:
                purchase['status'] = 'Safe'

        purchase_expired_count = sum(
            1 for purchase in purchase_list
            if purchase['status'] == 'Expired'
        )

        purchase_urgent_count = sum(
            1 for purchase in purchase_list
            if purchase['status'] == 'Urgent'
        )

        purchase_safe_count = sum(
            1 for purchase in purchase_list
            if purchase['status'] == 'Safe'
        )

    except mysql.connector.Error as error:

        print("Admin dashboard error:", error)
        return "Unable to load admin dashboard."

    finally:
        cursor.close()
        connection.close()

    return render_template(
        'admin_dashboard.html',
        total_users=total_users,
        total_medicines=total_medicines,
        total_customers=total_customers,
        total_purchases=total_purchases,
        expired_count=expired_count,
        urgent_count=urgent_count,
        safe_count=safe_count,
        purchase_expired_count=purchase_expired_count,
        purchase_urgent_count=purchase_urgent_count,
        purchase_safe_count=purchase_safe_count,
        users=users,
        medicines=medicines,
        customers=customer_list,
        purchases=purchase_list
    )


# ==========================================
# 10. USER DASHBOARD
# ==========================================

@app.route('/dashboard')
def dashboard():

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    search_query = request.args.get('search', '').strip()
    status_filter = request.args.get('status', 'All')

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM medicines
            WHERE user_id = %s
            ORDER BY expiry_date ASC
        """, (session['user_id'],))

        all_medicines = cursor.fetchall()

        for medicine in all_medicines:

            days_left = (
                medicine['expiry_date'] - date.today()
            ).days

            medicine['days_left'] = days_left

            if days_left < 0:
                medicine['status'] = 'Expired'

            elif days_left == 0:
                medicine['status'] = 'Expires Today'

            elif days_left <= 7:
                medicine['status'] = 'Urgent'

            elif days_left <= 30:
                medicine['status'] = 'Expiring Soon'

            else:
                medicine['status'] = 'Safe'

        total_medicines = len(all_medicines)

        expired_count = sum(
            1 for m in all_medicines if m['status'] == 'Expired'
        )

        today_count = sum(
            1 for m in all_medicines if m['status'] == 'Expires Today'
        )

        urgent_count = sum(
            1 for m in all_medicines if m['status'] == 'Urgent'
        )

        expiring_count = sum(
            1 for m in all_medicines if m['status'] == 'Expiring Soon'
        )

        safe_count = sum(
            1 for m in all_medicines if m['status'] == 'Safe'
        )

        notifications = []

        for medicine in all_medicines:

            if medicine['status'] == 'Expired':

                notifications.append({
                    'medicine_name': medicine['medicine_name'],
                    'message': f"Expired {abs(medicine['days_left'])} days ago",
                    'status': 'Expired'
                })

            elif medicine['status'] == 'Expires Today':

                notifications.append({
                    'medicine_name': medicine['medicine_name'],
                    'message': 'Expires today!',
                    'status': 'Expires Today'
                })

            elif medicine['status'] in ['Urgent', 'Expiring Soon']:

                notifications.append({
                    'medicine_name': medicine['medicine_name'],
                    'message': f"Expires in {medicine['days_left']} days",
                    'status': medicine['status']
                })

        medicines = all_medicines

        if search_query:

            medicines = [
                m for m in medicines
                if search_query.lower() in m['medicine_name'].lower()
            ]

        if status_filter != 'All':

            medicines = [
                m for m in medicines
                if m['status'] == status_filter
            ]

    except mysql.connector.Error as error:

        print("Dashboard Error:", error)
        return "Unable to load dashboard."

    finally:
        cursor.close()
        connection.close()

    return render_template(
        'dashboard.html',
        medicines=medicines,
        total_medicines=total_medicines,
        expired_count=expired_count,
        today_count=today_count,
        urgent_count=urgent_count,
        expiring_count=expiring_count,
        safe_count=safe_count,
        search_query=search_query,
        status_filter=status_filter,
        notifications=notifications
    )


# ==========================================
# 11. ADD MEDICINE
# ==========================================

@app.route('/add_medicine', methods=['GET', 'POST'])
def add_medicine():

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    if request.method == 'POST':

        medicine_name = request.form.get('medicine_name', '').strip()
        quantity = request.form.get('quantity', '')
        expiry_date_value = request.form.get('expiry_date', '')

        if not medicine_name or not quantity or not expiry_date_value:
            flash("Please fill in all fields.", "error")
            return redirect(url_for('add_medicine'))

        try:
            quantity = int(quantity)
            expiry_date = date.fromisoformat(expiry_date_value)

            if quantity <= 0:
                raise ValueError

        except ValueError:
            flash("Enter valid quantity and expiry date.", "error")
            return redirect(url_for('add_medicine'))

        connection = get_db_connection()

        if connection is None:
            return "Database connection failed!"

        cursor = connection.cursor()

        try:
            cursor.execute("""
                INSERT INTO medicines
                (user_id, medicine_name, quantity, expiry_date)
                VALUES (%s, %s, %s, %s)
            """, (
                session['user_id'],
                medicine_name,
                quantity,
                expiry_date
            ))

            connection.commit()

            flash("Medicine added successfully!", "success")

        except mysql.connector.Error as error:

            connection.rollback()
            print("Medicine insertion error:", error)
            flash("Unable to add medicine.", "error")

        finally:
            cursor.close()
            connection.close()

        return redirect(url_for('dashboard'))

    return render_template('add_medicine.html')


# ==========================================
# 12. EDIT MEDICINE
# ==========================================

@app.route('/edit_medicine/<int:id>', methods=['GET', 'POST'])
def edit_medicine(id):

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM medicines
            WHERE id = %s AND user_id = %s
        """, (id, session['user_id']))

        medicine = cursor.fetchone()

    finally:
        cursor.close()
        connection.close()

    if medicine is None:
        return "Medicine not found!", 404

    if request.method == 'POST':

        medicine_name = request.form.get('medicine_name', '').strip()
        quantity = request.form.get('quantity', '')
        expiry_date_value = request.form.get('expiry_date', '')

        try:

            quantity = int(quantity)
            expiry_date = date.fromisoformat(expiry_date_value)

            if not medicine_name or quantity <= 0:
                raise ValueError

        except ValueError:

            flash("Enter valid medicine details.", "error")
            return redirect(url_for('edit_medicine', id=id))

        connection = get_db_connection()

        if connection is None:
            return "Database connection failed!"

        cursor = connection.cursor()

        try:

            cursor.execute("""
                UPDATE medicines
                SET medicine_name = %s,
                    quantity = %s,
                    expiry_date = %s
                WHERE id = %s AND user_id = %s
            """, (
                medicine_name,
                quantity,
                expiry_date,
                id,
                session['user_id']
            ))

            connection.commit()
            flash("Medicine updated successfully!", "success")

        except mysql.connector.Error as error:

            print("Update Error:", error)
            flash("Unable to update medicine.", "error")

        finally:
            cursor.close()
            connection.close()

        return redirect(url_for('dashboard'))

    return render_template('edit_medicine.html', medicine=medicine)


# ==========================================
# 13. DELETE MEDICINE
# ==========================================

@app.route('/delete_medicine/<int:id>', methods=['POST'])
def delete_medicine(id):

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor()

    try:

        cursor.execute("""
            DELETE FROM medicines
            WHERE id = %s AND user_id = %s
        """, (id, session['user_id']))

        connection.commit()

        if cursor.rowcount > 0:
            flash("Medicine deleted successfully!", "success")
        else:
            flash("Medicine not found.", "error")

    except mysql.connector.Error as error:

        print("Delete Error:", error)
        flash("Unable to delete medicine.", "error")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for('dashboard'))


# ==========================================
# 14. ADD CUSTOMER
# ==========================================

@app.route('/add_customer', methods=['GET', 'POST'])
def add_customer():

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    if request.method == 'POST':

        customer_name = request.form.get('customer_name', '').strip()
        mobile_number = request.form.get('mobile_number', '').strip()
        email = request.form.get('email', '').strip().lower()

        sms_consent = 1 if request.form.get('sms_consent') == 'yes' else 0
        call_consent = 1 if request.form.get('call_consent') == 'yes' else 0

        if not customer_name or not mobile_number or not email:

            flash(
                "Customer name, mobile number and email are required.",
                "error"
            )

            return redirect(url_for('add_customer'))

        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):

            flash("Enter a valid email address.", "error")
            return redirect(url_for('add_customer'))

        if not re.fullmatch(r'[0-9]{10,15}', mobile_number):

            flash("Enter a valid mobile number (10 to 15 digits).", "error")
            return redirect(url_for('add_customer'))

        connection = get_db_connection()

        if connection is None:
            return "Database connection failed!"

        cursor = connection.cursor()

        try:

            cursor.execute("""
                INSERT INTO customers
                (user_id, customer_name, mobile_number, email,
                 sms_consent, call_consent)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                session['user_id'],
                customer_name,
                mobile_number,
                email,
                sms_consent,
                call_consent
            ))

            connection.commit()
            flash("Customer added successfully!", "success")

            return redirect(url_for('customers'))

        except mysql.connector.Error as error:

            print("Customer insertion error:", error)
            flash("Unable to save customer details.", "error")

            return redirect(url_for('add_customer'))

        finally:
            cursor.close()
            connection.close()

    return render_template('add_customer.html')


# ==========================================
# 15. EDIT CUSTOMER
# ==========================================

@app.route('/edit_customer/<int:id>', methods=['GET', 'POST'])
def edit_customer(id):

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM customers
            WHERE id = %s AND user_id = %s
        """, (id, session['user_id']))

        customer = cursor.fetchone()

    except mysql.connector.Error as error:

        print("Customer loading error:", error)
        return "Unable to load customer."

    finally:
        cursor.close()
        connection.close()

    if customer is None:
        return "Customer not found!", 404

    if request.method == 'POST':

        customer_name = request.form.get('customer_name', '').strip()
        mobile_number = request.form.get('mobile_number', '').strip()
        email = request.form.get('email', '').strip().lower()

        sms_consent = 1 if request.form.get('sms_consent') == 'yes' else 0
        call_consent = 1 if request.form.get('call_consent') == 'yes' else 0

        if not customer_name:
            flash("Customer name is required.", "error")
            return redirect(url_for('edit_customer', id=id))

        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            flash("Enter a valid email address.", "error")
            return redirect(url_for('edit_customer', id=id))

        if not re.fullmatch(r'[0-9]{10,15}', mobile_number):
            flash("Enter a valid mobile number.", "error")
            return redirect(url_for('edit_customer', id=id))

        connection = get_db_connection()

        if connection is None:
            return "Database connection failed!"

        cursor = connection.cursor()

        try:

            cursor.execute("""
                UPDATE customers
                SET customer_name = %s,
                    mobile_number = %s,
                    email = %s,
                    sms_consent = %s,
                    call_consent = %s
                WHERE id = %s AND user_id = %s
            """, (
                customer_name,
                mobile_number,
                email,
                sms_consent,
                call_consent,
                id,
                session['user_id']
            ))

            connection.commit()
            flash("Customer updated successfully!", "success")

        except mysql.connector.Error as error:

            print("Customer update error:", error)
            flash("Unable to update customer details.", "error")

        finally:
            cursor.close()
            connection.close()

        return redirect(url_for('customers'))

    return render_template('edit_customer.html', customer=customer)


# ==========================================
# 16. VIEW CUSTOMERS
# ==========================================

@app.route('/customers')
def customers():

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM customers
            WHERE user_id = %s
            ORDER BY created_at DESC
        """, (session['user_id'],))

        customer_list = cursor.fetchall()

    except mysql.connector.Error as error:

        print("Customer loading error:", error)
        return "Unable to load customers."

    finally:
        cursor.close()
        connection.close()

    return render_template(
        'customers.html',
        customers=customer_list
    )


# ==========================================
# 17. DELETE CUSTOMER
# ==========================================

@app.route('/delete_customer/<int:id>', methods=['POST'])
def delete_customer(id):

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor()

    try:

        cursor.execute("""
            DELETE FROM purchases
            WHERE customer_id = %s AND user_id = %s
        """, (id, session['user_id']))

        cursor.execute("""
            DELETE FROM customers
            WHERE id = %s AND user_id = %s
        """, (id, session['user_id']))

        if cursor.rowcount > 0:

            connection.commit()

            flash(
                "Customer and their purchase records deleted successfully!",
                "success"
            )

        else:

            connection.rollback()
            flash("Customer not found.", "error")

    except mysql.connector.Error as error:

        connection.rollback()
        print("Customer deletion error:", error)
        flash("Unable to delete customer.", "error")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for('customers'))


# ==========================================
# 18. ADD PURCHASE AND SEND EMAIL
# ==========================================

@app.route('/add_purchase', methods=['GET', 'POST'])
def add_purchase():

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    if request.method == 'POST':

        customer_id = request.form.get('customer_id', '').strip()
        medicine_name = request.form.get('medicine_name', '').strip()
        quantity = request.form.get('quantity', '').strip()
        purchase_date_value = request.form.get('purchase_date', '').strip()

        connection = None
        cursor = None

        try:

            if not all([
                customer_id,
                medicine_name,
                quantity,
                purchase_date_value
            ]):

                flash('Please fill in all required fields.', 'error')
                return redirect(url_for('add_purchase'))

            customer_id = int(customer_id)
            quantity = int(quantity)

            if quantity <= 0:
                raise ValueError

            purchase_date = date.fromisoformat(purchase_date_value)

            connection = get_db_connection()

            if connection is None:
                flash('Database connection failed.', 'error')
                return redirect(url_for('add_purchase'))

            cursor = connection.cursor(dictionary=True)

            cursor.execute("""
                SELECT id, customer_name, email
                FROM customers
                WHERE id = %s AND user_id = %s
            """, (customer_id, session['user_id']))

            customer = cursor.fetchone()

            if customer is None:
                flash('Selected customer was not found.', 'error')
                return redirect(url_for('add_purchase'))

            cursor.execute("""
                SELECT id, medicine_name, expiry_date
                FROM medicines
                WHERE medicine_name = %s AND user_id = %s
                ORDER BY id DESC
                LIMIT 1
            """, (medicine_name, session['user_id']))

            medicine = cursor.fetchone()

            if medicine is None:

                flash(
                    'Selected medicine was not found in your medicine records.',
                    'error'
                )

                return redirect(url_for('add_purchase'))

            expiry_date = medicine['expiry_date']

            if expiry_date < purchase_date:

                flash(
                    'Medicine expiry date cannot be before the purchase date.',
                    'error'
                )

                return redirect(url_for('add_purchase'))

            cursor.execute("""
                INSERT INTO purchases
                (user_id, customer_id, medicine_name, quantity,
                 purchase_date, expiry_date)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                session['user_id'],
                customer_id,
                medicine['medicine_name'],
                quantity,
                purchase_date,
                expiry_date
            ))

            connection.commit()

            email_body = f"""
Hello {customer['customer_name']},

Your medicine purchase has been recorded successfully.

Purchase Details
----------------
Medicine Name: {medicine['medicine_name']}
Quantity: {quantity}
Purchase Date: {purchase_date.strftime('%d-%m-%Y')}
Expiry Date: {expiry_date.strftime('%d-%m-%Y')}

Please keep track of the expiry date.

Thank you.
Medicine Expiry Reminder System
"""

            email_sent = send_email_notification(
                customer['email'],
                "Medicine Purchase Confirmation",
                email_body
            )

            if email_sent:

                flash(
                    "Purchase saved successfully! Confirmation email sent to customer.",
                    "success"
                )

            else:

                flash(
                    "Purchase saved successfully, but the email could not be sent. Check the customer email and email settings.",
                    "warning"
                )

        except (ValueError, TypeError):

            if connection:
                connection.rollback()

            flash(
                'Enter a valid quantity and valid dates.',
                'error'
            )

        except mysql.connector.Error as error:

            if connection:
                connection.rollback()

            print("Purchase insertion error:", error)

            flash(
                'Unable to save purchase. Please try again.',
                'error'
            )

        finally:

            if cursor:
                cursor.close()

            if connection:
                connection.close()

        return redirect(url_for('add_purchase'))

    connection = get_db_connection()

    customer_list = []
    medicine_list = []

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT id, customer_name
            FROM customers
            WHERE user_id = %s
            ORDER BY customer_name ASC
        """, (session['user_id'],))

        customer_list = cursor.fetchall()

        cursor.execute("""
            SELECT id, medicine_name, expiry_date
            FROM medicines
            WHERE user_id = %s
            ORDER BY medicine_name ASC, expiry_date ASC
        """, (session['user_id'],))

        medicine_list = cursor.fetchall()

    except mysql.connector.Error as error:

        print("Add purchase page loading error:", error)

        flash(
            'Unable to load customers or medicines.',
            'error'
        )

    finally:
        cursor.close()
        connection.close()

    return render_template(
        'add_purchase.html',
        customers=customer_list,
        medicines=medicine_list,
        today=date.today().isoformat()
    )


# ==========================================
# 19. VIEW ALL PURCHASES
# ==========================================

@app.route('/purchases')
def purchases():

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT
                p.id,
                c.customer_name,
                c.mobile_number,
                p.medicine_name,
                p.quantity,
                p.purchase_date,
                p.expiry_date
            FROM purchases p
            JOIN customers c ON p.customer_id = c.id
            WHERE p.user_id = %s
            ORDER BY p.expiry_date ASC
        """, (session['user_id'],))

        purchase_list = cursor.fetchall()

        for purchase in purchase_list:

            days_left = (
                purchase['expiry_date'] - date.today()
            ).days

            purchase['days_left'] = days_left

            if days_left < 0:
                purchase['status'] = 'Expired'

            elif days_left == 0:
                purchase['status'] = 'Expires Today'

            elif days_left <= 7:
                purchase['status'] = 'Urgent'

            elif days_left <= 30:
                purchase['status'] = 'Expiring Soon'

            else:
                purchase['status'] = 'Safe'

    except mysql.connector.Error as error:

        print("Purchase loading error:", error)
        return "Unable to load purchase history."

    finally:
        cursor.close()
        connection.close()

    return render_template(
        'purchases.html',
        purchases=purchase_list
    )


# ==========================================
# 20. DELETE PURCHASE
# ==========================================

@app.route('/delete_purchase/<int:id>', methods=['POST'])
def delete_purchase(id):

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor()

    try:

        cursor.execute("""
            DELETE FROM purchases
            WHERE id = %s AND user_id = %s
        """, (id, session['user_id']))

        connection.commit()

        if cursor.rowcount > 0:

            flash(
                "Purchase record deleted successfully!",
                "success"
            )

        else:

            flash(
                "Purchase record not found.",
                "error"
            )

    except mysql.connector.Error as error:

        print("Purchase deletion error:", error)

        flash(
            "Unable to delete purchase record.",
            "error"
        )

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for('purchases'))


# ==========================================
# 21. EDIT PURCHASE
# ==========================================

@app.route('/edit_purchase/<int:id>', methods=['GET', 'POST'])
def edit_purchase(id):

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM purchases
            WHERE id = %s AND user_id = %s
        """, (id, session['user_id']))

        purchase = cursor.fetchone()

    except mysql.connector.Error as error:

        print("Purchase loading error:", error)
        return "Unable to load purchase."

    finally:
        cursor.close()
        connection.close()

    if purchase is None:
        return "Purchase not found!", 404

    if request.method == 'POST':

        medicine_name = request.form.get('medicine_name', '').strip()
        quantity = request.form.get('quantity', '')
        purchase_date_value = request.form.get('purchase_date', '')
        expiry_date_value = request.form.get('expiry_date', '')

        try:

            quantity = int(quantity)
            purchase_date = date.fromisoformat(purchase_date_value)
            expiry_date = date.fromisoformat(expiry_date_value)

            if not medicine_name or quantity <= 0:
                raise ValueError

            if expiry_date < purchase_date:
                raise ValueError

        except ValueError:

            flash(
                "Enter valid purchase details and dates.",
                "error"
            )

            return redirect(url_for('edit_purchase', id=id))

        connection = get_db_connection()

        if connection is None:
            return "Database connection failed!"

        cursor = connection.cursor()

        try:

            cursor.execute("""
                UPDATE purchases
                SET medicine_name = %s,
                    quantity = %s,
                    purchase_date = %s,
                    expiry_date = %s
                WHERE id = %s AND user_id = %s
            """, (
                medicine_name,
                quantity,
                purchase_date,
                expiry_date,
                id,
                session['user_id']
            ))

            connection.commit()

            flash(
                "Purchase updated successfully!",
                "success"
            )

        except mysql.connector.Error as error:

            print("Purchase update error:", error)

            flash(
                "Unable to update purchase.",
                "error"
            )

        finally:
            cursor.close()
            connection.close()

        return redirect(url_for('purchases'))

    return render_template(
        'edit_purchase.html',
        purchase=purchase
    )


# ==========================================
# 22. CUSTOMER PURCHASE HISTORY
# ==========================================

@app.route('/customer_purchases/<int:id>')
def customer_purchases(id):

    if 'user_id' not in session or session.get('role') != 'user':
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM customers
            WHERE id = %s AND user_id = %s
        """, (id, session['user_id']))

        customer = cursor.fetchone()

        if customer is None:
            return "Customer not found!", 404

        cursor.execute("""
            SELECT
                p.id,
                p.medicine_name,
                p.quantity,
                p.purchase_date,
                p.expiry_date
            FROM purchases p
            WHERE p.customer_id = %s
              AND p.user_id = %s
            ORDER BY p.id DESC
        """, (id, session['user_id']))

        purchases = cursor.fetchall()

        today = date.today()

        for purchase in purchases:

            days_left = (
                purchase['expiry_date'] - today
            ).days

            purchase['days_left'] = days_left

            if days_left < 0:
                purchase['status'] = 'Expired'

            elif days_left == 0:
                purchase['status'] = 'Expires Today'

            elif days_left <= 7:
                purchase['status'] = 'Urgent'

            elif days_left <= 30:
                purchase['status'] = 'Expiring Soon'

            else:
                purchase['status'] = 'Safe'

        return render_template(
            'customer_purchases.html',
            customer=customer,
            purchases=purchases
        )

    except mysql.connector.Error as error:

        print("Customer purchase history error:", error)
        return "Unable to load customer purchase history."

    finally:
        cursor.close()
        connection.close()


# ==========================================
# 23. ADMIN LOGOUT
# ==========================================

@app.route('/admin-logout')
def admin_logout():

    session.clear()

    flash(
        "Admin logged out successfully.",
        "success"
    )

    return redirect(url_for('admin_login'))


# ==========================================
# 24. USER LOGOUT
# ==========================================

@app.route('/logout')
def logout():

    session.clear()

    flash(
        "You have logged out successfully.",
        "success"
    )

    return redirect(url_for('home'))


# ==========================================
# 25. RUN FLASK APPLICATION
# ==========================================

if __name__ == '__main__':

    create_tables()

    # Start automatic medicine expiry email reminders
    start_expiry_reminder_scheduler()

    # Disable reloader to prevent duplicate scheduler instances
    app.run(debug=True, use_reloader=False)
