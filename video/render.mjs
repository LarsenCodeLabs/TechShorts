import {readFile, mkdir} from 'node:fs/promises';
import path from 'node:path';
import {bundle} from '@remotion/bundler';
import {getCompositions, renderMedia} from '@remotion/renderer';

const [propsPath, outputPath] = process.argv.slice(2);
if (!propsPath || !outputPath) {
  process.stderr.write('Usage: node video/render.mjs <props.json> <output.mp4>\n');
  process.exit(2);
}

const inputProps = JSON.parse(await readFile(path.resolve(propsPath), 'utf8'));
const entryPoint = path.resolve('video/src/index.ts');
const serveUrl = await bundle({entryPoint, onProgress: () => undefined});
const compositions = await getCompositions(serveUrl, {inputProps});
const composition = compositions.find((item) => item.id === 'TechShort');
if (!composition) throw new Error('TechShort composition is not registered.');
await mkdir(path.dirname(path.resolve(outputPath)), {recursive: true});
let lastProgress = -1;
await renderMedia({
  composition,
  serveUrl,
  codec: 'h264',
  audioCodec: 'aac',
  pixelFormat: 'yuv420p',
  outputLocation: path.resolve(outputPath),
  inputProps,
  crf: 20,
  x264Preset: 'veryfast',
  concurrency: 4,
  enforceAudioTrack: true,
  timeoutInMilliseconds: 120000,
  onProgress: ({progress}) => {
    const percent = Math.floor(progress * 10) * 10;
    if (percent !== lastProgress) {
      process.stdout.write(`Render ${Math.min(percent, 100)}%\n`);
      lastProgress = percent;
    }
  },
});
