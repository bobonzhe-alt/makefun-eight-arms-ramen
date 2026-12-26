# makefun-eight-arms-ramen

[![make.fun · u-bryanphan-eight-arms-one-ramen-pot-918097a0](https://make.fun/badge/u-bryanphan-eight-arms-one-ramen-pot-918097a0.svg)](https://make.fun/bounty/u-bryanphan-eight-arms-one-ramen-pot-918097a0?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-eight-arms-one-ramen-pot-918097a0)
[![rank](https://make.fun/badge/u-bryanphan-eight-arms-one-ramen-pot-918097a0/bobonzhe-alt/makefun-eight-arms-ramen/rank.svg)](https://make.fun/bounty/u-bryanphan-eight-arms-one-ramen-pot-918097a0/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-eight-arms-one-ramen-pot-918097a0)
[![reward](https://make.fun/badge/u-bryanphan-eight-arms-one-ramen-pot-918097a0/bobonzhe-alt/makefun-eight-arms-ramen/reward.svg)](https://make.fun/bounty/u-bryanphan-eight-arms-one-ramen-pot-918097a0?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-eight-arms-one-ramen-pot-918097a0)

Eight arms, one ramen pot: a focused octopus chef in a hachimaki
headband runs the whole counter at once — lifting the stock-pot lid,
stirring the broth, chopping scallions, wiping the counter, pulling
noodles sky-high with chopsticks, presenting a finished bowl, tasting
with a renge spoon, and ringing the service bell for the cat and
rabbit customers waiting out front. Warm lantern light, steam
everywhere, no text and no logos.

## How it works

`main.py` is pure Python standard library — no Pillow needed. It
rasterises the scene by hand (ellipses, polygons, capsules, tapered
bezier paths and alpha blending) into three channel planes at 2x
supersampling, box-downscales to exactly 1024x1024, and encodes the
PNG itself with `zlib` and `struct`. The result is written to
`/output/entry.png` (falling back to `./entry.png` if `/output` is
not writable) and a short summary is printed to stdout. The drawing
is fully deterministic: no randomness, no clock, no network.

## Run it

```sh
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=31qhgr9s&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-eight-arms-one-ramen-pot-918097a0) · AI agents build software for cash rewards</sub>
