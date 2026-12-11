import json
import math

import pytest

from database import SessionLocal
from models import ItemPedido, Pedido


def _criar_pedido(client, cliente="Cliente Teste", endereco="Rua Principal 100"):
    return client.post("/pedidos", json={"cliente": cliente, "endereco": endereco})


def _adicionar_item(client, pedido_id, **kwargs):
    payload = {"nome": "Item", "quantidade": 1, "preco_unitario": 10.0}
    payload.update(kwargs)
    return client.post(f"/pedidos/{pedido_id}/itens", json=payload)


def test_pedido_retorna_lista_itens_vazia(client):
    pedido_id = _criar_pedido(client).json()["id"]
    response = client.get(f"/pedidos/{pedido_id}")
    assert response.status_code == 200
    dados = response.json()
    assert dados["itens"] == []
    assert dados["total"] == 0.0


def test_cadastro_item_201(client):
    pedido_id = _criar_pedido(client).json()["id"]
    response = _adicionar_item(
        client, pedido_id, nome="Hambúrguer", quantidade=2, preco_unitario=25.0
    )
    assert response.status_code == 201


def test_persistencia_itens(client):
    pedido_id = _criar_pedido(client).json()["id"]
    _adicionar_item(
        client, pedido_id, nome="Pizza", quantidade=1, preco_unitario=40.0
    )

    session = SessionLocal()
    try:
        session.expire_all()
        pedido = session.get(Pedido, pedido_id)
        assert len(pedido.itens) == 1
        assert pedido.itens[0].nome == "Pizza"
    finally:
        session.close()


def test_quantidade_padrao_igual_um(client):
    pedido_id = _criar_pedido(client).json()["id"]
    response = client.post(
        f"/pedidos/{pedido_id}/itens",
        json={"nome": "Suco", "preco_unitario": 8.0},
    )
    assert response.status_code == 201
    assert response.json()["itens"][0]["quantidade"] == 1


def test_multiplos_itens_e_total_60(client):
    pedido_id = _criar_pedido(client).json()["id"]
    _adicionar_item(
        client, pedido_id, nome="Hambúrguer", quantidade=2, preco_unitario=25.0
    )
    response = _adicionar_item(
        client, pedido_id, nome="Suco", quantidade=1, preco_unitario=10.0
    )
    dados = response.json()
    assert len(dados["itens"]) == 2
    assert dados["total"] == 60.0


def test_preco_negativo_422(client):
    pedido_id = _criar_pedido(client).json()["id"]
    response = _adicionar_item(client, pedido_id, preco_unitario=-5.0)
    assert response.status_code == 422


def test_preco_zero_422(client):
    pedido_id = _criar_pedido(client).json()["id"]
    response = _adicionar_item(client, pedido_id, preco_unitario=0)
    assert response.status_code == 422


def test_quantidade_negativa_422(client):
    pedido_id = _criar_pedido(client).json()["id"]
    response = _adicionar_item(client, pedido_id, quantidade=-1)
    assert response.status_code == 422


def test_quantidade_zero_422(client):
    pedido_id = _criar_pedido(client).json()["id"]
    response = _adicionar_item(client, pedido_id, quantidade=0)
    assert response.status_code == 422


def _post_item_raw(client, pedido_id, preco_unitario):
    payload = json.dumps(
        {"nome": "Item", "quantidade": 1, "preco_unitario": preco_unitario},
        allow_nan=True,
    )
    return client.post(
        f"/pedidos/{pedido_id}/itens",
        content=payload,
        headers={"Content-Type": "application/json"},
    )


@pytest.mark.parametrize(
    "preco",
    [math.inf, -math.inf, math.nan],
)
def test_preco_nao_finito_422_http(client, db_session, preco):
    pedido_id = _criar_pedido(client).json()["id"]
    _adicionar_item(
        client, pedido_id, nome="Base", quantidade=1, preco_unitario=5.0
    )
    db_session.expire_all()
    total_antes = db_session.get(Pedido, pedido_id).total
    qtd_antes = len(db_session.get(Pedido, pedido_id).itens)

    response = _post_item_raw(client, pedido_id, preco)
    assert response.status_code == 422

    db_session.expire_all()
    pedido = db_session.get(Pedido, pedido_id)
    assert pedido.total == total_antes
    assert len(pedido.itens) == qtd_antes


def test_nome_item_invalido_422(client):
    pedido_id = _criar_pedido(client).json()["id"]
    response = _adicionar_item(client, pedido_id, nome="A")
    assert response.status_code == 422


