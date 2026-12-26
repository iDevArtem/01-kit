"use client";

import { accountDate } from "@/lib/dates";

import { ViewSwitcher } from "@/components/view-switcher";
import { ProjectEditor, type ProjectDraft } from "@/components/project-editor";
import { ConfirmAction } from "@/components/confirm-action";
import { createAndSelect } from "@/lib/team";
import { useState } from "react";
import {
  Boxes,
  Folder,
  FolderPlus,
  Mail,
  Pencil,
  Archive,
  Plus,
  Settings2,
  Users,
} from "lucide-react";
import {
  Button,
  Card,
  CardGrid,
  ContentState,
  Input,
  IconButton,
  Badge,
  Select,
  SearchInput,
  SegmentedControl,
  Avatar,
} from "@zeroone-delivery/ui";
import { PrivatePage, Activity, submit, field, useResource } from "@/components/private-page";
import { useAccount } from "@/components/session";
import { request, type Model } from "@/lib/api";

const read = (signal: AbortSignal) => request("get", "/api/workspaces", { signal });

function RoleChoice({
  owner,
  value,
  member,
  onChange,
}: {
  owner: boolean;
  value: Model["Role"];
  member?: string;
  onChange: (value: Model["Assignable"]) => void;
}) {
  const { t } = useAccount();
  const roles: Model["Assignable"][] = ["viewer", "editor"];
  if (owner) roles.push("admin");
  return (
    <SegmentedControl
      className="role-choice"
      name={member ? undefined : "role"}
      label={member ? t.role + " @" + member : t.role}
      hideLabel={!!member}
      value={value}
      options={roles.map((value) => ({ value, label: t[value] }))}
      onValueChange={(next) => {
        const role = roles.find((item) => item === next);
        if (role) onChange(role);
      }}
    />
  );
}

type TeamProps = Pick<ReturnType<typeof useResource<Model["Cabinet"]>>, "run" | "opts"> & {
  data: Model["Cabinet"];
};

function projectTone(id: string) {
  let value = 0;
  for (const char of id) value = (value * 31 + char.charCodeAt(0)) % 3;
  return ["accent", "info", "success"][value];
}

