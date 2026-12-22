"use client";

import { accountDate } from "@/lib/dates";

import { ConfirmAction } from "@/components/confirm-action";
import { useCallback, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  ChevronDown,
  Download,
  FileText,
  FolderOpen,
  HardDrive,
  Trash2,
} from "lucide-react";
import { ContentState, Button, Progress } from "@zeroone-delivery/ui";
import { FilePicker } from "@/components/file-picker";
import { PrivatePage, useResource } from "@/components/private-page";
import { useAccount } from "@/components/session";
import { request, type Model } from "@/lib/api";
import { upload, contentUrl } from "@/lib/uploads";

function Versions({ fileId, start }: { fileId: string; start: number }) {
  const { t } = useAccount();
  const [before, setBefore] = useState(start);
  const read = useCallback(
    (signal: AbortSignal) =>
      request("get", "/api/files/versions", { signal, query: { fileId, before } }),
    [fileId, before],
  );
  const { data, notice } = useResource(read);
  if (!data) return notice ?? <ContentState state="loading" title={t.loading} />;
  const oldest = data.versions.at(-1)?.number ?? 1;
  return (
    <>
      {data.versions.map((v) => (
        <Version key={v.id} version={v} />
      ))}
      <div className="row pagination">
        {before !== start && (
          <Button size="sm" variant="secondary" onClick={() => setBefore(start)}>
            {t.newest}
          </Button>
        )}
        {oldest > 1 && (
          <Button size="sm" variant="secondary" onClick={() => setBefore(oldest)}>
            {t.older}
          </Button>
        )}
      </div>
    </>
  );
}

function History({ versions }: { versions: Model["FileVersion"][] }) {
  const [open, setOpen] = useState(false);
  const { t } = useAccount();
  const [latest, ...previous] = versions;
  if (!previous.length) return null;
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        {t.previous} ({latest.number - 1})<ChevronDown size={16} />
      </summary>
      {open &&
        (previous.length === latest.number - 1 ? (
          previous.map((v) => <Version key={v.id} version={v} />)
        ) : (
          <Versions fileId={latest.fileId} start={latest.number} />
        ))}
    </details>
  );
}

function bytes(value: number, locale: string) {
  const scale = value < 1024 ? 0 : value < 1048576 ? 1 : 2;
  return (
    new Intl.NumberFormat(locale, { maximumFractionDigits: 2 }).format(value / 1024 ** scale) +
    " " +
    ["B", "KiB", "MiB"][scale]
  );
}

function Version({ version: v }: { version: Model["FileVersion"] }) {
  const { locale, t, session } = useAccount();
  const stamp = accountDate(locale, session?.user?.timezone).format(
    new Date(v.createdAt),
  );
  return (
    <div className="file-version">
      {v.preview ? (
        <img crossOrigin="use-credentials" loading="lazy" width={48} height={48} src={contentUrl(v.id, true)} alt="" />
      ) : (
        <span className="document">
          <FileText size={21} />
        </span>
      )}
      <div>
        <strong dir="auto">{v.name}</strong>
        <p>
          v{v.number} · {bytes(v.size, locale)} · <time dateTime={v.createdAt}>{stamp}</time>
        </p>
      </div>
      <a
        className="icon"
        href={contentUrl(v.id)}
        download
        title={t.download}
        aria-label={t.download + " " + v.name + " v" + v.number}
      >
        <Download size={18} />
      </a>
    </div>
  );
}

function Library() {
  const { t, locale, features } = useAccount();
  const [before, setBefore] = useState<string | null>(null);
  const read = useCallback(
    (signal: AbortSignal) => request("get", "/api/files", { signal, query: { before } }),
    [before],
  );
  const { data, busy, notice, run, opts } = useResource(read);
  if (!data) return notice ?? <ContentState state="loading" title={t.loading} />;
  const { workspaceId, projectId, used, reserved, limit } = data;
  function save(file: File, current?: Model["FileVersion"]) {
    void run(() =>
      upload(
        file,
        { workspaceId, projectId, avatar: false, fileId: current?.fileId, baseVersion: current?.number },
        opts,
        data?.maxSize,
      ),
    ).then((saved) => {
      if (saved) setBefore(null);
    });
  }
  return (
    <>
      {notice}
      <div className="project-layout file-layout">
        <div className="card-stack">
          <section className="card panel storage-box">
            <h2>
              <HardDrive />
              {t.storage}
            </h2>
            <p>{data.personal ? t.personalSpace : data.workspaceName}</p>
            <Progress value={limit > 0 ? ((used + reserved) / limit) * 100 : 0} label={t.storage} />
            <strong>
              {bytes(used, locale)} / {bytes(limit, locale)}
            </strong>
            <p>
              {t.reservedSpace} · {bytes(reserved, locale)}
            </p>
            {features?.collaboration && (
              <Link className="kit-link" href="/projects">
                {t.switchContext}
                <ArrowUpRight size={15} />
              </Link>
            )}
          </section>
          {data.canWrite && (
            <section className="card panel">
              <FilePicker primary label={t.upload} disabled={busy} onFile={save} />
              <p>JPG, PNG, WebP, PDF, TXT · {bytes(data.maxSize, locale)}</p>
              {busy && <p role="status">{t.loading}</p>}
            </section>
          )}
        </div>
        <section className="card panel file-list">
          <h2>
            <FolderOpen />
            {data.projectName ?? (data.personal ? t.personalSpace : data.workspaceName)}
          </h2>
          <p>{data.canWrite ? t.filesHint : t.viewerHint}</p>
          {!data.files.length && <ContentState state="empty" title={t.emptyFiles} />}
          {data.files.map((file) => {
            const [latest] = file.versions;
            return (
              <article className="file-record" key={file.id}>
                <Version version={latest} />
                <History key={latest.id} versions={file.versions} />
                {data.canWrite && (
                  <div className="row file-actions">
                    <FilePicker label={t.newVersion} disabled={busy} onFile={(f) => save(f, latest)} />
                    <ConfirmAction revision={latest.number} label={t.deleteFile}
                      aria-label={t.deleteFile + " " + latest.name}
                      icon={<Trash2 size={17} />} disabled={busy}
                      message={latest.name + "\n\n" + t.deleteVersions}
                      onConfirm={() => void run(() => request("post", "/api/files/delete", opts, {
                        fileId: file.id, baseVersion: latest.number,
                      }))} />
                  </div>
                )}
              </article>
            );
          })}
          <div className="row pagination">
            {before && (
              <Button size="sm" variant="secondary" disabled={busy} onClick={() => setBefore(null)}>
                {t.newest}
              </Button>
            )}
            {data.older && (
              <Button
                size="sm"
                variant="secondary"
                disabled={busy}
                onClick={() => setBefore(data.older)}
              >
                {t.older}
              </Button>
            )}
          </div>
        </section>
      </div>
    </>
  );
}

export default function Files() {
  const { t, features } = useAccount();
  return (
    <PrivatePage enabled={!!features?.storage} title={t.files}>
      <Library />
    </PrivatePage>
  );
}
