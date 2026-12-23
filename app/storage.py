"""File storage: Azure Blob Storage in the cloud, a local folder on your laptop."""
import os
from pathlib import Path


def _blob(name: str):
    from azure.identity import DefaultAzureCredential
    from azure.storage.blob import BlobServiceClient

    service = BlobServiceClient(os.environ["STORAGE_ACCOUNT_URL"], credential=DefaultAzureCredential())
    return service.get_blob_client(os.getenv("STORAGE_CONTAINER", "uploads"), name)


def save(name: str, data: bytes) -> None:
    if os.getenv("STORAGE_ACCOUNT_URL"):
        _blob(name).upload_blob(data, overwrite=True)
        return
    folder = Path(os.getenv("LOCAL_STORAGE_DIR", "uploads"))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)


def load(name: str) -> bytes | None:
    if os.getenv("STORAGE_ACCOUNT_URL"):
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return _blob(name).download_blob().readall()
        except ResourceNotFoundError:
            return None
    path = Path(os.getenv("LOCAL_STORAGE_DIR", "uploads")) / name
    return path.read_bytes() if path.is_file() else None


def list_names() -> list[str]:
    if os.getenv("STORAGE_ACCOUNT_URL"):
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import ContainerClient

        container = ContainerClient(
            os.environ["STORAGE_ACCOUNT_URL"],
            os.getenv("STORAGE_CONTAINER", "uploads"),
            credential=DefaultAzureCredential(),
        )
        return sorted(container.list_blob_names())
    folder = Path(os.getenv("LOCAL_STORAGE_DIR", "uploads"))
    return sorted(p.name for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []
