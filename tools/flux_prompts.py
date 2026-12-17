#!/usr/bin/env python3
"""Промпты банка обложек (FLUX.1 schnell): 12 сцен x 6 настроений x 5 сидов = 360. Без людей/текста/брендов/имён художников.
python3 tools/flux_prompts.py OUT_DIR [--start 0 --count 360] [--res 1024] [--budget 4500]  -> OUT_DIR/job.json"""
import json, sys, os, argparse
SCENES = {
 'street': 'an empty, uninhabited night street with a single streetlamp, wet asphalt, a few distant parked cars',
 'yard': 'an empty courtyard between concrete apartment blocks at night, a few lit windows, a bare playground',
 'pylons': 'an empty field with a row of tall high-voltage pylons and power lines at blue hour, dry grass',
 'rails': 'railway tracks vanishing into thick fog, one lone signal light',
 'stairwell': 'a bare concrete apartment stairwell lit by a single bulb, peeling paint, metal railing',
 'corridor': 'a long empty corridor with flickering ceiling lights and closed doors on both sides',
 'parking': 'an empty parking lot under a concrete highway bridge, thick pillars, puddles',
 'forest': 'a dense pine forest in fog, faint light far between the trunks',
 'pier': 'a wooden pier reaching into still black water at night, distant lights across the bay',
 'bus': 'the empty interior of a night bus, rows of seats, window reflections, handrails',
 'room': 'a small dark room with a window, colored neon tube light spilling through the curtains, an unmade bed',
 'abstract': 'abstract drifting smoke, light leaks and rough grainy texture',
}
MOODS = {
 'dark': 'very dark, deep black shadows, one faint light source, ominous',
 'cold': 'cold blue and teal palette, frost, icy air, pale light',
 'dreamy': 'dreamy soft haze, pastel lavender and pink glow, gentle bloom',
 'red': 'aggressive saturated red light, harsh contrast, red fog',
 'glitchy': 'split magenta and cyan lighting, color-shifted light streaks, ghosted double exposure of light',
 'sodium': 'warm orange sodium vapor lamp glow, amber haze',
}
STYLES = {
 'film': 'cinematic film still, 35mm, heavy film grain, anamorphic lens, shallow depth of field',
 'ps1': 'PS1 era low-poly 3D render, flat shaded polygons, low resolution textures, pixelated, retro game',
 'ink': 'ink and gouache illustration, rough brush strokes, saturated pigment',
}
COMP = 'full-frame edge-to-edge image, centered composition, main subject in the center, large empty dark negative space in the lower third, square album cover'
SN, MN, YN = list(SCENES), list(MOODS), list(STYLES)

def items():
    out = []
    for si, s in enumerate(SN):
        for mi, m in enumerate(MN):
            for k in range(5):
                st = YN[(si + mi + k) % 3]
                out.append(dict(id=f'{s}-{m}-{k}', scene=s, mood=m, style=st, seed=1000 + si * 100 + mi * 10 + k,
                                prompt=f'{STYLES[st]}, {SCENES[s]}, {MOODS[m]}, {COMP}'))
    return out

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--start', type=int, default=0); ap.add_argument('--count', type=int, default=360)
    ap.add_argument('--res', type=int, default=1024); ap.add_argument('--budget', type=int, default=4500); ap.add_argument('--test', type=int, default=0)
    a = ap.parse_args(); it = items()
    if a.test: it = [it[(i * 53 + 7) % len(it)] for i in range(a.test)]   # разные сцены/настроения/стили
    else: it = it[a.start:a.start + a.count]
    os.makedirs(a.out, exist_ok=True)
    json.dump(dict(items=it, res=a.res, steps=4, budget=a.budget, tag=('t' if a.test else f's{a.start}')), open(a.out + '/job.json', 'w'), ensure_ascii=False)
    print(len(it), 'items')
