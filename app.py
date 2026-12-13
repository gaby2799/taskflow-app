import hmac
import secrets
import sqlite3
import unicodedata
from datetime import date
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for


def normalize_search(text):
    return "".join(
        char for char in unicodedata.normalize("NFD", text.casefold())
        if not unicodedata.combining(char)
    )


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=secrets.token_hex(32),
        DATABASE=str(Path(app.instance_path) / "taskflow.sqlite3"),
    )
    if test_config:
        app.config.update(test_config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
            g.db.create_function("normalize_search", 1, normalize_search)
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    with app.app_context():
        get_db().execute(
            """CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                priority TEXT NOT NULL CHECK (priority IN ('baja', 'media', 'alta')),
                due_date TEXT,
                completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1))
            )"""
        )
        get_db().commit()

    def csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        return session["csrf_token"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            expected = session.get("csrf_token", "")
            supplied = request.form.get("csrf_token", "")
            if not expected or not hmac.compare_digest(expected, supplied):
                abort(400, description="La sesión del formulario ha caducado. Recarga la página e inténtalo de nuevo.")

    def get_task(task_id):
        task = get_db().execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if task is None:
            abort(404)
        return task

    def task_values():
        return {
            "title": request.form.get("title", "").strip(),
            "description": request.form.get("description", "").strip(),
            "priority": request.form.get("priority", ""),
            "due_date": request.form.get("due_date", "").strip(),
        }

    def validate(values):
        if not values["title"]:
            return "El título es obligatorio."
        if len(values["title"]) > 160:
            return "El título no puede superar los 160 caracteres."
        if len(values["description"]) > 2000:
            return "La descripción no puede superar los 2000 caracteres."
        if values["priority"] not in ("baja", "media", "alta"):
            return "Selecciona una prioridad válida."
        if values["due_date"]:
            try:
                parsed = date.fromisoformat(values["due_date"])
                if parsed.isoformat() != values["due_date"]:
                    raise ValueError
            except ValueError:
                return "Introduce una fecha válida."
        return None

    def show_page(form=None, editing=None, error=None):
        state = request.args.get("state", "todas")
        query = request.args.get("q", "").strip()
        if state not in ("todas", "pendientes", "completadas"):
            abort(400, description="El filtro de estado no es válido.")
        conditions = []
        params = []
        if state != "todas":
            conditions.append("completed = ?")
            params.append(1 if state == "completadas" else 0)
        if query:
            conditions.append(
                "(instr(normalize_search(title), ?) > 0 OR instr(normalize_search(description), ?) > 0)"
            )
            normalized_query = normalize_search(query)
            params.extend((normalized_query, normalized_query))
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        tasks = get_db().execute("SELECT * FROM tasks" + where + " ORDER BY id DESC", params).fetchall()
        counts = get_db().execute(
            """SELECT COUNT(*) AS total,
                      COUNT(CASE WHEN completed = 0 THEN 1 END) AS pending,
                      COUNT(CASE WHEN completed = 1 THEN 1 END) AS completed
               FROM tasks"""
        ).fetchone()
        return render_template(
            "index.html", tasks=tasks, counts=counts, state=state, query=query,
            form=form or {"title": "", "description": "", "priority": "media", "due_date": ""},
            editing=editing, error=error,
        )

    @app.get("/")
    def index():
        return show_page()

    @app.post("/tasks")
    def create_task():
        values = task_values()
        error = validate(values)
        if error:
            return show_page(form=values, error=error), 400
        get_db().execute(
            "INSERT INTO tasks (title, description, priority, due_date) VALUES (?, ?, ?, ?)",
            (values["title"], values["description"], values["priority"], values["due_date"] or None),
        )
        get_db().commit()
        flash("Tarea creada.")
        return redirect(url_for("index"))

    @app.route("/tasks/<int:task_id>/edit", methods=["GET", "POST"])
    def edit_task(task_id):
        task = get_task(task_id)
        if request.method == "GET":
            return show_page(form=task, editing=task)
        values = task_values()
        error = validate(values)
        if error:
            return show_page(form=values, editing=task, error=error), 400
        get_db().execute(
            "UPDATE tasks SET title = ?, description = ?, priority = ?, due_date = ? WHERE id = ?",
            (values["title"], values["description"], values["priority"], values["due_date"] or None, task_id),
        )
        get_db().commit()
        flash("Tarea actualizada.")
        return redirect(url_for("index"))

    @app.post("/tasks/<int:task_id>/toggle")
    def toggle_task(task_id):
        get_task(task_id)
        get_db().execute("UPDATE tasks SET completed = 1 - completed WHERE id = ?", (task_id,))
        get_db().commit()
        flash("Estado actualizado.")
        return redirect(url_for("index"))

    @app.route("/tasks/<int:task_id>/delete", methods=["GET", "POST"])
    def delete_task(task_id):
        task = get_task(task_id)
        if request.method == "GET":
            return render_template("confirm_delete.html", task=task)
        get_db().execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        get_db().commit()
        flash("Tarea eliminada.")
        return redirect(url_for("index"))

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", message=error.description), 400

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", message="No se encontró la página o la tarea solicitada."), 404

    @app.errorhandler(500)
    def server_error(_error):
        return render_template("error.html", message="Ocurrió un error interno. Revisa la terminal del servidor."), 500

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
