# Cops and Robbers AI Sim

A rule-based AI simulation in which thieves and police officers with different personalities face off in one city, built to test game balance.

![Thieves and police chasing each other across the city](docs/media/gameplay.gif)

![Full watch mode: map, character cards, ranking and event log](docs/media/overview.png)

| Character panel | Item info box |
| --- | --- |
| ![Character panel with stats, equipment and recent events](docs/media/character-panel.png) | ![Info box shown when hovering over an item](docs/media/item-tooltip.png) |

The question behind the project: **which strategy beats which, and is the game balanced?** Thieves rob venues, sell the loot and have to leave the map to bank the money. Everything they carry can be lost on the way, to the police or to another thief.

The in-game interface is in Turkish.

## Features

- **A\* pathfinding** on a road graph with 105 nodes, 142 edges and bridges that can be closed during a match.
- **Personality-driven utility AI.** Every few seconds a character scores all of its options and picks the best one. The same rules drive everyone; only the personality values differ.
  - Thieves: *safe* (`Güvenli`), *aggressive* (`Agresif`), *ambusher* (`Pusucu`)
  - Police: *chaser* (`Kovalayan`), *exit guard* (`Çıkış tutan`), *patrol* (`Devriye`)
- **Limited information.** Characters see and hear within a range, never know what a rival is carrying, and infer it from behaviour. Police share sightings by radio.
- **Key system.** Robberies can drop a rare key to a vault on the other side of the city; vaults can drop a legendary key to the bank or the art gallery.
- **Combo selling.** The more robberies before a sale, the higher the bonus, and the more there is to lose.
- **Ranged combat** with weapon range, ambush bonus, numerical advantage and health that carries over between fights.
- **Levels and an item economy.** Three levels of weapons, armour and cars, bought with banked money.
- **Simulation core independent of rendering.** It runs without a window and is deterministic: the same seed gives the same match.
- **Headless batch matches** in parallel for balance testing, with confidence intervals, CSV files and an HTML report.
- **Two-sided evolution.** A genetic algorithm tunes the personality values of thieves and police against each other. The best results are playable as `Evrimleşmiş` (thief) and `Evrim polisi` (police).

## Getting started

Developed and tested with Python 3.15 on Windows 11.

```
git clone https://github.com/OWNER/cops-and-robbers-ai-sim.git
cd cops-and-robbers-ai-sim
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

On macOS or Linux, use `.venv/bin/python` instead of `.venv\Scripts\python` (not tested there yet).

### Watch mode

```
.venv\Scripts\python main_watch.py
```

A setup screen opens first: choose how many characters of each personality will play, then press **Başlat** (Start). To skip it, pass the roster directly:

```
.venv\Scripts\python main_watch.py --thieves Güvenli=2 Agresif=2 Pusucu=2 --police Kovalayan=3 --seed 7
```

| Input | Action |
| --- | --- |
| Left click | Select a character or venue |
| Drag / mouse wheel | Pan / zoom the map |
| Hover over an item | Show the item info box |
| `Space` | Pause |
| `+` / `-` | Change speed (0.25x to 8x) |
| `Tab` | Switch the cards between thieves and police |
| `R` | Reset the view |
| `L` / `G` | Toggle venue names / the road graph |
| `1` `2` `3` / `B` | Open or close one bridge / all bridges |
| `F1` `F2` `F3` | Trigger an event: bridge closed, police shift change, legendary key drop |
| `F11` | Full screen |
| `Esc` | Clear the selection, or quit if nothing is selected |

### Headless mode

```
.venv\Scripts\python main_headless.py --seconds 600 --seed 42      # one match, about a second
.venv\Scripts\python main_headless.py --runs 20                    # averages over 20 matches
.venv\Scripts\python main_balance.py --sweep polis --runs 100      # balance test, report in reports/
.venv\Scripts\python main_evolve.py --generations 20               # evolve both sides
.venv\Scripts\python -m pytest -q                                  # tests
```

## Architecture

```
sim/       simulation core: world, pathfinding, AI, combat, economy, events (never imports pygame)
render/    drawing and interface: reads the world, never changes the rules
config/    every number in the game, as JSON
data/      road graph of the city
assets/    map background, character and item icons
tools/     road graph validation, HTML balance report
tests/     pytest suite
docs/      design document
main_*.py  entry points: watch, headless, balance, evolve
```

- **Core and rendering are separate.** `World.tick(dt)` advances the match in fixed steps. The watch mode draws its state and the headless modes call the same code without a window. A test makes sure `sim/` does not import pygame.
- **Controllers decide, the world enforces the rules.** Thief and police AI only choose actions; movement, robbery and combat rules live in one place.
- **Balance lives in `config/`.** `personalities.json` holds personalities and default rosters, `ai_thief.json` and `ai_police.json` the decision weights, `venues.json`, `economy.json` and `combat.json` the game values, `balance.json` and `evolve.json` the experiments.

## Balance test results

Each roster played 100 matches of 30 simulated minutes on the same seeds (1 to 100), with 3 safe, 3 aggressive and 2 ambusher thieves. Values are the mean money banked per thief, with 95% confidence intervals.

| Police roster | Safe | Aggressive | Ambusher | Arrests per match |
| --- | --- | --- | --- | --- |
| 2 chasers, 2 exit guards, 1 patrol | $199k ± 10k | $121k ± 14k | $173k ± 18k | 68 |
| 3 chasers, 2 exit guards | $189k ± 10k | $121k ± 11k | $174k ± 20k | 69 |
| 5 chasers | $195k ± 10k | $110k ± 12k | $163k ± 19k | 69 |
| **5 evolved officers (default)** | $127k ± 8k | $63k ± 8k | $93k ± 14k | 98 |

- The mix of handmade police types makes little measurable difference to what thieves earn.
- The evolved team cuts the thieves' total income by about 42% compared with the mixed roster. It learned to spread out, stick to a plan and patrol instead of chasing cheap targets.
- The game is not balanced yet: the aggressive personality comes last against every police roster.

Reproduce it with `main_balance.py --sweep polis --runs 100`.

## Design document

Rules, numbers and design decisions are described in [docs/tasarim.md](docs/tasarim.md) (in Turkish).

## Built with

Python and [pygame-ce](https://pyga.me/). Tests use pytest.

## Credits

Inspired by the game ROB RUN. All art, map and assets in this repository are original.

No image, screenshot, logo or other asset from ROB RUN is used. This is an independent project and is not affiliated with the game or its developers.

## License

The code is released under the [MIT License](LICENSE).

## Türkçe özet

Farklı kişiliklere sahip hırsızlar ve polislerin bir şehirde karşı karşıya geldiği, oyun dengesini test eden kural tabanlı bir yapay zeka simülasyonu. Hırsızlar mekan soyar, ganimeti satar ve parayı güvene almak için haritadan çıkmaya çalışır; polisler onları kovalar, çıkışları tutar ve devriye gezer.

Simülasyon pencerede canlı izlenebilir ya da çizimsiz olarak yüzlerce kez oynatılıp ölçülebilir. Kurulumdan sonra izlemek için `main_watch.py`, tek bir çizimsiz maç için `main_headless.py`, denge testi için `main_balance.py` çalıştırılır. Kuralların tamamı [tasarım dokümanında](docs/tasarim.md).

ROB RUN oyunundan ilham alınmıştır; oyunun hiçbir görseli kullanılmamıştır.
