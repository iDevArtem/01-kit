import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  ArrowLeft, Ban, LayoutGrid, Maximize2, Moon, RotateCcw, Search, Star, Sun, X,
} from 'lucide-react';
import { Toast } from '@zeroone-delivery/ui';
import { Art, SymbolMark } from '../art';
import { locales, toggle } from '../model.mjs';
import { keywords, names, sections, translate, variants } from './catalog';
import { SilkChoice } from './choice';
import { Specimen } from './specimens';

const storage = '01.lab.silk.v1';
function preferences() {
  try {
    const {locale,dark,stars} = JSON.parse(localStorage.getItem(storage));
    if(locales.includes(locale) && typeof dark==='boolean' && Array.isArray(stars))
      return {locale,dark,stars:names.filter(n=>stars.includes(n))};
  } catch { /* Local files may not have access to storage. */ }
  return {locale:'ru',dark:false,stars:[]};
}

function Tool({label,children,...props}) {
  return <button type="button" className="tool" title={label} aria-label={label} {...props}>{children}</button>;
}

function compactLabels(name,t) {
  return {
    sm:'S',md:'M',lg:'L',size2:'2',size4:'4',disabled:<Ban size={14}/>,
    active:t.onShort,off:t.offShort,mixed:t.partial, horizontal:t.row,vertical:t.column,
    ...(['Progress','Slider'].includes(name) && {standard:'68%',blank:'0%',completeLabel:'100%'}),
    ...(name==='SegmentedControl' && {standard:'3'}),
    ...(name==='Container' && {reading:t.readingShort,full:'100%'}),
    ...(name==='Text' && {standard:t.baseText,mutedText:t.mutedShort}),
  };
}

function Tile({name,forced,t,starred,onStar,compare,tell}) {
  const choices = variants[name];
  const short = compactLabels(name,t);
  const [state,setState] = useState(name==='IconButton'?'md':choices[0]);
  const variant = forced || state;
  return <article className="tile" data-name={name}>
    <header>
      <h3>{forced?t[forced]:name}</h3>
      {!forced && <>
        <Tool label={(starred?t.unpinView:t.pinView)+' · '+name} aria-pressed={starred} onClick={onStar}>
          <Star fill={starred?'currentColor':'none'}/>
        </Tool>
        <Tool label={t.compareStates+' · '+name} onClick={compare}><Maximize2/></Tool>
      </>}
    </header>
    <div className="stage"><div>
      <Specimen key={variant} name={name} variant={variant} t={t} tell={tell}/>
    </div></div>
    {!forced && <footer>
      {choices.length>5 && <span>{t.variant}</span>}
      <SilkChoice label={t.variant+' · '+name} value={state} options={choices.map(key=>[key,t[key],short[key]])} onChange={setState}/>
    </footer>}
  </article>;
}

