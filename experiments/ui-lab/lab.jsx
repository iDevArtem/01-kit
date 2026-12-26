import { Avatar } from './portrait';
import { createContext, useContext, useId, useRef, useState, useEffect, useLayoutEffect } from 'react';
import { createRoot } from 'react-dom/client';
import {
  ArrowUpRight, Bell, Check, ChevronDown, ChevronLeft, ChevronRight, Columns2, Folder,
  Globe2, Heart, Layers, LayoutGrid, List, Moon, Palette, PanelsTopLeft, Plus,
  RotateCcw, SlidersHorizontal, Sun, Table2, X,
} from 'lucide-react';
import { Art, SymbolMark } from './art';
import { blends, original, categories, designs, initial, locales, panels, toggle, words } from './model.mjs';

const Lab = createContext(null);
const modes = ['concept', 'compare', 'mix'];
const filters = [[], ['all','entry','dropdown','checks','actions'], ['all','segments','tags','radio','slider']];
const views = ['grid','list','table'];
const priorities = ['low','medium','high'];
const tags = ['design','web','app'];
const people = ['Mia Chen','Alex Morgan','Eva Park','Sam Cruz','Leo Bell'];
const blend = document.documentElement.dataset.series === 'blend';
const series = blend ? [5, ...blends, 0] : original;
const storageKey = blend ? '01.lab.blend.v1' : '01.lab.v1';
const defaults = {
  language:'ru', mode:0, styleId:blend?7:0, part:blend?1:0, mix:blend?[7,6,8]:[0,2,1], dark:false,
};

function preferences() {
  try {
    const { language, mode, styleId, part, mix, dark } = JSON.parse(localStorage.getItem(storageKey));
    if (locales.includes(language) && modes[mode] && series.includes(styleId) && panels[part] &&
      Array.isArray(mix) && mix.length === panels.length && mix.every(i => series.includes(i)) &&
      [mode,styleId,part].every(Number.isInteger) && typeof dark === 'boolean') {
      return {language,mode,styleId,part,mix,dark};
    }
  } catch { /* Storage is optional when opened as a local file. */ }
  return defaults;
}

function IconButton({label,children,...props}) {
  return <button type="button" className="circle" aria-label={label} title={label} {...props}>{children}</button>;
}

function Header() {
  const {t, preferences:p, configure} = useContext(Lab);
  return <header className="mast"><div className="limit">
    <div className="brand" aria-label="01.delivery UI Lab">
      <svg viewBox="0 0 44 32" width="38" aria-hidden="true" fill="currentColor">
        <g transform="translate(8 1) skewX(-14)"><path fillRule="evenodd" d="M10 0h5q7 0 7 8v12q0 10-10 10H7q-7 0-7-8V10Q0 0 10 0Zm1 6q-4 0-4 5v10q0 3 3 3h1q4 0 4-5V9q0-3-3-3Z"/>
        <path d="M24 5l7-5h6v30h-8V9l-5 3Z"/></g>
      </svg><span/>UI Lab
    </div>
    <div role="group" aria-label={t.mode} className="modes">
      {[Layers, Columns2, PanelsTopLeft].map((Icon,i)=>
        <button key={i} aria-pressed={p.mode===i} onClick={()=>configure({mode:i})}>
          <Icon/>{t[modes[i]]}
        </button>)}
    </div>
    <div className="tools">
      <label className="language"><Globe2/>
        <select aria-label={t.lang} value={p.language} onChange={e=>configure({language:e.target.value})}>
          {locales.map(l=><option key={l} value={l}>{l.toUpperCase()}</option>)}
        </select><ChevronDown/>
      </label>
      <IconButton label={p.dark?t.light:t.dark} onClick={()=>configure({dark:!p.dark})}>
        {p.dark?<Sun/>:<Moon/>}
      </IconButton>
    </div>
  </div></header>;
}

function Styles() {
  const {t,preferences:p,configure} = useContext(Lab);
  return <div className="styles limit" role="group" aria-label={t.concept}>
    {series.map(i=>
      <button key={i} data-id={i} aria-pressed={p.styleId===i} onClick={()=>configure({styleId:i})}>
        <SymbolMark styleId={i}/><span>{designs[i]}</span><small>{blend ? (blends.includes(i) ? '0'+(blends.indexOf(i)+1) : '') : 'ABCDEF'[i]}</small>
      </button>)}
  </div>;
}

