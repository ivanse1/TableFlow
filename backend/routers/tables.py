from typing import Annotated
from psycopg.errors import UniqueViolation

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from dependencies import get_db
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
):
    statement = select(RestaurantTableDB).order_by(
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
):
    table = RestaurantTableDB(**table_data.model_dump())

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
):
    table = session.get(RestaurantTableDB, table_id)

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
):
    table = session.get(RestaurantTableDB, table_id)

    if table is None:
        raise HTTPException(
            status_code=404,
            detail="Table not found.",
        )

    session.delete(table)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete a table with existing references.",
        )