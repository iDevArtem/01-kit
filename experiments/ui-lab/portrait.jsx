export function Avatar({i}) {
  const [bg, skin, hair, shirt] = [
    ['#f3b9d4','#ffd5ab','#382732','#bd4089'], ['#b7dfef','#be734a','#2c1c21','#365daf'],
    ['#ffe194','#ffd4ad','#ae5328','#e28535'], ['#a8dfc9','#ac603e','#261923','#129979'],
    ['#beb4f4','#f9c29b','#644538','#6752bc']
  ][i];
  return <svg className="avatar" aria-hidden="true" viewBox="0 0 48 48">
    <rect width="48" height="48" fill={bg}/>
    <path d={i%2 ? 'M10 21Q7 4 23 5Q40 2 38 23Z' : 'M7 38Q4 4 22 5T41 38Z'} fill={hair}/>
    <ellipse cx="24" cy="49" rx="20" ry="14" fill={shirt}/>
    <path d="M20 29h8v9q-4 5-8 0Z" fill={skin}/><ellipse cx="24" cy="22" rx="12" ry="13" fill={skin}/>
    <path d={i%2 ? 'M10 21Q8 3 26 6Q43 6 36 21L31 14Q17 20 13 16Z' : 'M11 20Q10 6 24 6T37 20L28 12Q25 18 11 20'} fill={hair}/>
    <g fill="#332324"><circle cx="19" cy="22" r="1.4"/><circle cx="29" cy="22" r="1.4"/></g>
    <path d="M21 28q3 3 6 0" fill="none" stroke="#873b38" strokeWidth="1.5" strokeLinecap="round"/>
  </svg>;
}
