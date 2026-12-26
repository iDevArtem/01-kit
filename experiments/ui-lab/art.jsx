import { BlendMark, studies } from './blend-art';
import { memo, useId } from 'react';

const series = (n, draw) => Array.from({length:n}, (_,i) => draw(i));
const star = (n, inner, outer=20) => series(n*2, i => {
  const angle = i * Math.PI/n;
  const r = i % 2 ? inner : outer;
  return [Math.cos(angle)*r, Math.sin(angle)*r].join(',');
}).join(' ');

export function SymbolMark({styleId}) {
  return <svg className="symbol" aria-hidden="true" viewBox="-22 -22 44 44" fill="currentColor">
    {styleId>=6 ? <BlendMark styleId={styleId}/> : [
      <g>{series(8, i => <ellipse key={i} cy="-10" rx="5.6" ry="11" transform={`rotate(${45*i})`}/>)}</g>,
      <path d="M-21 16 -6 -16H4L-11 16ZM-7 16 8 -16H18L3 16ZM7 16 14 1 21 16Z"/>,
      <g>{series(6, i => <path key={i} d="M0 0Q-14 -9 -4 -21Q7 -12 0 0" transform={`rotate(${60*i})`}/>)}</g>,
      <g>{series(3,i => <rect key={i} x="-13" y="-13" width="26" height="26" rx="7" opacity={0.45+i*.22} transform={`translate(${6-6*i} ${6*i-6}) rotate(25)`}/>)}</g>,
      <polygon points={star(11,13,22)}/>,
      <g>{series(5,i => <path key={i} d="M-18 -18H18V-13H-18Z" transform={`translate(0 ${i*7.6}) skewX(-12)`}/>)}</g>,
    ][styleId]}
  </svg>;
}

function Petal({id}) {
  // Depth-sorted sections of a trefoil, ribbed like folded satin.
  const loops = series(320, i => {
    const a = 2*Math.PI*i/320;
    const r = 99 + 46*Math.cos(3*a);
    return { x: r*Math.cos(2*a), y: r*Math.sin(2*a), z: Math.sin(3*a), i };
  }).sort((a,b)=>a.z-b.z);
  return <>
    <defs>
      <radialGradient id={id} cx=".37" cy=".15" r=".87">
        <stop stopColor="#fff9fe"/><stop offset=".25" stopColor="#e4d6ff"/>
        <stop offset=".49" stopColor="#bba1ff"/><stop offset=".74" stopColor="#8d61ed"/>
        <stop offset=".94" stopColor="#5e34c2"/><stop offset="1" stopColor="#b998fc"/>
      </radialGradient>
      <linearGradient id={id+'bg'} x2=".9" y2="1">
        <stop stopColor="#e4dfff"/><stop offset=".5" stopColor="#d1bcff"/><stop offset="1" stopColor="#a483ef"/>
      </linearGradient>
    </defs>
    <path fill={`url(#${id}bg)`} d="M0 0H600V300H0Z"/>
    <g fill="none" stroke="white" strokeWidth="1.1" opacity=".6" transform="rotate(-24 300 150)">
      <ellipse cx="300" cy="150" rx="312" ry="104"/>
      <circle cx="572" cy="99" r="6" fill="white"/>
    </g>
    <g transform="translate(315 153) rotate(-20) scale(1.19 .94)" fill={`url(#${id})`}>
      {loops.map(({x,y,z,i})=><circle key={i} cx={x} cy={y} r={45+z*9} stroke="#fff" strokeOpacity=".27" strokeWidth="1.4"/>)}
    </g>
    <path d="M87 189Q87 211 65 211Q87 211 87 233Q87 211 109 211Q87 211 87 189 M502 74Q502 90 518 90Q502 90 502 106Q502 90 486 90Q502 90 502 74" fill="white"/>
  </>;
}

