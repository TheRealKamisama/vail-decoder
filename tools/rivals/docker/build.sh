#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Makes the images and programs with which tools/rivals/adapters.py runs other CW decoders:
#   tools/rivals/docker/build.sh RIVALS [OUT]
# OUT is RIVALS/_build, where the adapters look for the programs, if it is not given. RIVALS holds what is not in this
# repository:
#   - clones of the decoders at the commits in docs/versus.md, each under the name of its repository, and for csdr-cwskimmer also
#     of luarvique/csdr (2684a5c);
#   - fldigi/src: Debian's source of fldigi 4.2 (deb.debian.org/debian/pool/main/f/fldigi), unpacked;
#   - dl/cwformer-v5/x: cwformer-field-greedy-standalone.zip from release v0.5.0 of CWformer, unpacked;
#   - dl/morseformer: rnnt_phase11b.pt and lm_amateur_3gram.pkl from huggingface.co/sderhy/morseformer;
#   - dl/deepfist: the files of DeepFist's release exp27_bt-champion;
#   - dl/modern-cw: models/v7/modern-cw-model-v7.zip of modern-cw-decoder, unpacked.
# Their sources are mounted read-only. Only the images and the Rust programs need the network, for their packages.
set -e
here=$(cd "$(dirname "$0")" && pwd)
rivals=$(cd "$1" && pwd)
mkdir -p "${2:-$rivals/_build}"
out=$(cd "${2:-$rivals/_build}" && pwd)
docker build -q -t cw-rivals -f "$here/python.Dockerfile" "$here"
docker build -q -t cw-rivals-exe -f "$here/exe.Dockerfile" "$here"
run() {
    docker run --rm "$@" --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$rivals:/r:ro" -v "$here:/b:ro" -v "$out:/out" cw-rivals-exe bash /b/inside.sh
}
bad=0
run -e STEPS="sherlock morse_rs modern_cw manta cw4i" || bad=1
run -e STEPS="ggmorse multimon morsedec x6x00 csdr skimmer fldigi" --network none || bad=1
[ $bad = 0 ] || { echo "not everything was built" >&2; exit 1; }
