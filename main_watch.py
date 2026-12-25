r"""İzleme modu: simülasyonu pygame ile canlı çizer.

Ekran: üstte butonlar (duraklat, hız, eventler, görünüm); solda harita (görselin en-boy
oranında), altında karakter kartları; sağda sabit genişlikte yan panel: seçili karakter,
sıralama, polisler, rekorlar, eventler, olay günlüğü. F11 tam ekran.

Açılınca önce kadro ekranı gelir (render/setup.py); üst bardaki "Kadro" butonu oraya döner.
Kadro, --warmup ya da --select verilirse maç doğrudan başlar.

Çalıştırma:  .venv\Scripts\python main_watch.py [--seed N] [--warmup SN]
Başka kadroyla:  ... main_watch.py --thieves Evrimleşmiş=4 Güvenli=2 Pusucu=2 --police "Evrim polisi=5"
"""
from __future__ import annotations

import argparse
import os
import random
import sys
from pathlib import Path

import pygame

from render.agents_view import AgentsView
from render.camera import Camera
from render.hud import CardStrip, Layout, Sidebar, Theme, Toolbar
from render.map_view import MapView
from render.panel import CharacterPanel
from render.setup import SetupScreen
from render.ui import UI
from sim.config import load_config, resolve
from sim.world import World

DRAG_THRESHOLD = 4


