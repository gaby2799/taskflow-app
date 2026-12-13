import re
import tempfile
import unittest
from pathlib import Path

from app import create_app


class TaskFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.database = str(Path(self.tmp.name) / "test.sqlite3")
        self.app = create_app({"TESTING": True, "DATABASE": self.database, "SECRET_KEY": "test-key"})
        self.client = self.app.test_client()
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.token = session["csrf_token"]

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, url, **data):
        return self.client.post(url, data={"csrf_token": self.token, **data})

    def create_task(self, title="Comprar pan"):
        return self.post("/tasks", title=title, description="En la tienda", priority="alta", due_date="2027-01-15")

    def test_create_and_persist_across_app_restart(self):
        self.assertEqual(self.create_task().status_code, 302)
        other_app = create_app({"TESTING": True, "DATABASE": self.database, "SECRET_KEY": "other-key"})
        response = other_app.test_client().get("/")
        self.assertIn("Comprar pan", response.get_data(as_text=True))
        self.assertIn("2027-01-15", response.get_data(as_text=True))

    def test_validation_preserves_input(self):
        response = self.post("/tasks", title="  ", description="Conservar", priority="media", due_date="")
        self.assertEqual(response.status_code, 400)
        self.assertIn("El título es obligatorio.", response.get_data(as_text=True))
        self.assertIn("Conservar", response.get_data(as_text=True))
        for priority, due_date in [("urgente", ""), ("alta", "2027-02-30")]:
            response = self.post("/tasks", title="Tarea", priority=priority, due_date=due_date)
            self.assertEqual(response.status_code, 400)
        self.assertNotIn("Conservar", self.client.get("/").get_data(as_text=True))

    def test_edit_toggle_filters_search_and_delete(self):
        self.create_task()
        self.assertEqual(self.post("/tasks/1/edit", title="Nuevo título", description="Detalle",
                                   priority="baja", due_date="").status_code, 302)
        self.assertEqual(self.post("/tasks/1/toggle").status_code, 302)
        self.assertIn("Nuevo título", self.client.get("/?state=completadas&q=detalle").get_data(as_text=True))
        self.assertNotIn("Nuevo título", self.client.get("/?state=pendientes").get_data(as_text=True))
        self.post("/tasks/1/toggle")
        self.assertIn("Nuevo título", self.client.get("/?state=pendientes").get_data(as_text=True))
        self.assertEqual(self.post("/tasks/1/delete").status_code, 302)
        self.assertNotIn("Nuevo título", self.client.get("/").get_data(as_text=True))
        self.assertEqual(self.client.get("/tasks/1/edit").status_code, 404)

    def test_rejects_missing_csrf_and_invalid_filter(self):
        self.assertEqual(self.client.post("/tasks", data={"title": "Sin token"}).status_code, 400)
        self.assertEqual(self.client.get("/?state=invalido").status_code, 400)
        self.assertNotIn("Sin token", self.client.get("/").get_data(as_text=True))

    def test_user_content_is_escaped(self):
        self.create_task("<script>alert(1)</script>")
        html = self.client.get("/").get_data(as_text=True)
        self.assertIsNone(re.search(r"<script>alert\(1\)</script>", html))
        self.assertIn("&lt;script&gt;", html)

    def test_summary_counts_all_tasks_independent_of_filters(self):
        html = self.client.get("/").get_data(as_text=True)
        for expected in ("Total: <strong>0</strong>", "Pendientes: <strong>0</strong>",
                         "Completadas: <strong>0</strong>"):
            self.assertIn(expected, html)
        self.create_task("Primera")
        self.create_task("Segunda")
        self.post("/tasks/1/toggle")
        html = self.client.get("/?state=pendientes&q=Segunda").get_data(as_text=True)
        for expected in ("Total: <strong>2</strong>", "Pendientes: <strong>1</strong>",
                         "Completadas: <strong>1</strong>"):
            self.assertIn(expected, html)
        self.post("/tasks/2/delete")
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn("Total: <strong>1</strong>", html)
        self.assertIn("Pendientes: <strong>0</strong>", html)

    def test_search_ignores_accents_case_and_combines_state(self):
        self.create_task("Reunión de equipo")
        self.post("/tasks", title="Otra tarea", description="CAFÉ con leche", priority="media")
        self.post("/tasks/1/toggle")
        for query in ("reunion", "REUNIÓN", "reunio\u0301n"):
            html = self.client.get("/", query_string={"q": query, "state": "completadas"}).get_data(as_text=True)
            self.assertIn("Reunión de equipo", html)
            self.assertNotIn("<h3 class=\"\">Otra tarea</h3>", html)
        html = self.client.get("/", query_string={"q": "cafe", "state": "pendientes"}).get_data(as_text=True)
        self.assertIn("Otra tarea", html)
        html = self.client.get("/", query_string={"q": "reunion", "state": "pendientes"}).get_data(as_text=True)
        self.assertNotIn("Reunión de equipo", html)

    def test_delete_requires_confirmation_page_and_allows_cancel(self):
        self.create_task("<Tarea>")
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn('href="/tasks/1/delete">Eliminar</a>', html)
        response = self.client.get("/tasks/1/delete")
        self.assertEqual(response.status_code, 200)
        self.assertIn("&lt;Tarea&gt;", response.get_data(as_text=True))
        self.assertIn("Sí, eliminar", response.get_data(as_text=True))
        self.assertIn("&lt;Tarea&gt;", self.client.get("/").get_data(as_text=True))
        self.assertEqual(self.client.post("/tasks/1/delete").status_code, 400)
        self.assertEqual(self.post("/tasks/1/delete").status_code, 302)
        self.assertEqual(self.client.get("/tasks/1/delete").status_code, 404)


if __name__ == "__main__":
    unittest.main()
