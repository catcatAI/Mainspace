"""Phase 5.5 AI 顧問層（軟體層）：使用成熟 onnxruntime / llama-cpp-python。

- ONNX 推論（onnxruntime）。
- Llama 文字生成（llama-cpp-python）。
- 優雅降級（I20）：模型缺失/崩潰不影響核心功能。
- AI 只做解釋與建議，不做決策。
"""

from __future__ import annotations

from typing import Any

try:
    import onnxruntime as _ort
    _ONNX_AVAILABLE = True
except Exception:  # noqa: BLE001
    _ort = None
    _ONNX_AVAILABLE = False

try:
    from llama_cpp import Llama as _Llama
    _LLAMA_AVAILABLE = True
except Exception:  # noqa: BLE001
    _Llama = None
    _LLAMA_AVAILABLE = False


def onnx_available() -> bool:
    return _ONNX_AVAILABLE


def llama_available() -> bool:
    return _LLAMA_AVAILABLE


class OnnxRunner:
    def __init__(self, model_path: str) -> None:
        self.model_path = model_path
        self._session = None
        self._error: str | None = None
        if not _ONNX_AVAILABLE:
            self._error = "onnxruntime not available"
            return
        try:
            self._session = _ort.InferenceSession(model_path,
                                                  providers=["CPUExecutionProvider"])
        except Exception as e:  # noqa: BLE001
            self._error = f"failed to load model: {e}"
            self._session = None

    @property
    def available(self) -> bool:
        return self._session is not None

    @property
    def error(self) -> str | None:
        return self._error

    def run(self, inputs: dict[str, Any]) -> dict[str, Any]:
        if self._session is None:
            return {"ok": False, "error": self._error or "no session", "outputs": {}}
        try:
            out_names = [o.name for o in self._session.get_outputs()]
            res = self._session.run(out_names, inputs)
            return {"ok": True, "outputs": {n: r for n, r in zip(out_names, res)}}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"inference failed: {e}", "outputs": {}}

    def input_names(self) -> list[str]:
        if self._session is None:
            return []
        return [i.name for i in self._session.get_inputs()]


class LlamaRunner:
    def __init__(self, model_path: str, *, n_ctx: int = 512, n_threads: int = 2) -> None:
        self.model_path = model_path
        self._llm = None
        self._error: str | None = None
        if not _LLAMA_AVAILABLE:
            self._error = "llama-cpp-python not available"
            return
        try:
            self._llm = _Llama(model_path=model_path, n_ctx=n_ctx, n_threads=n_threads,
                               verbose=False)
        except Exception as e:  # noqa: BLE001
            self._error = f"failed to load model: {e}"
            self._llm = None

    @property
    def available(self) -> bool:
        return self._llm is not None

    @property
    def error(self) -> str | None:
        return self._error

    def generate(self, prompt: str, *, max_tokens: int = 64, temperature: float = 0.2) -> dict[str, Any]:
        if self._llm is None:
            return {"ok": False, "error": self._error or "no model", "text": ""}
        try:
            out = self._llm(prompt, max_tokens=max_tokens, temperature=temperature)
            text = out["choices"][0]["text"]
            return {"ok": True, "text": text}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"generation failed: {e}", "text": ""}


def explain_decision(record: dict[str, Any], runner: LlamaRunner | None = None) -> str:
    """把決策記錄轉為自然語言摘要（AI 建議，非決策）。"""
    actor = record.get("actor", "?")
    rule = record.get("rule", "?")
    trigger = record.get("trigger", "?")
    frm = record.get("from", "?")
    to = record.get("to", "?")
    result = record.get("result", "?")
    base = (f"AI 建議：{actor} 依規則 {rule}（觸發：{trigger}）"
            f"將狀態從 {frm} 轉為 {to}，結果 {result}。")
    if runner is not None and runner.available:
        prompt = (f"Summarize this decision record in one sentence: "
                  f"actor={actor} rule={rule} trigger={trigger} from={frm} to={to} result={result}\n")
        r = runner.generate(prompt, max_tokens=64)
        if r["ok"] and r["text"].strip():
            return f"AI 建議：{r['text'].strip()}"
    return base


def advisor_status() -> dict[str, Any]:
    return {
        "onnx_available": onnx_available(),
        "llama_available": llama_available(),
        "note": "AI 建議不直接修改系統狀態；模型缺失時核心功能不受影響（I20）。",
    }


__all__ = ["onnx_available", "llama_available", "OnnxRunner", "LlamaRunner",
           "explain_decision", "advisor_status"]
