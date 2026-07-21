# mcp/rag_mcp/blob_client.py
from azure.storage.blob import BlobServiceClient, ContentSettings


class BlobWriter:
    """Escribe y relee artículos Markdown en el contenedor de documentos."""

    def __init__(self, connection_string, container):
        service = BlobServiceClient.from_connection_string(connection_string)
        self.container = service.get_container_client(container)

    def upload_article(self, name, markdown):
        self.container.get_blob_client(name).upload_blob(
            markdown.encode("utf-8"), overwrite=True,
            content_settings=ContentSettings(content_type="text/markdown"))

    def read_article(self, name):
        return self.container.get_blob_client(name).download_blob().readall().decode("utf-8")