function Project({styleId}) {
  const {data:d,t,update,show} = useContext(Lab);
  return <section className="panel project" aria-label={t.card}>
    <div className="cover">
      <Art styleId={styleId}/>
      <span className="badge"><i/>{d.progress===100?t.done:t.working}</span>
      <IconButton label={t.star} aria-pressed={d.favorite} onClick={()=>update({favorite:!d.favorite})}>
        <Heart fill={d.favorite?'currentColor':'none'}/>
      </IconButton>
    </div>
    <div className="body">
      <div className="identity">
        <div><h2>{d.name.trim()||'Orbit Studio'}</h2><p>{t[d.category]} <b>·</b> {t.files}</p></div>
        <IconButton label={t.open} onClick={()=>show('details',styleId)}><ArrowUpRight/></IconButton>
      </div>
      <div className="meter">
        <div className="between">{t.progress}<strong>{d.progress}%</strong></div>
        <progress max="100" value={d.progress} aria-label={t.progress}/>
      </div>
      <div className="between team">
        <span>{t.members}</span>
        <button className="people" aria-label={t.editTeam} title={t.editTeam} onClick={()=>show('members',styleId)}>
          {d.people.map(i=><Avatar key={i} i={i}/>)}<span><Plus/></span>
        </button>
      </div>
    </div>
  </section>;
}

function Settings() {
  const {data:d,t,update,save,revert,state,invalid,visible} = useContext(Lab);
  const id = useId();
  const input = useRef(null);
  const error = invalid || state==='error';
  return <form className="panel settings" noValidate onSubmit={e=>{
    e.preventDefault();
    if (!save()) input.current?.focus();
  }}>
    {visible('title')&&<h2>{t.settings}<SlidersHorizontal/></h2>}
    <fieldset disabled={state==='disabled'}>
      {visible('entry')&&<label className="field">{t.name}
        <span className="entry"><Folder/>
          <input ref={input} required maxLength={42} placeholder={error?'': 'Orbit Studio'} value={state==='error'?'':d.name} aria-invalid={error}
            aria-describedby={error?id:undefined} onChange={e=>update({name:e.target.value})}/>
        </span>
        {error&&<span id={id} className="error" role="alert">{t.invalid}</span>}
      </label>}
      {visible('dropdown')&&<label className="field">{t.category}
        <span className="entry"><Palette/>
          <select value={d.category} onChange={e=>update({category:e.target.value})}>
            {categories.map(key=><option key={key} value={key}>{t[key]}</option>)}
          </select>
          <ChevronDown/>
        </span>
      </label>}
      {visible('checks')&&<div className="checks">
        <label className="between"><span><Bell/>{t.notify}</span>
          <input role="switch" type="checkbox" checked={d.notify} onChange={e=>update({notify:e.target.checked})}/>
        </label>
        <label className="between">{t.link}
          <input type="checkbox" checked={d.link} onChange={e=>update({link:e.target.checked})}/>
        </label>
      </div>}
      {visible('actions')&&<div className="actions">
        <button type="button" className="secondary" onClick={revert}>{t.cancel}</button>
        <button className="primary" type="submit"><Check/>{t.save}</button>
      </div>}
    </fieldset>
  </form>;
}

function Options({kind,keys}) {
  const {data,t,update} = useContext(Lab);
  const id = useId();
  return <fieldset className={kind}><legend>{t[kind]}</legend><div>
    {keys.map((key,i)=>{
      const Icon = [LayoutGrid,List,Table2][i];
      const multi = kind==='tags';
      const selected = multi?data.tags.includes(i):data[kind]===i;
      return <label key={key}>
        <input type={multi?'checkbox':'radio'} name={id} checked={selected}
          onChange={()=>update({[kind]:multi?toggle(data.tags,i):i})}/>
        {kind==='view'&&<Icon/>}
        {multi&&(selected?<Check/>:<Plus/>)}
        {t[key]}
      </label>;
    })}
  </div></fieldset>;
}