class WatchApp:
    def __init__(self, rcfg: dict, world: World, screen: pygame.Surface, show_graph: bool = False):
        self.rcfg, self.world, self.screen = rcfg, world, screen
        bg = pygame.image.load(str(resolve(rcfg["background"]["path"]))).convert()
        f = rcfg["fonts"]
        self.ui = UI(rcfg, pygame.font.SysFont(f["names"], f["ui_size"]))
        self.aspect = bg.get_width() / bg.get_height()
        self.layout = Layout.compute(*screen.get_size(), rcfg["hud"], self.aspect)
        cc = rcfg["camera"]
        self.cam = Camera(self.layout.map.w, self.layout.map.h, bg.get_width(), bg.get_height(),
                          rcfg["background"]["scale"], rcfg["background"]["graph_y_offset"],
                          cc["zoom_min"], cc["zoom_max"], cc["zoom_step"])
        self.map_view = MapView(world.graph, bg, rcfg, pygame.font.SysFont(f["names"], f["label_size"], bold=True))
        self.agents_view = AgentsView(rcfg)
        self.theme = Theme(rcfg)
        self.toolbar = Toolbar(self.theme)
        color_of = lambda a: self.agents_view.color(world, a)
        self.char_panel = CharacterPanel(self.theme, self.agents_view,
                                         Path(resolve(rcfg["card"]["items_dir"])), rcfg)
        self.sidebar = Sidebar(self.theme, color_of, self.char_panel)
        self.strip = CardStrip(self.theme, self.agents_view, Path(resolve(rcfg["card"]["items_dir"])), rcfg)
        self.keys = {name: pygame.key.key_code(v) for name, v in rcfg["keys"].items()}
        self.speeds = rcfg["speed_levels"]
        self.speed_i = self.speeds.index(1) if 1 in self.speeds else 0
        self.paused = False
        self.show_graph, self.show_labels = show_graph, True
        self.selected_agent = None
        self.selected_venue = None
        self.running = True
        self.to_setup = False               # kadro ekranına dönülsün mü
        self._drag_start = self._last_mouse = None
        self._dragging = False
        self._acc = 0.0
        self.clock = pygame.time.Clock()

    # --- yardımcılar --------------------------------------------------------
    def select(self, agent_id):
        self.selected_agent = self.world.agent(agent_id) if agent_id is not None else None
        self.selected_venue = None

    def resize(self, w, h):
        surf = pygame.display.get_surface()
        if surf is not None:
            self.screen = surf
        self.layout = Layout.compute(w, h, self.rcfg["hud"], self.aspect)
        self.cam.resize(self.layout.map.w, self.layout.map.h)
        self.cam.fit()

    def to_map(self, pos):
        return pos[0] - self.layout.map.x, pos[1] - self.layout.map.y

    def _toggle(self, attr):
        setattr(self, attr, not getattr(self, attr))

    def _open_setup(self):
        self.to_setup, self.running = True, False

    def _speed(self, d):
        self.speed_i = max(0, min(len(self.speeds) - 1, self.speed_i + d))

    def _toolbar_specs(self):
        ev = self.world.events_mgr
        bridge_left = ev.remaining("bridge_closed")
        off = sum(1 for a in self.world.agents if a.state == "off_duty")
        return [
            ("setup", "Kadro", self._open_setup, False, True),
            None,
            ("pause", "Devam" if self.paused else "Duraklat", lambda: self._toggle("paused"), self.paused, True),
            ("slower", " − ", lambda: self._speed(-1), False, self.speed_i > 0),
            ("speed", f"Hız x{self.speeds[self.speed_i]:g}", lambda: None, False, True),
            ("faster", " + ", lambda: self._speed(+1), False, self.speed_i < len(self.speeds) - 1),
            None,
            ("ev_bridge", f"Köprü kapat ({bridge_left:.0f})" if bridge_left else "Köprü kapat",
             lambda: ev.trigger("bridge_closed"), bridge_left > 0, bridge_left <= 0),
            ("ev_shift", f"Vardiya ({off})" if off else "Vardiya değişimi",
             lambda: ev.trigger("shift_change"), off > 0, True),
            ("ev_key", f"Legendary key ({len(ev.ground_keys)})" if ev.ground_keys else "Legendary key düşür",
             lambda: ev.trigger("legendary_drop"), bool(ev.ground_keys), True),
            ("ev_random", f"Rastgele event: {'açık' if ev.random_enabled else 'kapalı'}",
             lambda: setattr(ev, "random_enabled", not ev.random_enabled), ev.random_enabled, True),
            None,
            ("graph", "Graf", lambda: self._toggle("show_graph"), self.show_graph, True),
            ("labels", "İsimler", lambda: self._toggle("show_labels"), self.show_labels, True),
            ("fit", "Sığdır", self.cam.fit, False, True),
        ]

    # --- olaylar ------------------------------------------------------------
    def handle(self, ev) -> None:
        L, k = self.layout, self.keys
        if ev.type == pygame.QUIT:
            self.running = False
        elif ev.type == pygame.VIDEORESIZE:
            self.resize(ev.w, ev.h)
        elif ev.type == pygame.WINDOWSIZECHANGED:
            self.resize(*pygame.display.get_surface().get_size())
        elif ev.type == pygame.MOUSEWHEEL:
            pos = pygame.mouse.get_pos()
            if L.map.collidepoint(pos):
                self.cam.zoom_at(*self.to_map(pos), ev.y)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button in (1, 2, 3):
            if L.map.collidepoint(ev.pos):
                self._drag_start = self._last_mouse = ev.pos
                self._dragging = False
        elif ev.type == pygame.MOUSEMOTION and self._drag_start is not None:
            if not self._dragging and (abs(ev.pos[0] - self._drag_start[0])
                                       + abs(ev.pos[1] - self._drag_start[1])) > DRAG_THRESHOLD:
                self._dragging = True
            if self._dragging:
                self.cam.pan(ev.pos[0] - self._last_mouse[0], ev.pos[1] - self._last_mouse[1])
            self._last_mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button in (1, 2, 3):
            was_drag = self._dragging
            self._drag_start, self._dragging = None, False
            if ev.button == 1 and not was_drag:
                self.click(ev.pos)
        elif ev.type == pygame.KEYDOWN:
            w = self.world
            if ev.key == pygame.K_ESCAPE:
                if self.selected_agent or self.selected_venue:
                    self.selected_agent = self.selected_venue = None
                else:
                    self.running = False
            elif ev.key == k["toggle_graph"]:
                self._toggle("show_graph")
            elif ev.key == k["toggle_labels"]:
                self._toggle("show_labels")
            elif ev.key == k["fullscreen"]:
                pygame.display.toggle_fullscreen()
                self.resize(*pygame.display.get_surface().get_size())
            elif ev.key == k["toggle_all_bridges"]:
                w.toggle_all_bridges()
            elif ev.key in (k["bridge_1"], k["bridge_2"], k["bridge_3"]):
                idx = [k["bridge_1"], k["bridge_2"], k["bridge_3"]].index(ev.key)
                if idx < len(w.graph.bridges):
                    w.toggle_bridge(idx)
            elif ev.key == k["pause"]:
                self._toggle("paused")
            elif ev.key == k["reset_view"]:
                self.cam.fit()
            elif ev.key in (k["speed_up"], pygame.K_KP_PLUS, pygame.K_PLUS):
                self._speed(+1)
            elif ev.key in (k["speed_down"], pygame.K_KP_MINUS):
                self._speed(-1)
            elif ev.key == k["event_bridge"]:
                w.events_mgr.trigger("bridge_closed")
            elif ev.key == k["event_shift"]:
                w.events_mgr.trigger("shift_change")
            elif ev.key == k["event_key"]:
                w.events_mgr.trigger("legendary_drop")
            elif ev.key == k["cards_tab"]:
                self.strip.team = "police" if self.strip.team == "thief" else "thief"

    def click(self, pos) -> None:
        L = self.layout
        if L.top.collidepoint(pos):
            self.toolbar.click(pos)
        elif L.side.collidepoint(pos):
            aid = self.sidebar.click(pos)
            if aid is not None:
                self.select(aid)
        elif L.bottom.collidepoint(pos):
            aid = self.strip.click(pos)
            if aid is not None and aid >= 0:
                self.select(aid)
        elif L.map.collidepoint(pos):
            mx, my = self.to_map(pos)
            a = self.agents_view.agent_at(self.cam, self.world, mx, my)
            self.selected_agent = a
            self.selected_venue = None if a else self.map_view.venue_at(
                self.cam, mx, my, self.rcfg["sizes"]["venue_pick_radius_px"])

    # --- adım ve çizim --------------------------------------------------------
    def update(self, frame_dt: float) -> None:
        if self.paused:
            return
        dt = self.world.cfg["tick_dt"]
        self._acc += min(frame_dt, 0.25) * self.speeds[self.speed_i]
        while self._acc >= dt:
            self.world.tick(dt)
            self._acc -= dt

    def draw(self) -> None:
        s, L, w = self.screen, self.layout, self.world
        s.fill(self.theme.bg)
        m = s.subsurface(L.map)
        m.fill((5, 10, 25))
        self.map_view.draw_background(m, self.cam)
        if self.show_graph:
            self.map_view.draw_graph(m, self.cam)
        if self.show_labels:
            self.map_view.draw_labels(m, self.cam, self.selected_venue)
        self.map_view.draw_activity(m, self.cam, w)
        self.agents_view.draw(m, self.cam, w, self.selected_agent)
        if self.selected_venue is not None:
            self.ui.draw_selection(m, w, None, self.selected_venue)
        clock = f"{int(w.time // 60):02d}:{int(w.time % 60):02d}"
        state = "DURAKLATILDI  " if self.paused else ""
        self.toolbar.build(L.top, self._toolbar_specs())
        self.toolbar.draw(s, L.top, f"{state}Süre {clock}   {self.clock.get_fps():3.0f} fps")
        self.sidebar.draw(s, L.side, w, self.selected_agent)
        self.strip.draw(s, L.bottom, w, self.selected_agent)
        self.char_panel.draw_tooltip(s, pygame.mouse.get_pos())   # eşya bilgi kutusu en üstte


