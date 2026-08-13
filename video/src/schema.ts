import {z} from 'zod';

export const techShortPropsSchema = z.object({
  jobId: z.string(),
  topic: z.string(),
  category: z.enum([
    'TECH_HISTORY',
    'PROGRAMMING',
    'ARTIFICIAL_INTELLIGENCE',
    'WEB_DEVELOPMENT',
    'WEB_DESIGN',
    'TECH_FACTS',
  ]),
  hook: z.string(),
  script: z.string(),
  captionCues: z.array(z.object({
    text: z.string(),
    start: z.number().min(0),
    end: z.number().positive(),
  })).default([]),
  narrationFile: z.string(),
  durationSeconds: z.number().min(10).max(20).default(12),
});

export type TechShortProps = z.infer<typeof techShortPropsSchema>;
