import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {clamp} from './motion';
import {palette} from './palette';
import type {TechShortProps} from './schema';

const chunks = (script: string) => {
  const words = script.trim().split(/\s+/);
  const output: string[] = [];
  for (let i = 0; i < words.length; i += 5) output.push(words.slice(i, i + 5).join(' '));
  return output;
};

type CaptionCue = TechShortProps['captionCues'][number];

const fallbackCues = (script: string, duration: number): CaptionCue[] => {
  const lines = chunks(script);
  const step = duration / Math.max(lines.length, 1);
  return lines.map((text, index) => ({text, start:index * step, end:(index + 1) * step}));
};

export const Captions: React.FC<Pick<TechShortProps, 'script' | 'captionCues'>> = ({script, captionCues}) => {
  const frame = useCurrentFrame();
  const {durationInFrames, fps} = useVideoConfig();
  const seconds = frame / fps;
  const cues = captionCues.length > 0 ? captionCues : fallbackCues(script, durationInFrames / fps);
  const cue = cues.find((item) => seconds >= item.start && seconds < item.end);
  if (!cue) return null;
  const fade = Math.min(0.14, Math.max(0.06, (cue.end - cue.start) / 5));
  const opacity = interpolate(seconds, [cue.start, cue.start + fade, cue.end - fade, cue.end], [0,1,1,0], clamp);
  return (
    <div style={{position:'absolute', left:72, right:72, bottom:205, minHeight:185, display:'grid', placeItems:'center', textAlign:'center'}}>
      <div style={{fontFamily:'Arial, sans-serif', fontSize:70, fontWeight:800, lineHeight:1.05, letterSpacing:-1.5, color:palette.white, textShadow:`0 4px 0 ${palette.void}, 0 0 25px rgba(0,217,255,.3)`, opacity, transform:`translateY(${(1-opacity)*18}px)`}}>{cue.text.toUpperCase()}</div>
    </div>
  );
};
