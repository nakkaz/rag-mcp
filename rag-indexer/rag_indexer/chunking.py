def chunk_text(text, size, overlap):
    """Trocea `text` en fragmentos de hasta `size` caracteres con `overlap` de solape."""
    if size <= 0:
        raise ValueError("size debe ser > 0")
    if overlap >= size:
        raise ValueError("overlap debe ser menor que size")
    text = text.strip()
    if not text:
        return []
    chunks, start = [], 0
    while start < len(text):
        end = start + size
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = end - overlap
    return chunks
