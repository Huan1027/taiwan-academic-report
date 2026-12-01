import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).parent / "fixtures"))


class Command:
    def __init__(self, cwd):
        self.cwd = cwd
        self.env = dict(os.environ, PYTHONUTF8="1")

    def __call__(self, script, *args, code=0, installer=False):
        area = "installers" if installer else "scripts"
        command = [sys.executable, str(ROOT / area / script), *(str(arg) for arg in args)]
        result = subprocess.run(command, cwd=self.cwd, capture_output=True, encoding="utf-8",
                                env=self.env, timeout=45)
        assert result.returncode == code, (command, result.stdout[-3000:], result.stderr[-4000:])
        return json.loads(result.stdout)

    def put(self, name, document):
        path = self.cwd / name
        if isinstance(document, (dict, list)):
            path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
        elif isinstance(document, str):
            path.write_text(document, encoding="utf-8")
        else:
            path.write_bytes(document)
        return path


@pytest.fixture
def command(tmp_path):
    return Command(tmp_path)


@pytest.fixture
def complex_docx(tmp_path):
    from synthetic import docx_fixture
    return docx_fixture(tmp_path / "source.docx", multi=True, complex_objects=True)


@pytest.fixture
def pdf_rules(tmp_path):
    from synthetic import pdf_fixture
    return pdf_fixture(tmp_path / "rules.pdf")
