import os
import secrets
import hashlib
import urllib.request
import urllib.error
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from pwdlib import PasswordHash
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.database import SessionLocal

router = APIRouter(prefix="/auth", tags=["Authentication"])
password_hasher = PasswordHash.recommended()

SESSION_COOKIE_NAME = "kiranai_session"
SESSION_DURATION_DAYS = int(os.getenv("SESSION_DURATION_DAYS", "7"))
OTP_MINUTES = int(os.getenv("AUTH_OTP_MINUTES", "10"))
OTP_RESEND_SECONDS = int(os.getenv("AUTH_OTP_RESEND_SECONDS", "60"))
OTP_MAX_ATTEMPTS = int(os.getenv("AUTH_OTP_MAX_ATTEMPTS", "5"))
OTP_PEPPER = os.getenv("AUTH_OTP_PEPPER", "")
COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EmailCodeRequest(BaseModel):
    email: EmailStr


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^\d{6}$")


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^\d{6}$")
    new_password: str = Field(min_length=12, max_length=128)


def normalized_email(value: str) -> str:
    return str(value).strip().lower()


def is_android_request(request: Request) -> bool:
    return request.headers.get("origin") == "https://localhost"


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_otp(code: str) -> str:
    # A server-side pepper prevents a database-only leak from directly exposing OTPs.
    return hashlib.sha256(f"{OTP_PEPPER}:{code}".encode("utf-8")).hexdigest()


def send_email(to_email: str, subject: str, html: str) -> None:
    """Send transactional email through Brevo's HTTPS API."""
    api_key = os.getenv("BREVO_API_KEY", "").strip()
    sender_email = os.getenv("BREVO_SENDER_EMAIL", "").strip()

    if not api_key or not sender_email:
        raise HTTPException(
            status_code=503,
            detail="Email service is not configured. Check BREVO_API_KEY and BREVO_SENDER_EMAIL."
        )

    payload = {
        "sender": {
            "name": "KiranAI",
            "email": sender_email
        },
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html,
        "textContent": "This email contains your KiranAI verification information."
    }

    request = urllib.request.Request(
        url="https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            if response.status not in (200, 201, 202):
                raise HTTPException(
                    status_code=502,
                    detail="The email provider did not accept the message."
                )
    except urllib.error.HTTPError as exc:
        # Do not log the response body: provider errors may contain personal data.
        print(f"KiranAI email provider returned HTTP {exc.code}.")
        raise HTTPException(
            status_code=502,
            detail="Email delivery failed. Check the Brevo sender and API configuration."
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print("KiranAI email provider connection failed.")
        raise HTTPException(
            status_code=502,
            detail="Email service is temporarily unavailable."
        ) from exc

def send_code_email(email: str, code: str, purpose: str) -> None:
    if purpose == "verify":
        subject = "Verify your KiranAI email"
        heading = "Verify your email address"
        intro = "Enter this code in KiranAI to activate your account."
    else:
        subject = "Your KiranAI password reset code"
        heading = "Reset your KiranAI password"
        intro = "Enter this code in KiranAI to reset your password."
    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:520px;margin:auto;padding:28px;color:#172033">
      <div style="font-size:24px;font-weight:800;color:#6258dc">KiranAI</div>
      <h2>{heading}</h2>
      <p>{intro}</p>
      <div style="font-size:32px;font-weight:800;letter-spacing:9px;background:#f2f3ff;padding:18px;border-radius:12px;text-align:center">{code}</div>
      <p>This code expires in {OTP_MINUTES} minutes and can be used only once.</p>
      <p style="color:#6b7280;font-size:12px">If you did not request this, you can ignore this email. KiranAI will never ask you to share your password.</p>
    </div>
    """
    send_email(email, subject, html)


def issue_otp(db, user_id: str, table: str):
    if not OTP_PEPPER:
        raise HTTPException(status_code=503, detail="OTP security is not configured. Set AUTH_OTP_PEPPER.")
    if table not in ("email_verification_codes", "password_reset_codes"):
        raise RuntimeError("Invalid OTP table.")

    recent = db.execute(text(f"""
        SELECT COUNT(*) FROM {table}
        WHERE user_id = CAST(:user_id AS UUID)
          AND created_at > CURRENT_TIMESTAMP - INTERVAL '15 minutes'
    """), {"user_id": user_id}).scalar_one()
    if recent >= 5:
        raise HTTPException(status_code=429, detail="Too many code requests. Please try again later.")

    cooldown = db.execute(text(f"""
        SELECT created_at FROM {table}
        WHERE user_id = CAST(:user_id AS UUID)
        ORDER BY created_at DESC LIMIT 1
    """), {"user_id": user_id}).scalar_one_or_none()
    if cooldown and cooldown > datetime.now(timezone.utc) - timedelta(seconds=OTP_RESEND_SECONDS):
        raise HTTPException(status_code=429, detail=f"Please wait {OTP_RESEND_SECONDS} seconds before requesting another code.")

    code = f"{secrets.randbelow(1_000_000):06d}"
    db.execute(text(f"""
        INSERT INTO {table} (user_id, code_hash, expires_at)
        VALUES (CAST(:user_id AS UUID), :code_hash, :expires_at)
    """), {
        "user_id": user_id,
        "code_hash": hash_otp(code),
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=OTP_MINUTES)
    })
    return code


def create_session(db, user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=SESSION_DURATION_DAYS)
    db.execute(text("""
        INSERT INTO user_sessions (user_id, token_hash, expires_at)
        VALUES (CAST(:user_id AS UUID), :token_hash, :expires_at)
    """), {
        "user_id": user_id,
        "token_hash": hash_session_token(token),
        "expires_at": expires_at
    })
    return token


def set_session_cookie(response: Response, token: str, request: Request):
    android_request = is_android_request(request)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_DURATION_DAYS * 24 * 60 * 60,
        httponly=True,
        secure=True if android_request else COOKIE_SECURE,
        samesite="none" if android_request else "lax",
        path="/"
    )


def get_current_user(request: Request):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Please log in to continue.")
    db = SessionLocal()
    try:
        user = db.execute(text("""
            SELECT u.id, u.full_name, u.email, u.role, u.is_verified, u.is_active,
                   u.subscription_plan, u.subscription_status
            FROM user_sessions s
            INNER JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = :token_hash
              AND s.revoked_at IS NULL
              AND s.expires_at > CURRENT_TIMESTAMP
              AND u.is_active = TRUE
        """), {"token_hash": hash_session_token(token)}).mappings().first()
        if not user:
            raise HTTPException(status_code=401, detail="Your session is invalid or expired.")
        return dict(user)
    finally:
        db.close()


@router.post("/register", status_code=201)
def register_user(request: RegisterRequest):
    email = normalized_email(request.email)
    full_name = request.full_name.strip()
    if len(full_name) < 2:
        raise HTTPException(status_code=422, detail="Please enter your full name.")

    db = SessionLocal()
    try:
        user_id = db.execute(text("""
            INSERT INTO users (full_name, email, password_hash, role, is_verified, subscription_plan, subscription_status)
            VALUES (:full_name, :email, :password_hash, 'user', FALSE, 'free', 'active')
            RETURNING id
        """), {
            "full_name": full_name,
            "email": email,
            "password_hash": password_hasher.hash(request.password)
        }).scalar_one()

        code = issue_otp(db, str(user_id), "email_verification_codes")
        db.commit()
        send_code_email(email, code, "verify")
        return {"message": "Account created. Check your email for the verification code.", "email": email}
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@router.post("/verify-email")
def verify_email(request: VerifyEmailRequest):
    email = normalized_email(request.email)
    db = SessionLocal()
    try:
        user = db.execute(text("SELECT id, is_verified FROM users WHERE email = :email"),
                          {"email": email}).mappings().first()
        if not user:
            raise HTTPException(status_code=400, detail="The verification code is invalid or expired.")
        if user["is_verified"]:
            return {"message": "Email is already verified. You can sign in."}

        row = db.execute(text("""
            SELECT id, code_hash, expires_at, attempts
            FROM email_verification_codes
            WHERE user_id = CAST(:user_id AS UUID) AND used_at IS NULL
            ORDER BY created_at DESC LIMIT 1
        """), {"user_id": str(user["id"])}).mappings().first()
        if not row or row["expires_at"] <= datetime.now(timezone.utc) or row["attempts"] >= OTP_MAX_ATTEMPTS:
            raise HTTPException(status_code=400, detail="The verification code is invalid or expired.")
        if not secrets.compare_digest(row["code_hash"], hash_otp(request.code)):
            db.execute(text("UPDATE email_verification_codes SET attempts = attempts + 1 WHERE id = :id"), {"id": row["id"]})
            db.commit()
            raise HTTPException(status_code=400, detail="The verification code is invalid or expired.")

        db.execute(text("UPDATE email_verification_codes SET used_at = CURRENT_TIMESTAMP WHERE id = :id"), {"id": row["id"]})
        db.execute(text("UPDATE users SET is_verified = TRUE, email_verified_at = CURRENT_TIMESTAMP WHERE id = CAST(:user_id AS UUID)"),
                   {"user_id": str(user["id"])})
        db.commit()
        return {"message": "Email verified successfully. You can now sign in."}
    finally:
        db.close()


@router.post("/resend-verification")
def resend_verification(request: EmailCodeRequest):
    email = normalized_email(request.email)
    db = SessionLocal()
    try:
        user = db.execute(text("SELECT id, is_verified FROM users WHERE email = :email"),
                          {"email": email}).mappings().first()
        # Generic response avoids revealing whether an account exists.
        if user and not user["is_verified"]:
            code = issue_otp(db, str(user["id"]), "email_verification_codes")
            db.commit()
            send_code_email(email, code, "verify")
        return {"message": "If the account needs verification, a code has been sent."}
    finally:
        db.close()


@router.post("/login")
def login_user(request: LoginRequest, response: Response, http_request: Request):
    email = normalized_email(request.email)
    db = SessionLocal()
    try:
        user = db.execute(text("""
            SELECT id, full_name, email, password_hash, role, is_active, is_verified,
                   subscription_plan, subscription_status
            FROM users WHERE LOWER(email) = :email
        """), {"email": email}).mappings().first()

        if not user or not password_hasher.verify(request.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        if not user["is_active"]:
            raise HTTPException(status_code=403, detail="This account is disabled.")
        if not user["is_verified"]:
            raise HTTPException(status_code=403, detail="Please verify your email before signing in. You can resend the verification code.")

        token = create_session(db, str(user["id"]))
        db.commit()
        set_session_cookie(response, token, http_request)
        return {"message": "Login successful.", "user": {
            "id": str(user["id"]), "full_name": user["full_name"], "email": user["email"],
            "role": user["role"], "subscription_plan": user["subscription_plan"],
            "subscription_status": user["subscription_status"]
        }}
    finally:
        db.close()


@router.post("/forgot-password")
def forgot_password(request: EmailCodeRequest):
    email = normalized_email(request.email)
    db = SessionLocal()
    try:
        user = db.execute(text("SELECT id, is_active FROM users WHERE email = :email"),
                          {"email": email}).mappings().first()
        if user and user["is_active"]:
            code = issue_otp(db, str(user["id"]), "password_reset_codes")
            db.commit()
            send_code_email(email, code, "reset")
        return {"message": "If an active account exists for this email, a password reset code has been sent."}
    finally:
        db.close()


@router.post("/reset-password")
def reset_password(request: ResetPasswordRequest):
    email = normalized_email(request.email)
    db = SessionLocal()
    try:
        user = db.execute(text("SELECT id FROM users WHERE email = :email AND is_active = TRUE"),
                          {"email": email}).mappings().first()
        if not user:
            raise HTTPException(status_code=400, detail="The reset code is invalid or expired.")

        row = db.execute(text("""
            SELECT id, code_hash, expires_at, attempts
            FROM password_reset_codes
            WHERE user_id = CAST(:user_id AS UUID) AND used_at IS NULL
            ORDER BY created_at DESC LIMIT 1
        """), {"user_id": str(user["id"])}).mappings().first()
        if not row or row["expires_at"] <= datetime.now(timezone.utc) or row["attempts"] >= OTP_MAX_ATTEMPTS:
            raise HTTPException(status_code=400, detail="The reset code is invalid or expired.")
        if not secrets.compare_digest(row["code_hash"], hash_otp(request.code)):
            db.execute(text("UPDATE password_reset_codes SET attempts = attempts + 1 WHERE id = :id"), {"id": row["id"]})
            db.commit()
            raise HTTPException(status_code=400, detail="The reset code is invalid or expired.")

        db.execute(text("UPDATE password_reset_codes SET used_at = CURRENT_TIMESTAMP WHERE id = :id"), {"id": row["id"]})
        db.execute(text("UPDATE users SET password_hash = :password_hash WHERE id = CAST(:user_id AS UUID)"),
                   {"password_hash": password_hasher.hash(request.new_password), "user_id": str(user["id"])})
        db.execute(text("""
            UPDATE user_sessions SET revoked_at = CURRENT_TIMESTAMP
            WHERE user_id = CAST(:user_id AS UUID) AND revoked_at IS NULL
        """), {"user_id": str(user["id"])})
        db.commit()
        return {"message": "Password updated successfully. Please sign in with your new password."}
    finally:
        db.close()


@router.get("/me")
def get_my_account(current_user: dict = Depends(get_current_user)):
    return {"user": {
        "id": str(current_user["id"]),
        "full_name": current_user.get("full_name"),
        "email": current_user["email"],
        "role": current_user["role"],
        "is_verified": current_user["is_verified"],
        "subscription_plan": current_user.get("subscription_plan", "free"),
        "subscription_status": current_user.get("subscription_status", "active")
    }}


@router.get("/plans")
def get_available_plans():
    # Premium checkout is intentionally not enabled until a payment provider is configured.
    return {"plans": [
        {"id": "free", "name": "Free", "description": "Core KiranAI workspace", "active_for_new_accounts": True},
        {"id": "premium", "name": "Premium", "description": "Expanded limits and premium capabilities when billing is enabled", "active_for_new_accounts": False}
    ]}


@router.post("/logout")
def logout_user(response: Response, request: Request):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        db = SessionLocal()
        try:
            db.execute(text("""
                UPDATE user_sessions SET revoked_at = CURRENT_TIMESTAMP
                WHERE token_hash = :token_hash AND revoked_at IS NULL
            """), {"token_hash": hash_session_token(token)})
            db.commit()
        finally:
            db.close()

    android_request = is_android_request(request)
    response.delete_cookie(
        key=SESSION_COOKIE_NAME, path="/", httponly=True,
        secure=True if android_request else COOKIE_SECURE,
        samesite="none" if android_request else "lax"
    )
    return {"message": "Logout successful."}


def require_admin(current_user: dict = Depends(get_current_user)):
    if (current_user.get("role") or "").strip().lower() != "admin":
        raise HTTPException(status_code=403, detail="Admin access required.")
    return current_user