function VectorArt({id}) {
  return <>
    <defs>
      <pattern width="30" height="30" patternUnits="userSpaceOnUse" id={id}>
        <path d="M0 30V0H30" stroke="#414840" strokeWidth="1" fill="none"/>
      </pattern>
    </defs>
    <rect width="600" height="300" fill="#141811"/>
    <rect width="600" height="300" fill={`url(#${id})`}/>
    <circle cx="360" cy="143" r="104" fill="#c4ff37"/>
    <g stroke="#bcfb3d" strokeWidth="1.25" fill="#13170f">
      {series(28,i=><path key={i} d={`M-10 ${110+6*i} Q82 ${202+5*i} 182 ${99+7*i} T337 ${156+6*i} T491 ${140+5*i} T640 ${107+7*i} V320H-10Z`}/>)}
    </g>
    <g stroke="#fff" fill="none" strokeWidth="2">{[46,554].map(x=><path key={x} d={`M${x-10} 246h20m-10 -10v20`}/>)}</g>
    <path d="M48 91H158M48 99H119M48 107H93" stroke="#a9cc5d" strokeWidth="2"/>
  </>;
}

function FolioArt() {
  return <>
    <rect width="600" height="300" fill="#efe4cd"/>
    <circle cx="366" cy="147" r="136" fill="#da4326"/>
    <g transform="translate(230 240) rotate(-17)" fill="#201f1b">
      {series(8, i=><path key={i} d="M0 0 C-84 -98 -67 -187 4 -224 Q84 -109 0 0" transform={`rotate(${i*45})`}/>)}
      <circle r="53" fill="#f6e8cf"/>
    </g>
    <g fill="none" stroke="#efe4cd" strokeWidth="2">
      {series(12,i=><ellipse key={i} cx="411" cy="150" rx={114-i*3} ry={114-i*8} transform="rotate(-52 411 150)"/>)}
    </g>
  </>;
}

function GlassArt({id}) {
  return <>
    <defs>
      <linearGradient id={id} x1="0" y1=".2" x2="1" y2=".85">
        {['#0b41d1','#79daff','#dafaff','#51baff','#3644ea','#9390ff','#dcfcff','#0091ff'].map((c,i)=>
          <stop key={c} offset={i/7} stopColor={c}/>)}
      </linearGradient>
      <linearGradient id={id+'bg'} x2="1" y2="1"><stop stopColor="#233ed8"/><stop offset=".57" stopColor="#59c3ff"/><stop offset="1" stopColor="#95ffed"/></linearGradient>
    </defs>
    <rect width="600" height="300" fill={`url(#${id}bg)`}/>
    <g transform="translate(302 155) rotate(-30)">
      {series(12,i=><rect key={i} x={-212+22*i} y="-121" width="170" height="242" rx="46" transform={`skewY(${-24+i*4})`} fill={`url(#${id})`} fillOpacity=".65" stroke="white" strokeWidth="1.5"/>)}
    </g>
  </>;
}

function PunchArt({id}) {
  return <>
    <defs><pattern id={id} width="14" height="14" patternUnits="userSpaceOnUse"><circle r="2.1" cx="7" cy="7"/></pattern></defs>
    <rect width="600" height="300" fill="#ffda42"/>
    <path d="M0 93L600 210V300H0Z" fill={`url(#${id})`}/>
    <g transform="translate(314 155) rotate(-14)" stroke="#161515" strokeWidth="6" strokeLinejoin="round">
      <polygon points={star(14,105,150)} transform="translate(7 8)"/>
      <polygon points={star(14,105,150)} fill="#ff86bf"/>
      <ellipse cx="-26" cy="-28" rx="8" ry="23"/><ellipse cx="26" cy="-28" rx="8" ry="23"/>
      <path d="M-54 12Q0 92 54 12M-62 19l15 -13M62 19 47 6" strokeLinecap="round" fill="none" strokeWidth="9"/>
    </g>
    <g fill="white" stroke="#161515" strokeWidth="5"><polygon points={star(4,11,43)} transform="translate(114 152)"/><polygon points={star(4,10,36)} transform="translate(506 97)"/></g>
  </>;
}

function IndexArt() {
  return <>
    <rect width="600" height="300" fill="#e2e2e2"/>
    <g transform="translate(296 148) rotate(-28)" stroke="#f5f5f5" fill="#171717" strokeWidth="2">
      {series(28,i=><rect key={i} x={-251+i*10} y="-146" width="230" height="292" rx="22"
        transform={`skewY(${-35+i*2.5})`}/>)}
    </g>
  </>;
}

const illustrations = [Petal, VectorArt, FolioArt, GlassArt, PunchArt, IndexArt, ...studies];
export const Art = memo(function Art({styleId}) {
  const id = useId();
  const Scene = illustrations[styleId];
  return <svg viewBox="0 0 600 300" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <Scene id={id}/>
  </svg>;
});
