// SPDX-License-Identifier: GPL-3.0-or-later
// MorseDecode on a list of WAV files, fed as its own benchmark feeds it: 20 ms blocks, a snapshot every 120 ms, defaults. A file
// on which it fails gets an error instead of a text.
import { createInterface } from "node:readline";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const { CWDecoder } = await import(pathToFileURL(process.argv[2]));

function readWav(path) {
  const b = readFileSync(path);
  let at = 12, rate = 8000, channels = 1, data = null;
  while (at + 8 <= b.length) {
    const id = b.toString("latin1", at, at + 4), size = b.readUInt32LE(at + 4);
    if (id === "fmt ") { channels = b.readUInt16LE(at + 10); rate = b.readUInt32LE(at + 12); }
    if (id === "data") { data = b.subarray(at + 8, Math.min(b.length, at + 8 + size)); break; }
    at += 8 + size + (size & 1);
  }
  const n = Math.floor(data.length / 2 / channels);
  return { rate, samples: Float32Array.from({ length: n }, (_, i) => data.readInt16LE(2 * i * channels) / 32768) };
}

function decode(wav) {
  const { rate, samples } = readWav(wav);
  const decoder = new CWDecoder(rate), block = Math.round(rate * 0.02);
  for (let i = 0; i < samples.length; i += block) {
    decoder.push(samples.subarray(i, i + block));
    if (i % (block * 6) === 0) decoder.snapshot();
  }
  return decoder.finish().text;
}

for await (const line of createInterface({ input: process.stdin, crlfDelay: Infinity })) {
  if (!line.trim()) continue;
  const { id, wav } = JSON.parse(line);
  let answer;
  try {
    answer = { text: decode(wav) };
  } catch (e) {
    answer = { error: String(e) };
  }
  console.log(JSON.stringify({ id, ...answer }));
}
