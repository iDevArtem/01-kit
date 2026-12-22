"use client";

import { useId, useRef, useState, type FormEvent } from "react";
import { Button, Dialog, Input, Notice } from "@zeroone-delivery/ui";
import { DiscardDialog } from "./confirm-action";
import { useAccount } from "./session";

export type ProjectDraft = { id?: string; name: string; version: number };

type Snapshot = { version: number; projects: readonly { id: string; name: string }[] };

export function projectConflict(draft: ProjectDraft, version: number, current?: Snapshot) {
  if (!current || version === current.version) return null;
  const project = current.projects.find((p) => p.id === draft.id);
  if (draft.id && !project) return { unavailable: true } as const;
  return { unavailable: false, version: current.version, name: project?.name } as const;
}

export function ProjectEditor({
  draft, current, refresh,
  busy,
  saveError,
  onSave,
  onClose,
}: {
  draft: ProjectDraft;
  current?: Snapshot;
  refresh?: () => Promise<void>;
  busy: boolean;
  saveError: string | null;
  onSave: (name: string, version: number) => Promise<boolean>;
  onClose: () => void;
}) {
  const { t } = useAccount();
  const formId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [name, setName] = useState(draft.name);
  const [version, setVersion] = useState(draft.version);
  const conflict = projectConflict(draft, version, current);
  const [invalid, setInvalid] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [failed, setFailed] = useState(false);
  const title = draft.id ? t.rename : t.newProject;

  function cancel() {
    if (busy) return;
    if (name !== draft.name) setConfirm(true);
    else onClose();
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || confirm || refresh || conflict) return;
    if (!name.trim()) {
      setInvalid(true);
      input.current?.focus();
      return;
    }
    setFailed(false);
    if (await onSave(name.trim(), version)) onClose();
    else {
      setFailed(true);
      input.current?.focus();
    }
  }

  return (
    <>
      <Dialog
        open
        title={title}
        onDismiss={cancel}
        closeLabel={t.close}
        initialFocus={input}
        busy={busy}
        actions={
          <>
            <Button variant="secondary" disabled={busy} onClick={cancel}>
              {t.cancel}
            </Button>
            {refresh ? <Button onClick={() => void refresh()}>{t.reload}</Button> :
              conflict ? !conflict.unavailable && (
                <Button onClick={() => {
                  setVersion(conflict.version);
                  setFailed(false);
                  input.current?.focus();
                }}>{t.reviewChanges}</Button>
              ) : (
                <Button type="submit" form={formId} loading={busy}>
                  {failed ? t.retry : draft.id ? t.save : t.newProject}
                </Button>
              )}
          </>
        }
      >
        <form id={formId} method="post" noValidate onSubmit={submit}>
          <Input
            label={t.projectName}
            name="name"
            required
            maxLength={80}
            value={name}
            disabled={busy}
            ref={input}
            error={invalid ? t.nameError : undefined}
            onChange={(e) => {
              setName(e.target.value);
              setInvalid(false);
            }}
          />
          {refresh ? <Notice tone="warning">{t.staleRead}</Notice> : conflict ? (
            <Notice tone="warning">
              {conflict.unavailable ? t.goneProject : conflict.name ? t.currentName + " · " + conflict.name :
                <>{t.spaceChanged}<p>{current?.projects.map((p) => p.name).join(", ") || t.noProjects}</p></>}
            </Notice>
          ) : failed && saveError && <Notice tone="danger">{saveError}</Notice>}
        </form>
      </Dialog>
      <DiscardDialog t={t} open={confirm} onKeep={() => setConfirm(false)} onDiscard={onClose} />
    </>
  );
}
