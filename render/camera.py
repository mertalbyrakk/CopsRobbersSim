"""Kamera ve koordinat dönüşümleri.

Üç uzay var:
- graf uzayı: city_graph.json koordinatları (çekirdek bunu kullanır)
- görsel uzayı: map_bg.png pikselleri (1536x1024)
- ekran uzayı: pencere pikselleri
"""
from __future__ import annotations


class Camera:
    def __init__(self, view_w: int, view_h: int, img_w: int, img_h: int,
                 graph_scale: float, graph_y_offset: float,
                 zoom_min: float, zoom_max: float, zoom_step: float):
        self.view_w, self.view_h = view_w, view_h
        self.img_w, self.img_h = img_w, img_h
        self.k = graph_scale
        self.y_off = graph_y_offset
        self.zoom_min, self.zoom_max, self.zoom_step = zoom_min, zoom_max, zoom_step
        self.zoom = 1.0
        self.ox = 0.0   # ekranın sol üstündeki görsel-uzayı koordinatı
        self.oy = 0.0
        self.fit()

    # --- dönüşümler -----------------------------------------------------
    def graph_to_img(self, x: float, y: float) -> tuple[float, float]:
        return x * self.k, (y - self.y_off) * self.k

    def img_to_graph(self, ix: float, iy: float) -> tuple[float, float]:
        return ix / self.k, iy / self.k + self.y_off

    def img_to_screen(self, ix: float, iy: float) -> tuple[float, float]:
        return (ix - self.ox) * self.zoom, (iy - self.oy) * self.zoom

    def screen_to_img(self, sx: float, sy: float) -> tuple[float, float]:
        return sx / self.zoom + self.ox, sy / self.zoom + self.oy

    def g2s(self, x: float, y: float) -> tuple[float, float]:
        return self.img_to_screen(*self.graph_to_img(x, y))

    def s2g(self, sx: float, sy: float) -> tuple[float, float]:
        return self.img_to_graph(*self.screen_to_img(sx, sy))

    # --- kontrol --------------------------------------------------------
    def resize(self, w: int, h: int) -> None:
        cx, cy = self.screen_to_img(self.view_w / 2, self.view_h / 2)
        self.view_w, self.view_h = w, h
        self.ox, self.oy = cx - w / 2 / self.zoom, cy - h / 2 / self.zoom

    def fit(self) -> None:
        self.zoom = min(self.view_w / self.img_w, self.view_h / self.img_h)
        self.ox = (self.img_w - self.view_w / self.zoom) / 2
        self.oy = (self.img_h - self.view_h / self.zoom) / 2

    def zoom_at(self, sx: float, sy: float, steps: int) -> None:
        ix, iy = self.screen_to_img(sx, sy)
        z = self.zoom * (self.zoom_step ** steps)
        self.zoom = max(self.zoom_min, min(self.zoom_max, z))
        self.ox, self.oy = ix - sx / self.zoom, iy - sy / self.zoom

    def pan(self, dx_screen: float, dy_screen: float) -> None:
        self.ox -= dx_screen / self.zoom
        self.oy -= dy_screen / self.zoom
