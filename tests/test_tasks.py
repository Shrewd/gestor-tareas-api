# Tests de integración para los endpoints de tareas

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from aplicacion.base_de_datos import Base, get_db
from aplicacion.principal import app

# Motor en memoria compartido entre hilos gracias a StaticPool
engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def setup_db():
    """Crea las tablas antes de cada test y las elimina después."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client():
    """Cliente HTTP que usa la base de datos en memoria."""

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


# --- Tests para la validación de longitud del título al crear ---


def test_create_task_short_title_returns_400(client):
    """No se puede crear una tarea con un título de menos de 3 caracteres."""
    resp = client.post("/tasks/", json={"title": "ab"})
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Title must be at least 3 characters long"


def test_create_task_whitespace_title_returns_400(client):
    """Un título compuesto solo de espacios no cuenta como válido."""
    resp = client.post("/tasks/", json={"title": "   "})
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Title must be at least 3 characters long"


def test_create_task_valid_title_succeeds(client):
    """Se crea correctamente una tarea cuyo título tiene 3+ caracteres."""
    resp = client.post("/tasks/", json={"title": "abc"})
    assert resp.status_code == 201
    assert resp.json()["title"] == "abc"


# --- Tests para la restricción de tareas completadas ---


def test_update_done_task_returns_400(client):
    """No se puede modificar una tarea con estado 'done'."""
    # Crear tarea con estado 'done'
    resp = client.post(
        "/tasks/", json={"title": "Tarea finalizada", "status": "done"}
    )
    assert resp.status_code == 201
    task_id = resp.json()["id"]

    # Intentar actualizar el título de la tarea completada
    resp = client.patch(
        f"/tasks/{task_id}", json={"title": "Nuevo título"}
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Cannot update a completed task"


def test_update_pending_task_succeeds(client):
    """Se puede modificar una tarea que NO está en estado 'done'."""
    resp = client.post(
        "/tasks/", json={"title": "Tarea pendiente"}
    )
    assert resp.status_code == 201
    task_id = resp.json()["id"]

    resp = client.patch(
        f"/tasks/{task_id}", json={"title": "Título actualizado"}
    )
    assert resp.status_code == 200
    assert resp.json()["title"] == "Título actualizado"


def test_update_in_progress_task_to_done_succeeds(client):
    """Se puede mover una tarea de 'in_progress' a 'done'."""
    resp = client.post(
        "/tasks/", json={"title": "En progreso", "status": "in_progress"}
    )
    assert resp.status_code == 201
    task_id = resp.json()["id"]

    resp = client.patch(
        f"/tasks/{task_id}", json={"status": "done"}
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "done"


def test_update_done_task_status_returns_400(client):
    """No se puede cambiar el estado de una tarea ya completada."""
    resp = client.post(
        "/tasks/", json={"title": "Completada", "status": "done"}
    )
    assert resp.status_code == 201
    task_id = resp.json()["id"]

    resp = client.patch(
        f"/tasks/{task_id}", json={"status": "pending"}
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Cannot update a completed task"
