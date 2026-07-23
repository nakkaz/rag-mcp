import httpx


class ReindexClient:
    """Dispara el reindexado de un blob concreto llamando al endpoint HTTP del indexer.

    `url` es la URL completa del endpoint `reindex` (incluida su function key,
    p.ej. https://<func>.azurewebsites.net/api/reindex?code=<key>).
    """

    def __init__(self, url, timeout=30.0):
        self.url = url
        self.timeout = timeout

    def reindex_blob(self, name):
        resp = httpx.post(self.url, json={"blob": name}, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()
