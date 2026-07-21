# mcp/build_zip.py
"""Construye build.zip para el deploy al App Service Linux (separadores '/' garantizados)."""
import pathlib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent
TOP_FILES = ["server.py", "requirements.txt"]
OUT = ROOT / "build.zip"


def keep(path):
    return "__pycache__" not in path.parts and path.suffix != ".pyc"


def main():
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for name in TOP_FILES:
            z.write(ROOT / name, arcname=name)
        for sub in ("rag_mcp", "templates"):
            for path in sorted((ROOT / sub).rglob("*")):
                if path.is_file() and keep(path):
                    z.write(path, arcname=path.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(OUT) as z:
        names = z.namelist()
    assert not any("\\" in n for n in names), "el zip contiene separadores '\\'"
    print(f"build.zip creado con {len(names)} entradas")


if __name__ == "__main__":
    main()
