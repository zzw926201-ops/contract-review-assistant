# app/core/responses.py
"""统一响应格式与全局异常处理（参考 day01 / day03 笔记）"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


def success_response(data=None, msg: str = "success") -> dict:
    """统一成功响应：code=0"""
    return {"code": 0, "msg": msg, "data": data}


def error_response(code: int, msg: str, data=None) -> dict:
    """统一错误响应：code 非 0"""
    return {"code": code, "msg": msg, "data": data}


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Pydantic 参数校验失败 → 400 统一结构"""
    errors = [
        {"field": ".".join(str(x) for x in e.get("loc", ())), "msg": e.get("msg", "")}
        for e in exc.errors()
    ]
    return JSONResponse(
        status_code=400,
        content=error_response(400, "请求参数校验失败", errors),
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """主动抛出的 HTTPException → 统一结构"""
    return JSONResponse(
        status_code=exc.status_code,
        content=error_response(exc.status_code, str(exc.detail)),
    )


async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """未知异常 → 500 统一结构"""
    return JSONResponse(
        status_code=500,
        content=error_response(500, f"服务器内部错误: {exc}"),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """注册统一异常处理器"""
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, global_exception_handler)
