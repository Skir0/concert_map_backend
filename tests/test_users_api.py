import pytest


@pytest.mark.asyncio
async def test_user_crud(database_client):
    client, _ = database_client
    create_response = await client.post("/api/users", json={
        "name": "Test User",
        "age": 25,
        "city": "Minsk",
        "email": "test@example.com",
    })
    assert create_response.status_code == 201
    user = create_response.json()
    assert user["email"] == "test@example.com"

    user_id = user["id"]
    assert (await client.get(f"/api/users/{user_id}")).json() == user
    assert any(item["id"] == user_id for item in (await client.get("/api/users")).json())

    update_response = await client.patch(f"/api/users/{user_id}", json={"city": "Brest"})
    assert update_response.status_code == 200
    assert update_response.json()["city"] == "Brest"

    assert (await client.delete(f"/api/users/{user_id}")).status_code == 204
    assert (await client.get(f"/api/users/{user_id}")).status_code == 404