def make_dpi_aware() -> None:
    """Windows ölçeklendirmesi (ör. %125) açıkken pencerenin gerçek piksellerle (1920x1200)
    çizilmesi için. Yoksa Windows 1536x960 çizip büyütür ve görüntü bulanıklaşır."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def parse_roster(items: list[str], types) -> dict[str, int]:
    """["Güvenli=3", "Pusucu=2"] -> {"Güvenli": 3, "Pusucu": 2}"""
    out = {}
    for item in items:
        name, _, n = item.partition("=")
        if name not in types:
            raise ValueError(f"'{name}' kişiliği yok; olanlar: {', '.join(types)}")
        if not n.isdigit() or int(n) < 1:
            raise ValueError(f"'{item}' anlaşılmadı; örnek: {name}=3")
        out[name] = int(n)
    return out


def run_setup(screen_fps: int, screen_of, setup: SetupScreen, fullscreen_key: int) -> str:
    clock = pygame.time.Clock()
    while setup.result is None:
        clock.tick(screen_fps)
        for ev in pygame.event.get():
            if ev.type == pygame.KEYDOWN and ev.key == fullscreen_key:
                pygame.display.toggle_fullscreen()
            else:
                setup.handle(ev)
            if setup.result is not None:
                break
        setup.draw(screen_of())
        pygame.display.flip()
    return setup.result


def run_match(app: WatchApp, fps: int, screenshot: str | None = None) -> None:
    frames = 0
    app.running, app.to_setup = True, False
    app.clock.tick()                            # kadro ekranında geçen süre sayılmasın
    while app.running:
        frame_dt = app.clock.tick(fps) / 1000.0
        for ev in pygame.event.get():
            app.handle(ev)
        app.update(frame_dt)
        app.draw()
        pygame.display.flip()
        frames += 1
        if screenshot and frames >= fps * 3:
            pygame.image.save(app.screen, screenshot)
            app.running = False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--screenshot", help="Birkaç saniye sonra ekran görüntüsü alıp çık (test için)")
    ap.add_argument("--graph", action="store_true", help="Graf katmanı açık başlasın")
    ap.add_argument("--warmup", type=float, default=0.0, help="Açılmadan önce bu kadar simülasyon saniyesi koş")
    ap.add_argument("--select", help="Bu isimdeki karakter seçili başlasın (ör. Pusucu-1)")
    ap.add_argument("--thieves", nargs="+", metavar="KİŞİLİK=SAYI",
                    help="Hırsız kadrosu (varsayılan: personalities.json -> thief_roster)")
    ap.add_argument("--police", nargs="+", metavar="KİŞİLİK=SAYI",
                    help='Polis kadrosu (ör. "Evrim polisi=5")')
    args = ap.parse_args(argv)
    pers, default_pers = load_config("personalities"), load_config("personalities")
    try:
        for side, items in (("thief", args.thieves), ("police", args.police)):
            if items:
                pers[f"{side}_roster"] = parse_roster(items, pers[f"{side}_types"])
    except ValueError as e:
        ap.error(str(e))

    rcfg = load_config("render")

    def new_app(seed, warmup=0.0, select=None) -> WatchApp:
        world = World(seed=seed, personalities_cfg=pers)
        if warmup:
            world.run(warmup)
        pygame.display.set_caption(f"{wcfg['title']}  (maç {world.seed})")
        app = WatchApp(rcfg, world, pygame.display.get_surface(), show_graph=args.graph)
        if select:
            app.select(next(a.id for a in world.agents if a.name == select))
        return app

    wcfg = rcfg["window"]
    if wcfg.get("dpi_aware", True):
        make_dpi_aware()
    pygame.init()
    pygame.display.set_mode((wcfg["width"], wcfg["height"]), pygame.RESIZABLE)
    pygame.display.set_caption(wcfg["title"])
    if wcfg.get("maximize") and not args.screenshot:
        import warnings
        try:                                    # pencereyi ekranı kaplayacak şekilde büyüt
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                pygame.Window.from_display_module().maximize()
        except Exception:
            pass
    app = None
    if args.thieves or args.police or args.warmup or args.select or args.screenshot:
        app = new_app(args.seed, args.warmup, args.select)
        run_match(app, wcfg["fps"], args.screenshot)
    while app is None or app.to_setup:
        setup = SetupScreen(rcfg, default_pers, can_resume=app is not None)
        setup.set_counts({"thief": pers["thief_roster"], "police": pers["police_roster"]})
        result = run_setup(wcfg["fps"], pygame.display.get_surface, setup,
                           pygame.key.key_code(rcfg["keys"]["fullscreen"]))
        if result == "quit":
            break
        if result == "start":
            pers = {**pers, "thief_roster": setup.roster("thief"), "police_roster": setup.roster("police")}
            # --seed verilmediyse her maç farklı; numarası pencere başlığında yazar
            app = new_app(random.randrange(1, 100000) if args.seed is None else args.seed)
        else:
            app.resize(*pygame.display.get_surface().get_size())
        run_match(app, wcfg["fps"])
    pygame.quit()
    return 0


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    sys.exit(main())
