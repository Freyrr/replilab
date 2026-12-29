import hashlib
import shutil
from pathlib import Path
from uuid import UUID


class ArtifactStore:
    """File binari su disco, indirizzati dal contenuto e separati per progetto."""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def save(self, project_id: UUID, content: bytes, extension: str) -> tuple[str, str]:
        digest = hashlib.sha256(content).hexdigest()
        uri = f"{project_id}/{digest[:2]}/{digest}.{extension}"
        path = self._root / uri
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(content)
            temporary.replace(path)
        return uri, digest

    def path(self, uri: str) -> Path:
        path = (self._root / uri).resolve()
        if not path.is_relative_to(self._root) or not path.is_file():
            raise FileNotFoundError(uri)
        return path

    def read(self, uri: str) -> bytes:
        return self.path(uri).read_bytes()

    def delete(self, uri: str) -> None:
        path = (self._root / uri).resolve()
        if path.is_relative_to(self._root):
            path.unlink(missing_ok=True)

    def delete_project(self, project_id: UUID) -> None:
        shutil.rmtree(self._root / str(project_id), ignore_errors=True)
