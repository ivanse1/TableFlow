from datetime import UTC, datetime, timedelta
from hashlib import scrypt
from secrets import compare_digest, token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from db_models import RestaurantDB, StaffAccountDB, StaffSessionDB
from dependencies import get_db
from onboard_restaurant import hash_password, token_digest

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
BROWSER_ORIGINS = ["http://127.0.0.1:5173", "http://localhost:5173"]
SESSION_COOKIE = "tableflow_session"
SESSION_HOURS = 8

bearer = HTTPBearer(auto_error=False)
DB = Annotated[Session, Depends(get_db)]


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AccountResponse(BaseModel):
    id: int
    email: str
    restaurant_id: int
    role: str
    password_change_required: bool


class SessionProfile(AccountResponse):
    restaurant_address: str | None
    time_zone: str


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


def invalid_credentials():
    return HTTPException(401, "Invalid credentials or session.", {"WWW-Authenticate": "Bearer"})


def verify_password(password: str, stored_hash: str | None) -> bool:
    # Do comparable work even when no account matches the email.
    stored = stored_hash or ("scrypt$131072$8$1$" + "00" * 16 + "$" + "00" * 64)
    try:
        algorithm, n, r, p, salt, digest = stored.split("$")
        if (algorithm, n, r, p) != ("scrypt", "131072", "8", "1"):
            return False
        actual = scrypt(
            password.encode("utf-8"), salt=bytes.fromhex(salt),
            n=131072, r=8, p=1, maxmem=256 * 1024 * 1024,
        )
        return compare_digest(actual, bytes.fromhex(digest)) and stored_hash is not None
    except ValueError:
        return False


def require_browser_origin(request: Request) -> None:
    if request.headers.get("origin") not in BROWSER_ORIGINS:
        raise HTTPException(403, "Untrusted request origin.")


class OwnerActivation(BaseModel):
    token: SecretStr
    password: SecretStr


@router.post("/owner-activation", status_code=204)
def activate_owner(data: OwnerActivation, db: DB, request: Request) -> None:
    require_browser_origin(request)
    token = data.token.get_secret_value()
    password = data.password.get_secret_value()
    if not 12 <= len(password) <= 128:
        raise HTTPException(422, "Password must be 12 to 128 characters.")
    if len(token) != 43:
        raise HTTPException(400, "Invalid or expired invitation.")

    owner = db.scalar(select(StaffAccountDB).where(
        StaffAccountDB.invitation_hash == token_digest(token),
        StaffAccountDB.role == "owner",
        StaffAccountDB.password_hash.is_(None),
    ).with_for_update())
    if owner is None or owner.invitation_expires_at is None or owner.invitation_expires_at <= datetime.now(UTC):
        raise HTTPException(400, "Invalid or expired invitation.")

    owner.password_hash = hash_password(password)
    owner.password_change_required = False
    owner.invitation_hash = None
    owner.invitation_expires_at = None
    db.commit()


def current_session(
    request: Request,
    db: DB,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> StaffSessionDB:
    if credentials is not None:
        token = credentials.credentials
    else:
        token = request.cookies.get(SESSION_COOKIE)
        if token and request.method not in {"GET", "HEAD", "OPTIONS"}:
            require_browser_origin(request)
    if not token:
        raise invalid_credentials()
    session = db.get(StaffSessionDB, token_digest(token))
    if session is None or session.expires_at <= datetime.now(UTC):
        raise invalid_credentials()
    return session


ActiveSession = Annotated[StaffSessionDB, Depends(current_session)]


@router.post("/login")
def login(data: LoginRequest, db: DB) -> TokenResponse:
    account = db.scalar(select(StaffAccountDB).where(
        StaffAccountDB.email == data.email.strip().lower(),
    ).with_for_update())
    if not verify_password(data.password, account.password_hash if account else None) or account is None:
        raise invalid_credentials()

    token = token_urlsafe(32)
    db.add(StaffSessionDB(
        token_hash=token_digest(token),
        account_id=account.id,
        expires_at=datetime.now(UTC) + timedelta(hours=SESSION_HOURS),
    ))
    db.commit()
    return TokenResponse(access_token=token)


@router.post("/browser-login", status_code=204)
def browser_login(data: LoginRequest, db: DB, request: Request, response: Response) -> None:
    require_browser_origin(request)
    token = login(data, db).access_token
    previous = request.cookies.get(SESSION_COOKIE)
    if previous:
        old_session = db.get(StaffSessionDB, token_digest(previous))
        if old_session is not None:
            db.delete(old_session)
            db.commit()
    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=SESSION_HOURS * 3600,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
        path="/api",
    )


def session_account(db: DB, session: ActiveSession) -> StaffAccountDB:
    account = db.get(StaffAccountDB, session.account_id)
    if account is None:
        raise invalid_credentials()
    return account


SessionAccount = Annotated[StaffAccountDB, Depends(session_account)]


def current_account(account: SessionAccount) -> StaffAccountDB:
    if account.password_change_required:
        raise HTTPException(403, "Change your temporary password first.")
    return account


CurrentAccount = Annotated[StaffAccountDB, Depends(current_account)]


@router.get("/me")
def me(account: SessionAccount, db: DB) -> SessionProfile:
    restaurant = db.get(RestaurantDB, account.restaurant_id)
    return SessionProfile(
        restaurant_address=restaurant.address,
        time_zone=restaurant.time_zone,
        id=account.id, email=account.email,
        restaurant_id=account.restaurant_id, role=account.role,
        password_change_required=account.password_change_required,
    )


@router.post("/password", status_code=204)
def change_password(data: PasswordChange, db: DB, session: ActiveSession, response: Response) -> None:
    account = db.scalar(select(StaffAccountDB).where(
        StaffAccountDB.id == session.account_id,
    ).with_for_update())
    if account is None or db.scalar(select(StaffSessionDB.token_hash).where(
        StaffSessionDB.token_hash == session.token_hash,
    )) is None or session.expires_at <= datetime.now(UTC):
        raise invalid_credentials()
    if not verify_password(data.current_password, account.password_hash):
        raise HTTPException(400, "Current password is incorrect.")
    if data.current_password == data.new_password:
        raise HTTPException(400, "Choose a different password.")

    account.password_hash = hash_password(data.new_password)
    account.password_change_required = False
    db.execute(delete(StaffSessionDB).where(StaffSessionDB.account_id == account.id))
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/api")


@router.post("/logout", status_code=204)
def logout(db: DB, session: ActiveSession, response: Response) -> None:
    db.delete(session)
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/api")
