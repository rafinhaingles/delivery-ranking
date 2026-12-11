import json
import math

import pytest

from database import SessionLocal
from models import Pedido
from pedido_service import MSG_ALTERAR_ITENS, MSG_SEM_ITENS


def _criar(client, cliente="Cliente Fluxo", endereco="Rua do Fluxo 200"):
    return client.post("/pedidos", json={"cliente": cliente, "endereco": endereco})


def _item(client, pedido_id, **kwargs):
    dados = {"nome": "Prato", "quantidade": 1, "preco_unitario": 10.0}
    dados.update(kwargs)
    return client.post(f"/pedidos/{pedido_id}/itens", json=dados)


def _avancar(client, pedido_id):
    return client.patch(f"/pedidos/{pedido_id}/avancar-status")


def _cancelar(client, pedido_id):
    return client.patch(f"/pedidos/{pedido_id}/cancelar")


def _preparar_com_itens(client, total=10.0):
    pedido_id = _criar(client).json()["id"]
    _item(client, pedido_id, preco_unitario=total)
    return pedido_id


def test_estado_inicial_criado(client):
    dados = _criar(client).json()
    assert dados["status"] == "CRIADO"


def test_transicao_para_em_preparo(client):
    pedido_id = _preparar_com_itens(client)
    resp = _avancar(client, pedido_id)
    assert resp.status_code == 200
    assert resp.json()["status"] == "EM_PREPARO"


def test_transicao_para_saiu_para_entrega(client):
    pedido_id = _preparar_com_itens(client)
    _avancar(client, pedido_id)
    resp = _avancar(client, pedido_id)
    assert resp.status_code == 200
    assert resp.json()["status"] == "SAIU_PARA_ENTREGA"


def test_transicao_para_entregue(client):
    pedido_id = _preparar_com_itens(client)
    _avancar(client, pedido_id)
    _avancar(client, pedido_id)
    resp = _avancar(client, pedido_id)
    assert resp.status_code == 200
    assert resp.json()["status"] == "ENTREGUE"


def test_fluxo_completo_entrega(client):
    pedido_id = _preparar_com_itens(client, total=25.0)
    for status in ("EM_PREPARO", "SAIU_PARA_ENTREGA", "ENTREGUE"):
        resp = _avancar(client, pedido_id)
        assert resp.status_code == 200
        assert resp.json()["status"] == status


def test_bloqueio_avanco_pedido_vazio(client):
    pedido_id = _criar(client).json()["id"]
    resp = _avancar(client, pedido_id)
    assert resp.status_code == 400
    assert resp.json()["detail"] == MSG_SEM_ITENS
    assert client.get(f"/pedidos/{pedido_id}").json()["status"] == "CRIADO"


def test_bloqueio_avanco_entregue(client):
    pedido_id = _preparar_com_itens(client)
    for _ in range(3):
        _avancar(client, pedido_id)
    resp = _avancar(client, pedido_id)
    assert resp.status_code == 400


def test_bloqueio_avanco_cancelado(client):
    pedido_id = _preparar_com_itens(client)
    _cancelar(client, pedido_id)
    resp = _avancar(client, pedido_id)
    assert resp.status_code == 400


def test_avanco_pedido_inexistente(client):
    resp = _avancar(client, 99999)
    assert resp.status_code == 404


def test_persistencia_alteracoes_status(client, db_session):
    pedido_id = _preparar_com_itens(client)
    _avancar(client, pedido_id)

    db_session.expire_all()
    assert db_session.get(Pedido, pedido_id).status == "EM_PREPARO"


def test_adicao_itens_permitida_criado(client):
    pedido_id = _criar(client).json()["id"]
    resp = _item(client, pedido_id)
    assert resp.status_code == 201


def test_remocao_itens_permitida_criado(client):
    pedido_id = _preparar_com_itens(client)
    item_id = client.get(f"/pedidos/{pedido_id}").json()["itens"][0]["id"]
    resp = client.delete(f"/pedidos/{pedido_id}/itens/{item_id}")
    assert resp.status_code == 200


@pytest.mark.parametrize(
    "status",
    ["EM_PREPARO", "SAIU_PARA_ENTREGA", "ENTREGUE", "CANCELADO"],
)
def test_bloqueio_adicao_itens_outros_status(client, db_session, status):
    pedido_id = _preparar_com_itens(client)
    if status == "EM_PREPARO":
        _avancar(client, pedido_id)
    elif status == "SAIU_PARA_ENTREGA":
        _avancar(client, pedido_id)
        _avancar(client, pedido_id)
    elif status == "ENTREGUE":
        for _ in range(3):
            _avancar(client, pedido_id)
    elif status == "CANCELADO":
        _cancelar(client, pedido_id)

    db_session.expire_all()
    qtd = len(db_session.get(Pedido, pedido_id).itens)
    total = db_session.get(Pedido, pedido_id).total

    resp = _item(client, pedido_id, nome="Extra", preco_unitario=3.0)
    assert resp.status_code == 400
    assert resp.json()["detail"] == MSG_ALTERAR_ITENS

    db_session.expire_all()
    pedido = db_session.get(Pedido, pedido_id)
    assert len(pedido.itens) == qtd
    assert pedido.total == total


