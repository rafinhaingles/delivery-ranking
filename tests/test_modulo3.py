from models import ItemPedido, Pedido


def _criar(client, cliente="Maria Silva", endereco="Rua das Palmeiras 100"):
    return client.post("/pedidos", json={"cliente": cliente, "endereco": endereco})


def test_listagem_vazia(client):
    response = client.get("/pedidos")
    assert response.status_code == 200
    assert response.json() == []


def test_listagem_pedidos_persistidos(client):
    _criar(client, "Ana Costa", "Av. Brasil 500")
    _criar(client, "Bruno Lima", "Rua Norte 22")

    response = client.get("/pedidos")
    assert response.status_code == 200
    dados = response.json()
    assert len(dados) == 2
    clientes = {p["cliente"] for p in dados}
    assert clientes == {"Ana Costa", "Bruno Lima"}


def test_filtro_por_cliente(client):
    _criar(client, "Carla Souza", "Rua A 10")
    _criar(client, "Daniel Pereira", "Rua B 20")

    response = client.get("/pedidos", params={"cliente": "souza"})
    assert response.status_code == 200
    dados = response.json()
    assert len(dados) == 1
    assert dados[0]["cliente"] == "Carla Souza"


def test_filtro_cliente_case_insensitive(client):
    _criar(client, "Eduardo Santos", "Rua C 30")

    response = client.get("/pedidos", params={"cliente": "EDUARDO"})
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["cliente"] == "Eduardo Santos"


def test_filtro_por_status(client, db_session):
    r1 = _criar(client, "Fernanda Luiz", "Rua D 40")
    r2 = _criar(client, "Gabriel Alves", "Rua E 50")
    pedido2 = db_session.get(Pedido, r2.json()["id"])
    pedido2.status = "ENVIADO"
    db_session.commit()

    response = client.get("/pedidos", params={"status": "CRIADO"})
    assert response.status_code == 200
    dados = response.json()
    assert len(dados) == 1
    assert dados[0]["id"] == r1.json()["id"]


def test_filtros_combinados(client, db_session):
    _criar(client, "Helena Costa", "Rua F 60")
    r2 = _criar(client, "Helena Dias", "Rua G 70")
    pedido2 = db_session.get(Pedido, r2.json()["id"])
    pedido2.status = "ENTREGUE"
    db_session.commit()

    response = client.get(
        "/pedidos",
        params={"cliente": "helena", "status": "ENTREGUE"},
    )
    assert response.status_code == 200
    dados = response.json()
    assert len(dados) == 1
    assert dados[0]["cliente"] == "Helena Dias"


def test_filtros_sem_correspondencia(client):
    _criar(client, "Igor Martins", "Rua H 80")

    response = client.get("/pedidos", params={"cliente": "inexistente"})
    assert response.status_code == 200
    assert response.json() == []


def test_busca_por_id_existente(client):
    criado = _criar(client, "Julia Rocha", "Rua I 90").json()

    response = client.get(f"/pedidos/{criado['id']}")
    assert response.status_code == 200
    assert response.json() == criado


def test_busca_por_id_inexistente_404(client):
    response = client.get("/pedidos/99999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Pedido não encontrado"}


def test_atualizacao_pedido(client):
    pedido_id = _criar(client, "Karina Pires", "Rua J 100").json()["id"]
    payload = {"cliente": "Karina Pires Nova", "endereco": "Av. Nova 2000"}

    response = client.put(f"/pedidos/{pedido_id}", json=payload)
    assert response.status_code == 200
    dados = response.json()
    assert dados["cliente"] == payload["cliente"]
    assert dados["endereco"] == payload["endereco"]


def test_persistencia_atualizacao(client, db_session):
    pedido_id = _criar(client, "Leo Fernandes", "Rua K 110").json()["id"]
    payload = {"cliente": "Leonardo Fernandes", "endereco": "Rua Atualizada 999"}

    client.put(f"/pedidos/{pedido_id}", json=payload)

    pedido = db_session.get(Pedido, pedido_id)
    assert pedido.cliente == payload["cliente"]
    assert pedido.endereco == payload["endereco"]


def test_atualizacao_preserva_id_status_total(client, db_session):
    criado = _criar(client, "Marcos Vieira", "Rua L 120").json()
    pedido_id = criado["id"]
    pedido = db_session.get(Pedido, pedido_id)
    pedido.total = 42.5
    pedido.status = "PREPARANDO"
    db_session.commit()

    response = client.put(
        f"/pedidos/{pedido_id}",
        json={"cliente": "Marcos Vieira Jr", "endereco": "Rua M 130"},
    )
    dados = response.json()
    assert dados["id"] == pedido_id
    assert dados["status"] == "PREPARANDO"
    assert dados["total"] == 42.5


def test_atualizacao_inexistente_404(client):
    response = client.put(
        "/pedidos/88888",
        json={"cliente": "Nome Valido", "endereco": "Endereco Valido 1"},
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "Pedido não encontrado"}


def test_atualizacao_dados_invalidos_422(client):
    pedido_id = _criar(client, "Nina Castro", "Rua N 140").json()["id"]
    response = client.put(
        f"/pedidos/{pedido_id}",
        json={"cliente": "ab", "endereco": "rua"},
    )
    assert response.status_code == 422


def test_exclusao_pedido(client):
    pedido_id = _criar(client, "Otavio Nunes", "Rua O 150").json()["id"]

    response = client.delete(f"/pedidos/{pedido_id}")
    assert response.status_code == 200
    assert response.json() == {"mensagem": "Pedido removido com sucesso"}


def test_busca_apos_exclusao_404(client):
    pedido_id = _criar(client, "Paula Reis", "Rua P 160").json()["id"]
    client.delete(f"/pedidos/{pedido_id}")

    response = client.get(f"/pedidos/{pedido_id}")
    assert response.status_code == 404


def test_exclusao_inexistente_404(client):
    response = client.delete("/pedidos/77777")
    assert response.status_code == 404
    assert response.json() == {"detail": "Pedido não encontrado"}


def test_exclusao_cascata_itens(client, db_session):
    pedido_id = _criar(client, "Quiteria Lopes", "Rua Q 170").json()["id"]
    pedido = db_session.get(Pedido, pedido_id)
    item = ItemPedido(
        pedido_id=pedido.id,
        nome="Refrigerante",
        quantidade=1,
        preco_unitario=6.0,
    )
    db_session.add(item)
    db_session.commit()
    item_id = item.id

    client.delete(f"/pedidos/{pedido_id}")

    db_session.expire_all()
    assert db_session.get(Pedido, pedido_id) is None
    assert db_session.get(ItemPedido, item_id) is None