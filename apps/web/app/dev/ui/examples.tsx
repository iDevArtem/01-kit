import { useState, type ReactNode } from "react";
import {
  Bell, GalleryVertical, MessageCircle, PanelTopOpen, PanelTopDashed, Rows2,
  CircleUser, Columns3, IdCard, List, ListCollapse, Menu, PanelTop, Table2, Users, GalleryHorizontal, Inbox,
  AlignLeft, AppWindow, BadgeCheck, Box, CircleDot, Columns2, Heading as TypeIcon,
  ListChecks, MessageSquareText, PanelsTopLeft, SlidersHorizontal, SquareDashed,
  ListFilter, MousePointer2, Plus, RectangleEllipsis, Rows3, Search, SquareCheck,
  SquareMousePointer, Tag, Text as TextIcon, TextCursorInput, ToggleRight,
} from "lucide-react";
import {
  DropdownMenu, Popover, Skeleton, Tabs, Toast, Tooltip,
  AppShell, Avatar, AvatarGroup, Card, CardGrid, ContentState, ListGroup, ListItem, Navigation, Progress, Table,
  Badge, Button, ButtonGroup, Checkbox, Chip, Container, Dialog, FormSections, Heading, IconButton,
  Input, MultiChoice, Notice, Radio, RadioGroup, SearchInput, SegmentedControl, Select, Slider, Stack, Switch, Text, Textarea,
} from "@zeroone-delivery/ui";
import type { Labels } from "./labels";
import { people } from "./forms";
import { folders, inFolder, members as team, samples } from "./projects";
import { CopyButton } from "./shared";
import s from "./catalog.module.css";

export type Name = keyof typeof import("@zeroone-delivery/ui");
export const icons = {
  DropdownMenu: Rows2, Popover: PanelTopOpen, Tooltip: MessageCircle, Toast: Bell, Tabs: PanelTopDashed, Skeleton: GalleryVertical,
  AppShell: PanelTop, Navigation: Menu, Card: IdCard, CardGrid: Columns3, ListGroup: ListCollapse,
  ListItem: List, Table: Table2, Avatar: CircleUser, AvatarGroup: Users, Progress: GalleryHorizontal, ContentState: Inbox,
  Button: MousePointer2, IconButton: SquareMousePointer, ButtonGroup: Columns2,
  Input: TextCursorInput, SearchInput: Search, Textarea: AlignLeft, Select: ListFilter,
  Checkbox: SquareCheck, Switch: ToggleRight, Radio: CircleDot, RadioGroup: Rows3,
  SegmentedControl: RectangleEllipsis, Badge: BadgeCheck, Chip: Tag,
  Dialog: SquareDashed, FormSections: PanelsTopLeft, MultiChoice: ListChecks, Slider: SlidersHorizontal, Notice: MessageSquareText,
  Heading: TypeIcon, Text: TextIcon, Stack: Box, Container: AppWindow,
} satisfies Record<Name, typeof Plus>;
export const names = Object.keys(icons) as Name[];
export const groups = {
  action: ["Button", "IconButton", "ButtonGroup"],
  dataDisplay: ["Card", "CardGrid", "ListGroup", "ListItem", "Table",
    "Avatar", "AvatarGroup", "Progress", "ContentState", "Skeleton"],
  interactions: ["Dialog", "DropdownMenu", "Popover", "Tooltip", "Toast", "Tabs", "FormSections", "MultiChoice", "Slider", "Notice"],
  inputs: ["Input", "SearchInput", "Textarea", "Select"],
  options: ["Checkbox", "Switch", "Radio", "RadioGroup", "SegmentedControl"],
  status: ["Badge", "Chip"], type: ["Heading", "Text"], layout: ["AppShell", "Navigation", "Stack", "Container"],
} satisfies Record<string, Name[]>;

export const headings = ["display", "heading-1", "heading-2", "heading-3", "editorial-title", "editorial-heading"] as const;
export const texts = ["body", "body-small", "label", "caption"] as const;

type Values = Record<string, string | boolean | undefined>;
const sizes = ["sm", "md", "lg"] as const;

// Keep the preview and its copyable JSX on the same set of primitive props.
function attrs(props: Values) {
  return Object.entries(props).map(([key, value]) =>
    value === undefined ? "" : typeof value === "boolean" ? (value ? ` ${key}` : "") : ` ${key}=${JSON.stringify(value)}`
  ).join("");
}

