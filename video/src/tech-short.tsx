import React from 'react';
import {AbsoluteFill, Sequence, staticFile, useCurrentFrame} from 'remotion';
import {Audio} from '@remotion/media';
import type {TechShortProps} from './schema';
import {BlueprintEnvironment} from './grid';
import {TechnicalHero} from './hero';
import {Captions} from './captions';
import {palette} from './palette';
import {mechanical} from './motion';

export const TechShort: React.FC<TechShortProps> = (props) => {
  const frame = useCurrentFrame();
  const intro = mechanical(frame, 0, 14);
  const resolve = mechanical(frame, 300, 325);
  return (
    <AbsoluteFill style={{backgroundColor:palette.void, overflow:'hidden'}}>
      <BlueprintEnvironment/>
      <TechnicalHero category={props.category}/>
      <div style={{position:'absolute', left:54, top:60, display:'flex', alignItems:'center', gap:14, opacity:intro}}>
        <div style={{width:16, height:16, border:`2px solid ${palette.cyan}`, transform:'rotate(45deg)', boxShadow:`0 0 16px ${palette.cyan}`}}/>
        <span style={{color:palette.cyan, fontFamily:'Consolas, monospace', fontSize:25, letterSpacing:5}}>LCL // TECH SHORTS</span>
      </div>
      <div style={{position:'absolute', right:54, top:64, color:palette.muted, fontFamily:'Consolas, monospace', fontSize:19, letterSpacing:3, opacity:intro}}>{props.category.replaceAll('_',' ')}</div>
      <Captions script={props.script} captionCues={props.captionCues}/>
      <Sequence from={300} durationInFrames={60}>
        <div style={{position:'absolute', inset:'190px 0 auto', textAlign:'center', opacity:resolve}}>
          <div style={{fontFamily:'Consolas, monospace', color:palette.cyan, fontSize:24, letterSpacing:8}}>LARSEN CODE LABS</div>
          <div style={{width:180, height:1, margin:'22px auto', background:palette.cyan, boxShadow:`0 0 18px ${palette.cyan}`}}/>
          <div style={{fontFamily:'Arial, sans-serif', color:palette.white, fontWeight:800, fontSize:46, letterSpacing:1}}>TECH SHORTS</div>
        </div>
      </Sequence>
      {props.narrationFile ? <Audio src={staticFile(props.narrationFile)}/> : null}
      <div style={{position:'absolute', inset:0, pointerEvents:'none', boxShadow:'inset 0 0 180px rgba(0,0,0,.7)'}}/>
    </AbsoluteFill>
  );
};