function ProjectList({
  run,
  opts,
  data,
  select,
  busy,
  saveError,
  stale, reload,
}: TeamProps & Pick<ReturnType<typeof useResource>, "stale" | "reload"> & {
  busy: boolean;
  saveError: string | null;
  select: (workspaceId: string, projectId: string | null) => Promise<void>;
}) {
  const { t } = useAccount();
  const { current: space, projectId } = data;
  const [editing, setEditing] = useState<ProjectDraft | null>(null);
  const scope = { workspaceId: space.id, version: space.version };
  const [query, setQuery] = useState("");
  const [view, setView] = useState<"cards" | "list">("cards");
  const needle = query.trim().toLowerCase();
  const matches = space.projects.filter((p) => p.name.toLowerCase().includes(needle));
  const writer = (space.permissions ?? []).includes("write");
  return (
    <>
      {writer && editing && (
        <ProjectEditor
          draft={editing}
          busy={busy && !stale}
          refresh={stale ? reload : undefined}
          current={{ version: space.version, projects: space.projects }}
          saveError={saveError}
          onClose={() => setEditing(null)}
          onSave={(name, version) =>
            run(async () => {
              await request("post", "/api/workspaces/project", opts, {
                workspaceId: space.id,
                version,
                ...(editing.id ? { projectId: editing.id } : {}),
                name,
              });
              setQuery("");
            })
          }
        />
      )}
      <fieldset disabled={busy} className="card panel project-collection">
        <div className="project-heading">
          <h2>
            <Folder />
            {space.personal ? t.projects : space.name}
            <Badge>{space.projects.length}</Badge>
          </h2>
          {writer && (
            <Button
              size="sm"
              leadingIcon={<FolderPlus size={17} />}
              onClick={() => setEditing({ name: "", version: space.version })}
            >
              {t.newProject}
            </Button>
          )}
        </div>
        {space.projects.length > 0 && (
          <div className="project-tools">
            <SearchInput
              aria-label={t.search}
              placeholder={t.search}
              clearLabel={t.clear}
              value={query}
              onValueChange={setQuery}
            />
            <ViewSwitcher className="role-choice" label={t.layout} value={view} change={setView}
              options={[{ value: "cards", name: t.cards }, { value: "list", name: t.listView }]} />
          </div>
        )}
        {!space.projects.length ? (
          <ContentState state="empty" title={t.noProjects} />
        ) : (
          !matches.length && (
            <ContentState
              state="empty"
              title={t.emptyView}
              action={
                <Button variant="secondary" onClick={() => setQuery("")}>
                  {t.clear}
                </Button>
              }
            />
          )
        )}
        <CardGrid size="sm" className="project-results" data-view={view}>
          {matches.map((project) => (
            <Card key={project.id} className="project-tile" data-tone={projectTone(project.id)} data-current={projectId === project.id}>
              <div className="row">
                <Avatar name={project.name} />
                <strong dir="auto">{project.name}</strong>
                {projectId === project.id && <Badge variant="success">{t.activeProject}</Badge>}
              </div>
              <div className="row">
                <Button
                  size="sm"
                  variant="secondary"
                  aria-label={
                    (projectId === project.id ? t.clearProject : t.openProject) + " · " + project.name
                  }
                  onClick={() =>
                    void run(() => select(space.id, projectId === project.id ? null : project.id))
                  }
                >
                  {projectId === project.id ? t.clearProject : t.openProject}
                </Button>
                {writer && (
                  <>
                    <IconButton
                      label={t.rename + " · " + project.name}
                      title={t.rename}
                      size="sm"
                      variant="ghost"
                      onClick={() => setEditing({ ...project, version: space.version })}
                    >
                      <Pencil size={16} />
                    </IconButton>
                    <ConfirmAction
                      revision={space.version}
                      label={t.archive}
                      aria-label={t.archive + " · " + project.name}
                      icon={<Archive size={16} />}
                      message={t.archive + " · " + project.name + "?\n\n" + t.archiveFiles}
                      onConfirm={() =>
                        void run(() =>
                          request("post", "/api/workspaces/archive", opts, {
                            ...scope,
                            projectId: project.id,
                          }),
                        )
                      }
                    />
                  </>
                )}
              </div>
            </Card>
          ))}
        </CardGrid>
        {(space.permissions ?? []).includes("delete") && space.archivedProjects?.length > 0 && (
          <>
            <h3>{t.archivedProjects}</h3>
            {space.archivedProjects.map((item) => (
              <div className="item" key={item.id}>
                <strong>{item.name}</strong>
                <div className="row">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() =>
                      void run(() =>
                        request("post", "/api/workspaces/restore", opts, { ...scope, projectId: item.id }),
                      )
                    }
                  >
                    {t.restoreProject}
                  </Button>
                  <ConfirmAction
                    revision={space.version}
                    variant="danger"
                    label={t.purgeProject}
                    message={item.name + " · " + t.purgeWarning}
                    onConfirm={() =>
                      void run(() =>
                        request("post", "/api/workspaces/purge", opts, {
                          ...scope,
                          projectId: item.id,
                        }),
                      )
                    }
                  />
                </div>
              </div>
            ))}
          </>
        )}
      </fieldset>
    </>
  );
}

function Members({ run, opts, data }: TeamProps) {
  const { t } = useAccount();
  const { current: space, username } = data;
  const scope = { workspaceId: space.id, version: space.version };
  const owner = (space.permissions ?? []).includes("transfer");
  const manager = (space.permissions ?? []).includes("manage");
  const permission = (member: Model["Participant"]) =>
    manager &&
    member.role !== "owner" &&
    (owner || member.role !== "admin") &&
    member.username !== username;
  return (
    <section className="card panel">
      <h2>
        <Users />
        {t.members}
        <Badge>{space.members.length}</Badge>
      </h2>
      {space.members.map((member) => {
        const target = member.username;
        const suspended = member.status === "suspended";
        const change = (action: Model["MemberChange"]["action"], role?: Model["Assignable"]) =>
          run(() =>
            request("post", "/api/workspaces/member", opts, {
              ...scope,
              username: target,
              action,
              role,
            }),
          );
        return (
          <div className="member" key={target}>
            <div className="item">
              <div className="row">
                <Avatar name={target} size="sm" />
                <strong>@{target}</strong>
                {suspended && <Badge variant="warning">{t.suspended}</Badge>}
              </div>
              {permission(member) ? (
                <RoleChoice
                  owner={owner}
                  member={target}
                  value={member.role}
                  onChange={(role) => void change("role", role)}
                />
              ) : (
                <Badge>{t[member.role]}</Badge>
              )}
            </div>
            {permission(member) && (
              <div className="member-actions row">
                <button onClick={() => void change(suspended ? "resume" : "suspend")}>
                  {suspended ? t.resume : t.suspend}
                </button>
                {owner && !suspended && (
                  <ConfirmAction
                    revision={space.version}
                    label={t.transfer}
                    message={t.transferWarning + " @" + target + "?"}
                    onConfirm={() =>
                      void run(() =>
                        request("post", "/api/workspaces/transfer", opts, {
                          ...scope,
                          username: target,
                        }),
                      )
                    }
                  />
                )}
                <ConfirmAction
                  revision={space.version}
                  className="negative"
                  label={t.revoke}
                  message={t.revoke + " @" + target + "?"}
                  onConfirm={() => void change("revoke")}
                />
              </div>
            )}
          </div>
        );
      })}
    </section>
  );
}

