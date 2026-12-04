"""Resolve a full restaurant address during operator onboarding."""

import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

GEOCODING_URL = "https://api.geoapify.com/v1/geocode/search"


def resolve_addresses(address: str) -> list[tuple[str, str]]:
    if not address.strip() or len(address) > 500:
        raise ValueError("Enter a full address of up to 500 characters.")

    api_key = os.getenv("GEOAPIFY_API_KEY", "").strip()
    if not api_key:
        raise ValueError("Set GEOAPIFY_API_KEY before onboarding a restaurant.")

    try:
        response = httpx.get(
            GEOCODING_URL,
            params={"text": address, "format": "json", "type": "building", "limit": 5, "apiKey": api_key},
            timeout=10,
        )
        response.raise_for_status()
        results = response.json()["results"]
        if not isinstance(results, list):
            raise ValueError
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise ValueError("Address lookup failed. Check the geocoding configuration and try again.") from None

    matches = []
    for result in results:
        formatted = result.get("formatted")
        time_zone = (result.get("timezone") or {}).get("name")
        if not formatted or len(formatted) > 500 or not time_zone or len(time_zone) > 100:
            continue
        if not all(result.get(field) for field in ("street", "housenumber", "country")):
            continue
        try:
            ZoneInfo(time_zone)
        except (ValueError, ZoneInfoNotFoundError):
            continue
        match = (formatted, time_zone)
        if match not in matches:
            matches.append(match)

    if not matches:
        raise ValueError("No complete address with a time zone was found. Check the street, number, city and country.")
    return matches
