import sqlite3
from pathlib import Path

import pytest


@pytest.mark.parametrize("title", ["Primera tarea", "Segunda tarea"])
def test_client_uses_a_fresh_isolated_database(app, client, tmp_path, title):
    database = Path(app.config["DATABASE"])
    assert database == tmp_path / "taskflow-test.sqlite3"

    response = client.get("/")
    assert response.status_code == 200
    assert "Total: <strong>0</strong>" in response.get_data(as_text=True)
    with client.session_transaction() as session:
        token = session["csrf_token"]

    response = client.post(
        "/tasks",
        data={"csrf_token": token, "title": title, "priority": "media"},
    )
    assert response.status_code == 302
    assert title in client.get("/").get_data(as_text=True)
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT title FROM tasks").fetchall() == [(title,)]
