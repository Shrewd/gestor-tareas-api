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


# --- Tests para el filtrado de tareas por estado ---


def test_list_tasks_by_status_returns_filtered(client):
    """Devuelve solo las tareas que coinciden con el estado solicitado."""
    client.post("/tasks/", json={"title": "Pendiente 1"})
    client.post("/tasks/", json={"title": "Pendiente 2"})
    client.post(
        "/tasks/", json={"title": "En progreso", "status": "in_progress"}
    )

    resp = client.get("/tasks/status/pending")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert all(t["status"] == "pending" for t in data)

    resp = client.get("/tasks/status/in_progress")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["title"] == "En progreso"


def test_list_tasks_by_status_empty(client):
    """Devuelve lista vacía cuando no hay tareas con el estado indicado."""
    resp = client.get("/tasks/status/done")
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_tasks_by_invalid_status_returns_422(client):
    """Devuelve 422 cuando el estado no pertenece al enum TaskStatus."""
    resp = client.get("/tasks/status/invalid")
    assert resp.status_code == 422
    assert "detail" in resp.json()
