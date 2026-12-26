#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run by build.sh in the container: builds STEPS from copies of the sources in /r, with the files in /b, into /out. It goes on after a
# step that fails, and fails itself in the end.
set -u
export CARGO_HOME=/out/cargo CARGO_TERM_PROGRESS_WHEN=never
mkdir -p /out/src /out/c /out/log
get() { rm -rf "/out/src/$1" && cp -r "/r/$1" "/out/src/$1" && cd "/out/src/$1"; }
crate() { local name=$1; shift; get "$name" && rm -f rust-toolchain.toml && CARGO_TARGET_DIR=/out/$name cargo build --release "$@"; }

sherlock() { crate SherlockMorse --locked --bin cwtool; }
morse_rs() { crate morse-rs --locked -p morse-cli -p morse-synth; }     # morse-synth makes its set (tools/rivals/home_make.py)
modern_cw() { crate modern-cw-decoder --locked -p cw-cli; }
manta() { crate manta --locked -p manta-cli; }
cw4i() {                                                       # it has a window only: a small program around its library
    get cw4i && cp /b/cw4i_wav.rs lib/examples/wav.rs && CARGO_TARGET_DIR=/out/cw4i cargo build --release -p cw4i --example wav
}
ggmorse() {
    get ggmorse && g++ -O3 -std=c++17 -Iinclude -Iexamples -o /out/c/ggmorse-from-file src/*.cpp examples/ggmorse-common.cpp \
        examples/ggmorse-from-file/main.cpp
}
multimon() { get multimon-ng && cmake -B b -DCMAKE_BUILD_TYPE=Release && cmake --build b -j3 && cp b/multimon-ng /out/c/; }
morsedec() {
    get libmorsedec && gcc -O3 -std=gnu11 -Iinclude -Isrc -Ithird_party/simde -Ithird_party -o /out/c/morsedec examples/decode.c \
        src/*.c -lfftw3f -lm -lpthread
}
x6x00() { get cw-decoder-lab && cd decoder && sh ./build.sh && cp cwdecode /out/c/; }
csdr() {
    get csdr && cmake -B b -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/out/c/csdr-inst && cmake --build b -j3 && cmake --install b
}
skimmer() {
    local lib=/out/c/csdr-inst/lib
    get csdr-cwskimmer && g++ -O3 -I/out/c/csdr-inst/include -o /out/c/csdr-cwskimmer cw-skimmer.cpp bufmodule.cpp -L$lib \
        -L$lib/x86_64-linux-gnu -Wl,-rpath,$lib -lcsdr++ -lfftw3f
}
fldigi() {                                                     # its CW receiver alone, without the window
    mkdir -p /out/c/fldigi && cd /out/c/fldigi && python3 /b/fldigi_extract.py /r/fldigi/src fldigi_rx.inc &&
        sed -n '/^bool CW_table_changed/,$p' /r/fldigi/src/src/cw/morse.cxx > morse_body.inc && : > config.h &&
        g++ -O2 -w -I. -I/r/fldigi/src/src/include -o /out/c/fldigi-cw /b/fldigi_cw.cpp /r/fldigi/src/src/filters/filters.cxx
}
bad=0
for s in $STEPS; do
    (set -e; "$s") > "/out/log/$s.log" 2>&1
    if [ $? = 0 ]; then echo "$s: built"; else bad=1; echo "$s: FAILED, see log/$s.log"; tail -n 5 "/out/log/$s.log"; fi
done
exit $bad
