"""Fuel-limited WebAssembly plugin sandbox.

Contract:
  memory export
  alloc(size: i32) -> ptr
  handle(ptr: i32, len: i32) -> ptr to a null-terminated JSON result
No WASI imports are provided.
"""
from __future__ import annotations

import json
import os

import wasmtime


class WasmSandboxError(RuntimeError):
    pass


class WasmSandbox:
    def __init__(self, wasm_path: str, fuel: int = 10_000_000):
        if not os.path.exists(wasm_path):
            raise FileNotFoundError(wasm_path)
        self.wasm_path = wasm_path
        self.fuel = int(fuel)
        self.config = wasmtime.Config()
        self.config.consume_fuel = True
        self.engine = wasmtime.Engine(self.config)
        self.module = wasmtime.Module.from_file(self.engine, wasm_path)

    def validate(self) -> list[str]:
        """Instantiate and verify the required exports without calling."""
        store = wasmtime.Store(self.engine)
        store.set_fuel(self.fuel)
        try:
            instance = wasmtime.Instance(store, self.module, [])
            exports = instance.exports(store)
            required = ["memory", "alloc", "handle"]
            missing = [name for name in required if name not in exports]
            if missing:
                raise WasmSandboxError(
                    f"missing exports: {', '.join(missing)}")
            return required
        except wasmtime.Trap as exc:
            raise WasmSandboxError(f"WASM trap: {exc}") from exc

    def call(self, payload: dict) -> dict:
        store = wasmtime.Store(self.engine)
        store.set_fuel(self.fuel)
        try:
            instance = wasmtime.Instance(store, self.module, [])
            exports = instance.exports(store)
            memory = exports["memory"]
            alloc = exports["alloc"]
            handle = exports["handle"]
            data = json.dumps(payload).encode("utf-8")
            ptr = alloc(store, len(data))
            memory.write(store, data, ptr)
            result_ptr = handle(store, ptr, len(data))
            raw = b""
            for offset in range(int(result_ptr), int(result_ptr) + 1_000_000):
                byte = memory.read(store, offset, offset + 1)
                if byte == b"\x00":
                    break
                raw += byte
            return json.loads(raw.decode("utf-8") or "{}")
        except wasmtime.Trap as exc:
            raise WasmSandboxError(f"WASM trap: {exc}") from exc
        except (KeyError, ValueError, TypeError) as exc:
            raise WasmSandboxError(f"WASM contract error: {exc}") from exc
