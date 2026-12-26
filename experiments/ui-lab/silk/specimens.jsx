import { useId, useState } from 'react';
import {
  Archive, Bell, Check, FileText, Folder, Heart, LayoutGrid, List, Pencil, Plus,
  Star, Table2, Trash2, Users,
} from 'lucide-react';
import {
  AppShell, Avatar, AvatarGroup, Badge, Button, ButtonGroup, Card, CardGrid, Checkbox,
  Chip, Container, ContentState, Dialog, DropdownMenu, FormSections, Heading, IconButton,
  Input, ListGroup, ListItem, MultiChoice, Navigation, Notice, Popover, Progress, Radio,
  RadioGroup, SearchInput, SegmentedControl, Skeleton, Slider, Stack, Switch,
  Table, Tabs, Text, Textarea, Tooltip,
} from '@zeroone-delivery/ui';
import { samples } from '@/app/dev/ui/projects';
import { SilkChoice } from './choice';
import { Art } from '../art';
import { Avatar as Portrait } from '../portrait';
import { categories, toggle } from '../model.mjs';

const people = ['Mia Chen','Alex Morgan','Eva Park','Sam Cruz','Leo Bell'].map((name,i)=>({
  id:name, name, image:<Portrait i={i}/>,
}));
const views = [['grid',LayoutGrid],['list',List],['table',Table2]];
const tags = ['design','web','app'];
const priorities = ['low','medium','high'];
const status = {success:'done',warning:'paused',accent:'working',danger:'error',neutral:'blank'};

function EditProject({t,variant,tell}) {
  const [open,setOpen] = useState(false);
  const [name,setName] = useState(samples[0].name);
  const [draft,setDraft] = useState(name);
  const close = ()=>setOpen(false);
  return <>
    <Button leadingIcon={<Folder/>} onClick={()=>{setDraft(name);setOpen(true);}}>{name}</Button>
    <Dialog title={t.example} variant={variant} open={open} onDismiss={close} closeLabel={t.close}
      actions={<><Button variant="secondary" onClick={close}>{t.cancel}</Button>
        <Button disabled={!draft.trim()} onClick={()=>{setName(draft.trim());close();tell(t.saved);}}>{t.save}</Button></>}>
      <Input label={t.name} value={draft} maxLength={40} error={!draft.trim() && t.invalid}
        onChange={event=>setDraft(event.target.value)}/>
    </Dialog>
  </>;
}

function Project({t,project,compact=false,cover=true}) {
  const [star,setStar] = useState(false);
  return <Card media={cover && <Art styleId={[9,7,8][project.id]}/>}
    footer={!compact && <div className="team"><Text variant="label">{t.members}</Text>
      <AvatarGroup label={t.members} people={people.slice(0,3)}/></div>}>
    <div className="team"><div><Heading as="h3" variant={compact?'heading-3':'heading-2'}>{project.name}</Heading>
      <Text variant="body-small" tone="muted">{t[project.kind]}</Text></div>
      <IconButton label={star?t.unpinView:t.pinView} aria-pressed={star} size="sm" onClick={()=>setStar(!star)}>
        <Heart fill={star?'currentColor':'none'}/></IconButton>
    </div>
    {!compact && <Progress label={t.progress} value={project.progress}/>}
  </Card>;
}

function Layout({name,t,variant}) {
  const [value,setValue] = useState('allView');
  const folders = [['allView',Folder,3],['favView',Star,2],['archiveView',Archive,1]];
  const nav = <Navigation label={t.projects} value={value} onValueChange={setValue}
    items={folders.map(([value,Icon,count])=>({value,label:t[value],icon:<Icon size={16}/>,count:variant==='short'?undefined:count}))}/>;
  if(name==='Navigation') return nav;
  const projects = value==='archiveView'?samples.slice(-1):samples.slice(0,value==='favView'?2:3);
  return <AppShell sidebar={nav} variant={variant==='flush'?'flush':'default'} header={<Heading as="h3" variant="heading-3">{t[value]}</Heading>}>
    <ul>{projects.map(p=><ListItem key={p.id} leading={<Folder size={17}/>} meta={<Badge variant="accent">{t[p.phase]}</Badge>}>{p.name}</ListItem>)}</ul>
  </AppShell>;
}

