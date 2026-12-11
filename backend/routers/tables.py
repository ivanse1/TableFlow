from typing import Annotated
from psycopg.errors import UniqueViolation

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from dependencies import get_db
from routers.auth import CurrentAccount
from db_models import RestaurantTableDB
from models import (
    RestaurantTable,
    RestaurantTableCreate,
    RestaurantTableUpdate,
)

router = APIRouter(
    prefix="/api/tables",
    tags=["Tables"],
)

@router.get("", response_model=list[RestaurantTable])
def get_tables(
    session: Annotated[Session, Depends(get_db)],
    account: CurrentAccount,
):
    statement = select(RestaurantTableDB).where(
        RestaurantTableDB.restaurant_id == account.restaurant_id
    ).order_by(
        RestaurantTableDB.number
    )
    return session.scalars(statement).all()


@router.post(
    "",
    response_model=RestaurantTable,
    status_code=201,
)
def create_table(
    table_data: RestaurantTableCreate,
    session: Annotated[Session, Depends(get_db)],
    account: CurrentAccount,
):
    require_table_manager(account.role)
    table = RestaurantTableDB(restaurant_id=account.restaurant_id, **table_data.model_dump())

    session.add(table)

    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()

        if isinstance(error.orig, UniqueViolation):
            raise HTTPException(
                status_code=409,
                detail="Table number already exists.",
            ) from error

        raise

    session.refresh(table)
    return table


@router.patch(
    "/{table_id}",
    response_model=RestaurantTable,
)
def update_table(
    table_id: int,
    table_data: RestaurantTableUpdate,
    session: Annotated[Session, Depends(get_db)],
    account: CurrentAccount,
):
    require_table_manager(account.role)
    table = session.scalar(select(RestaurantTableDB).where(
        RestaurantTableDB.id == table_id,
        RestaurantTableDB.restaurant_id == account.restaurant_id,
    ))

    if table is None:
        raise HTTPException(
            status_code=404,
            detail="Table not found.",
        )

    changes = table_data.model_dump(exclude_unset=True)

    if any(value is None for value in changes.values()):
        raise HTTPException(
            status_code=422,
            detail="Null values are not allowed.",
        )

    for field, value in changes.items():
        setattr(table, field, value)

    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()

        if isinstance(error.orig, UniqueViolation):
            raise HTTPException(
                status_code=409,
                detail="Table number already exists.",
            ) from error

        raise

    session.refresh(table)
    return table


@router.delete("/{table_id}", status_code=204)
def delete_table(
    table_id: int,
    session: Annotated[Session, Depends(get_db)],
    account: CurrentAccount,
):
    require_table_manager(account.role)
    try:
        # Keep reservation links intact and let the database enforce the foreign key.
        result = session.execute(delete(RestaurantTableDB).where(
            RestaurantTableDB.id == table_id,
            RestaurantTableDB.restaurant_id == account.restaurant_id,
        ))
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Table not found.")
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete a table with existing references.",
        )

def require_table_manager(role: str) -> None:
    if role not in {"owner", "manager"}:
        raise HTTPException(status_code=403, detail="Table management requires a manager or owner.")
