"""Create a restaurant and its first owner from the operator console."""

import argparse
from datetime import UTC, datetime, timedelta
from hashlib import scrypt, sha256
from secrets import token_bytes, token_urlsafe
from urllib.parse import urlsplit

from sqlalchemy import select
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


def token_digest(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def issue_invitation(owner: StaffAccountDB) -> str:
    token = token_urlsafe(32)
    owner.invitation_hash = token_digest(token)
    owner.invitation_expires_at = datetime.now(UTC) + timedelta(hours=24)
    return token


def reissue_invitation(email: str) -> str:
    with SessionLocal.begin() as session:
        owner = session.scalar(select(StaffAccountDB).where(
            StaffAccountDB.email == email.strip().lower(),
            StaffAccountDB.role == "owner",
            StaffAccountDB.password_hash.is_(None),
        ).with_for_update())
        if owner is None:
            raise ValueError("No pending owner invitation exists for this email.")
        return issue_invitation(owner)


def create_restaurant_owner(
    name: str, email: str, *, location: tuple[str, str],
) -> tuple[int, str]:
    address, time_zone = location
    name = name.strip()
    email = email.strip().lower()
    if not 1 <= len(name) <= 100:
        raise ValueError("Restaurant name must be 1 to 100 characters.")
    if len(email) > 254 or email.count("@") != 1 or any(c.isspace() for c in email):
        raise ValueError("Enter a valid owner email address.")
    if not all(email.split("@")):
        raise ValueError("Enter a valid owner email address.")
    with SessionLocal.begin() as session:
        restaurant = RestaurantDB(name=name, address=address, time_zone=time_zone)
        session.add(restaurant)
        session.flush()
        restaurant_id = restaurant.id
        owner = StaffAccountDB(email=email, restaurant_id=restaurant_id, role="owner")
        token = issue_invitation(owner)
        session.add(owner)
    return restaurant_id, token


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name")
    parser.add_argument("--email", required=True)
    parser.add_argument("--address", help="Street, number, postal code, city and country")
    parser.add_argument("--reissue", action="store_true")
    parser.add_argument("--app-url", default="http://127.0.0.1:5173")
    args = parser.parse_args()
    app_url = urlsplit(args.app_url)
    local_http = app_url.scheme == "http" and app_url.hostname in {"localhost", "127.0.0.1"}
    if (
        not app_url.hostname or app_url.username is not None or app_url.password is not None
        or app_url.query or app_url.fragment or app_url.path not in {"", "/"}
        or (app_url.scheme != "https" and not local_http)
    ):
        parser.error("Provide the HTTPS application origin or a localhost development URL.")

    try:
        if args.reissue:
            if args.name or args.address:
                parser.error("--reissue takes an email without a restaurant name or address.")
            token = reissue_invitation(args.email)
        else:
            if not args.name or not args.address:
                parser.error("--name and --address are required for new restaurants.")
            matches = resolve_addresses(args.address.strip())
            for number, (address, time_zone) in enumerate(matches, start=1):
                print(f"{number}. {address} ({time_zone})")
            choice = input("Confirm the correct address by number, or press Enter to cancel: ").strip()
            if choice not in {str(number) for number in range(1, len(matches) + 1)}:
                parser.exit(2, "Onboarding cancelled.\n")
            restaurant_id, token = create_restaurant_owner(
                args.name, args.email, location=matches[int(choice) - 1],
            )
            print(f"Created restaurant {restaurant_id} and its owner.")
    except ValueError as error:
        parser.exit(2, f"{error}\n")
    except IntegrityError:
        parser.exit(1, "Could not create the owner. Check whether the email is already registered.\n")

    print(f"Owner invitation (valid for 24 hours): {args.app_url.rstrip('/')}/#invite={token}")


if __name__ == "__main__":
    main()
