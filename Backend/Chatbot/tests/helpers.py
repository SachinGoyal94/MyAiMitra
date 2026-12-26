"""Small helpers shared by the API tests."""


def register(client, username="alice", password="wonderland123"):
    return client.post("/register", json={"username": username, "password": password})


def login(client, username="alice", password="wonderland123"):
    response = client.post("/token", data={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
