import { Check } from 'lucide-react';
import { DropdownMenu, SegmentedControl } from '@zeroone-delivery/ui';

// Short lists stay visible. Longer lists use the kit's keyboard-accessible menu.
export function SilkChoice({label,options,value,onChange,placeholder,disabled=false}) {
  if (options.length <= 5) {
    return <SegmentedControl className="silk-choice" layout="wrap" hideLabel label={label}
      options={options.map(([value,text,short])=>({
        value, label:short ? <span title={text}><span aria-hidden="true">{short}</span><span className="sr-only">{text}</span></span> : text,
      }))} value={value} onValueChange={onChange} disabled={disabled}/>;
  }
  const current = options.find(([key])=>key===value);
  return <div className="silk-menu" role="group" aria-label={label} data-empty={!current}>
    <DropdownMenu label={current?.[1] ?? placeholder} disabled={disabled} onSelect={onChange}
      items={options.map(([key,text])=>({value:key,label:text,icon:key===value?<Check/>:null}))}/>
  </div>;
}
