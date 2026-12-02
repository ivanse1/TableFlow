from typing import Literal

from fastapi import APIRouter, HTTPException
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy.exc import IntegrityError

from db_models import StaffAccountDB
from onboard_restaurant import hash_password
from routers.auth import AccountResponse, CurrentAccount, DB

router = APIRouter(prefix="/api/staff", tags=["Staff"])


class StaffCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=254)
    role: Literal["manager", "staff"]
    temporary_password: str = Field(min_length=12, max_length=128)


@router.post("", status_code=201)
def create_staff(data: StaffCreate, account: CurrentAccount, db: DB) -> AccountResponse:
    allowed_roles = {"owner": {"manager", "staff"}, "manager": {"staff"}}
    if data.role not in allowed_roles.get(account.role, set()):
        raise HTTPException(403, "You cannot create an account with this role.")

    employee = StaffAccountDB(
        email=data.email.lower(),
        role=data.role,
        restaurant_id=account.restaurant_id,
        password_hash=hash_password(data.temporary_password),
        password_change_required=True,
    )
    db.add(employee)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if isinstance(error.orig, UniqueViolation):
            raise HTTPException(409, "This email is already in use.") from error
        raise

    return AccountResponse(
        id=employee.id,
        email=employee.email,
        restaurant_id=employee.restaurant_id,
        role=employee.role,
        password_change_required=employee.password_change_required,
    )
