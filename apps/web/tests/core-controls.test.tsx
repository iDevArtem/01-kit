import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { nextIndex } from '../../../packages/ui/src/navigation-keys';

import {
  AppShell,
  Avatar,
  AvatarGroup,
  Card,
  CardGrid,
  ContentState,
  ListGroup,
  ListItem,
  Navigation,
  Progress,
  Table,
  Button,
  ButtonGroup,
  Container,
  Dialog,
  DropdownMenu,
  Popover,
  Skeleton,
  Tabs,
  Toast,
  Tooltip,
  FormSections,
  MultiChoice,
  Notice,
  Slider,
  Checkbox,
  IconButton,
  Input,
  Radio,
  RadioGroup,
  SearchInput,
  SegmentedControl,
  Select,
  Stack,
  Text,
  Switch,
} from '@zeroone-delivery/ui';

describe('core control semantics', () => {
  it('prevents activation and exposes progress while a button is loading', () => {
    const markup = renderToStaticMarkup(<Button loading>Saving</Button>);

    expect(markup).toContain('aria-busy="true"');
    expect(markup).toContain('disabled=""');
    expect(markup).toContain('Saving');
  });

  it('requires an accessible name for icon-only actions', () => {
    const markup = renderToStaticMarkup(
      <IconButton label="Save changes">
        <span aria-hidden="true">+</span>
      </IconButton>,
    );

    expect(markup).toContain('aria-label="Save changes"');
    expect(markup).toContain('type="button"');
  });

  it('associates input descriptions and errors with the native control', () => {
    const markup = renderToStaticMarkup(
      <Input
        description="Use a short name."
        error="This name is required."
        id="display-name"
        label="Display name"
      />,
    );

    expect(markup).toContain('for="display-name"');
    expect(markup).toContain('aria-invalid="true"');
    expect(markup).toContain(
      'aria-describedby="display-name-description display-name-error"',
    );
    expect(markup).toContain('id="display-name-error"');
  });

  it('exposes checked and mixed checkbox states through native semantics', () => {
    const checked = renderToStaticMarkup(<Checkbox defaultChecked label="Checked" />);
    const mixed = renderToStaticMarkup(<Checkbox indeterminate label="Mixed" />);

    expect(checked).toContain('type="checkbox"');
    expect(checked).toContain('checked=""');
    expect(mixed).toContain('aria-checked="mixed"');
  });

  it('keeps radio groups and switches keyboard-native', () => {
    const radioMarkup = renderToStaticMarkup(
      <RadioGroup label="View">
        <Radio defaultChecked label="List" name="view" value="list" />
        <Radio label="Grid" name="view" value="grid" />
      </RadioGroup>,
    );
    const switchMarkup = renderToStaticMarkup(
      <Switch defaultChecked label="Notifications" />,
    );

    expect(radioMarkup).toContain('<fieldset');
    expect(radioMarkup).toContain('type="radio"');
    expect(radioMarkup).toContain('name="view"');
    expect(switchMarkup).toContain('role="switch"');
    expect(switchMarkup).toContain('checked=""');
  });

  it('renders segmented choices as one native radio selection', () => {
    const markup = renderToStaticMarkup(
      <SegmentedControl
        defaultValue="preview"
        label="Mode"
        options={[
          { label: 'Preview', value: 'preview' },
          { label: 'Edit', value: 'edit' },
        ]}
      />,
    );

    expect(markup).toContain('<legend');
    expect(markup.match(/type="radio"/g)).toHaveLength(2);
    expect(markup).toContain('checked="" value="preview"');
  });

  it('only offers search clearing on editable, non-empty fields', () => {
    const search = (props: React.ComponentProps<typeof SearchInput>) =>
      renderToStaticMarkup(<SearchInput label="Search" clearLabel="Clear" {...props} />);
    expect(search({ defaultValue: '01' })).toContain('aria-label="Clear"');
    expect(search({ defaultValue: '01', disabled: true })).not.toContain('<button');
    expect(search({ defaultValue: '01', readOnly: true })).not.toContain('<button');
    expect(search({})).not.toContain('<button');
  });

  it.each([2, 3, 4, 5])('displays %i options as direct Silk choices', count => {
    const options = Array.from({ length: count }, (_, i) => <option key={i} value={i}>{i}</option>);
    const one = renderToStaticMarkup(<Select label="Project" defaultValue="1">{options}</Select>);
    expect(one).toContain('role="radiogroup"');
    expect(one).not.toContain('role="combobox"');
    expect(one.match(/type="radio"/g)).toHaveLength(count);
    expect(one).toContain('checked="" value="1"');
    const many = renderToStaticMarkup(<Select multiple aria-label="Tags" defaultValue={['0', '1']}>{options}</Select>);
    expect(many.match(/type="checkbox"/g)).toHaveLength(count);
    expect(many.match(/checked=""/g)).toHaveLength(2);
  });

  it('links the long picker to its list and keeps its form name, selection and unavailable options', () => {
    const html = renderToStaticMarkup(<Select aria-label="Team" name="team" value="4" onChange={() => {}}>
      {Array.from({ length: 6 }, (_, i) => <option key={i} disabled={i === 1} value={i}>Team {i}</option>)}
    </Select>);
    expect(html).toMatch(/<select[^>]*name="team"[^>]*aria-hidden="true"/);
    expect(html).toContain('role="combobox"');
    const list = html.match(/aria-controls="([^"]+)"/)?.[1];
    expect(html).toContain(`id="${list}" role="listbox"`);
    expect(html.match(/role="option"/g)).toHaveLength(6);
    expect(html).toMatch(/aria-selected="true"[^>]*><span>Team 4/);
    expect(html).toMatch(/aria-disabled="true"[^>]*><span>Team 1/);
  });

  it('uses a surface accent for text and contrasting ink inside primary buttons', () => {
    expect(renderToStaticMarkup(<Text tone="accent">Link</Text>)).toMatch(/text-accent[ "]/);
    expect(renderToStaticMarkup(<Button>Save</Button>)).toContain('text-accent-foreground');
  });

  it('retains group naming and layout semantics when composed', () => {
    const html = renderToStaticMarkup(
      <Container size="reading">
        <Stack direction="row" gap="sm">
          <ButtonGroup label="Actions"><Button>Save</Button><Button>Close</Button></ButtonGroup>
        </Stack>
      </Container>,
    );
    expect(html).toContain('max-w-reading');
    expect(html).toContain('flex-row');
    expect(html).toContain('role="group"');
    expect(html).toContain('aria-label="Actions"');
    expect(html.match(/<button /g)).toHaveLength(2);
  });
});

describe('form interactions', () => {
  it('only mounts the native dialog while open and labels it by its heading', () => {
    const props = { title: 'Edit', closeLabel: 'Close', onDismiss: () => {} };
    expect(renderToStaticMarkup(<Dialog {...props} open={false}>Draft</Dialog>)).toBe('');
    const html = renderToStaticMarkup(
      <Dialog {...props} open variant="panel" busy actions={<Button>Save</Button>}>Draft</Dialog>,
    );
    const title = html.match(/aria-labelledby="([^"]+)"/)?.[1];
    expect(html).toContain('<dialog');
    expect(html).toContain(`id="${title}">Edit</h2>`);
    expect(html).toContain('data-variant="panel"');
    expect(html).toContain('aria-busy="true"');
    expect(html).toMatch(/<button[^>]*aria-label="Close"[^>]*disabled=""/);
    expect(html).toContain('<footer>');
  });

  it('relates each expander to a mounted section and reveals only the chosen section', () => {
    const html = renderToStaticMarkup(<FormSections defaultOpen="second" sections={[
      { value: 'first', label: 'Notes', content: <Input label="Notes" defaultValue="Draft" /> },
      { value: 'second', label: 'Team', count: 0, content: 'None' },
    ]} />);
    const ids = Array.from(html.matchAll(/aria-controls="([^"]+)"/g), (match) => match[1]);
    expect(new Set(ids).size).toBe(2);
    for (const id of ids) expect(html).toContain(`id="${id}" role="region"`);
    expect(html.match(/aria-expanded="true"/g)).toHaveLength(1);
    expect(html.match(/hidden=""/g)).toHaveLength(1);
    expect(html).toContain('value="Draft"');
    expect(html).toContain('>0</span>');
  });

  it('preserves native form values, disabled choices and the group error', () => {
    const html = renderToStaticMarkup(<MultiChoice label="Team" name="people" value={['a']}
      options={[{ value: 'a', label: 'Alex' }, { value: 'b', label: 'Sam', disabled: true }]}
      error="Pick two" onValueChange={() => {}} />);
    expect(html.match(/name="people"/g)).toHaveLength(2);
    expect(html.match(/checked=""/g)).toHaveLength(1);
    expect(html).toMatch(/<input[^>]*disabled=""[^>]*value="b"/);
    expect(html).toContain('aria-invalid="true"');
    const error = html.match(/aria-describedby="([^"]+)"/)?.[1];
    expect(html).toContain(`id="${error}"`);
    expect(html).toContain('Pick two');
  });

  it('keeps range bounds, units and the native accessible name', () => {
    const html = renderToStaticMarkup(<Slider label="Progress" value={42} step={2} max={90}
      suffix="%" onValueChange={() => {}} />);
    expect(html).toContain('type="range"');
    expect(html).toContain('step="2"');
    expect(html).toContain('max="90"');
    expect(html).toContain('aria-valuetext="42%"');
    expect(html).toContain(`id="${html.match(/for="([^"]+)"/)?.[1]}"`);
  });

  it('announces failures urgently and gives dismissals a name', () => {
    const alert = renderToStaticMarkup(<Notice tone="danger">Failed</Notice>);
    const done = renderToStaticMarkup(
      <Notice tone="success" closeLabel="Close" onDismiss={() => {}}>Saved</Notice>,
    );
    expect(alert).toContain('role="alert"');
    expect(alert).not.toContain('<button');
    expect(done).toContain('role="status"');
    expect(done).toContain('aria-label="Close"');
  });
});