export function Specimen({name,variant:v,t,tell}) {
  const id = useId();
  const disabled = v==='disabled';
  const error = v==='errorState';
  const blank = v==='blank'||error;
  const size = v==='lg'||v==='sm'?v:'md';
  const side = v==='above'?'top':'bottom';
  const [amount,setAmount] = useState(blank?0:v==='completeLabel'?100:68);
  const [pressed,setPressed] = useState([]);
  const [selected,setSelected] = useState(blank?[]:tags.slice(0,2));
  const [visible,setVisible] = useState(tags);
  const [active,setActive] = useState(false);
  const [category,setCategory] = useState(blank?'':categories[0]);
  const [view,setView] = useState('grid');
  const choice = {disabled,defaultChecked:v!=='off'&&!error&&v!=='mixed'};
  const field = {disabled,error:error?t.selection:undefined};
  const message = {success:'saved',info:'favoriteHint',warning:'unsaved',danger:'saveError'}[v];
  const first = samples[0];
  const person = (i)=> <Avatar name={people[i].name} image={v==='initials'?undefined:people[i].image} size={size}/>;
  const team = <AvatarGroup label={t.members} people={v==='initials'?people.map(({id,name})=>({id,name})):people}
    limit={v==='size2'?2:v==='size4'?4:3}/>;
  const row = i=><ListItem key={i} leading={person(i)} meta={v==='expanded' && <Badge variant={i?'neutral':'accent'}>{t[i?'web':'design']}</Badge>}>{people[i].name}</ListItem>;

  switch(name){
    case 'Button':
      if(v==='destructive') return <Button variant="danger" leadingIcon={<Trash2/>} onClick={()=>setActive(!active)}>{active?t.restoreView:t.deleteLabel}</Button>;
      if(v==='ghost') return <Button variant="ghost" onClick={()=>tell(t.cancel,'info')}>{t.cancel}</Button>;
      return <div className="cluster">
      <Button size={size} variant="secondary" disabled={disabled} onClick={()=>tell(t.cancel,'info')}>{t.cancel}</Button>
      <Button size={size} leadingIcon={<Check/>} disabled={disabled} loading={v==='loadingState'} onClick={()=>tell(t.saved)}>{t.save}</Button>
    </div>;
    case 'IconButton': return <div className="cluster">
      {[[Heart,'favorites'],[Bell,'notify'],[Plus,'newProject'],[Trash2,'deleteLabel']].map(([Icon,key],i)=>
        <IconButton key={key} label={t[key]} variant={['secondary','ghost','secondary','danger'][i]} size={size}
          disabled={disabled} aria-pressed={pressed.includes(key)} onClick={()=>setPressed(toggle(pressed,key))}>
          {pressed.includes(key)&&i>1?<Check/>:<Icon fill={pressed.includes(key)?'currentColor':'none'}/>}
        </IconButton>)}
    </div>;
    case 'ButtonGroup': return <ButtonGroup label={t.view}>{views.map(([key,Icon])=>
      <Button key={key} aria-label={t[key]} aria-pressed={view===key} disabled={disabled} onClick={()=>setView(key)}
        variant={v==='primary'||v==='ghost'?v:'secondary'}><Icon/></Button>)}</ButtonGroup>;
    case 'Input': return <Input label={t.name} leadingIcon={<Folder size={17}/>} defaultValue={blank?'':first.name} maxLength={40}
      placeholder={t.newProject} disabled={disabled} description={t.hint} error={error?t.invalid:undefined}/>;
    case 'SearchInput': return <SearchInput {...field} label={t.search} clearLabel={t.clear} placeholder={t.projects}
      defaultValue={blank?'':'Orbit'} error={error?t.noResults:undefined}/>;
    case 'Select': return <div className="category" data-invalid={error&&!category}>
      <span className="type-label">{t.category}</span>
      <SilkChoice label={t.category} options={categories.map(key=>[key,t[key]])} value={category}
        onChange={setCategory} disabled={disabled} placeholder={t.selection}/>
      {error&&!category && <Text variant="body-small" tone="danger">{t.selection}</Text>}
    </div>;
    case 'Textarea': return <Textarea {...field} label={t.notes} defaultValue={blank?'':t.note} rows={2} placeholder={t.notes}/>;
    case 'FormSections': return <FormSections defaultOpen={v==='blank'?undefined:v} sections={[
      {value:'notes',label:t.notes,icon:<FileText/>,content:<Textarea aria-label={t.notes} defaultValue={t.note} rows={2}/>},
      {value:'members',label:t.members,count:people.length,icon:<Users/>,content:team},
    ]}/>;
    case 'Switch': return <Switch {...choice} label={t.notify}/>;
    case 'Checkbox': return <Checkbox {...choice} indeterminate={v==='mixed'&&!active} onChange={()=>setActive(true)}
      label={t.link} error={error?t.required:undefined}/>;
    case 'Radio': return <Radio {...choice} label={t.unreadOnly} name={id} value="unread"/>;
    case 'RadioGroup': return <RadioGroup {...field} label={t.priority} orientation={v==='vertical'?'vertical':'horizontal'}>
      {priorities.map(key=><Radio key={key} label={t[key]} value={key} name={id} defaultChecked={!error && key==='medium'}/>)}</RadioGroup>;
    case 'SegmentedControl': return <SegmentedControl disabled={disabled} label={t.view} layout="adaptive"
      options={(v==='size4'?['grid','list','table','card']:views.map(([key])=>key)).map(value=>({value,label:t[value]}))}/>;
    case 'MultiChoice': return <MultiChoice {...field} label={t.tags} options={tags.map(value=>({value,label:t[value]}))}
      value={selected} onValueChange={setSelected}/>;
    case 'Slider': return <div style={{'--progress':amount+'%'}}><Slider disabled={disabled} suffix="%" label={t.progress} value={amount} onValueChange={setAmount}/></div>;
    case 'Chip': return <div className="cluster">{visible.map(key=><Chip key={key} disabled={disabled}
      selected={selected.includes(key)} onSelect={()=>setSelected(toggle(selected,key))}
      onRemove={v==='editable'?()=>setVisible(visible.filter(k=>k!==key)):undefined} removeLabel={t.deleteLabel+' '+t[key]}>
      {selected.includes(key)?<Check/>:<Plus/>}{t[key]}</Chip>)}
      {!visible.length && <Button size="sm" onClick={()=>setVisible(tags)}>{t.noTag}</Button>}</div>;
    case 'Dialog': return <EditProject t={t} variant={v} tell={tell}/>;
    case 'DropdownMenu': return <DropdownMenu label={t.actionsView} side={side} disabled={disabled} onSelect={key=>tell(t[key])}
      items={[{value:'open',label:t.open,icon:<Folder/>},{value:'example',label:t.example,icon:<Pencil/>},
        {value:'editTeam',label:t.editTeam,icon:<Users/>},{value:'pinView',label:t.pinView,icon:<Star/>},
        {value:'sendView',label:t.sendView,icon:<Archive/>,disabled:true},
        {value:'deleteLabel',label:t.deleteLabel,icon:<Trash2/>,danger:true}]}/>;
    case 'Popover': return <Popover label={t.members} side={side} disabled={disabled} closeLabel={t.close}>
      <Stack gap="sm">{people.slice(0,3).map((p,i)=><div className="cluster" key={p.id}>{person(i)}{p.name}</div>)}</Stack>
    </Popover>;
    case 'Tooltip': return <Tooltip text={t.favoriteHint} side={side}>
      <Button variant="secondary" aria-pressed={active} leadingIcon={<Star fill={active?'currentColor':'none'}/>} onClick={()=>setActive(!active)}>{t.favorites}</Button>
    </Tooltip>;
    case 'Toast': return <Button onClick={()=>tell(t[message],v)} leadingIcon={<Bell/>}>{t.showToast}</Button>;
    case 'Badge': return <div className="cluster">{(v==='standard'?['accent','success','warning']: [v]).map(tone=>
      <Badge key={tone} variant={tone}>{t[status[tone]]}</Badge>)}</div>;
    case 'Progress': return <Progress label={t.progress} value={amount}/>;
    case 'Skeleton': return <Stack direction="row" align="center" role="status" aria-label={t.loadingState}>
      {v==='portrait' && <Skeleton shape="circle" width={44} height={44}/>}
      {v==='blockShape'?<Skeleton shape="block" height={80}/>:<Stack gap="sm" style={{flex:1}}><Skeleton width="72%"/><Skeleton/></Stack>}</Stack>;
    case 'ContentState': return <ContentState state={error?'error':v==='loadingState'?'loading':'empty'}
      title={error?t.loadFailed:v==='loadingState'?t.loadingState:t.noneView}/>;
    case 'Notice': return active?<Button size="sm" variant="secondary" onClick={()=>setActive(false)}>{t.restoreView}</Button>:
      <Notice tone={v} closeLabel={t.close} onDismiss={()=>setActive(true)}>{t[message]}</Notice>;
    case 'Avatar': return person(0);
    case 'AvatarGroup': return team;
    case 'ListItem': return <ul>{row(0)}</ul>;
    case 'ListGroup': return <ListGroup label={t.members} count={3}>{[0,1,2].map(row)}</ListGroup>;
    case 'Card': return <Project t={t} project={first} cover={v==='media'}/>;
    case 'CardGrid': return <CardGrid size={v}>{samples.slice(0,3).map(p=><Project key={p.id} t={t} project={p} compact/>)}</CardGrid>;
    case 'Table': return <Table label={t.projects}>
      <thead><tr><th>{t.projects}</th><th>{t.phase}</th>{v==='expanded'&&<th>{t.progress}</th>}</tr></thead>
      <tbody>{samples.slice(0,3).map(p=><tr key={p.id}><th scope="row">{p.name}</th><td><Badge variant={p.id===2?'warning':'accent'}>{t[p.phase]}</Badge></td>
        {v==='expanded'&&<td><Progress label={p.name} value={p.progress}/></td>}</tr>)}</tbody></Table>;
    case 'Tabs': return <Tabs label={t.details} items={[
      {value:'project',label:t.projects,content:<Heading as="h3" variant="heading-3">{first.name}</Heading>},
      {value:'team',label:t.members,content:team,disabled},
      {value:'notes',label:t.notes,content:<Text>{t.note}</Text>},
    ]}/>;
    case 'Navigation': case 'AppShell': return <Layout name={name} t={t} variant={v}/>;
    case 'Stack': return <Stack direction={v} gap="sm">{[1,2,3].map(i=><span className="unit" key={i}>{i}</span>)}</Stack>;
    case 'Container': return <div className="measure" data-size={v}><Container size={v}><div className="unit">{t[v]}</div></Container></div>;
    case 'Heading': return <Stack gap="xs">{(v==='editorial'?['editorial-title','editorial-heading']:v==='display'?['display']:['heading-1','heading-2','heading-3']).map((variant,i)=>
      <Heading as="h3" key={variant} variant={variant}>{[first.name,t.details,t.members][i]}</Heading>)}</Stack>;
    case 'Text': return <Stack gap="xs">{['body','body-small','label','caption'].map(variant=>
      <Text key={variant} variant={variant} tone={v==='standard'?'primary':v==='mutedText'?'muted':v}>{t.note}</Text>)}</Stack>;
    default: throw new Error(name);
  }
}