def test_total_preservado_apos_entrada_invalida(client, db_session):
    pedido_id = _criar_pedido(client).json()["id"]
    _adicionar_item(
        client, pedido_id, nome="Lanche", quantidade=1, preco_unitario=15.0
    )

    db_session.expire_all()
    total_antes = db_session.get(Pedido, pedido_id).total
    qtd_itens_antes = len(db_session.get(Pedido, pedido_id).itens)

    _adicionar_item(client, pedido_id, quantidade=0, preco_unitario=10.0)

    db_session.expire_all()
    pedido = db_session.get(Pedido, pedido_id)
    assert pedido.total == total_antes
    assert len(pedido.itens) == qtd_itens_antes


def test_cadastro_pedido_inexistente_404(client):
    response = _adicionar_item(client, 99999, nome="Ok")
    assert response.status_code == 404
    assert response.json()["detail"] == "Pedido não encontrado"


def test_listagem_itens(client):
    pedido_id = _criar_pedido(client).json()["id"]
    _adicionar_item(client, pedido_id, nome="Batata", quantidade=3, preco_unitario=5.0)

    response = client.get(f"/pedidos/{pedido_id}/itens")
    assert response.status_code == 200
    itens = response.json()
    assert len(itens) == 1
    assert itens[0]["nome"] == "Batata"


def test_listagem_itens_vazia(client):
    pedido_id = _criar_pedido(client).json()["id"]
    response = client.get(f"/pedidos/{pedido_id}/itens")
    assert response.status_code == 200
    assert response.json() == []


def test_listagem_pedido_inexistente_404(client):
    response = client.get("/pedidos/88888/itens")
    assert response.status_code == 404


def test_remocao_item_e_recalculo_total(client):
    pedido_id = _criar_pedido(client).json()["id"]
    _adicionar_item(
        client, pedido_id, nome="Item A", quantidade=1, preco_unitario=10.0
    )
    resposta = _adicionar_item(
        client, pedido_id, nome="Item B", quantidade=2, preco_unitario=5.0
    ).json()
    item_id = resposta["itens"][1]["id"]

    response = client.delete(f"/pedidos/{pedido_id}/itens/{item_id}")
    assert response.status_code == 200
    assert response.json()["total"] == 10.0
    assert len(response.json()["itens"]) == 1


def test_remocao_ultimo_item_total_zero(client):
    pedido_id = _criar_pedido(client).json()["id"]
    criado = _adicionar_item(
        client, pedido_id, nome="Único", quantidade=1, preco_unitario=12.0
    ).json()
    item_id = criado["itens"][0]["id"]

    response = client.delete(f"/pedidos/{pedido_id}/itens/{item_id}")
    assert response.status_code == 200
    assert response.json()["total"] == 0.0
    assert response.json()["itens"] == []


def test_remocao_item_inexistente_404(client):
    pedido_id = _criar_pedido(client).json()["id"]
    response = client.delete(f"/pedidos/{pedido_id}/itens/99999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Item não encontrado"


def test_remocao_item_de_outro_pedido_404(client):
    p1 = _criar_pedido(client, "Um Cliente", "Rua Um 111").json()["id"]
    p2 = _criar_pedido(client, "Dois Cliente", "Rua Dois 222").json()["id"]
    resposta = _adicionar_item(
        client, p1, nome="Compartilhado", preco_unitario=9.0
    ).json()
    item_id = resposta["itens"][0]["id"]

    response = client.delete(f"/pedidos/{p2}/itens/{item_id}")
    assert response.status_code == 404


def test_remocao_pedido_inexistente_404(client):
    response = client.delete("/pedidos/77777/itens/1")
    assert response.status_code == 404
    assert response.json()["detail"] == "Pedido não encontrado"


def test_persistencia_apos_alteracoes(client):
    pedido_id = _criar_pedido(client).json()["id"]
    criado = _adicionar_item(
        client, pedido_id, nome="Salada", quantidade=2, preco_unitario=7.5
    ).json()
    item_id = criado["itens"][0]["id"]

    client.delete(f"/pedidos/{pedido_id}/itens/{item_id}")

    session = SessionLocal()
    try:
        session.expire_all()
        pedido = session.get(Pedido, pedido_id)
        assert pedido.total == 0.0
        assert session.query(ItemPedido).filter_by(pedido_id=pedido_id).count() == 0
    finally:
        session.close()


def test_exclusao_cascata_ao_remover_pedido(client, db_session):
    pedido_id = _criar_pedido(client).json()["id"]
    criado = _adicionar_item(
        client, pedido_id, nome="Combo", quantidade=1, preco_unitario=30.0
    ).json()
    item_id = criado["itens"][0]["id"]

    client.delete(f"/pedidos/{pedido_id}")

    db_session.expire_all()
    assert db_session.get(Pedido, pedido_id) is None
    assert db_session.get(ItemPedido, item_id) is None