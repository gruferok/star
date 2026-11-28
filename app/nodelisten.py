"""
Второй слушатель панели — только для узлов.

Панель слушает петлю, потому что отдаёт живой tty. Узлам нужен адрес в
локальной сети, но им не нужно ничего, кроме кадров: ни страницы, ни /api,
ни терминалов. Поэтому это отдельное приложение на отдельном порту, и всё,
что оно умеет, — принять сокет и отдать кадры реестру.
"""
from __future__ import annotations

import asyncio
import contextlib
import socket

import uvicorn
from fastapi import FastAPI, WebSocket


class Listener:
    def __init__(self, registry, host: str, port: int, log=print):
        self.registry = registry
        self.host, self.port = host, port
        self.log = log
        self.app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        self._server: uvicorn.Server | None = None

        @self.app.websocket("/ws/node")
        async def node_ws(ws: WebSocket) -> None:
            nid = ws.query_params.get("id") or ""
            await ws.accept()
            await self.registry.serve(ws, nid)

    @property
    def started(self) -> bool:
        # Не флаг, выставленный перед `serve()`, а состояние самого uvicorn:
        # оно переключается только после того, как сокет привязан. Флаг
        # обещал бы порт раньше, чем он открыт, и первый же узел (или
        # проверка) стучался бы в закрытую дверь.
        return self._server is not None and self._server.started

    def _bind(self) -> socket.socket | None:
        """
        Сокет привязываем сами, а не отдаём это uvicorn.

        На занятом порту uvicorn пишет ошибку и делает sys.exit(1) — внутри
        задачи панели это уронило бы всю панель из-за порта, который панели
        не нужен для её собственной работы. Здесь занятый порт — строка в
        журнале и слушатель, который просто не поднялся.
        """
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                # Windows: SO_REUSEADDR там позволяет привязаться ПОВЕРХ
                # чужого слушателя, и двое делили бы порт молча. Нужен как раз
                # отказ, если порт занят.
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((self.host, self.port))
            sock.listen(128)
            sock.setblocking(False)
            return sock
        except OSError as exc:
            sock.close()
            self.log(f"порт узлов {self.host}:{self.port} занят или недоступен "
                     f"({exc.errno}: {exc.strerror}); слушатель узлов не поднят")
            return None

    async def serve(self) -> None:
        sock = self._bind()
        if sock is None:
            return
        cfg = uvicorn.Config(self.app, host=self.host, port=self.port, log_level="warning", ws="websockets")
        self._server = uvicorn.Server(cfg)
        # Обработчики сигналов ставит главный сервер; второй в том же процессе
        # перехватывал бы Ctrl+C у первого.
        self._server.capture_signals = lambda: contextlib.nullcontext()
        try:
            await self._server.serve(sockets=[sock])
        finally:
            with contextlib.suppress(OSError):
                sock.close()

    async def stop(self) -> None:
        if self._server:
            self._server.should_exit = True
            await asyncio.sleep(0.2)
