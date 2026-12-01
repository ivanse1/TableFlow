from datetime import UTC, datetime, timedelta
from hashlib import scrypt, sha256
from secrets import compare_digest, token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from db_models import StaffAccountDB, StaffSessionDB
from dependencies import get_db

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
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


def token_digest(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def current_session(
    db: DB,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> StaffSessionDB:
    if credentials is None:
        raise invalid_credentials()
    session = db.get(StaffSessionDB, token_digest(credentials.credentials))
    if session is None or session.expires_at <= datetime.now(UTC):
        raise invalid_credentials()
    return session


ActiveSession = Annotated[StaffSessionDB, Depends(current_session)]


@router.post("/login")
def login(data: LoginRequest, db: DB) -> TokenResponse:
    account = db.scalar(select(StaffAccountDB).where(
        StaffAccountDB.email == data.email.strip().lower(),
    ))
    if not verify_password(data.password, account.password_hash if account else None) or account is None:
        raise invalid_credentials()

    token = token_urlsafe(32)
    db.add(StaffSessionDB(
        token_hash=token_digest(token),
        account_id=account.id,
        expires_at=datetime.now(UTC) + timedelta(hours=8),
    ))
    db.commit()
    return TokenResponse(access_token=token)


def current_account(db: DB, session: ActiveSession) -> StaffAccountDB:
    account = db.get(StaffAccountDB, session.account_id)
    if account is None:
        raise invalid_credentials()
    return account


CurrentAccount = Annotated[StaffAccountDB, Depends(current_account)]


@router.get("/me")
def me(account: CurrentAccount) -> AccountResponse:
    return AccountResponse(
        id=account.id, email=account.email,
        restaurant_id=account.restaurant_id, role=account.role,
    )


@router.post("/logout", status_code=204)
def logout(db: DB, session: ActiveSession) -> None:
    db.delete(session)
    db.commit()
