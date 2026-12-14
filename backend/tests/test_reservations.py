import pytest


pytestmark = pytest.mark.anyio


@pytest.fixture
async def table_ids(client):
    ids = []

    for number in (9101, 9102):
        response = await client.post(
            "/api/tables",
            json={
                "number": number,
                "capacity": 4,
                "x": 0,
                "y": 0,
            },
        )

        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])

    return ids


def reservation_payload(table_ids, **changes):
    payload = {
        "guest_name": "Test Guest",
        "guest_count": 2,
        "starts_at": "2026-11-04T18:00:00+02:00",
        "ends_at": "2026-11-04T19:00:00+02:00",
        "table_ids": table_ids,
    }
    payload.update(changes)
    return payload


async def test_reservation_crud(client, table_ids):
    response = await client.post(
        "/api/reservations",
        json=reservation_payload(table_ids),
    )

    assert response.status_code == 201, response.text

    reservation = response.json()
    reservation_id = reservation["id"]

    assert set(reservation["table_ids"]) == set(table_ids)

    response = await client.get("/api/reservations")

    assert response.status_code == 200
    assert any(
        item["id"] == reservation_id
        for item in response.json()
    )

    response = await client.patch(
        f"/api/reservations/{reservation_id}",
        params={"version": 1},
        json={
            "guest_name": "Updated Guest",
            "table_ids": [table_ids[1]],
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["guest_name"] == "Updated Guest"
    assert response.json()["table_ids"] == [table_ids[1]]
    assert response.json()["guest_count"] == 2

    response = await client.delete(
        f"/api/reservations/{reservation_id}",
        params={"version": 2},
    )

    assert response.status_code == 204

    response = await client.get("/api/reservations")

    assert response.status_code == 200
    archived = next(
        item for item in response.json() if item["id"] == reservation_id
    )
    assert archived["status"] == "cancelled"
    assert archived["table_ids"] == [table_ids[1]]

    replacement = await client.post(
        "/api/reservations",
        json=reservation_payload([table_ids[1]]),
    )
    assert replacement.status_code == 201, replacement.text


async def test_reservation_status_transitions(client, table_ids):
    created = await client.post(
        "/api/reservations",
        json=reservation_payload([table_ids[0]]),
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "scheduled"
    path = f"/api/reservations/{created.json()['id']}/status"

    invalid = await client.patch(path, params={"version": 1}, json={"status": "departed"})
    assert invalid.status_code == 409

    arrived = await client.patch(path, params={"version": 1}, json={"status": "arrived"})
    assert arrived.status_code == 200, arrived.text
    assert arrived.json()["status"] == "arrived"

    departed = await client.patch(path, params={"version": 2}, json={"status": "departed"})
    assert departed.status_code == 200, departed.text
    assert departed.json()["status"] == "departed"

    original_arrival = arrived.json()["arrived_at"]
    assert original_arrival is not None
    assert departed.json()["departed_at"] is not None

    restored = await client.patch(path, params={"version": 3}, json={"status": "arrived"})
    assert restored.status_code == 200, restored.text
    assert restored.json()["arrived_at"] == original_arrival
    assert restored.json()["departed_at"] is None

    reset = await client.patch(path, params={"version": 4}, json={"status": "scheduled"})
    assert reset.status_code == 200, reset.text
    assert reset.json()["arrived_at"] is None
    assert [event["status"] for event in reset.json()["status_history"]] == [
        "arrived", "departed", "arrived", "scheduled",
    ]


async def test_departure_undo_rejects_rebooked_interval(client, table_ids):
    payload = reservation_payload([table_ids[0]])
    created = await client.post("/api/reservations", json=payload)
    assert created.status_code == 201, created.text
    path = f"/api/reservations/{created.json()['id']}/status"

    for version, status in enumerate(("arrived", "departed"), start=1):
        response = await client.patch(path, params={"version": version}, json={"status": status})
        assert response.status_code == 200, response.text

    replacement = await client.post("/api/reservations", json=payload)
    assert replacement.status_code == 201, replacement.text
    restored = await client.patch(path, params={"version": 3}, json={"status": "arrived"})
    assert restored.status_code == 409


@pytest.mark.parametrize(("year", "expected"), [(2000, 200), (2099, 409)])
async def test_no_show_requires_started_reservation(client, table_ids, year, expected):
    payload = reservation_payload(
        [table_ids[0]], starts_at=f"{year}-01-01T18:00:00Z",
        ends_at=f"{year}-01-01T19:00:00Z",
    )
    created = await client.post("/api/reservations", json=payload)
    assert created.status_code == 201, created.text
    path = f"/api/reservations/{created.json()['id']}/status"
    response = await client.patch(path, params={"version": 1}, json={"status": "no_show"})
    assert response.status_code == expected, response.text
    if expected == 200:
        assert response.json()["status"] == "no_show"

        restored = await client.patch(path, params={"version": 2}, json={"status": "scheduled"})
        assert restored.status_code == 200, restored.text
        assert restored.json()["status"] == "scheduled"
        event = restored.json()["status_history"][-1]
        assert (event["previous_status"], event["status"]) == ("no_show", "scheduled")

        marked_again = await client.patch(path, params={"version": 3}, json={"status": "no_show"})
        assert marked_again.status_code == 200, marked_again.text
        replacement = await client.post("/api/reservations", json=payload)
        assert replacement.status_code == 201, replacement.text
        blocked = await client.patch(path, params={"version": 4}, json={"status": "scheduled"})
        assert blocked.status_code == 409


@pytest.mark.parametrize(
    ("starts_at", "ends_at", "expected_status"),
    [
        (
            "2026-11-04T18:30:00+02:00",
            "2026-11-04T19:30:00+02:00",
            409,
        ),
        (
            "2026-11-04T19:00:00+02:00",
            "2026-11-04T20:00:00+02:00",
            201,
        ),
        (
            "2026-11-04T17:00:00+02:00",
            "2026-11-04T18:00:00+02:00",
            201,
        ),
    ],
)
async def test_reservation_time_boundaries(
    client,
    table_ids,
    starts_at,
    ends_at,
    expected_status,
):
    response = await client.post(
        "/api/reservations",
        json=reservation_payload([table_ids[0]]),
    )
    assert response.status_code == 201, response.text

    response = await client.post(
        "/api/reservations",
        json=reservation_payload(
            [table_ids[0]],
            starts_at=starts_at,
            ends_at=ends_at,
        ),
    )

    assert response.status_code == expected_status, response.text


async def test_same_time_on_different_tables(client, table_ids):
    for table_id in table_ids:
        response = await client.post(
            "/api/reservations",
            json=reservation_payload([table_id]),
        )

        assert response.status_code == 201, response.text


async def test_reassignment_conflict(client, table_ids):
    first = await client.post(
        "/api/reservations",
        json=reservation_payload([table_ids[0]]),
    )
    second = await client.post(
        "/api/reservations",
        json=reservation_payload([table_ids[1]]),
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    reservation_id = second.json()["id"]

    response = await client.patch(
        f"/api/reservations/{reservation_id}",
        params={"version": 1},
        json={"table_ids": [table_ids[0]]},
    )

    assert response.status_code == 409

    response = await client.get("/api/reservations")
    assert response.status_code == 200

    unchanged = next(
        item
        for item in response.json()
        if item["id"] == reservation_id
    )

    assert unchanged["table_ids"] == [table_ids[1]]


@pytest.mark.parametrize(
    "changes",
    [
        {"guest_count": 0},
        {"guest_name": ""},
        {"ends_at": "2026-11-04T17:00:00+02:00"},
    ],
)
async def test_invalid_reservation(client, table_ids, changes):
    response = await client.post(
        "/api/reservations",
        json=reservation_payload(table_ids, **changes),
    )

    assert response.status_code == 422


async def test_duplicate_table_ids(client, table_ids):
    response = await client.post(
        "/api/reservations",
        json=reservation_payload(
            [table_ids[0], table_ids[0]]
        ),
    )

    assert response.status_code == 422


async def test_missing_table(client):
    response = await client.post(
        "/api/reservations",
        json=reservation_payload([0]),
    )

    assert response.status_code == 404


async def test_missing_reservation(client):
    response = await client.patch(
        "/api/reservations/0",
        params={"version": 1},
        json={"guest_name": "Updated Guest"},
    )
    assert response.status_code == 404

    response = await client.delete("/api/reservations/0", params={"version": 1})
    assert response.status_code == 404

async def test_reservation_details_are_optional_and_independently_editable(client):
    path = "/api/reservations"
    details = {
        "guest_email": "guest@example.com",
        "guest_phone": "+358 40 123 4567",
        "internal_notes": "Prefers a quiet table.",
        "source": "phone",
    }
    for invalid in ({"guest_email": "invalid"}, {"guest_phone": "no digits"}, {"source": "invalid"}):
        response = await client.post(path, json=reservation_payload([], **invalid))
        assert response.status_code == 422

    created = await client.post(path, json=reservation_payload([], **details))
    assert created.status_code == 201
    reservation_id = created.json()["id"]
    assert {key: created.json()[key] for key in details} == details

    response = await client.patch(f"{path}/{reservation_id}", params={"version": 1}, json={
        "guest_email": None,
        "internal_notes": None,
        "source": "email",
    })
    assert response.status_code == 200
    listing = await client.get(path)
    saved = next(item for item in listing.json() if item["id"] == reservation_id)
    assert saved["guest_email"] is None
    assert saved["internal_notes"] is None
    assert saved["guest_phone"] == details["guest_phone"]
    assert saved["source"] == "email"
    assert (await client.patch(f"{path}/{reservation_id}", params={"version": 2}, json={"guest_name": None})).status_code == 422

    no_details = await client.post(path, json=reservation_payload([]))
    assert no_details.status_code == 201
    assert all(no_details.json()[key] is None for key in details)


async def test_cannot_delete_table_linked_to_reservation(client, table_ids):
    table_id = table_ids[0]
    created = await client.post("/api/reservations", json=reservation_payload([table_id]))
    assert created.status_code == 201
    deletion = await client.delete(f"/api/tables/{table_id}")
    assert deletion.status_code == 409
    listing = await client.get("/api/reservations")
    reservation = next(item for item in listing.json() if item["id"] == created.json()["id"])
    assert reservation["table_ids"] == [table_id]


async def test_retire_table_preserves_history_and_requires_moving_future_booking(client, table_ids):
    source, target = table_ids
    old = await client.post("/api/reservations", json=reservation_payload(
        [source], starts_at="2000-01-01T18:00:00Z", ends_at="2000-01-01T19:00:00Z",
    ))
    future = await client.post("/api/reservations", json=reservation_payload(
        [source], starts_at="2099-01-01T18:00:00Z", ends_at="2099-01-01T19:00:00Z",
    ))
    assert old.status_code == future.status_code == 201
    retire = f"/api/tables/{source}/retire"
    response = await client.post(retire)
    assert response.status_code == 409
    assert response.json()["detail"]["reservation_ids"] == [future.json()["id"]]

    url = f"/api/reservations/{future.json()['id']}"
    replacement = {"replace_table": {"source_id": source, "target_id": target}}
    assert (await client.patch(url, params={"version": 1}, json={**replacement, "guest_count": 5})).status_code == 422
    conflict = await client.post("/api/reservations", json=reservation_payload(
        [target], starts_at="2099-01-01T18:00:00Z", ends_at="2099-01-01T19:00:00Z",
    ))
    assert conflict.status_code == 201
    assert (await client.patch(url, params={"version": 1}, json=replacement)).status_code == 409
    assert (await client.delete(f"/api/reservations/{conflict.json()['id']}", params={"version": 1})).status_code == 204
    moved = await client.patch(url, params={"version": 1}, json=replacement)
    assert moved.status_code == 200
    assert moved.json()["table_ids"] == [target]
    assert (await client.patch(url, params={"version": 2}, json=replacement)).status_code == 409
    assert (await client.post(retire)).status_code == 204
    listing = await client.get("/api/tables")
    assert source not in {table["id"] for table in listing.json()}

    listing = await client.get("/api/reservations")
    history = next(item for item in listing.json() if item["id"] == old.json()["id"])
    assert history["table_ids"] == [source]
    assert (await client.post("/api/reservations", json=reservation_payload([source]))).status_code == 404
    assert (await client.patch(url, params={"version": 2}, json={"table_ids": [source]})).status_code == 409


async def test_stale_reservation_writes(client, table_ids):
    path = "/api/reservations"
    created = await client.post(path, json=reservation_payload(table_ids))
    original = created.json()
    assert original["version"] == 1
    url = f"{path}/{original['id']}"
    old = {"version": original["version"]}
    change = {"guest_name": "First editor"}
    assert (await client.patch(url, json=change)).status_code == 422
    saved = await client.patch(url, params=old, json=change)
    assert saved.json()["version"] == 2

    for result in (
        await client.patch(url, params=old, json={"guest_name": "Second editor"}),
        await client.patch(url + "/status", params=old, json={"status": "arrived"}),
        await client.delete(url, params=old),
    ):
        assert result.status_code == 409
        assert "has changed" in result.json()["detail"]

    rows = (await client.get(path)).json()
    current = next(row for row in rows if row["id"] == original["id"])
    assert current == saved.json()
    arrived = await client.patch(
        url + "/status", params={"version": current["version"]}, json={"status": "arrived"},
    )
    assert arrived.json()["version"] == 3
