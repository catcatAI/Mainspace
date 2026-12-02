import os, tempfile
from runtime.aiadvisor import (onnx_available, llama_available, OnnxRunner, LlamaRunner,
                              explain_decision, advisor_status)


def test_onnx_available():
    assert onnx_available() is True


def test_llama_available():
    assert llama_available() is True


def test_onnx_runner_missing_model():
    r = OnnxRunner("/tmp/no-such-model.onnx")
    assert r.available is False
    assert r.error is not None
    res = r.run({})
    assert res["ok"] is False


def test_onnx_runner_inference():
    import onnx
    from onnx import helper, TensorProto
    import numpy as np
    # build simple Add model: C = A + B
    A = helper.make_tensor_value_info("A", TensorProto.FLOAT, [2])
    B = helper.make_tensor_value_info("B", TensorProto.FLOAT, [2])
    C = helper.make_tensor_value_info("C", TensorProto.FLOAT, [2])
    node = helper.make_node("Add", ["A", "B"], ["C"])
    graph = helper.make_graph([node], "g", [A, B], [C])
    model = helper.make_model(graph, producer_name="test")
    path = os.path.join(tempfile.mkdtemp(), "add.onnx")
    onnx.save(model, path)
    runner = OnnxRunner(path)
    assert runner.available is True
    assert "A" in runner.input_names()
    res = runner.run({"A": np.array([1.0, 2.0], dtype=np.float32),
                      "B": np.array([3.0, 4.0], dtype=np.float32)})
    assert res["ok"] is True
    import numpy as np
    assert (res["outputs"]["C"] == np.array([4.0, 6.0])).all()


def test_llama_runner_missing_model():
    r = LlamaRunner("/tmp/no-such.gguf")
    assert r.available is False
    res = r.generate("hi")
    assert res["ok"] is False


def test_explain_decision_fallback():
    rec = {"actor": "resmgr", "rule": "place", "trigger": "t",
           "from": "x", "to": "y", "result": "ok"}
    text = explain_decision(rec, runner=None)
    assert "AI 建議" in text
    assert "resmgr" in text


def test_advisor_status():
    s = advisor_status()
    assert "onnx_available" in s
    assert "llama_available" in s
    assert s["onnx_available"] is True
