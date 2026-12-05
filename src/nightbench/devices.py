"""Devices are tool sets: call(tool, args) -> dict. The built-in simulator and any
instrument MCP server look the same to the runner."""
from __future__ import annotations

import asyncio
import concurrent.futures
import os
import tempfile
import threading
from typing import Any


class DeviceError(Exception):
    """The instrument or its server reported an error, timed out, or refused a command."""


class MCPDevice:
    """Drives another MCP server over stdio, the same way an agent would."""

    def __init__(self, command: str, args: list[str] | None = None, env: dict | None = None,
                 ok_field: str | None = None, errlog: str | None = None):
        self.ok_field = ok_field
        self.log: list[str] = []
        self.tool_names: set[str] = set()
        self._errlog_path = errlog or tempfile.mkstemp(prefix="nightbench-mcp-", suffix=".log")[1]
        self._params = (command, list(args or []), {**os.environ, **(env or {})})
        self._loop = asyncio.new_event_loop()
        self._ready: concurrent.futures.Future = concurrent.futures.Future()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._task = asyncio.run_coroutine_threadsafe(self._serve(), self._loop)
        try:
            self._ready.result(timeout=60)
        except Exception as e:
            self.close()
            tail = open(self._errlog_path, errors="replace").read()[-500:]
            raise DeviceError(f"could not start MCP server '{command}': {e}\n{tail}") from e

    async def _serve(self) -> None:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        command, args, env = self._params
        self._queue: asyncio.Queue = asyncio.Queue()
        try:
            with open(self._errlog_path, "a") as errlog:
                params = StdioServerParameters(command=command, args=args, env=env)
                async with stdio_client(params, errlog=errlog) as (r, w):
                    async with ClientSession(r, w) as session:
                        await session.initialize()
                        self.tool_names = {t.name for t in (await session.list_tools()).tools}
                        self._ready.set_result(True)
                        while (item := await self._queue.get()) is not None:
                            tool, args_, fut = item
                            try:
                                fut.set_result(await session.call_tool(tool, args_))
                            except Exception as e:
                                fut.set_exception(e)
        except Exception as e:
            if not self._ready.done():
                self._ready.set_exception(e)

    def call(self, tool: str, args: dict[str, Any]) -> dict:
        self.log.append(f"{tool} {args}")
        fut: concurrent.futures.Future = concurrent.futures.Future()
        self._loop.call_soon_threadsafe(self._queue.put_nowait, (tool, args, fut))
        try:
            res = fut.result(timeout=120)
        except concurrent.futures.TimeoutError as e:
            raise DeviceError(f"{tool} timed out") from e
        text = " ".join(getattr(c, "text", "") for c in res.content)
        if res.is_error:
            raise DeviceError(f"{tool}: {text[:300]}")
        data = res.structured_content or {"text": text}
        if self.ok_field and data.get(self.ok_field) is False:
            raise DeviceError(f"{tool} {args}: {self.ok_field} is false: {str(data.get('errors', data))[:300]}")
        return data

    def close(self) -> None:
        if hasattr(self, "_queue"):
            self._loop.call_soon_threadsafe(self._queue.put_nowait, None)
        try:
            self._task.result(timeout=10)
        except Exception:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5)


class PythonDevice:
    """Wraps your own instrument class. Each allowed tool is a method; args are keyword arguments.

    A method may return a dict, a number ({"value": x}), or None ({"ok": True}).
    Any exception it raises becomes an ERROR, never a crash.
    """

    def __init__(self, target: str, kwargs: dict | None = None, path: str | None = None):
        import importlib
        import sys

        module_name, _, class_name = target.partition(":")
        if not class_name:
            raise ValueError(f"python device must look like 'package.module:ClassName', got '{target}'")
        if path and path not in sys.path:
            sys.path.insert(0, path)
        try:
            cls = getattr(importlib.import_module(module_name), class_name)
            self.obj = cls(**(kwargs or {}))
        except Exception as e:
            raise DeviceError(f"could not create {target}: {e!r}") from e
        self.log: list[str] = []
        self.tool_names = {n for n in dir(self.obj) if not n.startswith("_") and callable(getattr(self.obj, n))}

    def call(self, tool: str, args: dict[str, Any]) -> dict:
        self.log.append(f"{tool} {args}")
        try:
            result = getattr(self.obj, tool)(**args)
        except Exception as e:
            raise DeviceError(f"{tool} {args}: {type(e).__name__}: {e}") from e
        if isinstance(result, dict):
            return result
        return {"ok": True} if result is None else {"value": result}

    def close(self) -> None:
        if callable(getattr(self.obj, "close", None)):
            self.obj.close()
