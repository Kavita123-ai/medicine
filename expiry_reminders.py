
import os
import smtplib

from datetime import date, timedelta
from email.message import EmailMessage
from dotenv import load_dotenv
from apscheduler.schedulers.background import BackgroundScheduler

from database import get_db_connection

load_dotenv()


def send_reminder_email(recipient, username, medicine_name, expiry_date, days_left):

    email_address = os.getenv("EMAIL_ADDRESS")
    email_password = os.getenv("EMAIL_PASSWORD")

    if not email_address or not email_password or not recipient:
        print("Email configuration or recipient is missing.")
        return False

    if days_left < 0:
        subject = "Medicine Expired Alert"
        reminder_message = f"This medicine expired {abs(days_left)} day(s) ago."
    elif days_left == 0:
        subject = "Medicine Expiry Alert - Today"
        reminder_message = "This medicine expires TODAY."
    elif days_left == 1:
        subject = "Medicine Expiry Reminder - Tomorrow"
        reminder_message = "This medicine expires TOMORROW."
    else:
        subject = f"Medicine Expiry Reminder - {days_left} Days Left"
        reminder_message = f"This medicine expires in {days_left} days."

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = email_address
    message["To"] = recipient

    message.set_content(f"""
Hello {username},

Medicine Expiry Reminder

Medicine Name: {medicine_name}
Expiry Date: {expiry_date.strftime('%d-%m-%Y')}

{reminder_message}

Please take the necessary action.

Thank you,
Medicine Expiry Reminder System
""")

    try:
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(email_address, email_password)
            server.send_message(message)

        print("Reminder email sent to:", recipient)
        return True

    except Exception as error:
        print("Email sending failed:", error)
        return False


def create_reminder_log_table(cursor, connection):

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS expiry_reminder_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            medicine_id INT NOT NULL,
            expiry_date DATE NOT NULL,
            reminder_days INT NOT NULL,
            sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY unique_reminder (
                medicine_id,
                expiry_date,
                reminder_days
            )
        )
    """)

    connection.commit()


def check_expiry_reminders():

    connection = get_db_connection()

    if connection is None:
        print("Database connection failed.")
        return

    cursor = connection.cursor(dictionary=True)

    try:
        create_reminder_log_table(cursor, connection)

        today = date.today()

        cursor.execute("""
            SELECT
                m.id AS medicine_id,
                m.medicine_name,
                m.expiry_date,
                u.username,
                u.email
            FROM medicines m
            JOIN users u ON m.user_id = u.id
            WHERE u.role = 'user'
              AND m.expiry_date <= %s
            ORDER BY m.expiry_date
        """, (today + timedelta(days=2),))

        medicines = cursor.fetchall()

        for medicine in medicines:

            expiry_date = medicine["expiry_date"]
            days_left = (expiry_date - today).days

            cursor.execute("""
                SELECT id
                FROM expiry_reminder_logs
                WHERE medicine_id = %s
                  AND expiry_date = %s
                  AND reminder_days = %s
            """, (
                medicine["medicine_id"],
                expiry_date,
                days_left
            ))

            if cursor.fetchone():
                continue

            email_sent = send_reminder_email(
                medicine["email"],
                medicine["username"],
                medicine["medicine_name"],
                expiry_date,
                days_left
            )

            if email_sent:
                cursor.execute("""
                    INSERT IGNORE INTO expiry_reminder_logs
                    (medicine_id, expiry_date, reminder_days)
                    VALUES (%s, %s, %s)
                """, (
                    medicine["medicine_id"],
                    expiry_date,
                    days_left
                ))

                connection.commit()

        print("Medicine expiry reminder check completed.")

    except Exception as error:
        connection.rollback()
        print("Expiry reminder error:", error)

    finally:
        cursor.close()
        connection.close()


scheduler = BackgroundScheduler(timezone="Asia/Kolkata")


def start_expiry_reminder_scheduler():

    if scheduler.running:
        return

    scheduler.add_job(
        check_expiry_reminders,
        trigger="cron",
        hour=9,
        minute=0,
        id="daily_medicine_expiry_reminder",
        replace_existing=True
    )

    scheduler.start()

    print("Daily medicine expiry reminder scheduler started.")
