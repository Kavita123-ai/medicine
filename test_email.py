
import os
from flask import Flask
from flask_mail import Mail, Message
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.getenv('EMAIL_ADDRESS')
app.config['MAIL_PASSWORD'] = os.getenv('EMAIL_PASSWORD')
app.config['MAIL_DEFAULT_SENDER'] = os.getenv('EMAIL_ADDRESS')

mail = Mail(app)

if not app.config['MAIL_USERNAME'] or not app.config['MAIL_PASSWORD']:
    print("Email credentials are missing. Check your .env file.")
else:
    try:
        with app.app_context():
            message = Message(
                subject="Medicine Expiry Reminder - Test Email",
                recipients=[app.config['MAIL_USERNAME']]
            )

            message.body = """
Hello!

This is a test email from the Medicine Expiry Reminder System.

Email notification setup is working successfully.

Thank you!
            """

            mail.send(message)

        print("Test email sent successfully!")

    except Exception as error:
        print("Email sending failed.")
        print("Error:", error)
