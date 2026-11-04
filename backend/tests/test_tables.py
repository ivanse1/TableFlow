import pytest


pytestmark = pytest.mark.anyio


def table_payload(number=9001):
    return {
        "number": number,
        "capacity": 4,
        "x": 100,
        "y": 200,
    }


async def test_health(client):
    response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_table_crud(client):
    response = await client.post(
        "/api/tables",
        json=table_payload(),
    )

    assert response.status_code == 201, response.text

    created = response.json()
    table_id = created["id"]

    assert created["number"] == 9001
    assert created["capacity"] == 4

    response = await client.get("/api/tables")

    assert response.status_code == 200
    assert any(
        table["id"] == table_id
        for table in response.json()
    )

    response = await client.patch(
        f"/api/tables/{table_id}",
        json={"capacity": 6},
    )

    assert response.status_code == 200, response.text
    assert response.json()["capacity"] == 6
    assert response.json()["number"] == 9001

    response = await client.delete(f"/api/tables/{table_id}")

    assert response.status_code == 204

    response = await client.get("/api/tables")

    assert response.status_code == 200
    assert all(
        table["id"] != table_id
        for table in response.json()
    )


async def test_duplicate_number_and_session_recovery(client):
    response = await client.post(
        "/api/tables",
        json=table_payload(),
    )
    assert response.status_code == 201, response.text

    response = await client.post(
        "/api/tables",
        json=table_payload(),
    )
    assert response.status_code == 409

    response = await client.post(
        "/api/tables",
        json=table_payload(number=9002),
    )
    assert response.status_code == 201, response.text


@pytest.mark.parametrize("capacity", [0, -1])
async def test_invalid_capacity(client, capacity):
    payload = table_payload()
    payload["capacity"] = capacity

    response = await client.post("/api/tables", json=payload)

    assert response.status_code == 422


async def test_patch_rejects_null(client):
    response = await client.post(
        "/api/tables",
        json=table_payload(),
    )
    assert response.status_code == 201, response.text
    table_id = response.json()["id"]

    response = await client.patch(
        f"/api/tables/{table_id}",
        json={"capacity": None},
    )

    assert response.status_code == 422


async def test_patch_rejects_duplicate_number(client):
    first = await client.post(
        "/api/tables",
        json=table_payload(number=9001),
    )
    second = await client.post(
        "/api/tables",
        json=table_payload(number=9002),
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    table_id = second.json()["id"]

    response = await client.patch(
        f"/api/tables/{table_id}",
        json={"number": 9001},
    )

    assert response.status_code == 409


async def test_missing_table(client):
    response = await client.patch(
        "/api/tables/0",
        json={"capacity": 6},
    )
    assert response.status_code == 404

    response = await client.delete("/api/tables/0")
    assert response.status_code == 404