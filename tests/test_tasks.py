import sqlite3
from contextlib import closing

import pytest
from markupsafe import escape

from app import create_app, normalize_search


@pytest.fixture
def token(client):
    client.get("/")
    with client.session_transaction() as session:
        return session["csrf_token"]


@pytest.fixture
def create_task(client, token):
    def create(**overrides):
        data = {
            "csrf_token": token,
            "title": "Preparar informe",
            "description": "Revisar fuentes",
            "priority": "media",
            "due_date": "2027-05-10",
        }
        data.update(overrides)
        return client.post("/tasks", data=data)

    return create


def stored_tasks(app):
    with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
        return connection.execute(
            "SELECT id, title, description, priority, due_date, completed "
            "FROM tasks ORDER BY id"
        ).fetchall()


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (
            {"title": "  Reunión  ", "description": "  Planificación  ", "priority": "alta"},
            (1, "Reunión", "Planificación", "alta", "2027-05-10", 0),
        ),
        (
            {"title": "Tarea mínima", "description": "", "priority": "baja", "due_date": ""},
            (1, "Tarea mínima", "", "baja", None, 0),
        ),
    ],
)
def test_create_valid_task_persists_in_sqlite(app, create_task, values, expected):
    response = create_task(**values)
    assert response.status_code == 302
    assert stored_tasks(app) == [expected]

    restarted = create_app({
        "TESTING": True,
        "DATABASE": app.config["DATABASE"],
        "SECRET_KEY": "restart-test-key",
    })
    assert expected[1] in restarted.test_client().get("/").get_data(as_text=True)
    assert stored_tasks(restarted) == [expected]


def test_home_renders_tasks_details_and_global_counts(client, create_task):
    assert "No hay tareas que coincidan" in client.get("/").get_data(as_text=True)
    create_task(title="Primera", description="Detalle primero", priority="alta")
    create_task(title="Segunda", description="", priority="baja", due_date="")

    html = client.get("/").get_data(as_text=True)
    assert html.index("Segunda</h3>") < html.index("Primera</h3>")
    assert "Detalle primero" in html
    assert "Prioridad alta" in html
    assert "Fecha límite: 2027-05-10" in html
    assert "Total: <strong>2</strong>" in html
    assert "Pendientes: <strong>2</strong>" in html
    assert "Completadas: <strong>0</strong>" in html


def test_toggle_changes_state_in_sqlite_and_filtered_list(app, client, token, create_task):
    create_task()
    assert client.post("/tasks/1/toggle", data={"csrf_token": token}).status_code == 302
    assert stored_tasks(app)[0][-1] == 1
    assert "Preparar informe" in client.get("/?state=completadas").get_data(as_text=True)
    assert "Preparar informe" not in client.get("/?state=pendientes").get_data(as_text=True)

    assert client.post("/tasks/1/toggle", data={"csrf_token": token}).status_code == 302
    assert stored_tasks(app)[0][-1] == 0
    assert "Preparar informe" in client.get("/?state=pendientes").get_data(as_text=True)


def test_edit_persists_fields_without_changing_completion(app, client, token, create_task):
    create_task()
    client.post("/tasks/1/toggle", data={"csrf_token": token})
    page = client.get("/tasks/1/edit")
    assert page.status_code == 200
    assert 'value="Preparar informe"' in page.get_data(as_text=True)

    response = client.post("/tasks/1/edit", data={
        "csrf_token": token,
        "title": "  Informe final  ",
        "description": "Cambios realizados",
        "priority": "alta",
        "due_date": "",
    })
    assert response.status_code == 302
    assert stored_tasks(app) == [(1, "Informe final", "Cambios realizados", "alta", None, 1)]
    html = client.get("/").get_data(as_text=True)
    assert "Informe final" in html
    assert "Cambios realizados" in html
    assert "Completada" in html


def test_delete_confirmation_does_not_delete_until_post(app, client, token, create_task):
    create_task(title="Conservar hasta confirmar")
    confirmation = client.get("/tasks/1/delete")
    assert confirmation.status_code == 200
    assert "Conservar hasta confirmar" in confirmation.get_data(as_text=True)
    assert "Cancelar" in confirmation.get_data(as_text=True)
    assert len(stored_tasks(app)) == 1

    assert client.post("/tasks/1/delete", data={"csrf_token": token}).status_code == 302
    assert stored_tasks(app) == []
    assert "Conservar hasta confirmar" not in client.get("/").get_data(as_text=True)
    assert client.get("/tasks/1/delete").status_code == 404


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_empty_titles_rejected_when_creating_and_editing(app, client, token, create_task, title):
    response = create_task(title=title)
    assert response.status_code == 400
    assert "El título es obligatorio." in response.get_data(as_text=True)
    assert stored_tasks(app) == []

    create_task()
    original = stored_tasks(app)
    response = client.post("/tasks/1/edit", data={
        "csrf_token": token, "title": title, "description": "Cambios",
        "priority": "alta", "due_date": "",
    })
    assert response.status_code == 400
    assert "El título es obligatorio." in response.get_data(as_text=True)
    assert stored_tasks(app) == original


@pytest.mark.parametrize("title", ["Reunión: año 2027 / 50%", 'O\'Brien & <script>alert("x")</script>'])
def test_special_characters_are_stored_and_html_escaped(app, client, create_task, title):
    assert create_task(title=title).status_code == 302
    assert stored_tasks(app)[0][1] == title
    html = client.get("/").get_data(as_text=True)
    assert str(escape(title)) in html
    if "<script>" in title:
        assert "<script>" not in html


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/tasks/999/edit"),
        ("POST", "/tasks/999/edit"),
        ("POST", "/tasks/999/toggle"),
        ("GET", "/tasks/999/delete"),
        ("POST", "/tasks/999/delete"),
    ],
)
def test_missing_task_returns_404_without_changing_data(app, client, token, create_task, method, path):
    create_task()
    original = stored_tasks(app)
    response = client.open(path, method=method, data={
        "csrf_token": token, "title": "Cambio", "priority": "alta",
    })
    assert response.status_code == 404
    assert "No se encontró" in response.get_data(as_text=True)
    assert stored_tasks(app) == original


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Reunión", "reunion"), ("REUNIO\u0301N", "reunion"), ("Árbol", "arbol")],
)
def test_normalize_search_ignores_accents_and_case(text, expected):
    assert normalize_search(text) == expected
