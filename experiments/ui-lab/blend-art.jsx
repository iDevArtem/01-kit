const repeat = (n, draw) => Array.from({length:n}, (_,i)=>draw(i));

export function BlendMark({styleId}) {
  switch (styleId) {
    case 6: return repeat(4,i=><rect key={i} width="30" height="6" rx="3"
      x={i%2?-18:-12} y={i*9-17} transform="rotate(-19)"/>);
    case 7: return repeat(6,i=><path key={i} transform={`rotate(${i*60})`}
      d="M1 -3 Q-8 -11 -1 -20 Q2 -23 5 -17 Q10 -8 1 -3"/>);
    case 8: return <path fillRule="evenodd" d="M0 -21C-3 -16 -17 -6 -17 4a17 17 0 0 0 34 0C17 -6 3 -16 0 -21ZM-8 1A9 9 0 0 0 3 13C-5 14 -12 6 -8 1Z"/>;
    case 9: return repeat(4,i=><path key={i} transform={`rotate(${90*i})`}
      d="M0 0 Q-21 0 -20 -14 Q-19 -22 -9 -17 Q-2 -13 0 0"/>);
  }
}

function Gradient({id,colors,vertical=false}) {
  return <linearGradient id={id} x1="0" y1="0" x2={vertical?0:1} y2="1">
    {colors.map((color,i)=><stop key={i} offset={i/(colors.length-1)} stopColor={color}/>)}
  </linearGradient>;
}

function Mist({id}) {
  return <>
    <defs>
      <Gradient id={id} colors={['#afc0dc','#edf4ff','#c9d9ed']}/>
      <Gradient id={id+'wave'} colors={['#505b7b','#a2b6d4','#dde7f8','#7c94bf','#364667']}/>
    </defs>
    <path fill={`url(#${id})`} d="M0 0H600V300H0Z"/>
    <circle cx="408" cy="92" r="49" fill="#fdfdfb"/>
    {repeat(32,i=><path key={i} fill={`url(#${id}wave)`} stroke="#f6f9ff" strokeOpacity=".66"
      d={`M-5 ${110+i*4} Q${130-i*4} ${-66+i*10} ${270+i*3} ${118+i*4} T610 ${50+i*7}V320H-5Z`}/>)}
    {repeat(24,i=><path key={i} fill={`url(#${id}wave)`} stroke="#eef7ff" strokeOpacity=".67"
      d={`M-5 ${228+i*6} C260 305 ${404+i*7} ${-20+i*4} 605 ${140+i*7}V320H-5Z`}/>)}
  </>;
}

function Iris({id}) {
  return <>
    <defs>
      <Gradient id={id} colors={['#d3d5fb','#f4efff','#d3c5ff']}/>
      <Gradient id={id+'fold'} colors={['#483aa6','#8175de','#c4bfff','#f5f2ff','#a18cea','#5747ba']}/>
      <Gradient id={id+'tip'} colors={['#fffefe','#cdd2ff','#a593fd','#6d61c5']}/>
    </defs>
    <rect width="600" height="300" fill={`url(#${id})`}/>
    <g transform="translate(318 152) rotate(-18) scale(1.15 1)">
      {repeat(18,i=><g key={i} transform={`rotate(${20*i})`}>
        <path d="M-20 -42 C-49 -96 -18 -204 71 -197 Q7 -159 1 -52Z"
          fill={`url(#${id}fold)`} stroke="white" strokeOpacity=".46"/>
        <path d="M-20 -42 Q-25 -152 71 -197 C0 -145 41 -65 -20 -42" fill={`url(#${id}tip)`}/>
      </g>)}
    </g>
  </>;
}

function Dew({id}) {
  return <>
    <defs>
      <Gradient id={id} colors={['#bdede0','#e0faf4','#80c9b4']}/>
      <Gradient id={id+'leaf'} colors={['#277870','#4caa9f','#bdfbef','#ebfcdd','#88d5b4','#28756a']}/>
      <radialGradient id={id+'drop'} cx=".35" cy=".23" r=".8">
        <stop stopColor="white"/><stop offset=".25" stopColor="#c5f5e680"/>
        <stop offset=".7" stopColor="#4caaa6a1"/><stop offset=".9" stopColor="#ddffe6"/><stop offset="1" stopColor="#4d9d86"/>
      </radialGradient>
    </defs>
    <path fill={`url(#${id})`} d="M0 0H600V300H0Z"/>
    <g transform="translate(306 165) rotate(-28)">
      {repeat(20,i=><ellipse key={i} cx={i*16-152} cy={Math.cos(i*.33)*28}
        rx={64+Math.sin(.22*i)*18} ry={88+Math.sin(.19*i)*39}
        fill={`url(#${id}leaf)`} transform={`rotate(${i*3-40} ${i*16-152} 0)`}
        stroke="#fff" strokeOpacity=".66" fillOpacity=".86"/>)}
    </g>
    {[[117,120,32],[149,75,11],[487,209,41],[435,235,10]].map(([x,y,r])=>
      <circle key={x} cx={x} cy={y} r={r} fill={`url(#${id}drop)`} stroke="#fff" strokeOpacity=".55"/>)}
  </>;
}

function Silk({id}) {
  return <>
    <defs>
      <Gradient id={id} colors={['#ffdcce','#ffeeeb','#edbfe4']}/>
      <Gradient id={id+'ribbon'} vertical colors={['#fff3e5','#ffccb9','#f3aacc','#9b5998','#ffbad6','#fff6dc']}/>
    </defs>
    <path fill={`url(#${id})`} d="M0 0H600V300H0Z"/>
    <g transform="translate(302 147) rotate(-26)">
      {repeat(52,i=><rect key={i} x={-270+7*i} y="-120" width="180" height="246" rx="85"
        transform={`rotate(${68*Math.sin(i*.113)} ${-180+7*i} 0)`}
        stroke="white" strokeWidth="1.2" strokeOpacity=".58" fill={`url(#${id}ribbon)`}/>)}
    </g>
  </>;
}

export const studies = [Mist,Iris,Dew,Silk];
