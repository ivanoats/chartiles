import {execFileSync, spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdirSync, mkdtempSync, readFileSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {PMTiles} from 'pmtiles';
import {fixture} from '../shilshole-observations.mjs';
import {observeTile57} from './observations.mjs';

const script = name => fileURLToPath(new URL(name, import.meta.url));
const hash = data => createHash('sha256').update(data).digest('hex');

function checkInputs(zip, sdk) {
  const bytes = readFileSync(zip);
  if (hash(bytes) !== fixture.input.sha256) {
    throw new Error('Wrong NOAA ZIP. Expected SHA-256 ' + fixture.input.sha256);
  }
  const cli = join(sdk, 'bin/tile57');
  const version = spawnSync(cli, ['--version'], {encoding: 'utf8'});
  if (version.error) throw version.error;
  if (version.status !== 0 || (version.stdout + version.stderr).trim() !== 'tile57 0.4.0') {
    throw new Error('Expected the tile57 0.4.0 release SDK');
  }

  return {cli, bytes};
}

function extract(sdk, cli, bytes) {
  mkdirSync('build', {recursive: true});
  const cwd = mkdtempSync(resolve('build/shilshole-tile57-'));
  console.error('Run directory:', cwd);
  const read = name => readFileSync(join(cwd, name), 'utf8');
  const write = (name, data) => writeFileSync(join(cwd, name), data);
  // Keep stdout reserved for the verifier's JSON.
  const command = (bin, args) => execFileSync(bin, args, {cwd, stdio: ['ignore', 2, 2]});
  write('US5SEAGK.zip', bytes);
  command('cc', ['-std=c11', '-Wall', '-Wextra', '-I', join(sdk, 'include'),
    script('extract.c'), join(sdk, 'lib/libtile57.a'), '-o', 'extract']);
  command('unzip', ['-q', 'US5SEAGK.zip']);
  command(cli, ['bake', 'US5SEAGK.zip', '-o', 'bake']);
  const input = fixture.probes.filter(p => p.inspection).map(p => [p.id, ...p.xy].join(' ')).join('\n');
  const raw = execFileSync('./extract', {cwd, input, encoding: 'utf8'});
  write('picks.jsonl', raw);
  const picks = raw.trim().split('\n').filter(Boolean).map(line => JSON.parse(line));
  const inventory = JSON.parse(read('inventory.json'));
  const [cell] = inventory;
  if (inventory.length !== 1 || cell.name !== fixture.input.cell
      || Number(cell.edition) !== fixture.input.edition || Number(cell.update) !== fixture.input.update) {
    throw new Error('Unexpected tile57 inventory');
  }

  return {cwd, write, command, picks, source: JSON.parse(read('source.json')).features};
}

async function decode({cwd, command, picks, source}) {
  // MLT 1.3.0 uses extensionless ESM imports. Bundle only the decoder for Node.
  const mlt = JSON.parse(readFileSync(script('../../node_modules/@maplibre/mlt/package.json')));
  command(script('../../node_modules/.bin/rolldown'),
    [fileURLToPath(import.meta.resolve('@maplibre/mlt')), '-f', 'esm', '-o', 'mlt.mjs']);
  const {decodeTile} = await import(pathToFileURL(join(cwd, 'mlt.mjs')));
  const data = readFileSync(join(cwd, 'bake/US5SEAGK/US5SEAGK.pmtiles'));
  const outputSha256 = hash(data);
  const archive = new PMTiles({
    getKey: () => outputSha256,
    getBytes: async (offset, length) => ({
      data: Uint8Array.from(data.subarray(offset, offset + length)).buffer
    })
  });
  const readTile = async (x, y) => {
    const tile = await archive.getZxy(fixture.zoom, x, y);
    return tile ? decodeTile(new Uint8Array(tile.data)) : [];
  };
  const tools = {tile57: '0.4.0', mlt: mlt.version};
  const observations = await observeTile57(source, picks, readTile);
  return {...observations, outputSha256, tools};
}

function verify(observations, write) {
  const json = JSON.stringify(observations, null, 2);
  write('observations.json', json);
  const report = spawnSync(process.execPath, [script('../verify-shilshole.mjs'), '--tile57'],
    {input: json, stdio: ['pipe', 'pipe', 'inherit']});
  if (report.error) throw report.error;
  if (!report.stdout.length) throw new Error('Verifier produced no report');
  write('report.json', report.stdout);
  process.stdout.write(report.stdout);
  process.exitCode = report.status ?? 1;
}

if (process.argv.length !== 4) {
  console.error('Usage: npm run --silent verify:tile57 -- US5SEAGK.zip path/to/tile57-sdk');
  process.exitCode = 2;
} else {
  const sdk = resolve(process.argv[3]);
  const {cli, bytes} = checkInputs(resolve(process.argv[2]), sdk);
  const run = extract(sdk, cli, bytes);
  verify(await decode(run), run.write);
}