@pytest.mark.parametrize(
    "status",
    ["EM_PREPARO", "SAIU_PARA_ENTREGA", "ENTREGUE", "CANCELADO"],
)
def test_bloqueio_remocao_itens_outros_status(client, db_session, status):
    pedido_id = _preparar_com_itens(client)
    item_id = client.get(f"/pedidos/{pedido_id}").json()["itens"][0]["id"]
    if status == "EM_PREPARO":
        _avancar(client, pedido_id)
    elif status == "SAIU_PARA_ENTREGA":
        _avancar(client, pedido_id)
        _avancar(client, pedido_id)
    elif status == "ENTREGUE":
        for _ in range(3):
            _avancar(client, pedido_id)
    elif status == "CANCELADO":
        _cancelar(client, pedido_id)

    db_session.expire_all()
    qtd = len(db_session.get(Pedido, pedido_id).itens)

    resp = client.delete(f"/pedidos/{pedido_id}/itens/{item_id}")
    assert resp.status_code == 400

    db_session.expire_all()
    assert len(db_session.get(Pedido, pedido_id).itens) == qtd


def test_cancelamento_pedido_criado(client):
    pedido_id = _preparar_com_itens(client)
    resp = _cancelar(client, pedido_id)
    assert resp.status_code == 200
    assert resp.json()["status"] == "CANCELADO"


def test_cancelamento_pedido_em_preparo(client):
    pedido_id = _preparar_com_itens(client)
    _avancar(client, pedido_id)
    resp = _cancelar(client, pedido_id)
    assert resp.status_code == 200
    assert resp.json()["status"] == "CANCELADO"


def test_bloqueio_cancelamento_apos_saida(client):
    pedido_id = _preparar_com_itens(client)
    _avancar(client, pedido_id)
    _avancar(client, pedido_id)
    resp = _cancelar(client, pedido_id)
    assert resp.status_code == 400


def test_bloqueio_cancelamento_apos_entrega(client):
    pedido_id = _preparar_com_itens(client)
    for _ in range(3):
        _avancar(client, pedido_id)
    resp = _cancelar(client, pedido_id)
    assert resp.status_code == 400


def test_bloqueio_cancelamento_duplicado(client):
    pedido_id = _preparar_com_itens(client)
    _cancelar(client, pedido_id)
    resp = _cancelar(client, pedido_id)
    assert resp.status_code == 400


def test_cancelamento_pedido_inexistente(client):
    resp = _cancelar(client, 88888)
    assert resp.status_code == 404


def test_total_preservado_apos_cancelamento(client, db_session):
    pedido_id = _preparar_com_itens(client, total=40.0)
    db_session.expire_all()
    total_antes = db_session.get(Pedido, pedido_id).total
    qtd_itens = len(db_session.get(Pedido, pedido_id).itens)

    _cancelar(client, pedido_id)

    db_session.expire_all()
    pedido = db_session.get(Pedido, pedido_id)
    assert pedido.total == total_antes
    assert len(pedido.itens) == qtd_itens


def test_relatorio_banco_vazio(client):
    resp = client.get("/relatorios/resumo")
    assert resp.status_code == 200
    assert resp.json() == {
        "total_pedidos": 0,
        "faturamento_total": 0.0,
        "pedidos_por_status": {},
    }


def test_relatorio_multiplos_pedidos(client):
    p1 = _preparar_com_itens(client, total=40.0)
    p2 = _criar(client, "Outro Cliente", "Rua Dois 300").json()["id"]
    _item(client, p2, preco_unitario=99.0)
    _cancelar(client, p2)

    resp = client.get("/relatorios/resumo")
    dados = resp.json()
    assert dados["total_pedidos"] == 2
    assert dados["faturamento_total"] == 40.0
    assert dados["pedidos_por_status"]["CRIADO"] == 1
    assert dados["pedidos_por_status"]["CANCELADO"] == 1


def test_relatorio_contagem_por_status(client):
    pedido_id = _preparar_com_itens(client)
    _avancar(client, pedido_id)
    resp = client.get("/relatorios/resumo")
    assert resp.json()["pedidos_por_status"]["EM_PREPARO"] == 1


def test_relatorio_faturamento_exclui_cancelados(client):
    _preparar_com_itens(client, total=15.0)
    cancelado = _preparar_com_itens(client, total=100.0)
    _cancelar(client, cancelado)
    resp = client.get("/relatorios/resumo")
    assert resp.json()["faturamento_total"] == 15.0


def test_relatorio_atualiza_apos_alteracoes(client):
    pedido_id = _criar(client).json()["id"]
    assert client.get("/relatorios/resumo").json()["total_pedidos"] == 1
    _item(client, pedido_id, preco_unitario=20.0)
    assert client.get("/relatorios/resumo").json()["faturamento_total"] == 20.0


@pytest.mark.parametrize("preco", [math.inf, -math.inf, math.nan])
def test_http_preco_nao_finito_422(client, db_session, preco):
    pedido_id = _criar(client).json()["id"]
    _item(client, pedido_id, nome="Ok", preco_unitario=5.0)
    db_session.expire_all()
    total_antes = db_session.get(Pedido, pedido_id).total

    payload = json.dumps(
        {"nome": "Ruim", "quantidade": 1, "preco_unitario": preco},
        allow_nan=True,
    )
    resp = client.post(
        f"/pedidos/{pedido_id}/itens",
        content=payload,
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 422
    db_session.expire_all()
    assert db_session.get(Pedido, pedido_id).total == total_antes