"""Validate the SegFormer Kaggle notebook structure and code syntax."""
import json
from pathlib import Path


def test_segformer_notebook_is_valid_python():
    path = Path("training/panel_segformer_kaggle.ipynb")
    notebook = json.loads(path.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    assert len(notebook["cells"]) >= 8
    for index, cell in enumerate(notebook["cells"]):
        if cell["cell_type"] != "code":
            continue
        source = "".join(cell["source"])
        source = "\n".join(
            line for line in source.splitlines()
            if not line.lstrip().startswith(("!", "%")))
        compile(source, f"notebook-cell-{index}", "exec")
