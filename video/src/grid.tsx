import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {clamp} from './motion';
import {palette} from './palette';

export const BlueprintEnvironment: React.FC = () => {
  const frame = useCurrentFrame();
  const push = interpolate(frame, [0, 359], [1, 1.05], clamp);
  return (
    <AbsoluteFill
      style={{
        overflow: 'hidden',
        background: `radial-gradient(circle at 22% 9%, rgba(0,217,255,.14), transparent 31%), radial-gradient(circle at 70% 57%, rgba(99,102,241,.08), transparent 35%), linear-gradient(180deg, ${palette.navy}, ${palette.void})`,
      }}
    >
      <div
        style={{
          position: 'absolute',
          inset: '54% -28% -42%',
          transform: `perspective(580px) rotateX(67deg) scale(${push})`,
          transformOrigin: '50% 0%',
          backgroundImage: `linear-gradient(${palette.cyanDim} 2px, transparent 2px), linear-gradient(90deg, ${palette.cyanDim} 2px, transparent 2px)`,
          backgroundSize: '68px 68px',
          maskImage: 'linear-gradient(to bottom, transparent, black 17%, black 66%, transparent)',
          boxShadow: `0 -3px 45px rgba(0,217,255,.12)`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          inset: 0,
          opacity: 0.15,
          backgroundImage: 'repeating-linear-gradient(0deg, transparent 0, transparent 5px, rgba(255,255,255,.035) 6px)',
          mixBlendMode: 'screen',
        }}
      />
    </AbsoluteFill>
  );
};
