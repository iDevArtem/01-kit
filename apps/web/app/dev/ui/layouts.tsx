import { useRef, useState, type ReactNode } from "react";
import {
  Archive,
  ArchiveRestore,
  Ellipsis,
  FolderKanban,
  RotateCcw,
  Star,
} from "lucide-react";
import {
  AppShell,
  Avatar,
  AvatarGroup,
  Badge,
  Button,
  Card,
  CardGrid,
  ContentState,
  Dialog,
  Heading,
  IconButton,
  ListGroup,
  ListItem,
  Navigation,
  Progress,
  SearchInput,
  SegmentedControl,
  Stack,
  Table,
  Text,
} from "@zeroone-delivery/ui";
import { ViewSwitcher, type View } from "@/components/view-switcher";
import { Art, Stamp } from "./art";
import { PreviewWidth } from "./shared";
import type { Labels } from "./labels";
import {
  defaults,
  filterProjects,
  folders,
  groupProjects,
  inFolder,
  phases,
  samples,
  toggleProject,
  type Filters,
  type Folder,
  type Project,
} from "./projects";
import s from "./layouts.module.css";

type State = "populated" | "loadingState" | "zero" | "errorState";

function Choices<T extends string>({
  label,
  options,
  value,
  change,
  className,
}: {
  label: string;
  options: readonly { value: T; label: ReactNode }[];
  value: T;
  change: (value: T) => void;
  className: string;
}) {
  return (
    <SegmentedControl
      hideLabel
      layout={options.length === 4 ? "adaptive" : "wrap"}
      label={label}
      className={className}
      options={options}
      value={value}
      onValueChange={(next) => {
        const match = options.find((item) => item.value === next);
        if (match) change(match.value);
      }}
    />
  );
}

function Phase({ project, t }: { project: Project; t: Labels }) {
  const tones = { activeView: "accent", paused: "warning", doneView: "success" } as const;
  return <Badge variant={tones[project.phase]}>{t[project.phase]}</Badge>;
}

