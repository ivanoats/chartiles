// Pack the BC trial page, its two archives and MapLibre into one HTML file that opens without a server.
import fs from 'node:fs/promises';
import path from 'node:path';
import {build} from 'vite';
import {rolldown} from 'rolldown';

const root = path.resolve(import.meta.dirname, '..');
const data = path.join(root, 'web/public/charts/bc-trial');
const output = path.resolve(process.argv[2] || path.join(root, 'build/bc-trial.html'));
const manifest = JSON.parse(await fs.readFile(path.join(data, 'manifest.json'), 'utf8'));

const page = await build({root: path.join(root, 'web'), logLevel: 'error', configFile: false, publicDir: false,
  build: {write: false, modulePreload: false, cssCodeSplit: false, rolldownOptions: {input: path.join(root, 'web/bc-trial.html')}}});
const script = page.output.find(f => f.type === 'chunk' && f.isEntry).code;
const style = page.output.filter(f => f.fileName.endsWith('.css')).map(f => f.source).join('\n');
const html = page.output.find(f => f.fileName.endsWith('.html')).source;

const bundle = await rolldown({input: path.join(root, 'node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs')});
const worker = (await bundle.generate({format: 'iife', name: 'maplibreWorker', codeSplitting: false, minify: true})).output[0].code;

const archives = {};
for (const [name, item] of Object.entries(manifest.archives)) {
  archives[name] = (await fs.readFile(path.join(data, item.pmtiles_url))).toString('base64');
}
const safe = text => text.replaceAll('</script', '<\\/script').replaceAll('<!--', '<\\!--');
// MapLibre wraps a worker from another origin in a module import, which a file:// page
// refuses. Every worker here is MapLibre's, so start the packed classic script instead.
const setup = `const trialWorkerUrl = URL.createObjectURL(new Blob([${safe(JSON.stringify(worker))}], {type: 'text/javascript'}));
globalThis.Worker = class extends Worker { constructor() { super(trialWorkerUrl); } };
globalThis.chartilesTrial = (() => {
  const packed = ${JSON.stringify(archives)};
  const bytes = Object.fromEntries(Object.entries(packed).map(([name, text]) => [name, Uint8Array.from(atob(text), c => c.charCodeAt(0)).buffer]));
  return {manifest: ${safe(JSON.stringify(manifest))},
    workerUrl: trialWorkerUrl,
    source: name => ({getKey: () => name, getBytes: async (offset, length) => ({data: bytes[name].slice(offset, offset + length)})})};
})();`;
const body = html.replace(/<script type="module"[^>]*><\/script>/g, '').replace(/<link rel="stylesheet"[^>]*>/g, '')
  .replace('</head>', () => `<style>${style}</style></head>`)
  .replace('</body>', () => `<script>${setup}</script><script type="module">${safe(script)}</script></body>`);
await fs.mkdir(path.dirname(output), {recursive: true});
await fs.writeFile(output, body);
console.log(`${output} ${(Buffer.byteLength(body) / 1048576).toFixed(1)} MiB`);
