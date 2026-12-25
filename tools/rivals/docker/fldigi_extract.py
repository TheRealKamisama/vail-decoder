# SPDX-License-Identifier: GPL-3.0-or-later
# fldigi_extract.py SRC OUT : the receive path of fldigi's CW modem, function by function as it stands
import re, sys
src = open(sys.argv[1] + '/src/cw/cw.cxx', encoding='utf-8', errors='replace').read()
src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)      # a comment holds a brace at the start of a line
out = []
i = src.index('const cw::SOM_TABLE cw::som_table[]'); out.append(src[i:src.index('\n};', i) + 3])
for name in ('normalize', 'find_winner', 'sync_transmit_parameters', 'sync_parameters', 'update_tracking', 'decode_stream', 'rx_FFTprocess',
             'usec_diff', 'handle_event'):
    m = re.search(r'^[^\n/]*\bcw::%s ?\(' % name, src, re.M)
    out.append(src[m.start():src.index('\n}', m.start()) + 2])
open(sys.argv[2], 'w', encoding='utf-8').write('\n\n'.join(out) + '\n')
