import pytest
from sqlalchemy import inspect

from database import engine
from models import ItemPedido, Pedido


def test_health_banco_conectado(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"healthy": True, "database": "connected"}


def test_debug_orm_tabelas_e_colunas(client):
    response = client.get("/debug/orm")
    assert response.status_code == 200
    tabelas = response.json()["tabelas"]
    assert "pedidos" in tabelas
    assert "itens_pedido" in tabelas
    assert set(tabelas["pedidos"]) == {
        "id",
        "cliente",
        "endereco",
        "status",
        "total",
    }
    assert set(tabelas["itens_pedido"]) == {
        "id",
        "pedido_id",
        "nome",
        "quantidade",
        "preco_unitario",
    }


def test_relacionamento_um_para_muitos(db_session):
    pedido = Pedido(cliente="Ana Costa", endereco="Rua das Flores, 42")
    item = ItemPedido(nome="Hambúrguer", quantidade=1, preco_unitario=25.0)
    pedido.itens.append(item)
    db_session.add(pedido)
    db_session.commit()
    db_session.refresh(pedido)

    assert len(pedido.itens) == 1
    assert pedido.itens[0].pedido_id == pedido.id
    assert pedido.itens[0].pedido is pedido


def test_cascade_delete_orphan(db_session):
    pedido = Pedido(cliente="Bruno Lima", endereco="Av. Central, 500")
    pedido.itens.append(
        ItemPedido(nome="Suco", quantidade=2, preco_unitario=8.5)
    )
    db_session.add(pedido)
    db_session.commit()
    item_id = pedido.itens[0].id

    db_session.delete(pedido)
    db_session.commit()

    assert db_session.get(ItemPedido, item_id) is None


@pytest.mark.parametrize(
    "payload",
    [
        {"cliente": "ab", "endereco": "Rua Longa 99"},
        {"cliente": "João", "endereco": "rua"},
        {"cliente": "", "endereco": ""},
    ],
)
def test_criar_pedido_validacao_422(client, payload):
    response = client.post("/pedidos", json=payload)
    assert response.status_code == 422


def test_criar_pedido_201(client, db_session):
    payload = {"cliente": "Carla Mendes", "endereco": "Praça da Sé, 10"}
    response = client.post("/pedidos", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["cliente"] == payload["cliente"]
    assert data["endereco"] == payload["endereco"]
    assert data["status"] == "CRIADO"
    assert data["total"] == 0.0
    assert isinstance(data["id"], int)

    persistido = db_session.get(Pedido, data["id"])
    assert persistido is not None
    assert persistido.cliente == payload["cliente"]
    assert persistido.endereco == payload["endereco"]
    assert persistido.status == "CRIADO"
    assert persistido.total == 0.0


def test_conexao_real_select1(db_session):
    from sqlalchemy import text

    resultado = db_session.execute(text("SELECT 1")).scalar()
    assert resultado == 1


def test_inspect_engine_reflete_modelos():
    inspector = inspect(engine)
    nomes = set(inspector.get_table_names())
    assert {"pedidos", "itens_pedido"}.issubset(nomes)