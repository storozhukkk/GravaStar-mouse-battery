"""Saturation/value field and hue strip for the mouse lighting dialog."""

import colorsys
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk


def hsv_rgb(h, s, v):
    return bytes(round(c * 255) for c in colorsys.hsv_to_rgb(h, s, v))


class Spectrum(tk.Canvas):
    def __init__(self, parent, initial, on_change, scale):
        self.width = round(336 * scale)
        self.height = round(122 * scale)
        self.rail = round(12 * scale)
        self.gap = round(12 * scale)
        self.padding = round(6 * scale)
        self.radius = max(4, round(5 * scale))
        super().__init__(parent, width=self.width + 2 * self.padding,
                         height=self.rail_y + self.rail + self.padding,
                         bd=0, highlightthickness=0, cursor="crosshair")
        self.on_change = on_change
        self.rgb = initial
        self.h, self.s, self.v = colorsys.rgb_to_hsv(*(c / 255 for c in initial))
        self.drag = None
        hue_strip = Image.new("RGB", (self.width, 1))
        hue_strip.putdata([tuple(hsv_rgb(x / (self.width - 1), 1, 1)) for x in range(self.width)])
        self.strip_image = self._rounded(hue_strip, self.rail)
        self.create_image(self.padding, self.rail_y, image=self.strip_image, anchor="nw")
        self.field = self.create_image(self.padding, self.padding, anchor="nw")
        self.drawn_hue = None
        self.redraw()
        self.bind("<Button-1>", self.press)
        self.bind("<B1-Motion>", self.pick)
        self.bind("<ButtonRelease-1>", self.release)

    @property
    def rail_y(self):
        return self.padding + self.height + self.gap

    def _rounded(self, image, height):
        image = image.resize((self.width, height), Image.Resampling.BILINEAR)
        mask = Image.new("L", image.size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, self.width - 1, height - 1),
                                                radius=self.radius, fill=255)
        image.putalpha(mask)
        return ImageTk.PhotoImage(image, master=self)

    def redraw(self):
        if self.h != self.drawn_hue:
            # Bilinear interpolation of the four HSV corners at a fixed hue.
            corners = Image.new("RGB", (2, 2))
            corners.putdata([(255, 255, 255), tuple(hsv_rgb(self.h, 1, 1)), (0, 0, 0), (0, 0, 0)])
            field = corners.resize((self.width, self.height), Image.Resampling.BILINEAR,
                                   box=(0.5, 0.5, 1.5, 1.5))
            self.field_image = self._rounded(field, self.height)
            self.itemconfigure(self.field, image=self.field_image)
            self.drawn_hue = self.h
        self.delete("cursor")
        self._ring(self.padding + self.s * (self.width - 1), self.padding + (1 - self.v) * (self.height - 1))
        self._ring(self.padding + self.h * (self.width - 1), self.rail_y + self.rail / 2)

    def _ring(self, x, y):
        r = self.radius
        for radius, stroke, width in [(r+1, "#252525", 1), (r, "white", 2)]:
            self.create_oval(x-radius, y-radius, x+radius, y+radius,
                             outline=stroke, width=width, tags="cursor")

    def set_rgb(self, rgb):
        if rgb != self.rgb:
            h, s, self.v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
            if s:
                self.h = h
            if self.v:
                self.s = s
            self.rgb = rgb
            self.redraw()

    def press(self, event):
        if event.y <= self.height + self.padding:
            self.drag = "field"
        elif event.y >= self.rail_y - 2:
            self.drag = "hue"
        else:
            self.drag = None
        self.pick(event)

    def release(self, event):
        self.drag = None

    def pick(self, event):
        pos = min(1, max(0, (event.x - self.padding) / (self.width - 1)))
        if self.drag == "hue":
            self.h = pos
        elif self.drag == "field":
            self.s = pos
            self.v = 1 - min(1, max(0, (event.y - self.padding) / (self.height - 1)))
        else:
            return
        self.rgb = hsv_rgb(self.h, self.s, self.v)
        self.redraw()
        self.on_change(self.rgb)
