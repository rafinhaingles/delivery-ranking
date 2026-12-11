import os
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

import models
from database import Base, engine, get_db
from models import ItemPedido, Pedido  # noqa: F401 — registra modelos no metadata
from pedido_service import (
    avancar_status_pedido,
    cancelar_pedido,
    exigir_pedido_criado_para_itens,
    gerar_relatorio_resumo,
    recalcular_total,
)
from schemas import ItemCreate, ItemResponse, PedidoCreate, PedidoResponse
from validation_handlers import request_validation_error_handler

NAO_ENCONTRADO = "Pedido não encontrado"
ITEM_NAO_ENCONTRADO = "Item não encontrado"


def _buscar_pedido(db: Session, pedido_id: int) -> Pedido:
    pedido = db.query(models.Pedido).filter(models.Pedido.id == pedido_id).first()
    if pedido is None:
        raise HTTPException(status_code=404, detail=NAO_ENCONTRADO)
    return pedido

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Delivery API")
app.add_exception_handler(RequestValidationError, request_validation_error_handler)


@app.get("/")
def root():
    return {"status": "online", "projeto": "Delivery API"}


@app.get("/info")
def info():
    ra = os.environ.get("RA", "")
    return {
        "aluno": "Rafael Inglês Vieira",
        "ra": ra,
        "versao": "1.0",
    }


@app.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return {"healthy": False, "database": "disconnected"}
    return {"healthy": True, "database": "connected"}


@app.get("/debug/orm")
def debug_orm():
    inspector = inspect(engine)
    tabelas = {}
    for nome_tabela in inspector.get_table_names():
        colunas = [col["name"] for col in inspector.get_columns(nome_tabela)]
        tabelas[nome_tabela] = colunas
    return {"tabelas": tabelas}


@app.post("/pedidos", response_model=PedidoResponse, status_code=201)
def criar_pedido(pedido_in: PedidoCreate, db: Session = Depends(get_db)):
    pedido = Pedido(
        cliente=pedido_in.cliente,
        endereco=pedido_in.endereco,
        status="CRIADO",
        total=0.0,
    )
    db.add(pedido)
    db.commit()
    db.refresh(pedido)
    return pedido


@app.get("/pedidos", response_model=List[PedidoResponse])
def listar_pedidos(
    db: Session = Depends(get_db),
    status: Optional[str] = Query(default=None),
    cliente: Optional[str] = Query(default=None),
):
    query = db.query(models.Pedido)
    if status is not None:
        query = query.filter(models.Pedido.status == status)
    if cliente is not None:
        query = query.filter(models.Pedido.cliente.ilike(f"%{cliente}%"))
    return query.all()


@app.get("/pedidos/{pedido_id}", response_model=PedidoResponse)
def obter_pedido(pedido_id: int, db: Session = Depends(get_db)):
    return _buscar_pedido(db, pedido_id)


@app.get("/pedidos/{pedido_id}/itens", response_model=List[ItemResponse])
def listar_itens_pedido(pedido_id: int, db: Session = Depends(get_db)):
    pedido = _buscar_pedido(db, pedido_id)
    return pedido.itens


@app.post(
    "/pedidos/{pedido_id}/itens",
    response_model=PedidoResponse,
    status_code=201,
)
def adicionar_item_pedido(
    pedido_id: int,
    item_in: ItemCreate,
    db: Session = Depends(get_db),
):
    pedido = _buscar_pedido(db, pedido_id)
    exigir_pedido_criado_para_itens(pedido)
    item = ItemPedido(
        nome=item_in.nome,
        quantidade=item_in.quantidade,
        preco_unitario=item_in.preco_unitario,
    )
    pedido.itens.append(item)
    db.flush()
    recalcular_total(pedido)
    db.commit()
    db.refresh(pedido)
    return pedido


@app.delete(
    "/pedidos/{pedido_id}/itens/{item_id}",
    response_model=PedidoResponse,
)
def remover_item_pedido(
    pedido_id: int,
    item_id: int,
    db: Session = Depends(get_db),
):
    pedido = _buscar_pedido(db, pedido_id)
    exigir_pedido_criado_para_itens(pedido)
    item = (
        db.query(models.ItemPedido)
        .filter(
            models.ItemPedido.id == item_id,
            models.ItemPedido.pedido_id == pedido_id,
        )
        .first()
    )
    if item is None:
        raise HTTPException(status_code=404, detail=ITEM_NAO_ENCONTRADO)
    pedido.itens.remove(item)
    db.delete(item)
    db.flush()
    recalcular_total(pedido)
    db.commit()
    db.refresh(pedido)
    return pedido


@app.put("/pedidos/{pedido_id}", response_model=PedidoResponse)
def atualizar_pedido(
    pedido_id: int,
    pedido_in: PedidoCreate,
    db: Session = Depends(get_db),
):
    pedido = _buscar_pedido(db, pedido_id)
    pedido.cliente = pedido_in.cliente
    pedido.endereco = pedido_in.endereco
    db.commit()
    db.refresh(pedido)
    return pedido


@app.patch("/pedidos/{pedido_id}/avancar-status", response_model=PedidoResponse)
def avancar_status(
    pedido_id: int,
    db: Session = Depends(get_db),
):
    pedido = _buscar_pedido(db, pedido_id)
    avancar_status_pedido(pedido)
    db.commit()
    db.refresh(pedido)
    return pedido


@app.patch("/pedidos/{pedido_id}/cancelar", response_model=PedidoResponse)
def cancelar_pedido_endpoint(
    pedido_id: int,
    db: Session = Depends(get_db),
):
    pedido = _buscar_pedido(db, pedido_id)
    cancelar_pedido(pedido)
    db.commit()
    db.refresh(pedido)
    return pedido


@app.get("/relatorios/resumo")
def relatorio_resumo(db: Session = Depends(get_db)):
    return gerar_relatorio_resumo(db)


@app.delete("/pedidos/{pedido_id}")
def excluir_pedido(pedido_id: int, db: Session = Depends(get_db)):
    pedido = _buscar_pedido(db, pedido_id)
    db.delete(pedido)
    db.commit()
    return {"mensagem": "Pedido removido com sucesso"}


@app.get("/frete/{distancia_km}")
def calcular_frete(
    distancia_km: float,
    cupom_frete_gratis: bool = Query(default=False),
):
    if distancia_km <= 0 or distancia_km > 50:
        raise HTTPException(
            status_code=400,
            detail="Distância deve ser maior que 0 e no máximo 50 km.",
        )

    if cupom_frete_gratis:
        taxa = 0.0
        cupom_aplicado = True
    else:
        taxa = 5.0 + distancia_km * 1.5
        cupom_aplicado = False

    return {
        "distancia_km": distancia_km,
        "taxa": taxa,
        "cupom_aplicado": cupom_aplicado,
    }