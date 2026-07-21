from azure.storage.blob import BlobServiceClient


class BlobStore:
    """Lectura del contenedor de documentos en Azure Blob Storage."""

    def __init__(self, connection_string, container):
        service = BlobServiceClient.from_connection_string(connection_string)
        self.container = service.get_container_client(container)

    def list_names(self):
        return [b.name for b in self.container.list_blobs()]

    def read_blob(self, name):
        return self.container.download_blob(name).readall()