export function Example({ name, t }: { name: Name; t: Labels }) {
  const [values, setValues] = useState<Values>({});
  const [result, setResult] = useState("");
  const [open, setOpen] = useState(false);
  const [members, setMembers] = useState(["Alex"]);
  const [progress, setProgress] = useState(65);
  const controls: ReactNode[] = [];
  function change(key: string, value: boolean | string) {
    setValues((old) => ({ ...old, [key]: value }));
    setResult("");
  }
  function choice<const T extends string>(key: keyof Labels, options: readonly T[], initial: T) {
    const labels: Record<string, string> = {
      top: t.above, bottom: t.below, line: t.lineShape, circle: t.circleShape, block: t.blockShape,
      empty: t.zero, loading: t.loadingState, error: t.errorState, notes: t.notes,
      members: t.members, modal: t.modal, panel: t.panel,
    };
    const value = options.find((option) => option === values[key]) ?? initial;
    if (options.length > 5) {
      controls.push(<Select key={key} label={t[key]} value={value} onChange={event => change(key, event.target.value)}>
        {options.map(option => <option key={option} value={option}>{labels[option] ?? option}</option>)}
      </Select>);
      return value;
    }
    controls.push(
      <SegmentedControl
        key={key}
        className={options.length >= 4 && key !== "gap" ? s.tiles : s.row}
        label={t[key]}
        value={value}
        options={options.map((option) => ({ value: option, label: labels[option] ?? option }))}
        onValueChange={(next) => change(key, next)}
      />
    );
    return value;
  }
  function toggle(key: keyof Labels, initial = false) {
    const checked = Boolean(values[key] ?? initial);
    controls.push(<Switch key={key} label={t[key]} checked={checked}
      onChange={(e) => change(key, e.target.checked)} />);
    return checked;
  }
  const disabled = () => toggle("disabled");
  const size = () => choice("size", sizes, "md");
  const hint = () => toggle("additional") ? { description: t.editHint } : {};
  const fields = () => ({
    required: toggle("required"), disabled: disabled(),
    ...(toggle("errorState") ? { error: name === "Input" ? t.invalidName : t.selection } : {}),
  });
  const options = [{ value: "preview", label: t.preview }, { value: "edit", label: t.edit }];
  const click = (label: string) => () => setResult(label);
  function sample(preview: ReactNode, jsx: string, imports: Name[] = [name], icon = "") {
    const prefix = icon ? `import { ${icon} } from "lucide-react";\n` : "";
    return { preview, code: `${prefix}import { ${imports.join(", ")} } from "@zeroone-delivery/ui";\n\n${jsx}` };
  }
  function interactive(preview: ReactNode, jsx: string, imports: Name[], setup: string) {
    const body = jsx.split("\n").map((line) => "    " + line).join("\n");
    const code = `"use client";
import { useState } from "react";
import { ${imports.join(", ")} } from "@zeroone-delivery/ui";

export function Demo() {
  ${setup}
  return (
${body}
  );
}`;
    return { preview, code };
  }
  function render() {
    switch (name) {
      case "AppShell": {
        const props = { sidebar: toggle("sideNav", true) ? t.workspace : undefined,
          header: toggle("headerBar", true) ? t.projects : undefined };
        return sample(<AppShell {...props}><Card>{samples[0].name}</Card></AppShell>,
          `<AppShell${attrs(props)}>\n  <Card>Orbit Studio</Card>\n</AppShell>`, [name, "Card"]);
      }
      case "Navigation": {
        const counts = toggle("showCounts", true);
        const items = folders.map((value, i) => ({
          label: t[value], value: String(i), ...(counts ? { count: samples.filter((p) => inFolder(p, value)).length } : {}),
        }));
        return interactive(<Navigation label={t.navigation} items={items} value={result || "0"} onValueChange={setResult} />,
          `<Navigation label="${t.navigation}" items={${JSON.stringify(items)}}\n  value={current} onValueChange={setCurrent} />`,
          [name], 'const [current, setCurrent] = useState("0");');
      }
      case "Card": {
        const footer = toggle("progress", true);
        const props = { label: t.progress, value: samples[0].progress };
        return sample(<Card footer={footer && <Progress {...props} />}>
          <Heading as="h3" variant="heading-3">Orbit Studio</Heading><Text tone="muted">{t.projectKind}</Text>
        </Card>, `<Card footer={${footer ? `<Progress label="${t.progress}" value={76} />` : "false"}}>
  <Heading as="h3" variant="heading-3">Orbit Studio</Heading>
  <Text tone="muted">${t.projectKind}</Text>
</Card>`, [name, "Heading", "Text", ...(footer ? ["Progress" as const] : [])]);
      }
      case "CardGrid": {
        const width = choice("size", sizes, "sm");
        return sample(<CardGrid size={width}>{samples.slice(0, 3).map((p) => <Card key={p.id}>{p.name}</Card>)}</CardGrid>,
          `<CardGrid size="${width}">\n  <Card>Orbit Studio</Card>\n  <Card>Forma</Card>\n  <Card>North Peak</Card>\n</CardGrid>`,
          [name, "Card"]);
      }
      case "ListItem":
      case "ListGroup": {
        const show = toggle("progress", true);
        const rows = samples.slice(0, name === "ListItem" ? 1 : 2);
        return sample(<ListGroup label={t.projects} count={rows.length}>
          {rows.map((p) => <ListItem key={p.id} meta={show && `${p.progress}%`}>{p.name}</ListItem>)}
        </ListGroup>, `<ListGroup label="${t.projects}" count={${rows.length}}>
${rows.map((p) => `  <ListItem meta={${show ? `"${p.progress}%"` : "false"}}>${p.name}</ListItem>`).join("\n")}
</ListGroup>`, ["ListGroup", "ListItem"]);
      }
      case "Table": {
        const rows = samples.slice(0, Number(choice("size", ["2", "3", "4"], "3")));
        return sample(<Table label={t.projects}>
          <thead><tr><th scope="col">{t.projectName}</th><th scope="col">{t.progress}</th></tr></thead>
          <tbody>{rows.map((p) => <tr key={p.id}><th scope="row">{p.name}</th><td>{p.progress}%</td></tr>)}</tbody>
        </Table>, `<Table label="${t.projects}">
  <thead><tr><th scope="col">${t.projectName}</th><th scope="col">${t.progress}</th></tr></thead>
  <tbody>
${rows.map((p) => `    <tr><th scope="row">${p.name}</th><td>${p.progress}%</td></tr>`).join("\n")}
  </tbody>
</Table>`);
      }
      case "Avatar": {
        const props = { name: team[0].name, size: size() };
        return sample(<Avatar {...props} />, `<Avatar${attrs(props)} />`);
      }
      case "AvatarGroup": {
        const limit = Number(choice("countLimit", ["2", "3", "4"], "3"));
        return sample(<AvatarGroup label={t.members} people={team} limit={limit} />,
          `<AvatarGroup label="${t.members}" limit={${limit}} people={${JSON.stringify(team)}} />`);
      }
      case "Progress": {
        controls.push(<Slider key="progress" label={t.progress} value={progress} suffix="%" onValueChange={setProgress} />);
        return sample(<Progress label={t.progress} value={progress} />,
          `<Progress label="${t.progress}" value={${progress}} />`);
      }
      case "ContentState": {
        const state = choice("dataState", ["empty", "loading", "error"], "empty");
        const title = { empty: t.noneView, loading: t.loading, error: t.loadFailed }[state];
        return sample(<ContentState state={state} title={title} />, `<ContentState state="${state}" title="${title}" />`);
      }
      case "DropdownMenu": {
        const props = { label: t.actionsView, side: choice("placement", ["bottom", "top"], "bottom") };
        const items = [
          { value: "edit", label: t.edit },
          { value: "favorite", label: t.pinView, disabled: disabled() },
          { value: "archive", label: t.sendView, danger: true },
        ];
        return interactive(<DropdownMenu {...props} items={items}
          onSelect={(value) => setResult(items.find((item) => item.value === value)?.label ?? "")} />,
          `<>
  <DropdownMenu${attrs(props)} items={items}
    onSelect={(value) => setResult(items.find((item) => item.value === value)?.label ?? "")} />
  {result && <output>${t.selected} · {result}</output>}
</>`, [name], `const items = ${JSON.stringify(items, null, 2)};
  const [result, setResult] = useState("");`);
      }
      case "Popover": {
        const props = { label: t.members, closeLabel: t.close, disabled: disabled(),
          side: choice("placement", ["bottom", "top"], "bottom") };
        return sample(<Popover {...props}>
          <Stack gap="sm">
            {team.slice(0, 3).map((person) => <Stack key={person.id} direction="row" align="center" gap="sm">
              <Avatar name={person.name} size="sm" />{person.name}
            </Stack>)}
          </Stack>
        </Popover>, `<Popover${attrs(props)}>
  <Stack gap="sm">
    {${JSON.stringify(team.slice(0, 3))}.map((person) => (
      <Stack key={person.id} direction="row" align="center" gap="sm">
        <Avatar name={person.name} size="sm" />{person.name}
      </Stack>
    ))}
  </Stack>
</Popover>`, [name, "Stack", "Avatar"]);
      }
      case "Tooltip": {
        const props = { text: t.favoriteHint, side: choice("placement", ["top", "bottom"], "top") };
        return interactive(<Tooltip {...props}>
          <Button onClick={() => setOpen(!open)}>{open ? t.unpinView : t.pinView}</Button>
        </Tooltip>, `<Tooltip${attrs(props)}>
  <Button onClick={() => setPinned(!pinned)}>
    {pinned ? "${t.unpinView}" : "${t.pinView}"}
  </Button>
</Tooltip>`, [name, "Button"], "const [pinned, setPinned] = useState(false);");
      }
      case "Toast": {
        const tone = choice("tone", ["success", "info", "warning", "danger"], "success");
        const duration = tone !== "danger" && toggle("autoClose", true) ? 5000 : 0;
        const message = { info: t.local, success: t.saved, warning: t.discardHint, danger: t.saveError }[tone];
        return interactive(<>
          <Button onClick={() => setOpen(true)} disabled={open}>{t.showToast}</Button>
          <Toast tone={tone} open={open} closeLabel={t.close} duration={duration}
            onDismiss={() => setOpen(false)}>{message}</Toast>
        </>, `<>
  <Button onClick={() => setOpen(true)} disabled={open}>${t.showToast}</Button>
  <Toast tone="${tone}" open={open} closeLabel="${t.close}" duration={${duration}}
    onDismiss={() => setOpen(false)}>${message}</Toast>
</>`, [name, "Button"], "const [open, setOpen] = useState(false);");
      }
      case "Tabs": {
        const items = [
          { value: "project", label: t.projects, content: samples[0].name },
          { value: "members", label: t.members, content: "Alex, Sam", disabled: disabled() },
          { value: "notes", label: t.notes, content: t.local },
        ];
        return sample(<Tabs label={t.workspace} items={items} />,
          `<Tabs label="${t.workspace}" items={${JSON.stringify(items, null, 2)}} />`);
      }
      case "Skeleton": {
        const shape = choice("shape", ["line", "circle", "block"], "line");
        return sample(<Stack role="status" aria-label={t.loadingState} gap="sm">
          <Skeleton shape={shape} />
          <Skeleton width="80%" />
          <Skeleton width="56%" />
        </Stack>, `<Stack role="status" aria-label="${t.loadingState}" gap="sm">
  <Skeleton shape="${shape}" />
  <Skeleton width="80%" />
  <Skeleton width="56%" />
</Stack>`, ["Stack", name]);
      }
      case "Dialog": {
        const props = { title: t.example, closeLabel: t.close, variant: choice("variant", ["modal", "panel"], "modal") };
        return interactive(<>
          <Button onClick={() => setOpen(true)}>{t.open}</Button>
          <Dialog {...props} open={open} onDismiss={() => setOpen(false)}
            actions={<Button onClick={() => setOpen(false)}>{t.close}</Button>}>
            <Text>{t.local}</Text>
          </Dialog>
        </>, `<>
  <Button onClick={() => setOpen(true)}>${t.open}</Button>
  <Dialog${attrs(props)} open={open} onDismiss={() => setOpen(false)}
    actions={<Button onClick={() => setOpen(false)}>${t.close}</Button>}>
    <Text>${t.local}</Text>
  </Dialog>
</>`, [name, "Button", "Text"], "const [open, setOpen] = useState(false);");
      }
      case "FormSections": {
        const sections = [
          { value: "notes", label: t.notes, content: <Input label={t.notes} placeholder={t.write} /> },
          { value: "members", label: t.members, count: members.length,
            content: <MultiChoice label={t.members} options={people} value={members} onValueChange={setMembers} /> },
        ];
        const first = choice("extra", ["notes", "members"], "notes");
        return interactive(<FormSections key={first} defaultOpen={first} sections={sections} />,
          `<FormSections defaultOpen="${first}" sections={[
  { value: "notes", label: "${t.notes}", content: <Input label="${t.notes}" placeholder="${t.write}" /> },
  { value: "members", label: "${t.members}", count: members.length,
    content: <MultiChoice label="${t.members}" options={people} value={members} onValueChange={setMembers} /> },
]} />`, [name, "Input", "MultiChoice"],
          `const people = ${JSON.stringify(people)};\n  const [members, setMembers] = useState(["Alex"]);`);
      }
      case "MultiChoice": {
        const props = { label: t.members, disabled: disabled(),
          ...(toggle("errorState") ? { error: t.selection } : {}) };
        return interactive(<MultiChoice {...props} options={people} value={members} onValueChange={setMembers} />,
          `<MultiChoice${attrs(props)} options={${JSON.stringify(people)}}
  value={members} onValueChange={setMembers} />`, [name], 'const [members, setMembers] = useState(["Alex"]);');
      }
      case "Slider": {
        const props = { label: t.progress, suffix: "%", disabled: disabled() };
        return interactive(<Slider {...props} value={progress} onValueChange={setProgress} />,
          `<Slider${attrs(props)} value={progress} onValueChange={setProgress} />`, [name], `const [progress, setProgress] = useState(${progress});`);
      }
      case "Notice": {
        const tone = choice("tone", ["info", "success", "warning", "danger"], "success");
        const message = { info: t.local, success: t.saved, warning: t.discardHint, danger: t.saveError }[tone];
        return sample(<Notice tone={tone}>{message}</Notice>, `<Notice tone="${tone}">${message}</Notice>`);
      }
      case "Button": {
        const props = { variant: choice("variant", ["primary", "secondary", "ghost", "danger"], "primary"),
          size: size(), loading: toggle("loadingState"), disabled: disabled() };
        const icon = toggle("icon", true);
        return sample(<Button {...props} leadingIcon={icon && <Plus size={16} />} onClick={click(t.newProject)}>{t.newProject}</Button>,
          `<Button${attrs(props)}${icon ? " leadingIcon={<Plus size={16} />}" : ""}>\n  ${t.newProject}\n</Button>`, [name], icon ? "Plus" : "");
      }
      case "IconButton": {
        const props = { label: t.add, variant: choice("variant", ["secondary", "ghost", "danger"], "secondary"),
          size: size(), disabled: disabled() };
        return sample(<IconButton {...props} onClick={click(t.add)}><Plus size={18} /></IconButton>,
          `<IconButton${attrs(props)}>\n  <Plus size={18} />\n</IconButton>`, [name], "Plus");
      }
      case "ButtonGroup": {
        const props = { variant: choice("variant", ["secondary", "ghost", "primary"], "secondary"),
          size: size(), disabled: disabled() };
        const actions = [t.preview, t.edit];
        return sample(<ButtonGroup label={t.action}>{actions.map((label) =>
          <Button key={label} {...props} onClick={click(label)}>{label}</Button>)}</ButtonGroup>,
          `<ButtonGroup label="${t.action}">\n${actions.map((label) => `  <Button${attrs(props)}>${label}</Button>`).join("\n")}\n</ButtonGroup>`, [name, "Button"]);
      }
      case "Input": {
        const props = { label: t.displayName, placeholder: "Alex", ...hint(), ...fields() };
        return sample(<Input {...props} />, `<Input${attrs(props)} />`);
      }
      case "SearchInput": {
        const props = { label: t.search, clearLabel: t.clear, defaultValue: "Silk", disabled: disabled() };
        return sample(<SearchInput {...props} />, `<SearchInput${attrs(props)} />`);
      }
      case "Textarea": {
        const props = { label: t.notes, placeholder: t.write, ...fields() };
        return sample(<Textarea {...props} />, `<Textarea${attrs(props)} />`);
      }
      case "Select": {
        const props = { label: t.projects, ...fields() };
        const options = samples.map(item => ({ value: String(item.id), label: item.name }));
        return sample(<Select {...props}>{options.map(({ value, label }) =>
          <option key={value} value={value}>{label}</option>)}</Select>,
          `<Select${attrs(props)}>\n${options.map(({ value, label }) => `  <option value="${value}">${label}</option>`).join("\n")}\n</Select>`);
      }
      case "Checkbox": {
        const props = { label: t.selected, indeterminate: toggle("mixed"), disabled: disabled() };
        const { indeterminate, ...rest } = props;
        return interactive(<Checkbox {...props} onChange={() => change("mixed", false)} />,
          `<Checkbox${attrs(rest)} indeterminate={mixed} onChange={() => setMixed(false)} />`,
          [name], `const [mixed, setMixed] = useState(${indeterminate});`);
      }
      case "Switch": {
        const props = { label: t.notifications, defaultChecked: true, disabled: disabled() };
        return sample(<Switch {...props} />, `<Switch${attrs(props)} />`);
      }
      case "Radio": {
        const props = { label: t.compact, name: "density", value: "compact", disabled: disabled() };
        return sample(<Radio {...props} />, `<Radio${attrs(props)} />`);
      }
      case "RadioGroup": {
        const props = { label: t.layout, orientation: choice("direction", ["vertical", "horizontal"], "vertical"), disabled: disabled() };
        const radios = options.map((item, i) => ({ ...item, name: "mode", defaultChecked: i === 0 }));
        return sample(<RadioGroup {...props}>{radios.map((radio) => <Radio key={radio.value} {...radio} />)}</RadioGroup>,
          `<RadioGroup${attrs(props)}>\n${radios.map((radio) => `  <Radio${attrs(radio)} />`).join("\n")}\n</RadioGroup>`, [name, "Radio"]);
      }
      case "SegmentedControl": {
        const props = { label: t.layout, disabled: disabled() };
        return sample(<SegmentedControl {...props} options={options} />,
          `<SegmentedControl${attrs(props)} options={${JSON.stringify(options)}} />`);
      }
      case "Badge": {
        const variant = choice("variant", ["neutral", "success", "accent", "warning", "danger"], "success");
        const label = { success: t.ready, warning: t.pending, danger: t.failed, neutral: t.neutral, accent: t.accent }[variant];
        return sample(<Badge variant={variant}>{label}</Badge>, `<Badge variant="${variant}">${label}</Badge>`);
      }
      case "Chip": {
        const props = { selected: toggle("selected", true), disabled: disabled() };
        return interactive(<Chip {...props} onSelect={() => change("selected", !props.selected)}>Silk</Chip>,
          `<Chip${attrs({ disabled: props.disabled })} selected={selected} onSelect={() => setSelected(!selected)}>Silk</Chip>`,
          [name], `const [selected, setSelected] = useState(${props.selected});`);
      }
      case "Heading": {
        const props = { variant: choice("variant", headings, "heading-1") };
        return sample(<Heading {...props}>{t.projects}</Heading>, `<Heading${attrs(props)}>${t.projects}</Heading>`);
      }
      case "Text": {
        const props = { variant: choice("variant", texts, "body"),
          tone: choice("tone", ["primary", "secondary", "muted", "accent", "danger", "disabled"], "primary") };
        return sample(<Text {...props}>{t.sample}</Text>, `<Text${attrs(props)}>${t.sample}</Text>`);
      }
      case "Stack": {
        const props = { direction: choice("direction", ["column", "row"], "row"), gap: choice("gap", ["xs", "sm", "md", "lg", "xl"], "md") };
        return sample(<Stack {...props}><Badge>01</Badge><Badge>02</Badge><Badge>03</Badge></Stack>,
          `<Stack${attrs(props)}>\n  <Badge>01</Badge>\n  <Badge>02</Badge>\n  <Badge>03</Badge>\n</Stack>`, [name, "Badge"]);
      }
      case "Container": {
        const props = { size: choice("size", ["reading", "content", "wide", "full"], "reading") };
        return sample(<Container {...props}><Text>{t.sample}</Text></Container>,
          `<Container${attrs(props)}>\n  <Text>${t.sample}</Text>\n</Container>`, [name, "Text"]);
      }
    }
  }
  const { preview, code } = render();
  return (
    <>
      <div className={s.workspace}>
        <div className={s.canvas}>
          <div className={s.viewport} data-example={name}>
            {preview}
            {result && name !== "Navigation" && <output>{t.selected} · {result}</output>}
          </div>
        </div>
        <section className={s.settings}>
          <h3 className={s.kicker}>{t.settings}</h3>
          {controls}
        </section>
      </div>
      <div className={s.source}>
        <div><span>TSX</span><CopyButton value={code} t={t} /></div>
        <pre tabIndex={0}><code>{code}</code></pre>
      </div>
    </>
  );
}
