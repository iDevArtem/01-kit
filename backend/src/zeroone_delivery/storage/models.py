from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from zeroone_delivery.identity.models import Input
from zeroone_delivery.workspaces.models import Identifier

from .images import MAX_INPUT

Key = Annotated[str, Field(pattern="^[a-f0-9]{32}$")]
Number = Annotated[int, Field(ge=1, le=2**53 - 1)]


class UploadSpec(Input):
    workspaceId: Identifier
    projectId: Identifier | None = None
    fileId: Key | None = None
    baseVersion: Number | None = None
    avatar: bool = False
    requestId: Key
    name: str = Field(min_length=1, max_length=150, pattern=r"^[^/\\\p{C}]+$")
    mime: Literal["image/jpeg", "image/png", "image/webp", "text/plain", "application/pdf"]
    size: int = Field(ge=1, le=MAX_INPUT)
    sha256: str = Field(pattern="^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def valid(self):
        extensions = {
            "image/jpeg": (".jpg", ".jpeg"),
            "image/png": (".png",),
            "image/webp": (".webp",),
            "text/plain": (".txt",),
            "application/pdf": (".pdf",),
        }
        if not self.name.lower().endswith(extensions[self.mime]) or self.name.strip() != self.name:
            raise ValueError("Invalid filename")
        if (self.fileId is None) != (self.baseVersion is None):
            raise ValueError("Expected current version")
        if self.avatar and (self.fileId or self.projectId or not self.mime.startswith("image/")):
            raise ValueError("Expected a personal image")
        return self


class Upload(Input):
    uploadId: Key


class SignedPost(BaseModel):
    url: str
    fields: dict[str, str]


class Ticket(BaseModel):
    uploadId: str
    direct: SignedPost | None
    confirmed: bool
    checking: bool


class FileVersion(BaseModel):
    id: str
    fileId: str
    number: int
    name: str
    mime: str
    size: int
    createdAt: datetime
    preview: bool


class StoredFile(BaseModel):
    id: str
    versions: list[FileVersion] = Field(min_length=1)


class VersionPage(BaseModel):
    username: str
    versions: list[FileVersion]


class Library(BaseModel):
    username: str
    workspaceId: str
    workspaceName: str
    projectId: str | None
    projectName: str | None
    personal: bool
    canWrite: bool
    used: int
    reserved: int
    limit: int
    maxSize: int
    files: list[StoredFile]
    older: str | None


class DeleteFile(Input):
    fileId: Key
    baseVersion: Number


class AvatarUpdate(Input):
    versionId: Key | None


class Avatar(BaseModel):
    username: str
    workspaceId: str
    versionId: str | None
