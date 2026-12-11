# Delivery Ranking

API acadêmica da disciplina Desenvolvimento de Sistemas (CEUB) — projeto **Delivery Ranking**.

## Requisitos

- Python 3.9+

## Configuração

```bash
cd ~/Documents/delivery-ranking
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edite .env e defina RA (não commitar .env)
export RA=seu_ra
```

## Executar o servidor

Local:

```bash
source .venv/bin/activate
uvicorn main:app --reload
```

Na LAN (acessível na rede local):

```bash
source .venv/bin/activate
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Documentação interativa: http://127.0.0.1:8000/docs

## Testes

```bash
pytest -v
```

Os testes usam banco SQLite temporário (`tests/conftest.py`).

---

## Endpoints e regras (25 passos)

### Módulo 1 — API básica e frete

| Método | Rota | Descrição |
|--------|------|-----------|
| GET | `/` | `{"status": "online", "projeto": "Delivery API"}` |
| GET | `/info` | Aluno, `RA` (env), versão |
| GET | `/health` | `SELECT 1`; `database: connected` |
| GET | `/frete/{distancia_km}` | Taxa: `5.0 + km × 1.5`; cupom zera taxa; km ∈ (0, 50] |

### Módulo 2 — Banco e pedidos

| Método | Rota | Descrição |
|--------|------|-----------|
| GET | `/debug/orm` | Tabelas/colunas via `inspect` |
| POST | `/pedidos` | Cria pedido (`201`); status `CRIADO`, total `0` |

SQLite: `sqlite:///./delivery.db` (ou `DATABASE_URL`).

### Módulo 3 — CRUD de pedidos

| Método | Rota | Descrição |
|--------|------|-----------|
| GET | `/pedidos` | Lista; filtros `status` (exato) e `cliente` (`ilike`) |
| GET | `/pedidos/{id}` | Por ID |
| PUT | `/pedidos/{id}` | Atualiza `cliente` / `endereco` |
| DELETE | `/pedidos/{id}` | Remove pedido e itens (cascade) |

### Módulo 4 — Itens

| Método | Rota | Descrição |
|--------|------|-----------|
| POST | `/pedidos/{id}/itens` | Adiciona item (`201`); recalcula `total` |
| GET | `/pedidos/{id}/itens` | Lista itens |
| DELETE | `/pedidos/{id}/itens/{item_id}` | Remove item; recalcula `total` |

Validação de item: `nome` ≥ 2; `quantidade` > 0; `preco_unitario` > 0 e finito.

**Alteração de itens:** somente com status `CRIADO` (módulo 5).

### Módulo 5 — Status, cancelamento e relatório

| Método | Rota | Descrição |
|--------|------|-----------|
| PATCH | `/pedidos/{id}/avancar-status` | Avança um passo no fluxo |
| PATCH | `/pedidos/{id}/cancelar` | Cancela pedido (regras abaixo) |
| GET | `/relatorios/resumo` | Totais gerenciais |

**Fluxo de status:** `CRIADO` → `EM_PREPARO` → `SAIU_PARA_ENTREGA` → `ENTREGUE`

- Avançar exige pelo menos um item e `total` > 0.
- `ENTREGUE` e `CANCELADO` não avançam.
- Itens: POST/DELETE de itens apenas em `CRIADO`.
- Cancelar: permitido em `CRIADO` e `EM_PREPARO`; bloqueado depois.
- Cancelado mantém itens e total histórico.

**Relatório** (`GET /relatorios/resumo`):

```json
{
  "total_pedidos": 0,
  "faturamento_total": 0.0,
  "pedidos_por_status": {}
}
```

- `total_pedidos`: todos os pedidos (inclui cancelados).
- `faturamento_total`: soma dos `total` dos pedidos **não** cancelados (2 casas decimais).
- `pedidos_por_status`: contagem por status presente no banco.

Respostas de validação (`422`) sanitizam `inf`/`nan` nos detalhes para evitar erro de serialização JSON.