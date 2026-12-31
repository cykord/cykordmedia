"""Private download authorization. Supply an R2 signer only after provider setup."""

from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import UUID


@dataclass(frozen=True)
class Download:
    url: str = field(repr=False)
    lifetime_seconds: int


@dataclass(frozen=True)
class PrivateStorage:
    # The resolver must query server-side grants and return the object's owning project.
    resolve_authorized: Callable[[UUID, UUID], UUID | None]
    sign_get: Callable[[str, int], str]

    def download(self, actor: UUID, version: UUID, lifetime: int = 60) -> Download:
        if not 1 <= lifetime <= 120:
            raise ValueError("Invalid grant lifetime")
        project = self.resolve_authorized(actor, version)
        if project is None:
            raise PermissionError("No download access")
        key = f"projects/{project}/versions/{version}"
        return Download(self.sign_get(key, lifetime), lifetime)