describe('layout semantics', () => {
  it('marks only the current destination and preserves a zero count and named card actions', () => {
    const markup = renderToStaticMarkup(
      <AppShell
        sidebar={<Navigation label="Sections" value="a" onValueChange={() => {}}
          items={[{ value: 'a', label: 'All' }, { value: 'b', label: 'Saved', count: 0 }]} />}
        header={<h2>All</h2>}
      >
        <CardGrid size="lg">
          <Card aria-label="Project" actions={<button type="button">Save</button>} footer="Preview">Orbit</Card>
        </CardGrid>
      </AppShell>,
    );
    expect(markup).toContain('<aside><nav');
    expect(markup.match(/aria-current="page"/g)).toHaveLength(1);
    expect(markup).toContain('>0</span>');
    expect(markup).toContain('<header><h2>All</h2></header>');
    expect(markup).toContain('data-size="lg"');
    expect(markup).toMatch(/<article[^>]*aria-label="Project".*<footer>Preview<\/footer>.*>Save<\/button>/);
  });

  it('uses native disclosure, list and table semantics including keyboard scrolling', () => {
    const list = renderToStaticMarkup(
      <ListGroup label="Members" count={1}><ListItem meta="Editor">Alex</ListItem></ListGroup>,
    );
    expect(list).toMatch(/<details[^>]* open=""><summary.*Members.*<ul aria-label="Members"><li/);
    expect(list).toContain('Editor');
    const table = renderToStaticMarkup(
      <Table label="Members"><tbody><tr><th scope="row">Alex</th><td>Editor</td></tr></tbody></Table>,
    );
    expect(table).toContain('role="region"');
    expect(table).toMatch(/tabindex="0"/i);
    expect(table).toMatch(/<caption[^>]*>Members<\/caption>.*<th scope="row">Alex<\/th>/);
  });

  it('exposes initials and names including people beyond the avatar limit', () => {
    expect(renderToStaticMarkup(<Avatar name="  Софія Де Ліс  " />)).toContain('>СЛ</span>');
    const group = renderToStaticMarkup(
      <AvatarGroup label="Team" limit={1} people={['Mia', 'Alex', 'Nina'].map((name) => ({ id: name, name }))} />,
    );
    expect(group).toContain('role="group" aria-label="Team"');
    expect(group).toContain('aria-label="Alex, Nina"');
    expect(group).toContain('>+2</span>');
  });

  it.each([[Number.NaN, 0], [-5, 0], [15.7, 16], [120, 100]])('bounds progress for %s', (value, expected) => {
    const markup = renderToStaticMarkup(<Progress label="Completion" value={value} />);
    expect(markup).toContain('aria-label="Completion"');
    expect(markup).toContain('value="' + expected + '"');
    expect(markup).toContain('>' + expected + '%</span>');
  });

  it.each(['loading', 'empty', 'error'] as const)('announces %s and separates actions from the live region', (state) => {
    const markup = renderToStaticMarkup(
      <ContentState state={state} title="Feedback" action={<button type="button">Return</button>} />,
    );
    expect(markup).toContain(state === 'error' ? 'role="alert"' : 'role="status"');
    expect(markup).toContain('Feedback</h3></div><button');
  });
});

