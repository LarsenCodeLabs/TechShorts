import React from 'react';
import {Composition} from 'remotion';
import {TechShort} from './tech-short';
import {techShortPropsSchema} from './schema';

export const TechShortsRoot: React.FC = () => (
  <Composition
    id="TechShort"
    component={TechShort}
    durationInFrames={360}
    fps={30}
    width={1080}
    height={1920}
    schema={techShortPropsSchema}
    defaultProps={{
      jobId: 'preview',
      topic: 'The first website was built to explain the web itself',
      category: 'TECH_HISTORY',
      hook: 'The first website explained itself.',
      script: 'The first website explained the World Wide Web itself. Tim Berners-Lee published it at CERN, giving visitors instructions for creating pages and finding information online.',
      captionCues: [],
      narrationFile: '',
      durationSeconds: 12,
    }}
  />
);
