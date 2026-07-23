# web-demo/build_zip.py
"""Empaqueta web-demo para 'az webapp deploy' con separadores '/' (compatibles Linux)."""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "build.zip"
INCLUDE = ["server.py", "requirements.txt", "web_demo"]
EXCLUDE_DIRS = {"__pycache__", ".venv", ".pytest_cache", "tests"}


def _iter_files():
    for name in INCLUDE:
        path = ROOT / name
        if path.is_file():
            yield path
        elif path.is_dir():
            for p in path.rglob("*"):
                if p.is_file() and not (EXCLUDE_DIRS & set(p.relative_to(ROOT).parts)):
                    yield p


if __name__ == "__main__":
    if OUT.exists():
        OUT.unlink()
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for f in _iter_files():
            z.write(f, f.relative_to(ROOT).as_posix())
        # El system prompt se carga de AGENTS.md (raíz del repo). Lo empaquetamos junto
        # al código para que prompt.py lo encuentre en el App Service.
        agents_md = ROOT.parent / "AGENTS.md"
        if agents_md.exists():
            z.write(agents_md, "web_demo/AGENTS.md")
        else:
            raise SystemExit(f"No se encontró AGENTS.md en {agents_md}; la web no arrancaría.")
    print(f"Escrito {OUT}")
