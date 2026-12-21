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

// SHA256SUMS from the tile57 v0.4.0 release, selected by Node's host target.
const releases = {
  'darwin-arm64': '1eccb3f3087965a26d76fcde858112605086e9adf1a4b3c8bae278487da91f29',
  'darwin-x64': '4b95a701c87afac350ce08e4fedae10ed1d98b54dee938d13a5a718051813ea6',
  'linux-arm64': '65577ae5d5f0bf8e101f37e6d380d9404306e925d76167ec30141a960b9b0df3',
  'linux-x64': 'a633c63be078c077aa605e1fd2ee8b273078491b8fbbe963e7bbd508262ad98a'
};

export function checkInputs(read = readFileSync) {
  const bytes = read('build/US5SEAGK.zip');
  if (hash(bytes) !== fixture.input.sha256) {
    throw new Error('Wrong NOAA ZIP. Expected SHA-256 ' + fixture.input.sha256);
  }
  const target = process.platform + '-' + process.arch;
  const digest = releases[target];
  if (!digest) throw new Error('Unsupported tile57 target: ' + target);
  const archive = read('build/tile57-sdk.tar.gz');
  if (hash(archive) !== digest) {
    throw new Error('Wrong tile57 0.4.0 SDK for ' + target + '. Expected SHA-256 ' + digest);
  }
  return {bytes, archive};
}

function extract({bytes, archive}) {
  mkdirSync('build', {recursive: true});
  const cwd = mkdtempSync(resolve('build/shilshole-tile57-'));
  console.error('Run directory:', cwd);
  const read = name => readFileSync(join(cwd, name), 'utf8');
  const write = (name, data) => writeFileSync(join(cwd, name), data);
  // Keep stdout reserved for the verifier's JSON.
  const command = (bin, args) => execFileSync(bin, args, {cwd, stdio: ['ignore', 2, 2]});
  write('US5SEAGK.zip', bytes);
  write('sdk.tar.gz', archive);
  mkdirSync(join(cwd, 'sdk'));
  command('tar', ['-xzf', 'sdk.tar.gz', '-C', 'sdk', '--strip-components=1']);
  command('cc', ['-std=c11', '-Wall', '-Wextra', '-I', 'sdk/include',
    script('extract.c'), 'sdk/lib/libtile57.a', '-lm', '-o', 'extract']);
  command('unzip', ['-q', 'US5SEAGK.zip']);
  command('./sdk/bin/tile57', ['bake', 'US5SEAGK.zip', '-o', 'bake']);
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

if (import.meta.main) {
  if (process.argv.length !== 2) throw new Error('Use npm run --silent verify:tile57 without arguments');
  const run = extract(checkInputs());
  verify(await decode(run), run.write);
}
