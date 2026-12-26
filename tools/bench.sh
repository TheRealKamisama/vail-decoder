#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Engine speed and memory: tools/bench.sh [BUILD_DIR] (default build/, made by build.sh).
# Synthesises the cases once into BUILD_DIR/benchdata/ (about 5 minutes of audio each, fixed seeds) and prints, for each,
# the least user CPU time of 3 runs, or of 12 for the short ones, as seconds per hour of audio:
#   idle     one engine fed noise spectra, no FE (an I/Q skimmer's empty slices)
#   noise    one engine and the FE on band noise
#   2 sig    one engine and the FE, two stations (25 and 20 WPM)
#   6 sig    one engine and the FE, six stations 18-32 WPM across the passband
# with the joint decoder (API_FeedBins) and with the older one (API_Feed), and for each the bytes of an idle engine, of a new
# channel, and of an engine that decodes two stations (glibc); then
#   FE       the FE alone
cd "$(dirname "$0")/.." || exit 1
B=${1:-build}
D=$B/benchdata
mkdir -p "$D" || exit 1

QSO="CQ CQ DE DL1ABC DL1ABC K DL1ABC DE W1XYZ W1XYZ GM OM TNX FER CALL UR RST 579 579 NAME IS JOHN JOHN QTH BOSTON \
HW CPY? BK R R TNX JOHN FB RIG IS IC7300 PWR 100W ANT DIPOLE WX SUNNY TEMP 22C HR 73 ES GL SK"

# text that keeps a sender at WPM busy for about 300 s (PARIS: 12 / WPM seconds per character)
text() {
    n=$(($1 * 25)); s=""
    while [ ${#s} -lt "$n" ]; do s="$s $QSO $2"; done
    printf '%s' "$s" | cut -c "2-$n"
}

gen() {
    out=$D/$1.wav; shift
    [ -f "$out" ] || "$B/cwgen" -o "$out" "$@" || exit 1
}

gen noise -t "" -l 300 -n 0 -r 101
gen two -t "$(text 25 A)" -w 25 -f 600 -n 10 -j 0.03 -r 102 -S "880:20:-6:$(text 20 B)"
gen sixa -t "$(text 22 C)" -w 22 -f 420 -n 10 -j 0.03 -r 103 -S "700:28:-3:$(text 28 D)" -S "960:18:-8:$(text 18 E)"
gen sixb -t "$(text 25 F)" -w 25 -f 540 -n 10 -j 0.03 -r 104 -S "830:32:-5:$(text 32 G)" -S "1090:20:-2:$(text 20 H)"

for old in "" "-P"; do
    if [ -z "$old" ]; then echo "joint decoder"; else echo "older decoder"; fi
    printf '%-8s' "idle";  "$B/bench" $old -n 12 -i 3000
    printf '%-8s' "noise"; "$B/bench" $old -n 12 "$D/noise.wav"
    printf '%-8s' "2 sig"; "$B/bench" $old "$D/two.wav"
    printf '%-8s' "6 sig"; "$B/bench" $old "$D/sixa.wav" "$D/sixb.wav"
    "$B/bench" $old -M "$D/two.wav"
done
printf '%-8s' "FE"; "$B/bench" -f "$D/two.wav"
