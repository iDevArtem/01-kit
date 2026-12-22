from fastapi import Request

from zeroone_delivery.identity.routes import Member, Reader, accounts, api_router

from . import models, service

router = api_router("/workspaces")


@router.get("", operation_id="workspaces")
async def read(request: Request, session: Reader) -> models.Cabinet:
    return await service.cabinet(accounts(request), session)


@router.post("", operation_id="createTeam")
async def create(request: Request, session: Member, body: models.NewSpace) -> models.Created:
    return await service.create(accounts(request), session, body)


@router.post("/select", operation_id="workspace_select", status_code=204)
async def select(request: Request, session: Member, body: models.Selection) -> None:
    await service.select(accounts(request), session, body)


@router.post("/respond", operation_id="workspace_respond", status_code=204)
async def respond(request: Request, session: Member, body: models.MatchInvitation) -> None:
    await service.respond(accounts(request), session, body)


@router.post("/project", operation_id="workspace_project", status_code=204)
async def project(request: Request, session: Member, body: models.ProjectEdit) -> None:
    await service.edit(accounts(request), session, body)


@router.post("/archive", operation_id="workspace_archive", status_code=204)
async def archive(request: Request, session: Member, body: models.Archive) -> None:
    await service.edit(accounts(request), session, body)


@router.post("/restore", operation_id="restoreProject", status_code=204)
async def restore(request: Request, session: Member, body: models.Restore) -> None:
    await service.edit(accounts(request), session, body)


@router.post("/purge", operation_id="purgeProject", status_code=204)
async def purge(request: Request, session: Member, body: models.Purge) -> None:
    await service.edit(accounts(request), session, body)


@router.post("/rename", operation_id="workspace_rename", status_code=204)
async def rename(request: Request, session: Member, body: models.Rename) -> None:
    await service.edit(accounts(request), session, body)


@router.post("/invite", operation_id="workspace_invite", status_code=204)
async def invite(request: Request, session: Member, body: models.Invitation) -> None:
    await service.edit(accounts(request), session, body)


@router.post("/cancel", operation_id="workspace_cancel", status_code=204)
async def cancel(request: Request, session: Member, body: models.Cancel) -> None:
    await service.edit(accounts(request), session, body)


@router.post("/member", operation_id="workspace_member", status_code=204)
async def member(request: Request, session: Member, body: models.MemberChange) -> None:
    await service.edit(accounts(request), session, body)


@router.post("/transfer", operation_id="workspace_transfer", status_code=204)
async def transfer(request: Request, session: Member, body: models.Transfer) -> None:
    await service.edit(accounts(request), session, body)


@router.post("/delete", operation_id="workspace_delete", status_code=204)
async def delete(request: Request, session: Member, body: models.ArchiveTeam) -> None:
    await service.edit(accounts(request), session, body)


@router.post("/archive/restore", operation_id="restoreWorkspace", status_code=204)
async def restore_team(request: Request, session: Member, body: models.Scoped) -> None:
    await service.manage_archive(accounts(request), session, body)


@router.post("/archive/purge", operation_id="purgeWorkspace", status_code=204)
async def purge_team(request: Request, session: Member, body: models.PurgeTeam) -> None:
    await service.manage_archive(accounts(request), session, body)
