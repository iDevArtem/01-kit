import { DiscardDialog } from "@/components/confirm-action";
import Image from "next/image";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Image as Picture, PanelRight, SquareDashed, Users } from "lucide-react";
import {
  Button, Dialog, FormSections, Heading, Input, MultiChoice, Notice, SegmentedControl,
  Slider, Switch, Text,
} from "@zeroone-delivery/ui";
import { scenes } from "@/components/scenes";
import type { Labels } from "./labels";
import s from "./catalog.module.css";

export const people = ["Alex", "Mia", "Sam", "Leo"].map((label) => ({ label, value: label }));
export const initialProject = {
  name: "Orbit Studio", notes: "", phase: "active", progress: 76, cover: "1", members: ["Alex", "Mia"],
};
type Project = typeof initialProject;
type Mode = "modal" | "panel";

export function prepareProject(draft: Project): Project | null {
  const name = draft.name.trim();
  return name ? { ...draft, name, notes: draft.notes.trim() } : null;
}

export function hasChanges(draft: Project, saved: Project) {
  return draft.name !== saved.name || draft.notes !== saved.notes || draft.phase !== saved.phase ||
    draft.progress !== saved.progress || draft.cover !== saved.cover ||
    draft.members.length !== saved.members.length || draft.members.some((id) => !saved.members.includes(id));
}

type FormsProps = {
  t: Labels;
  saved: Project;
  draft: Project;
  setDraft: (next: Project) => void;
  onSave: (next: Project) => void;
};

export function Forms({ t, saved, draft, setDraft, onSave }: FormsProps) {
  const formId = useId();
  const input = useRef<HTMLInputElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const error = useRef<HTMLDivElement>(null);
  const [mode, setMode] = useState<Mode | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [fail, setFail] = useState(false);
  const [status, setStatus] = useState<"idle" | "invalid" | "busy" | "failed" | "saved">("idle");
  const busy = status === "busy";
  useEffect(() => () => clearTimeout(timer.current), []);

  useEffect(() => {
    if (status === "failed") {
      error.current?.focus({ preventScroll: true });
      error.current?.scrollIntoView({ block: "nearest" });
    }
    if (status !== "saved") return;
    const id = setTimeout(() => setStatus("idle"), 4500);
    return () => clearTimeout(id);
  }, [status]);

  function update(changes: Partial<Project>) {
    setDraft({ ...draft, ...changes });
    if (status !== "invalid" || changes.name?.trim()) setStatus("idle");
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (timer.current !== undefined) return;
    const next = prepareProject(draft);
    if (!next) {
      setStatus("invalid");
      input.current?.focus();
      return;
    }
    event.currentTarget.focus({ preventScroll: true });
    setStatus("busy");
    timer.current = setTimeout(() => {
      timer.current = undefined;
      if (fail) {
        setFail(false);
        setStatus("failed");
        return;
      }
      setDraft(next);
      onSave(next);
      setMode(null);
      setStatus("saved");
    }, 650);
  }

  function discard() {
    setDraft(saved);
    setConfirm(false);
    setMode(null);
    setStatus("idle");
  }
  function cancel() {
    if (!busy) {
      if (hasChanges(draft, saved)) setConfirm(true);
      else discard();
    }
  }
  const actions = (
    <>
      <Button variant="secondary" disabled={busy} onClick={cancel}>{t.cancel}</Button>
      <Button form={formId} type="submit" loading={busy}>
        {busy ? t.loading : status === "failed" ? t.retry : t.save}
      </Button>
    </>
  );
  const form = (
    <form id={formId} tabIndex={-1} aria-label={t.example} onSubmit={submit} noValidate aria-busy={busy}>
      <fieldset className={s.fields} disabled={busy}>
        <Input label={t.projectName} ref={input} required maxLength={56} value={draft.name}
          error={status === "invalid" ? t.nameError : undefined}
          onChange={(e) => update({ name: e.target.value })} />
        <Input label={t.notes} placeholder={t.write} maxLength={96} value={draft.notes}
          onChange={(e) => update({ notes: e.target.value })} />
        <SegmentedControl label={t.phase} className={s.phase} value={draft.phase}
          options={[
            { value: "active", label: t.activeProject },
            { value: "paused", label: t.paused },
            { value: "done", label: t.complete },
          ]}
          onValueChange={(phase) => update({ phase })} />
        <Slider label={t.progress} suffix="%" value={draft.phase === "done" ? 100 : draft.progress}
          disabled={draft.phase === "done"} max={draft.phase === "done" ? 100 : 99}
          onValueChange={(progress) => update({ progress })} />
        <FormSections sections={[
          {
            value: "cover", label: t.cover, icon: <Picture size={16} />,
            content: (
              <SegmentedControl label={t.cover} hideLabel className={s.covers}
                value={draft.cover} onValueChange={(cover) => update({ cover })}
                options={scenes.map(({ landscape }, i) => ({
                  value: String(i),
                  label: <Image src={landscape} alt={`${t.cover} ${i + 1}`} width={160} height={90} />,
                }))} />
            ),
          },
          {
            value: "members", label: t.members, icon: <Users size={16} />, count: draft.members.length,
            content: <MultiChoice label={t.members} options={people} value={draft.members}
              onValueChange={(members) => update({ members })} />,
          },
        ]} />
      </fieldset>
      {status === "failed" && <div ref={error} tabIndex={-1}><Notice tone="danger">{t.saveError}</Notice></div>}
    </form>
  );

  return (
    <section className={s.forms}>
      <div className={s.formBar}>
        <Heading variant="heading-3">{t.example}</Heading>
        <Button variant="secondary" size="sm" leadingIcon={<SquareDashed size={16} />}
          disabled={busy} onClick={() => setMode("modal")}>{t.modal}</Button>
        <Button variant="secondary" size="sm" leadingIcon={<PanelRight size={16} />}
          disabled={busy} onClick={() => setMode("panel")}>{t.panel}</Button>
      </div>
      <div className={s.formLayout}>
        <div className={s.editor}>
          {!mode && <>{form}<div className={s.actions}>{actions}</div></>}
        </div>
        <aside>
          <div className={s.scenePreview}>
            <Image src={scenes[Number(draft.cover)].landscape} width={480} height={270} alt="" />
            <strong>{draft.name.trim() || t.projectName}</strong>
          </div>
          <Switch label={t.simulate} checked={fail} disabled={busy} onChange={(e) => setFail(e.target.checked)} />
          <Text tone="muted" variant="body-small">{t.local}</Text>
        </aside>
      </div>
      {status === "saved" && (
        <div className={s.notification}>
          <Notice tone="success" closeLabel={t.close} onDismiss={() => setStatus("idle")}>{t.saved}</Notice>
        </div>
      )}
      <Dialog open={!!mode} variant={mode ?? "modal"} title={t.example} closeLabel={t.close}
        initialFocus={input} onDismiss={cancel} busy={busy} actions={actions}>{form}</Dialog>
      <DiscardDialog t={t} open={confirm} onKeep={() => setConfirm(false)} onDiscard={discard} />
    </section>
  );
}
