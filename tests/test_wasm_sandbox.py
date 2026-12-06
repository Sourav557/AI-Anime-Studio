import pytest

from core.plugins.wasm import WasmSandbox, WasmSandboxError
import wasmtime


WAT = """
(module
  (memory (export "memory") 1)
  (func (export "alloc") (param i32) (result i32)
    i32.const 1024)
  (func (export "handle") (param i32 i32) (result i32)
    i32.const 2048)
  (data (i32.const 2048) "{\\"ok\\":true,\\"echo\\":\\"sandbox\\"}\\00")
)
"""

LOOP_WAT = """
(module
  (memory (export "memory") 1)
  (func (export "alloc") (param i32) (result i32)
    i32.const 1024)
  (func (export "handle") (param i32 i32) (result i32)
    (loop $l br $l)
    i32.const 2048)
)
"""


def test_wasm_sandbox_returns_json(tmp_path):
    wasm = tmp_path / "plugin.wasm"
    wasm.write_bytes(wasmtime.wat2wasm(WAT))
    result = WasmSandbox(str(wasm)).call({"value": 1})
    assert result == {"ok": True, "echo": "sandbox"}


def test_wasm_sandbox_fuel_stops_loop(tmp_path):
    wasm = tmp_path / "loop.wasm"
    wasm.write_bytes(wasmtime.wat2wasm(LOOP_WAT))
    with pytest.raises(WasmSandboxError):
        WasmSandbox(str(wasm), fuel=10_000).call({})