function Catalog() {
  const [prefs,update] = useState(preferences);
  const {locale,dark,stars} = prefs;
  const t = translate(locale);
  const [filter,setFilter] = useState('all');
  const [query,setQuery] = useState('');
  const [compare,setCompare] = useState(null);
  const [revision,reset] = useState(0);
  const [toast,notify] = useState(null);
  const search = useRef(null);
  const origin = useRef(null);
  const back = useRef(null);
  const tell = (message,tone='success')=>notify({message,tone,id:Date.now()});
  const groups = [['all',LayoutGrid,names],['favorites',Star,stars],...sections];
  const needle = query.trim().toLowerCase();
  const matches = sections.map(([key,Icon,items])=>[key,Icon,items.filter(name=>
    (filter==='all'||filter===key||(filter==='favorites'&&stars.includes(name))) &&
    [name,keywords[name],t[key],...variants[name].map(v=>t[v])].join(' ').toLowerCase().includes(needle)
  )]).filter(([, ,items])=>items.length);
  const show = (group,text='')=>{
    setCompare(null);setFilter(group);setQuery(text);notify(null);window.scrollTo(0,0);
  };
  const close = ()=>{
    setCompare(null);notify(null);
    requestAnimationFrame(()=>{
      if(origin.current){
        window.scrollTo(0,origin.current.scroll);
        origin.current.target.focus({preventScroll:true});
      }
    });
  };
  useLayoutEffect(()=>{
    document.documentElement.lang=locale;
    document.documentElement.dataset.dark=String(dark);
    try {localStorage.setItem(storage,JSON.stringify(prefs));} catch { /* Optional. */ }
  },[prefs]);
  useEffect(()=>{
    function onKey(e) {
      if(e.defaultPrevented||e.ctrlKey||e.metaKey||e.altKey||document.querySelector('dialog[open],:popover-open'))return;
      if(e.key==='Escape'&&compare)close();
      if(e.key==='/'&&!e.target.closest('input,textarea,[contenteditable]')){
        e.preventDefault();search.current.focus();
      }
    }
    window.addEventListener('keydown',onKey);
    return ()=>window.removeEventListener('keydown',onKey);
  },[compare]);
  useLayoutEffect(()=>{
    if(compare){window.scrollTo(0,0);back.current.focus({preventScroll:true});}
  },[compare]);
  const resetExamples = ()=>{reset(r=>r+1);notify(null);};
  const resetButton = <button className="reset" onClick={resetExamples} title={t.startOver} aria-label={t.startOver}>
    <RotateCcw/><span>{t.startOver}</span></button>;
  return <>
    <header className="mast"><div className="frame">
      <button className="brand" onClick={()=>show('all')} aria-label={'01 UI Lab · '+t.all}><b>01</b><span/>UI Lab</button>
      <div className="lookup"><Search/><input ref={search} aria-label={t.lookUp} placeholder={t.lookUp}
        value={query} onChange={e=>show(filter,e.target.value)}/>
        {query?<Tool label={t.clear} onClick={()=>{show(filter);search.current.focus();}}><X/></Tool>:<kbd>/</kbd>}
      </div>
      <div className="tools"><SilkChoice label={t.lang} value={locale} options={locales.map(l=>[l,l.toUpperCase()])}
        onChange={locale=>{update({...prefs,locale});notify(null);}}/>
        <Tool label={dark?t.light:t.dark} onClick={()=>update({...prefs,dark:!dark})}>{dark?<Sun/>:<Moon/>}</Tool>
      </div>
    </div></header>
    <div className="frame layout">
      <nav className="rail" aria-label={t.library}>
        {groups.map(([key,Icon,items],i)=><div key={key}>
          {i===2&&<h2>{t.sections}</h2>}
          <button aria-current={key===filter?'page':undefined} onClick={()=>show(key)}><Icon/>{t[key]}<small>{items.length}</small></button>
        </div>)}
        {resetButton}
      </nav>
      <div className="compactNav"><SilkChoice label={t.sections} value={filter} onChange={show}
        options={groups.map(([k,,items])=>[k,t[k]+' · '+items.length])}/>{resetButton}</div>
      <main key={locale+revision}>
        {compare && <section className="comparison">
          <button className="back" ref={back} onClick={close}><ArrowLeft/>{t[filter]}</button>
          <h1>{compare}</h1>
          <div className="tiles" data-count={variants[compare].length}>{variants[compare].map(v=>
            <Tile key={v} name={compare} forced={v} t={t} tell={tell}/>)}</div>
        </section>}
        <div hidden={!!compare}>
          {filter==='all'&&!needle && <div className="silk"><Art styleId={9}/>
            <h1><SymbolMark styleId={9}/>Silk</h1><p>{t.intro}</p>
          </div>}
          {!matches.length && <div className="nothing">{filter==='favorites'&&!stars.length?<><Star/>{t.noStars}</>:<><Search/>{t.noResults}</>}
            <button className="back" onClick={()=>show('all')}>{t.all}</button></div>}
          {matches.map(([key,Icon,items])=><section key={key}>
            <h2 className="groupTitle"><Icon/>{t[key]}<small>{items.length}</small></h2>
            <div className="tiles">{items.map(name=><Tile key={name} name={name} t={t} tell={tell}
              starred={stars.includes(name)} onStar={()=>update({...prefs,stars:toggle(stars,name)})}
              compare={e=>{origin.current={target:e.currentTarget,scroll:window.scrollY};notify(null);setCompare(name);}}/>)}</div>
          </section>)}
        </div>
      </main>
    </div>
    {toast && <Toast key={toast.id} open tone={toast.tone} closeLabel={t.close} onDismiss={()=>notify(null)}>{toast.message}</Toast>}
  </>;
}
createRoot(document.getElementById('lab')).render(<Catalog/>);