function Management({ run, opts, data }: TeamProps) {
  const { t, locale, session } = useAccount();
  const space = data.current;
  const [inviteRole, setInviteRole] = useState<Model["Assignable"]>("viewer");
  const scope = { workspaceId: space.id, version: space.version };
  const owner = (space.permissions ?? []).includes("transfer");
  const date = accountDate(locale, session?.user?.timezone, false);
  return (
    <>
      <section className="card panel">
        <h2>
          <Mail />
          {t.invitations}
        </h2>
        <p>{t.invitationHint}</p>
        <form
          onReset={() => setInviteRole("viewer")}
          method="post"
          className="create-inline"
          onSubmit={submit(
            (fields, form) =>
              void run(
                () =>
                  request("post", "/api/workspaces/invite", opts, {
                    ...scope,
                    username: field(fields, "username").trim(),
                    role: field(fields, "role") as Model["Assignable"],
                  }),
                form,
              ),
          )}
        >
          <Input required label={t.username} name="username" autoComplete="off" maxLength={32} />
          <RoleChoice owner={owner} value={inviteRole} onChange={setInviteRole} />
          <Button type="submit">{t.invite}</Button>
        </form>
        {space.invitations.map((inv) => (
          <div className="item" key={inv.id}>
            <div>
              <strong>
                @{inv.username} · {t[inv.role]}
              </strong>
              <p>
                {t.expires} {date.format(new Date(inv.expires))}
              </p>
            </div>
            {(owner || inv.role !== "admin") && (
              <Button
                size="sm"
                variant="secondary"
                onClick={() =>
                  void run(() =>
                    request("post", "/api/workspaces/cancel", opts, {
                      ...scope,
                      invitationId: inv.id,
                    }),
                  )
                }
              >
                {t.withdraw}
              </Button>
            )}
          </div>
        ))}
      </section>
      <Activity events={space.audit} />
      <details className="card panel">
        <summary>
          <Settings2 size={18} />
          {t.manage}
        </summary>
        <form
          key={space.name}
          method="post"
          className="create-inline"
          onSubmit={submit(
            (fields) =>
              void run(() =>
                request("post", "/api/workspaces/rename", opts, {
                  ...scope,
                  name: field(fields, "name"),
                }),
              ),
          )}
        >
          <Input name="name" defaultValue={space.name} required maxLength={80} label={t.teamName} />
          <Button variant="secondary" type="submit">
            {t.rename}
          </Button>
        </form>
        {owner && (
          <ConfirmAction
            revision={space.version}
            label={t.closeTeam}
            variant="danger"
            size="md"
            message={t.closeTeam + " · " + space.name + "?"}
            onConfirm={() => void run(() => request("post", "/api/workspaces/delete", opts, scope))}
          />
        )}
      </details>
    </>
  );
}
function Projects() {
  const { t, locale, session } = useAccount();
  const { data, busy, notice, run, opts, saveError, stale, reload } = useResource(read);
  if (!data) return notice ?? <ContentState state="loading" title={t.loading} />;
  const { current: space, spaces, revision } = data;
  const manager = (space.permissions ?? []).includes("manage");
  const owner = (space.permissions ?? []).includes("transfer");
  const select = (workspaceId: string, projectId: string | null = null) =>
    request("post", "/api/workspaces/select", opts, { workspaceId, projectId, revision });
  const date = accountDate(locale, session?.user?.timezone, false);
  const props = { run, opts, data };
  return (
    <>
      {notice}
      <div className="card-stack project-page">
        <fieldset disabled={busy} className="space-bar">
          {spaces.length > 1 && (spaces.length <= 5 ? (
            <SegmentedControl label={t.workspace} hideLabel layout="adaptive"
              value={space.id} onValueChange={(id) => void run(() => select(id))}
              options={spaces.map((item) => ({ value: item.id, label: item.personal ? t.personalSpace : item.name }))} />
          ) : (
            <Select aria-label={t.workspace} value={space.id} onChange={(event) => {
              const id = event.target.value;
              void run(() => select(id));
            }}>
              {spaces.map((item) => <option key={item.id} value={item.id}>{item.personal ? t.personalSpace : item.name}</option>)}
            </Select>
          ))}
          {data.inbox.length > 0 && (
            <details className="card panel">
              <summary>
                <Mail />
                {t.invitations}
                <Badge variant="accent">{data.inbox.length}</Badge>
              </summary>
              {data.inbox.map((inv) => (
                <div key={inv.id} className="invitation">
                  <strong>
                    {inv.name} · {t[inv.role]}
                  </strong>
                  <p>
                    {t.invitedBy} @{inv.username}
                  </p>
                  <p>
                    {t.expires} {date.format(new Date(inv.expires))}
                  </p>
                  <div className="row">
                    {[true, false].map((accept) => (
                      <Button
                        key={String(accept)}
                        size="sm"
                        variant={accept ? "primary" : "secondary"}
                        onClick={() =>
                          void run(() =>
                            request("post", "/api/workspaces/respond", opts, {
                              invitationId: inv.id,
                              accept,
                            }),
                          )
                        }
                      >
                        {accept ? t.accept : t.decline}
                      </Button>
                    ))}
                  </div>
                </div>
              ))}
            </details>
          )}
        </fieldset>
        <ProjectList key={space.id} {...props} select={select} busy={busy}
          stale={stale} reload={reload} saveError={saveError} />
        <fieldset disabled={busy} key={"admin-" + space.id} className="card-stack project-admin">
          {!space.personal && (
            <details className="card team-settings">
              <summary><Users size={18} />{t.manageTeam}<Badge>{t[space.role]}</Badge></summary>
              <div className="card-stack">
                <Members {...props} />
                {manager && <Management key={String(owner)} {...props} />}
              </div>
            </details>
          )}
          {space.personal && space.audit.length > 0 && <Activity events={space.audit} />}
          <details className="card panel">
            <summary><Plus size={18} />{t.newTeam}</summary>
            <p>{t.teamHint}</p>
            <form
              method="post"
              onSubmit={submit(
                (fields, form) =>
                  void run(async () => {
                    const name = field(fields, "name").trim();
                    await createAndSelect(
                      { ...opts, username: data.username, name },
                      (requestId) => request("post", "/api/workspaces", opts, { name, requestId }),
                      select,
                    );
                  }, form),
              )}
            >
              <Input name="name" label={t.teamName} maxLength={80} required />
              <Button type="submit" variant="secondary" leadingIcon={<Plus size={17} />}>
                {t.newTeam}
              </Button>
            </form>
          </details>
          {data.archivedSpaces?.length > 0 && (
            <section className="card panel">
              <h2>
                <Boxes />
                {t.archivedSpaces}
              </h2>
              {data.archivedSpaces.map((item) => {
                const scope = { workspaceId: item.id, version: item.version };
                return (
                  <div key={item.id} className="invitation">
                    <strong>{item.name}</strong>
                    <div className="row">
                      <ConfirmAction
                        revision={item.version}
                        label={t.restoreSpace}
                        variant="secondary"
                        aria-label={t.restoreSpace + " · " + item.name}
                        destructive={false}
                        message={item.name + "\n\n" + t.restoreSpaceWarning}
                        onConfirm={() =>
                          void run(() => request("post", "/api/workspaces/archive/restore", opts, scope))
                        }
                      />
                      <ConfirmAction
                        revision={item.version}
                        label={t.purgeProject}
                        variant="danger"
                        aria-label={t.purgeProject + " · " + item.name}
                        message={t.purgeSpaceWarning + "\n\n" + item.name}
                        confirmName={item.name}
                        onConfirm={(confirmName) =>
                          void run(() =>
                            request("post", "/api/workspaces/archive/purge", opts, {
                              ...scope,
                              confirmName,
                            }),
                          )
                        }
                      />
                    </div>
                  </div>
                );
              })}
            </section>
          )}
        </fieldset>
      </div>
    </>
  );
}

export default function ProjectPage() {
  const { t, features } = useAccount();
  return (
    <PrivatePage enabled={!!features?.collaboration} title={t.projects}>
      <Projects />
    </PrivatePage>
  );
}
