"""Create a restaurant and its first owner from the operator console."""

import argparse
from getpass import getpass
from hashlib import scrypt
from secrets import token_bytes

from sqlalchemy.exc import IntegrityError

from database import SessionLocal
from db_models import RestaurantDB, StaffAccountDB
from services.geocoding import resolve_addresses


def hash_password(password: str) -> str:
    salt = token_bytes(16)
    digest = scrypt(
        password.encode("utf-8"), salt=salt, n=2**17, r=8, p=1,
        maxmem=256 * 1024 * 1024,
    )
    return f"scrypt$131072$8$1${salt.hex()}${digest.hex()}"


def create_restaurant_owner(
    name: str, email: str, password: str, *, location: tuple[str, str],
) -> int:
    address, time_zone = location
    name = name.strip()
    email = email.strip().lower()
    if not 1 <= len(name) <= 100:
        raise ValueError("Restaurant name must be 1 to 100 characters.")
    if len(email) > 254 or email.count("@") != 1 or any(c.isspace() for c in email):
        raise ValueError("Enter a valid owner email address.")
    if not all(email.split("@")):
        raise ValueError("Enter a valid owner email address.")
    if not 12 <= len(password) <= 128:
        raise ValueError("Password must be 12 to 128 characters.")

    password_hash = hash_password(password)
    with SessionLocal.begin() as session:
        restaurant = RestaurantDB(name=name, address=address, time_zone=time_zone)
        session.add(restaurant)
        session.flush()
        restaurant_id = restaurant.id
        session.add(StaffAccountDB(
            email=email,
            password_hash=password_hash,
            restaurant_id=restaurant_id,
            role="owner",
        ))
    return restaurant_id


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--address", required=True, help="Street, number, postal code, city and country")
    args = parser.parse_args()

    try:
        matches = resolve_addresses(args.address.strip())
    except ValueError as error:
        parser.exit(2, f"{error}\n")
    for number, (address, time_zone) in enumerate(matches, start=1):
        print(f"{number}. {address} ({time_zone})")
    choice = input("Confirm the correct address by number, or press Enter to cancel: ").strip()
    if choice not in {str(number) for number in range(1, len(matches) + 1)}:
        parser.exit(2, "Onboarding cancelled.\n")
    location = matches[int(choice) - 1]

    password = getpass("Temporary owner password: ")
    if password != getpass("Repeat password: "):
        parser.exit(2, "Passwords do not match.\n")

    try:
        restaurant_id = create_restaurant_owner(args.name, args.email, password, location=location)
    except ValueError as error:
        parser.exit(2, f"{error}\n")
    except IntegrityError:
        parser.exit(1, "Could not create the owner. Check whether the email is already registered.\n")

    print(f"Created restaurant {restaurant_id} and its owner.")


if __name__ == "__main__":
    main()