export function Layouts({ t }: { t: Labels }) {
  const [projects, setProjects] = useState(samples);
  const [view, setView] = useState<View>("cards");
  const [filters, setFilters] = useState(defaults);
  const [state, setState] = useState<State>("populated");
  const [selected, setSelected] = useState<number | null>(null);
  const [phone, setPhone] = useState(false);
  const collection = useRef<HTMLDivElement>(null);
  const project = projects.find((p) => p.id === selected);
  const results = filterProjects(projects, filters, t);
  const filtered = Boolean(filters.query.trim()) || filters.phase !== "anyView";
  const patch = (changes: Partial<Filters>) => setFilters((old) => ({ ...old, ...changes }));
  const viewOptions = [
    { value: "cards", name: t.cards },
    { value: "list", name: t.listView },
    { value: "table", name: t.tableView },
  ] as const;
  const folderIcons = { allView: FolderKanban, favView: Star, archiveView: Archive };
  function count(items: Project[]) {
    return state === "populated" ? items.length : state === "zero" ? 0 : undefined;
  }
  function reset() {
    setFilters(defaults);
    setProjects(samples);
    setState("populated");
    setView("cards");
    setPhone(false);
  }
  function change(p: Project, key: "starred" | "archived") {
    setProjects((old) => toggleProject(old, p.id, key));
    if (key === "archived" || filters.folder === "favView") {
      setSelected(null);
      requestAnimationFrame(() => collection.current?.focus());
    }
  }
  function star(p: Project) {
    const label = `${p.starred ? t.unpinView : t.pinView} · ${p.name}`;
    return (
      <IconButton
        label={label}
        title={label}
        size="sm"
        variant="ghost"
        aria-pressed={p.starred}
        className={s.star}
        onClick={() => change(p, "starred")}
      >
        <Star size={17} fill={p.starred ? "currentColor" : "none"} />
      </IconButton>
    );
  }
  function actions(p: Project) {
    return (
      <div className={s.actions}>
        {star(p)}
        <IconButton
          label={`${t.actionsView} · ${p.name}`}
          size="sm"
          variant="ghost"
          onClick={() => setSelected(p.id)}
        >
          <Ellipsis size={18} />
        </IconButton>
      </div>
    );
  }
  function title(p: Project, stamp = true) {
    return (
      <div className={s.identity}>
        {stamp && <Stamp n={p.cover} />}
        <div>
          <button type="button" className={s.target} onClick={() => setSelected(p.id)}>
            {p.name}
          </button>
          <Text tone="muted" variant="body-small">
            {t[p.kind]}
          </Text>
        </div>
      </div>
    );
  }
  function members(p: Project) {
    return <AvatarGroup label={t.members} people={p.people} />;
  }
  function progress(p: Project) {
    return <Progress label={`${t.progress} · ${p.name}`} value={p.progress} />;
  }
  function content() {
    if (state === "loadingState") return <ContentState state="loading" title={t.loading} />;
    if (state === "errorState")
      return (
        <ContentState
          state="error"
          title={t.loadFailed}
          action={<Button onClick={() => setState("populated")}>{t.retry}</Button>}
        />
      );
    if (state === "zero")
      return (
        <ContentState
          state="empty"
          title={t.noneView}
          action={<Button onClick={() => setState("populated")}>{t.populated}</Button>}
        />
      );
    if (!results.length) {
      const folder = filtered ? filters.folder : filters.folder === "allView" ? "archiveView" : "allView";
      return (
        <ContentState
          state="empty"
          title={filtered ? t.emptyView : t.noneView}
          action={
            <Button variant="secondary" onClick={() => setFilters({ ...defaults, folder })}>
              {filtered ? t.clearView : t[folder]}
            </Button>
          }
        />
      );
    }
    if (view === "cards")
      return (
        <CardGrid>
          {results.map((p) => (
            <Card
              key={p.id}
              className={s.card}
              media={<Art n={p.cover} />}
              actions={actions(p)}
              footer={progress(p)}
            >
              {title(p)}
              <div className={s.stats}>
                <Phase project={p} t={t} />
                {members(p)}
              </div>
            </Card>
          ))}
        </CardGrid>
      );
    if (view === "list")
      return (
        <Stack gap="sm" className={s.list}>
          {groupProjects(results, filters).map(({ key, items }) => (
            <ListGroup key={key} label={t[key]} count={items.length}>
              {items.map((p) => (
                <ListItem
                  key={p.id}
                  leading={<Stamp n={p.cover} />}
                  actions={actions(p)}
                  meta={
                    <>
                      {filters.order !== "phase" && <Phase project={p} t={t} />}
                      {members(p)}
                      <div className={s.meter}>{progress(p)}</div>
                    </>
                  }
                >
                  {title(p, false)}
                </ListItem>
              ))}
            </ListGroup>
          ))}
        </Stack>
      );
    return (
      <Table label={t[filters.folder]}>
        <thead>
          <tr>
            {[t.projectName, t.phase, t.members, t.progress, t.actionsView].map((text) => (
              <th scope="col" key={text}>
                {text}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {results.map((p) => (
            <tr key={p.id}>
              <th scope="row">{title(p)}</th>
              <td>
                <Phase project={p} t={t} />
              </td>
              <td>{members(p)}</td>
              <td>
                <div className={s.meter}>{progress(p)}</div>
              </td>
              <td>{actions(p)}</td>
            </tr>
          ))}
        </tbody>
      </Table>
    );
  }

  return (
    <section className={s.lab} aria-label={t.layouts}>
      <div className={s.toolbar}>
        <Choices<State>
          label={t.dataState}
          className={s.switcher}
          value={state}
          change={setState}
          options={(["populated", "loadingState", "zero", "errorState"] as const).map((value) => ({
            value,
            label: t[value],
          }))}
        />
        <PreviewWidth t={t} phone={phone} setPhone={setPhone} />
        <IconButton variant="ghost" size="sm" label={t.resetView} title={t.resetView} onClick={reset}>
          <RotateCcw size={17} />
        </IconButton>
      </div>
      <div className={s.frame} data-phone={phone}>
        <AppShell
          sidebar={
            <>
              <div className={s.studio}>
                <Stamp n={0} />
                Design Studio
              </div>
              <Navigation<Folder>
                label={t.navigation}
                value={filters.folder}
                onValueChange={(folder) => patch({ folder, phase: "anyView", query: "" })}
                items={folders.map((value) => {
                  const Icon = folderIcons[value];
                  return {
                    value,
                    label: t[value],
                    icon: <Icon size={17} />,
                    count: count(projects.filter((p) => inFolder(p, value))),
                  };
                })}
              />
            </>
          }
          header={
            <>
              <div className={s.heading}>
                <Heading variant="heading-2">{t[filters.folder]}</Heading>
                <Badge variant="accent">{count(results) ?? "–"}</Badge>
              </div>
              <SearchInput
                aria-label={t.search}
                placeholder={t.search}
                clearLabel={t.clear}
                className={s.search}
                value={filters.query}
                onValueChange={(query) => patch({ query })}
              />
              <ViewSwitcher label={t.layout} value={view} change={setView} className={s.views}
                options={viewOptions} />
            </>
          }
        >
          <div className={s.filters}>
            <Choices
              label={t.phase}
              className={s.switcher}
              value={filters.phase}
              change={(phase) => patch({ phase })}
              options={(["anyView", ...phases] as const).map((value) => ({ value, label: t[value] }))}
            />
            <Choices
              label={t.orderView}
              className={s.switcher}
              value={filters.order}
              change={(order) => patch({ order })}
              options={(["recentView", "alphaView", "progress", "phase"] as const).map((value) => ({
                value,
                label: t[value],
              }))}
            />
          </div>
          <div ref={collection} tabIndex={-1} role="group" aria-label={t[filters.folder]}>
            {content()}
          </div>
        </AppShell>
      </div>
      {project && (
        <Dialog
          open
          variant="panel"
          title={project.name}
          onDismiss={() => setSelected(null)}
          closeLabel={t.close}
          actions={
            <>
              {star(project)}
              <Button
                variant="secondary"
                onClick={() => change(project, "archived")}
                leadingIcon={project.archived ? <ArchiveRestore size={17} /> : <Archive size={17} />}
              >
                {project.archived ? t.restoreView : t.sendView}
              </Button>
            </>
          }
        >
          <Stack className={s.detail}>
            <Art n={project.cover} />
            <div className={s.stats}>
              <Text>{t[project.kind]}</Text>
              <Phase project={project} t={t} />
            </div>
            {progress(project)}
            <Heading as="h3" variant="heading-3">
              {t.members}
            </Heading>
            {project.people.map((person) => (
              <div key={person.id} className={s.person}>
                <Avatar name={person.name} />
                {person.name}
              </div>
            ))}
          </Stack>
        </Dialog>
      )}
    </section>
  );
}
