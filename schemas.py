import math
from typing import List

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PedidoCreate(BaseModel):
    cliente: str = Field(min_length=3)
    endereco: str = Field(min_length=5)


class ItemCreate(BaseModel):
    nome: str = Field(min_length=2)
    quantidade: int = Field(default=1, gt=0)
    preco_unitario: float = Field(gt=0)

    @field_validator("preco_unitario")
    @classmethod
    def preco_deve_ser_finito(cls, valor: float) -> float:
        if not math.isfinite(valor):
            raise ValueError("preco_unitario deve ser um número finito")
        return valor


class ItemResponse(BaseModel):
    id: int
    nome: str
    quantidade: int
    preco_unitario: float

    model_config = ConfigDict(from_attributes=True)


class PedidoResponse(BaseModel):
    id: int
    cliente: str
    endereco: str
    status: str
    total: float
    itens: List[ItemResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)