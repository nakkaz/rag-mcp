import pytest
from rag_indexer.chunking import chunk_text


def test_trocea_con_solape():
    out = chunk_text("abcdefghij", size=4, overlap=1)
    assert out == ["abcd", "defg", "ghij"]


def test_texto_vacio_da_lista_vacia():
    assert chunk_text("   ", size=4, overlap=1) == []


def test_overlap_invalido():
    with pytest.raises(ValueError):
        chunk_text("abc", size=2, overlap=2)
