from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.requests import Request

from pedido_service import sanitizar_para_json


async def request_validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    detalhes = []
    for erro in exc.errors():
        item = dict(erro)
        if "input" in item:
            item["input"] = sanitizar_para_json(item["input"])
        if "ctx" in item:
            item["ctx"] = sanitizar_para_json(item["ctx"])
        detalhes.append(item)
    return JSONResponse(status_code=422, content={"detail": detalhes})