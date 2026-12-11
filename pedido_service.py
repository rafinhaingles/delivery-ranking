import math
from typing import Any, Dict

from fastapi import HTTPException
from sqlalchemy.orm import Session

import models
from models import Pedido

TRANSICOES_STATUS = {
    "CRIADO": "EM_PREPARO",
    "EM_PREPARO": "SAIU_PARA_ENTREGA",
    "SAIU_PARA_ENTREGA": "ENTREGUE",
}

MSG_SEM_ITENS = "Não é possível avançar um pedido sem itens"
MSG_ALTERAR_ITENS = "Só é permitido alterar itens quando o pedido está CRIADO"
MSG_AVANCO_INVALIDO = "Não é possível avançar o status do pedido"
MSG_CANCELAR_INVALIDO = "Não é possível cancelar o pedido neste status"


def recalcular_total(pedido: Pedido) -> float:
    total = sum(
        item.quantidade * item.preco_unitario for item in pedido.itens
    )
    pedido.total = round(total, 2)
    return pedido.total


def exigir_pedido_criado_para_itens(pedido: Pedido) -> None:
    if pedido.status != "CRIADO":
        raise HTTPException(status_code=400, detail=MSG_ALTERAR_ITENS)


def avancar_status_pedido(pedido: Pedido) -> Pedido:
    if pedido.status in ("ENTREGUE", "CANCELADO"):
        raise HTTPException(status_code=400, detail=MSG_AVANCO_INVALIDO)
    if len(pedido.itens) == 0 or pedido.total <= 0:
        raise HTTPException(status_code=400, detail=MSG_SEM_ITENS)
    proximo = TRANSICOES_STATUS.get(pedido.status)
    if proximo is None:
        raise HTTPException(status_code=400, detail=MSG_AVANCO_INVALIDO)
    pedido.status = proximo
    return pedido


def cancelar_pedido(pedido: Pedido) -> Pedido:
    if pedido.status not in ("CRIADO", "EM_PREPARO"):
        raise HTTPException(status_code=400, detail=MSG_CANCELAR_INVALIDO)
    pedido.status = "CANCELADO"
    return pedido


def gerar_relatorio_resumo(db: Session) -> Dict[str, Any]:
    pedidos = db.query(models.Pedido).all()
    total_pedidos = len(pedidos)
    faturamento = sum(
        pedido.total for pedido in pedidos if pedido.status != "CANCELADO"
    )
    pedidos_por_status: Dict[str, int] = {}
    for pedido in pedidos:
        pedidos_por_status[pedido.status] = (
            pedidos_por_status.get(pedido.status, 0) + 1
        )
    return {
        "total_pedidos": total_pedidos,
        "faturamento_total": round(faturamento, 2),
        "pedidos_por_status": pedidos_por_status,
    }


def sanitizar_para_json(valor: Any) -> Any:
    if isinstance(valor, float):
        if math.isnan(valor):
            return "NaN"
        if math.isinf(valor):
            return "Infinity" if valor > 0 else "-Infinity"
        return valor
    if isinstance(valor, dict):
        return {chave: sanitizar_para_json(item) for chave, item in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [sanitizar_para_json(item) for item in valor]
    if isinstance(valor, BaseException):
        return str(valor)
    return valor