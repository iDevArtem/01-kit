from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from zeroone_delivery.core.audit import Event
from zeroone_delivery.identity.credentials import USERNAME_PATTERN, username_key
from zeroone_delivery.identity.models import Input

from .access import Assignable, Role

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\p{C}]+$")
]
Identifier = Annotated[str, Field(min_length=1, max_length=80)]
Username = Annotated[str, Field(pattern=USERNAME_PATTERN)]


class NewSpace(Input):
    requestId: str
    name: Name

    @field_validator("requestId")
    @classmethod
    def valid_id(cls, value):
        return str(UUID(value))


class Selection(Input):
    workspaceId: Identifier
    projectId: Identifier | None = None
    revision: int = Field(ge=0, le=2**53 - 2)


class Scoped(Input):
    workspaceId: Identifier
    version: int = Field(ge=1, le=2**53 - 2)


class ProjectEdit(Scoped):
    name: Name
    projectId: Identifier | None = None


class Archive(Scoped):
    projectId: Identifier


class Restore(Archive):
    pass


class Purge(Archive):
    pass


class Rename(Scoped):
    name: Name


class ArchiveTeam(Scoped):
    pass


class PurgeTeam(Scoped):
    confirmName: Name


class Target(Scoped):
    username: Username

    @field_validator("username")
    @classmethod
    def valid_target(cls, name):
        username_key(name)
        return name


class Transfer(Target):
    pass


class Invitation(Target):
    role: Assignable


class MatchInvitation(Input):
    invitationId: Identifier
    accept: bool


class Cancel(Scoped):
    invitationId: Identifier


class MemberChange(Target):
    action: Literal["role", "suspend", "resume", "revoke"]
    role: Assignable | None = None

    @model_validator(mode="after")
    def valid(self):
        if (self.action == "role") != (self.role is not None):
            raise ValueError("Role required only for role changes")
        return self


class Created(BaseModel):
    id: str


class Space(Created):
    name: str
    personal: bool
    role: Role


class Project(Created):
    name: str


class InvitationInfo(Created):
    name: str
    username: str
    role: Assignable
    expires: datetime


class Participant(BaseModel):
    username: str
    role: Role
    status: Literal["active", "suspended"]


class Workspace(Space):
    permissions: list[Literal["read", "write", "manage", "transfer", "delete"]]
    archivedProjects: list[Project]
    version: int
    projects: list[Project]
    members: list[Participant]
    invitations: list[InvitationInfo]
    audit: list[Event]


class ArchivedSpace(Project):
    version: int


class Cabinet(BaseModel):
    username: str
    revision: int
    projectId: str | None
    current: Workspace
    spaces: list[Space]
    archivedSpaces: list[ArchivedSpace]
    inbox: list[InvitationInfo]