function Controls() {
  const {data:d,t,update,state,visible} = useContext(Lab);
  return <section className="panel controls">
    {visible('title')&&<h2>{t.controls}<LayoutGrid/></h2>}
    <fieldset disabled={state==='disabled'}>
      {visible('segments')&&<Options kind="view" keys={views}/>}
      {visible('tags')&&<Options kind="tags" keys={tags}/>}
      {visible('radio')&&<Options kind="priority" keys={priorities}/>}
      {visible('slider')&&<label className="slider">
        <span className="between">{t.progress}<strong>{d.progress}%</strong></span>
        <input type="range" min="0" max="100" value={d.progress}
          style={{'--value':d.progress+'%'}} onChange={e=>update({progress:Number(e.target.value)})}/>
      </label>}
    </fieldset>
  </section>;
}

function ProjectDialog({kind,styleId,close}) {
  const {t,data:d,update} = useContext(Lab);
  const ref = useRef(null);
  const id = useId();
  const [chosen,choose] = useState(d.people);
  useLayoutEffect(()=>{
    const dialog = ref.current;
    dialog.showModal();
    return ()=>dialog.close();
  },[]);
  return <dialog ref={ref} onCancel={close} aria-labelledby={id} className={blends.includes(styleId)?'sample hybrid':'sample'} data-style={styleId}
    onClick={e=>{if(e.target===e.currentTarget)close()}}>
    <section className="panel">
      <h2 id={id}>{kind==='members'?t.members:d.name.trim()||'Orbit Studio'}
        <IconButton label={t.close} onClick={close}><X/></IconButton>
      </h2>
      {kind==='members'?<>
        {people.map((name,i)=><label className="between" key={name}>
          <span><Avatar i={i}/>{name}</span>
          <input type="checkbox" checked={chosen.includes(i)} onChange={()=>choose(toggle(chosen,i))}/>
        </label>)}
        <button className="primary" onClick={()=>{update({people:chosen}); close()}}>{t.ready}</button>
      </>:<>
        <div className="cover"><Art styleId={styleId}/></div>
        <dl>{[
          [t.category,t[d.category]],[t.priority,t[priorities[d.priority]]],
          [t.progress,d.progress+'%'],[t.tags,d.tags.map(i=>t[tags[i]]).join(', ')||t.empty],
          [t.members,d.people.map(i=>people[i]).join(', ')||t.empty],
        ].map(([label,value])=><div className="between" key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      </>}
    </section>
  </dialog>;
}

function Sample({part,styleId}) {
  const {t,preferences:p,configure} = useContext(Lab);
  const Component = [Project,Settings,Controls][part];
  return <div className="cell">
    {p.mode===1&&<button className="caption" data-id={styleId} onClick={()=>configure({styleId,mode:0})}>
      <SymbolMark styleId={styleId}/>{designs[styleId]}<ArrowUpRight/>
    </button>}
    {p.mode===2&&<label className="caption" data-id={styleId}>
      <SymbolMark styleId={styleId}/>{t[panels[part]]}
      <select aria-label={t.theme+' · '+t[panels[part]]} value={styleId}
        onChange={e=>configure({mix:p.mix.map((i,n)=>part===n?Number(e.target.value):i)})}>
        {series.map(i=><option key={i} value={i}>{designs[i]}</option>)}
      </select><ChevronDown/>
    </label>}
    <div className={blends.includes(styleId)?'sample hybrid':'sample'} data-style={styleId}>
      <Component styleId={styleId}/>
    </div>
  </div>;
}

function App() {
  const [p,setPreferences] = useState(preferences);
  const [data,setData] = useState(initial);
  const [saved,setSaved] = useState(initial);
  const [state,setState] = useState('normal');
  const [references,setReferences] = useState(false);
  const [filter,setFilter] = useState('all');
  const [invalid,setInvalid] = useState(false);
  const [toast,setToast] = useState(0);
  const [dialog,setDialog] = useState(null);
  const {language,mode,part,styleId,mix,dark} = p;
  const t = Object.fromEntries(Object.entries(words).map(([k,list])=>[k,list[locales.indexOf(language)]]));
  useEffect(()=>{
    document.documentElement.lang = language;
    document.documentElement.dataset.dark = String(dark);
    try {localStorage.setItem(storageKey,JSON.stringify(p))} catch { /* Private window. */ }
  },[p]);
  useEffect(()=>{
    if (!toast) return;
    const timer = setTimeout(()=>setToast(0),2200);
    return ()=>clearTimeout(timer);
  },[toast]);
  function configure(patch) {
    if ('part' in patch || 'mode' in patch) setFilter('all');
    setPreferences(old=>({...old,...patch}));
  }
  function update(patch) {
    if ('name' in patch) {
      setInvalid(false);
      if(state==='error')setState('normal');
    }
    setData(old=>({...old,...patch}));
    setToast(0);
  }
  function save() {
    if (!data.name.trim()||state==='error') {
      setInvalid(true);
      if (filter==='actions') setFilter('all');
      return false;
    }
    const next = {...data,name:data.name.trim()};
    setSaved(next);
    setData(next);
    setToast(Date.now());
    return true;
  }
  function revert() {
    const {name,category,notify,link} = saved;
    update({name,category,notify,link});
  }
  function reset() {
    update(initial);
    setSaved(initial);
    setState('normal');
  }
  const visible = key => filter==='all' || filter===key;
  const canShowError = visible('entry') && (mode!==1 || part===1);
  const api = {visible,preferences:p,configure,t,data,update,save,revert,state,invalid,show:(kind,styleId)=>setDialog({kind,styleId})};
  const compared = blend && !references ? blends : series;
  function step(delta) {
    const index = (series.indexOf(styleId)+delta+series.length)%series.length;
    configure({styleId:series[index]});
  }
  const title = mode===0?designs[styleId]:modes[mode];
  return <Lab.Provider value={api}>
    <Header/>
    {mode===0&&<Styles/>}
    <main data-board={mode===0?styleId:'neutral'}>
      <div className="limit">
        <div className="heading">
          <div className="title">
            <h1>{mode===0?title:t[title]}</h1>
            {mode!==1&&<p>{t[mode===0?title:'mixHint']}</p>}
          </div>
          {mode===1&&<div className="modes" role="group" aria-label={t.compare}>
            {panels.map((key,i)=><button key={key} aria-pressed={part===i} onClick={()=>{
              if (i!==1 && state==='error') setState('normal');
              configure({part:i});
            }}>{t[key]}</button>)}
          </div>}
          <div className="tools">
            {(mode!==1||part!==0)&&<label className="state">
              <span>{t.state}</span>
              <select aria-label={t.state} value={state} onChange={e=>{
                setInvalid(false);setToast(0);setState(e.target.value);
              }}>
                {['normal','error','disabled'].filter(s=>s!=='error'||canShowError).map(s=><option key={s} value={s}>{t[s]}</option>)}
              </select><ChevronDown/>
            </label>}
            <IconButton label={t.reset} onClick={reset}><RotateCcw/></IconButton>
            {mode===0&&<div className="step">
              <IconButton label={t.previous} onClick={()=>step(-1)}><ChevronLeft/></IconButton>
              <IconButton label={t.next} onClick={()=>step(1)}><ChevronRight/></IconButton>
            </div>}
          </div>
        </div>
        {mode===1&&(blend||part!==0)&&<div className="filters" role="group" aria-label={t[panels[part]]}>
          {filters[part].map(key=><button key={key} aria-pressed={filter===key} onClick={()=>{
            if (state==='error' && !['all','entry'].includes(key)) setState('normal');
            setFilter(key);
          }}>{t[key]}</button>)}
          {blend&&<label className="references">
            <input type="checkbox" checked={references} onChange={e=>setReferences(e.target.checked)}/>{t.originals}
          </label>}
        </div>}
        <div className="board" data-four={mode===1&&compared.length===4} data-isolated={filter!=='all'}>
          {mode===1?compared.map(i=><Sample key={i} part={part} styleId={i}/>):
            panels.map((key,i)=><Sample key={key} part={i} styleId={mode===0?styleId:mix[i]}/>)}
        </div>
      </div>
    </main>
    <div className="message" role="status">{toast>0&&<span><Check/>{t.saved}</span>}</div>
    {dialog&&<ProjectDialog {...dialog} close={()=>setDialog(null)}/>}
  </Lab.Provider>;
}

createRoot(document.getElementById('lab')).render(<App/>);
