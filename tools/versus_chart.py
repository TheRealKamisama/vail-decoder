#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The README's chart: errors against SNR, vail and the other decoders, for light and dark pages.

  tools/versus_chart.py            # docs/versus.md -> docs/versus-snr.svg, docs/versus-snr-dark.svg

The numbers are those of the table "The synthetic set by SNR" in docs/versus.md, so chart and table cannot differ."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
NAMES = {"vail": "vail", "old vail": "vail's older decoder"}
SKIMMER = "CW Skimmer 2.1"
W, H, LEFT, RIGHT, TOP, BOTTOM = 860, 440, 56, 668, 78, 384
YMAX, LABEL_STEP, LABEL_X = 112, 16, 700
MODES = {"": dict(bg="#ffffff", ink="#191919", ink2="#666666", grid="#e7e7e7", axis="#c2c2c2",
                  other="#b0b0b0", vail="#257de0", skimmer="#b34c09"),
         "-dark": dict(bg="#191919", ink="#efefef", ink2="#9c9c9c", grid="#303030", axis="#474747",
                       other="#6b6b6b", vail="#338ced", skimmer="#ffac63")}


def table():
    """the SNRs, and {decoder: CER at each}"""
    text = open(os.path.join(DOCS, "versus.md"), encoding="utf-8").read().split("### The synthetic set by SNR", 1)[1]
    rows = [[c.strip(" *") for c in line.strip("|").split("|")] for line in re.findall(r"^\|.*\|$", text.split("###", 1)[0], re.M)]
    return [float(v.replace("−", "-")) for v in rows[0][1:]], {r[0]: [float(v) for v in r[1:]] for r in rows[2:]}


def spread(ys):
    """label heights near ys, in their order, LABEL_STEP apart or more"""
    out = []
    for y in ys:
        group = [y, 1]
        while out and out[-1][0] + (out[-1][1] + group[1]) / 2 * LABEL_STEP > group[0]:
            y0, n = out.pop()
            group = [(y0 * n + group[0] * group[1]) / (n + group[1]), n + group[1]]
        out.append(group)
    return [y + (k - (n - 1) / 2) * LABEL_STEP for y, n in out for k in range(n)]


def chart(snrs, cers, c):
    def x(snr):
        return LEFT + (snrs[0] - snr) / (snrs[0] - snrs[-1]) * (RIGHT - LEFT)

    def y(cer):
        return BOTTOM - cer / YMAX * (BOTTOM - TOP)

    def text(px, py, s, size=13, fill="ink2", more=""):
        return f'<text x="{px:.1f}" y="{py:.1f}" font-size="{size}" fill="{c[fill]}"{more}>{s}</text>'
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
           'font-family="system-ui, -apple-system, \'Segoe UI\', sans-serif">',
           f"<title>Errors per 100 characters against SNR, vail and {len(cers) - 1} other decoders</title>",
           f'<rect width="{W}" height="{H}" rx="6" fill="{c["bg"]}"/>',
           text(LEFT - 32, 30, "Errors per 100 characters as the signal gets weaker", 17, "ink", ' font-weight="600"'),
           text(LEFT - 32, 51, "Synthetic test half: 576 recordings, 14 to 36 WPM, with fading, noise, drift, uneven hands, other stations")]
    for v in (0, 25, 50, 75, 100):
        out.append(f'<path d="M{LEFT} {y(v):.1f}H{RIGHT}" stroke="{c["grid" if v else "axis"]}"/>')
        out.append(text(LEFT - 8, y(v) + 4.5, v, 12, "ink2", ' text-anchor="end"'))
    for s in snrs:
        out.append(text(x(s), BOTTOM + 19, f"{s:g}".replace("-", "−"), 12, "ink2", ' text-anchor="middle"'))
    out.append(text((LEFT + RIGHT) / 2, BOTTOM + 40, "SNR in 2500 Hz, dB", 12, "ink2", ' text-anchor="middle"'))
    order = sorted(cers, key=lambda d: -cers[d][-1])
    labels = zip(order, spread([y(cers[d][-1]) for d in order]))
    # Draw both highlighted lines above the others. Dashes distinguish the recorder input.
    highlights = {"vail": ("vail", 3, "ink"), SKIMMER: ("skimmer", 2.5, "skimmer")}
    for d, ly in sorted(labels, key=lambda p: p[0] in highlights):
        line, width, label = highlights.get(d, ("other", 1.5, "ink2"))
        color, end = c[line], y(cers[d][-1])
        dash = ' stroke-dasharray="7 5"' if d == SKIMMER else ""
        path = "L".join(f"{x(s):.1f} {y(v):.1f}" for s, v in zip(snrs, cers[d]))
        out.append(f'<path d="M{path}" fill="none" stroke="{color}" stroke-width="{width}"{dash} stroke-linejoin="round" '
                   'stroke-linecap="round"/>')
        if d == "vail":
            out += [f'<circle cx="{x(s):.1f}" cy="{y(v):.1f}" r="4.5" fill="{color}" stroke="{c["bg"]}" stroke-width="2"/>'
                    for s, v in zip(snrs, cers[d])]
        out.append(f'<path d="M{RIGHT + 6} {end:.1f}L{LABEL_X - 12} {ly:.1f}H{LABEL_X - 5}" fill="none" stroke="{color}"/>')
        out.append(text(LABEL_X, ly + 4.5, NAMES.get(d, d), 15 if d in highlights else 13, label,
                        ' font-weight="600"' if d in highlights else ""))
    return "\n".join(out + ["</svg>"]) + "\n"


def main():
    snrs, cers = table()
    for mode, colors in MODES.items():
        with open(os.path.join(DOCS, f"versus-snr{mode}.svg"), "w", encoding="utf-8") as f:
            f.write(chart(snrs, cers, colors))


if __name__ == "__main__":
    main()
