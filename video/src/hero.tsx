import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import type {TechShortProps} from './schema';
import {clamp, damped, mechanical} from './motion';
import {palette} from './palette';

type HeroProps = Pick<TechShortProps, 'category'>;

const lineStyle: React.CSSProperties = {
  fill: 'rgba(16, 42, 61, .44)',
  stroke: palette.cyan,
  strokeWidth: 5,
  vectorEffect: 'non-scaling-stroke',
};

const History = () => (
  <g>
    <rect x="135" y="95" width="430" height="300" rx="32" style={lineStyle} />
    <rect x="185" y="142" width="330" height="190" rx="46" style={{...lineStyle, fill: 'rgba(99,102,241,.18)'}} />
    <path d="M210 430h280l44 74H166z" style={lineStyle} />
    <circle cx="490" cy="365" r="10" style={lineStyle} />
  </g>
);

const Programming = () => (
  <g>
    <path d="M240 125 120 250l120 125M460 125l120 125-120 125" style={{...lineStyle, fill: 'none', strokeWidth: 14}} />
    <path d="m405 80-110 360" style={{...lineStyle, fill: 'none', stroke: palette.indigo, strokeWidth: 10}} />
    {[0, 1, 2].map((row) => <rect key={row} x={255 + row * 35} y={155 + row * 95} width={180 - row * 20} height="16" rx="8" style={{...lineStyle, strokeWidth: 2}} />)}
  </g>
);

const Web = ({design = false}: {design?: boolean}) => (
  <g>
    <rect x="85" y="80" width="530" height="365" rx="25" style={lineStyle} />
    <path d="M85 145h530" style={{...lineStyle, fill: 'none'}} />
    <circle cx="130" cy="113" r="9" style={lineStyle} /><circle cx="163" cy="113" r="9" style={lineStyle} />
    {design ? <><rect x="135" y="195" width="200" height="190" rx="12" style={{...lineStyle, fill: 'rgba(99,102,241,.15)'}}/><rect x="370" y="195" width="190" height="45" rx="8" style={lineStyle}/><rect x="370" y="265" width="145" height="18" rx="7" style={lineStyle}/><rect x="370" y="310" width="175" height="18" rx="7" style={lineStyle}/></> : <><path d="M150 200h150v70H150zm210 0h180v70H360zM150 320h390v62H150z" style={lineStyle}/><path d="M325 175v230" style={{...lineStyle, fill:'none', stroke: palette.indigo}}/></>}
  </g>
);

const AI = () => {
  const nodes = [[350,90],[205,175],[495,175],[130,300],[280,300],[420,300],[570,300],[220,420],[480,420]];
  return <g>{nodes.map(([x1,y1], i) => nodes.slice(i + 1).map(([x2,y2], j) => Math.abs(y2-y1) < 180 && Math.abs(x2-x1) < 260 ? <line key={`${i}-${j}`} x1={x1} y1={y1} x2={x2} y2={y2} style={{...lineStyle, strokeWidth:2, opacity:.55}}/> : null))}{nodes.map(([x,y], i) => <circle key={i} cx={x} cy={y} r={i % 3 === 0 ? 26 : 17} style={{...lineStyle, fill: i % 2 ? 'rgba(99,102,241,.28)' : 'rgba(0,217,255,.16)'}}/>)}</g>;
};

const Fact = () => (
  <g>
    <path d="m350 70 225 130v260L350 590 125 460V200z" style={lineStyle}/>
    <path d="m125 200 225 132 225-132M350 332v258" style={{...lineStyle, fill:'none'}}/>
    <path d="m220 255 130-75 130 75-130 75z" style={{...lineStyle, fill:'rgba(99,102,241,.24)', stroke:palette.indigo}}/>
  </g>
);

export const TechnicalHero: React.FC<HeroProps> = ({category}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const trace = mechanical(frame, 0, 45);
  const fill = mechanical(frame, 24, 72);
  const settle = damped(frame, fps, 45);
  const resolve = interpolate(frame, [286, 315], [0, 1], clamp);
  const rotation = interpolate(frame, [0, 285], [-2, 2], clamp);
  const heroByCategory = {
    TECH_HISTORY: <History/>, PROGRAMMING: <Programming/>, ARTIFICIAL_INTELLIGENCE: <AI/>,
    WEB_DEVELOPMENT: <Web/>, WEB_DESIGN: <Web design/>, TECH_FACTS: <Fact/>,
  };
  return (
    <div style={{position:'absolute', left:90, top:420 + resolve * 200, width:900, height:790, transform:`scale(${.83 + settle * .17 - resolve * .12}) rotate(${rotation}deg)`, opacity:1 - resolve * .2}}>
      <svg viewBox="0 0 700 650" width="100%" height="100%" style={{overflow:'visible'}}>
        <g style={{strokeDasharray:1600, strokeDashoffset:1600 * (1-trace), fillOpacity:fill, opacity:.96}}>{heroByCategory[category]}</g>
        <ellipse cx="350" cy="620" rx="235" ry="18" fill="rgba(0,217,255,.12)" style={{opacity:fill}}/>
      </svg>
    </div>
  );
};
