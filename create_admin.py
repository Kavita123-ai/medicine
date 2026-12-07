
from werkzeug.security import generate_password_hash
from database import get_db_connection
import getpass

print("=== Create Admin Account ===")

username = input("Enter admin username: ").strip()
email = input("Enter admin email: ").strip()
password = getpass.getpass("Enter admin password: ")
confirm_password = getpass.getpass("Confirm admin password: ")

if not username or not email or not password:
    print("All fields are required.")
    exit()

if password != confirm_password:
    print("Passwords do not match.")
    exit()

password_hash = generate_password_hash(password)

connection = get_db_connection()

if connection:
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO users (username, email, password, role)
            VALUES (%s, %s, %s, 'admin')
            """,
            (username, email, password_hash)
        )

        connection.commit()
        print("Admin account created successfully!")

    except Exception as error:
        connection.rollback()
        print("Error:", error)

    finally:
        cursor.close()
        connection.close()
else:
    print("Database connection failed.")
