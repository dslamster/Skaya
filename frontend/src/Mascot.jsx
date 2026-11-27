import React, {useEffect, useId, useRef} from 'react';

export default function Mascot({className = '', gesture = '', gestureTick = 0}) {
  const uid = useId().replaceAll(':', '');
  const element = useRef(null);
  useEffect(() => {
    const part = element.current?.querySelector(gesture === 'wave' ? '.mascot-wave' : '.mascot-eye-right');
    part?.getAnimations().forEach(animation => {animation.cancel(); animation.play();});
  }, [gesture, gestureTick]);
  return <svg ref={element} className={`mascot ${className} gesture-${gesture}`} viewBox="0 0 180 190" fill="none" aria-hidden="true">
    <defs>
      <linearGradient id={`${uid}-body`} x1="40" y1="20" x2="140" y2="160" gradientUnits="userSpaceOnUse"><stop stopColor="#C7F99B"/><stop offset=".45" stopColor="#75D541"/><stop offset="1" stopColor="#329225"/></linearGradient>
      <linearGradient id={`${uid}-face`} x1="50" y1="60" x2="130" y2="130" gradientUnits="userSpaceOnUse"><stop stopColor="#203D33"/><stop offset="1" stopColor="#11251E"/></linearGradient>
      <radialGradient id={`${uid}-shine`}><stop stopColor="white" stopOpacity=".8"/><stop offset="1" stopColor="white" stopOpacity="0"/></radialGradient>
    </defs>
    <ellipse cx="88" cy="174" rx="44" ry="8" fill="#1C5422" opacity=".14"/>
    <g className="mascot-float">
      <path d="M87 39C83 22 94 12 109 11C106 25 100 35 87 39Z" fill="#5BBB24"/>
      <path d="M87 39C79 28 68 24 58 28C61 39 71 43 87 39Z" fill="#ACED7A"/>
      <path d="M47 109C28 104 22 114 26 127C29 137 38 139 49 131" fill={`url(#${uid}-body)`} stroke="#4BAC31" strokeWidth="2"/>
      <g className="mascot-wave"><path d="M135 108C148 109 158 99 160 88C163 76 169 77 169 87C169 105 162 125 140 130" fill={`url(#${uid}-body)`} stroke="#4BAC31" strokeWidth="2"/></g>
      <path d="M57 147L53 157C49 168 70 171 78 159L82 151M102 151L108 162C116 174 135 164 125 155L119 147" fill="#4BAD31"/>
      <path d="M89 35C122 35 144 57 145 94L143 122C141 145 120 158 89 158C57 158 36 144 35 121L34 94C34 58 56 35 89 35Z" fill={`url(#${uid}-body)`}/>
      <ellipse cx="70" cy="57" rx="32" ry="19" fill={`url(#${uid}-shine)`} opacity=".5"/>
      <rect x="45" y="65" width="88" height="69" rx="30" fill={`url(#${uid}-face)`} stroke="#D7FFB8" strokeOpacity=".65" strokeWidth="2"/>
      <g className="mascot-eyes" stroke="#D6FFA8" strokeWidth="6" strokeLinecap="round"><path className="mascot-eye-left" d="M62 94C65 85 72 85 75 94"/><path className="mascot-eye-right" d="M103 94C106 85 113 85 116 94"/></g>
      <path d="M77 109C81 120 97 120 101 109H77Z" fill="#D6FFA8"/>
      <ellipse cx="60" cy="107" rx="5" ry="3" fill="#78CBA0" opacity=".5"/><ellipse cx="118" cy="107" rx="5" ry="3" fill="#78CBA0" opacity=".5"/>
      <path d="M50 59C63 43 83 40 103 44" stroke="white" strokeOpacity=".35" strokeWidth="3" strokeLinecap="round"/>
    </g>
  </svg>;
}
