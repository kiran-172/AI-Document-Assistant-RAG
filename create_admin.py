
import getpass

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.database import SessionLocal
from backend.auth import password_hasher


def create_admin():
    print("\n=== KiranAI Admin Account Creation ===")

    email = input("Enter admin email: ").strip().lower()
    password = getpass.getpass("Enter admin password: ")
    confirm_password = getpass.getpass("Confirm admin password: ")

    if not email or "@" not in email:
        print("Invalid email address.")
        return

    if len(password) < 12 or len(password) > 128:
        print("Password must contain 12 to 128 characters.")
        return

    if password != confirm_password:
        print("Passwords do not match.")
        return

    db = SessionLocal()

    try:
        existing_user = db.execute(
            text("""
                SELECT id, role
                FROM users
                WHERE LOWER(email) = :email
            """),
            {"email": email}
        ).mappings().first()

        if existing_user:
            print(f"An account already exists with role: {existing_user['role']}")
            print("No account was changed.")
            return

        result = db.execute(
            text("""
                INSERT INTO users (
                    email,
                    password_hash,
                    role,
                    is_active,
                    is_verified
                )
                VALUES (
                    :email,
                    :password_hash,
                    'admin',
                    TRUE,
                    TRUE
                )
                RETURNING id
            """),
            {
                "email": email,
                "password_hash": password_hasher.hash(password)
            }
        )

        admin_id = result.scalar_one()
        db.commit()

        print("\nAdmin account created successfully!")
        print("Admin ID:", admin_id)
        print("Admin Email:", email)
        print("Role: admin")

    except IntegrityError:
        db.rollback()
        print("An account with this email already exists.")

    except Exception as error:
        db.rollback()
        print("Admin creation failed:", str(error))

    finally:
        db.close()


if __name__ == "__main__":
    create_admin()
