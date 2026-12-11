import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"status": "online", "projeto": "Delivery API"}


def test_info(monkeypatch):
    monkeypatch.setenv("RA", "1234567")
    response = client.get("/info")
    assert response.status_code == 200
    data = response.json()
    assert data["aluno"] == "Rafael Inglês Vieira"
    assert data["ra"] == "1234567"
    assert data["versao"] == "1.0"


def test_info_sem_ra(monkeypatch):
    monkeypatch.delenv("RA", raising=False)
    response = client.get("/info")
    assert response.status_code == 200
    assert response.json()["ra"] == ""


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"healthy": True, "database": "connected"}


@pytest.mark.parametrize(
    "distancia,esperado_taxa",
    [
        (1, 5.0 + 1 * 1.5),
        (10, 5.0 + 10 * 1.5),
        (50, 5.0 + 50 * 1.5),
    ],
)
def test_frete_sem_cupom(distancia, esperado_taxa):
    response = client.get(f"/frete/{distancia}")
    assert response.status_code == 200
    data = response.json()
    assert data["distancia_km"] == distancia
    assert data["taxa"] == pytest.approx(esperado_taxa)
    assert data["cupom_aplicado"] is False


def test_frete_com_cupom():
    response = client.get("/frete/10?cupom_frete_gratis=true")
    assert response.status_code == 200
    data = response.json()
    assert data["distancia_km"] == 10
    assert data["taxa"] == 0.0
    assert data["cupom_aplicado"] is True


@pytest.mark.parametrize("distancia", [0, -1, 50.01, 100])
def test_frete_distancia_invalida(distancia):
    response = client.get(f"/frete/{distancia}")
    assert response.status_code == 400