describe('overlay and tab semantics', () => {
  const items = [
    { value: 'a', label: 'A', content: 'First' },
    { value: 'b', label: 'B', content: 'Second', disabled: true },
    { value: 'c', label: 'C', content: 'Third' },
  ];

  it('links the trigger to its menu and keeps actions out of the tab sequence', () => {
    const html = renderToStaticMarkup(<DropdownMenu label="Actions" items={items} onSelect={() => {}} />);
    const id = html.match(/aria-controls="([^"]+)"/)?.[1];
    expect(html).toContain(`popoverTarget="${id}"`);
    expect(html).toContain(`id="${id}"`);
    expect(html).toContain('aria-haspopup="menu"');
    expect(html).toContain('aria-expanded="false"');
    expect(html).toContain('role="menu"');
    expect(html.match(/role="menuitem" tabindex="-1"/gi)).toHaveLength(3);
    expect(html).toMatch(/disabled="">B<\/button>/);
  });

  it('disables empty menus and labels nonmodal popovers and their close buttons', () => {
    const html = renderToStaticMarkup(<DropdownMenu label="Actions" items={[items[1]]} onSelect={() => {}} />);
    expect(html.split('>')[0]).toContain('disabled=""');
    const panel = renderToStaticMarkup(<Popover label="People" closeLabel="Close">Alex</Popover>);
    expect(panel).toContain('role="dialog" aria-label="People"');
    expect(panel).toContain('aria-label="Close"');
    expect(panel).toContain('popover="auto"');
  });

  it('adds a tooltip description without dropping an existing one', () => {
    const html = renderToStaticMarkup(
      <Tooltip text="Details"><Button aria-describedby="original">Read</Button></Tooltip>,
    );
    const id = html.match(/id="([^"]+)" role="tooltip"/)?.[1];
    expect(id).toBeTruthy();
    expect(html).toContain(`aria-describedby="original ${id}"`);
    expect(html).toContain('Details');
  });

  it('wraps at the ends, skips disabled items and ignores the other axis', () => {
    expect(nextIndex(items, 0, 'ArrowDown', 'vertical')).toBe(2);
    expect(nextIndex(items, 2, 'ArrowRight', 'horizontal')).toBe(0);
    expect(nextIndex(items, 0, 'ArrowLeft', 'horizontal')).toBe(2);
    expect(nextIndex(items, 0, 'ArrowUp', 'horizontal')).toBe(-1);
    expect(nextIndex(items, 2, 'Home', 'vertical')).toBe(0);
    expect(nextIndex(items, 0, 'End', 'horizontal')).toBe(2);
    expect(nextIndex([items[1]], 0, 'Home', 'horizontal')).toBe(-1);
    expect(nextIndex([], 0, 'ArrowDown', 'vertical')).toBe(-1);
  });

  it('selects one enabled tab, links its panel and respects controlled values', () => {
    const html = renderToStaticMarkup(<Tabs items={items} label="View" defaultValue="a" value="c" />);
    expect(html.match(/aria-selected="true"/g)).toHaveLength(1);
    expect(html.match(/hidden=""/g)).toHaveLength(2);
    const active = html.match(/id="([^"]+)" aria-controls="([^"]+)" aria-selected="true"[^>]*>C</);
    expect(active).toBeTruthy();
    expect(html).toContain(`id="${active?.[2]}" aria-labelledby="${active?.[1]}">Third`);
    const fallback = renderToStaticMarkup(<Tabs items={items} label="View" defaultValue="b" />);
    expect(fallback).toMatch(/aria-selected="true"[^>]*>A</);
  });

  it('keeps closed toasts silent, marks urgent messages and hides skeletons from assistive technology', () => {
    const toast = (open: boolean) => renderToStaticMarkup(
      <Toast open={open} closeLabel="Close" onDismiss={() => {}} tone="danger">Failed</Toast>,
    );
    expect(toast(false)).not.toContain('Failed');
    expect(toast(true)).toContain('role="alert">Failed');
    const html = renderToStaticMarkup(<Skeleton shape="circle" width={40} />);
    expect(html).toContain('aria-hidden="true"');
    expect(html).toContain('width:40px');
  });
});
