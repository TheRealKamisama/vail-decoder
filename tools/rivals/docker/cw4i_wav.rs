// SPDX-License-Identifier: GPL-3.0-or-later
// prints the committed text of every track of a WAV, one "id: text" line each (tools/rivals/worker_exe.py)
use cw4i::{Decoder, Event};
use std::collections::BTreeMap;
fn main() {
    let mut r = hound::WavReader::open(std::env::args().nth(1).expect("wav")).unwrap();
    let rate = r.spec().sample_rate;
    let x: Vec<f32> = r.samples::<i16>().map(|s| s.unwrap() as f32 / 32768.0).collect();
    let mut d = Decoder::new(rate);
    let mut ev = Vec::new();
    for b in x.chunks((rate / 10) as usize) { ev.extend(d.push(b)); }
    ev.extend(d.flush());
    let mut t: BTreeMap<u32, String> = BTreeMap::new();
    for e in ev { if let Event::Commit { track, text, .. } = e { t.entry(track).or_default().push_str(&text); } }
    for (k, v) in t { println!("{}: {}", k, v.replace('\n', " ")); }
}
