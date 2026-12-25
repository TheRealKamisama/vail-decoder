// SPDX-License-Identifier: GPL-3.0-or-later
// The part of home.py for the generator inside MorseDecode's accuracy test: node home.mjs SOURCE OUT
import {readFileSync, writeFileSync, mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const [source, out] = process.argv.slice(2);
const file = `${source}/tests/accuracy.mjs`;
const text = readFileSync(file, 'utf8');
const end = text.indexOf('const args = process.argv.slice(2);');       // the tests themselves begin there
if (end < 0) throw new Error('the accuracy test has changed');
const body = text.slice(0, end).replace("'../morse_decode/core/decoder.mjs'",
  JSON.stringify(pathToFileURL(`${source}/morse_decode/core/decoder.mjs`).href)) + '\nexport {cases, messages, freshMessages, synth};';
mkdirSync('/tmp/h', {recursive: true});
writeFileSync('/tmp/h/generator.mjs', body);
const {cases, messages, freshMessages, synth} = await import('/tmp/h/generator.mjs');

function wav(path, samples, rate) {
  let top = 0;
  for (const v of samples) top = Math.max(top, Math.abs(v));
  const gain = top > 0.98 ? 0.98 / top : 1, b = Buffer.alloc(44 + 2 * samples.length);
  b.write('RIFF', 0); b.writeUInt32LE(36 + 2 * samples.length, 4); b.write('WAVEfmt ', 8); b.writeUInt32LE(16, 16);
  b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22); b.writeUInt32LE(rate, 24); b.writeUInt32LE(2 * rate, 28);
  b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write('data', 36); b.writeUInt32LE(2 * samples.length, 40);
  samples.forEach((v, i) => b.writeInt16LE(Math.round(v * gain * 32767), 44 + 2 * i));
  writeFileSync(path, b);
}

function save(part, sets) {
  const rows = [];
  mkdirSync(`${out}/morsedecode-${part}`, {recursive: true});
  for (const [selected, firstSeed] of sets)
    for (const [label, options, generate = synth] of cases)
      selected.forEach((message, i) => {
        const {samples, rate, reference} = generate(message, options, firstSeed + i * 81);
        if (!reference) return;                                         // idle noise has no text to score
        const n = String(rows.length).padStart(4, '0');
        wav(`${out}/morsedecode-${part}/${n}.wav`, samples, rate);
        rows.push(JSON.stringify({id: `${label}_${n}`, wav: `morsedecode-${part}/${n}.wav`, text: reference, cond: label}));
      });
  writeFileSync(`${out}/morsedecode-${part}.jsonl`, rows.join('\n') + '\n');
}
save('dev', [[messages.slice(0, 4), 47]]);
save('test', [[messages.slice(4), 7121], [freshMessages, 87211]]);
