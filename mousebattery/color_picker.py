"""Mouse lighting effects and RGB picker for the tray menu."""

import re
import tkinter as tk
from tkinter import ttk

from .dialogs import dialog_window, fit_expanded_dialog, show_dialog
from .gravastar import MAX_BRIGHTNESS, Lighting, LightMode
from .spectrum import Spectrum


def choose_lighting(initial, strings, *, present=show_dialog, master=None):
    window = dialog_window(strings.lighting, master)
    scale = window.winfo_fpixels("1i") / 96
    panel = ttk.Frame(window, padding=(18, 10, 18, 16))
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(0, weight=1, minsize=round(348 * scale))
    ttk.Label(panel, text=strings.effect).grid(row=0, column=0, sticky="w")
    modes = ttk.Combobox(panel, values=strings.light_modes, state="readonly")
    modes.current(initial.mode)
    modes.grid(row=1, column=0, sticky="ew", pady=(4, 12))

    draft_brightness = initial.brightness
    level = tk.DoubleVar(window)
    ttk.Label(panel, text=strings.brightness).grid(row=2, column=0, sticky="w")
    level_label = ttk.Label(panel)
    level_label.grid(row=2, column=0, sticky="e")

    def sync_brightness(value=None):
        nonlocal draft_brightness
        off = LightMode(modes.current()) == LightMode.OFF
        if value is not None and not off:
            draft_brightness = round(float(value))
        shown = initial.brightness if off else draft_brightness
        level.set(shown)
        level_label.configure(text=f"{shown} / {MAX_BRIGHTNESS}")

    brightness = ttk.Scale(panel, from_=1, to=MAX_BRIGHTNESS, variable=level, command=sync_brightness,
                           orient="horizontal", takefocus=True)
    brightness.grid(row=3, column=0, sticky="ew", pady=(4, 10))

    frame = ttk.Frame(panel)
    frame.grid(row=4, column=0, sticky="ew")
    value = tk.StringVar(window, "#" + initial.rgb.hex().upper())
    channels = [tk.DoubleVar(window, n) for n in initial.rgb]
    amounts = [tk.StringVar(window, str(n)) for n in initial.rgb]
    selected = None
    syncing = False

    def read_hex():
        digits = value.get().strip().removeprefix("#")
        if re.fullmatch("[0-9a-fA-F]{6}", digits):
            return bytes.fromhex(digits)
        return None

    def hex_changed(*_):
        nonlocal syncing
        rgb = read_hex()
        apply.state(["disabled"] if rgb is None and LightMode(modes.current()).uses_rgb else ["!disabled"])
        if rgb is not None:
            color = "#" + rgb.hex()
            preview.itemconfigure(swatch, fill=color)
            spectrum.set_rgb(rgb)
            syncing = True
            try:
                for channel, amount, n in zip(channels, amounts, rgb):
                    channel.set(n)
                    amount.set(str(n))
            finally:
                syncing = False

    def slider_changed(*_):
        if not syncing:
            rgb = bytes(round(channel.get()) for channel in channels)
            value.set("#" + rgb.hex().upper())

    def accept(event=None):
        nonlocal selected
        mode = LightMode(modes.current())
        rgb = read_hex() if mode.uses_rgb else initial.rgb
        if rgb is not None:
            selected = Lighting(mode, rgb, round(level.get()))
            window.destroy()

    def mode_changed(event=None):
        mode = LightMode(modes.current())
        brightness.state(["disabled"] if mode == LightMode.OFF else ["!disabled"])
        sync_brightness()
        if mode.uses_rgb:
            expanding = window.winfo_ismapped() and not frame.winfo_manager()
            frame.grid()
            if expanding:
                fit_expanded_dialog(window)
        else:
            frame.grid_remove()
        hex_changed()

    spectrum = Spectrum(frame, initial.rgb, lambda rgb: value.set("#" + rgb.hex().upper()), scale)
    spectrum.grid(row=0, column=0, columnspan=3, pady=(0, 8))
    frame.columnconfigure(1, weight=1)
    for row, (label, channel) in enumerate(zip("RGB", channels), start=1):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(6, 0))
        ttk.Scale(frame, from_=0, to=255, variable=channel, orient="horizontal",
                  takefocus=True).grid(row=row, column=1, sticky="ew", padx=12, pady=3)
        ttk.Label(frame, textvariable=amounts[row - 1], width=3, anchor="e").grid(row=row, column=2, padx=(0, 6))
    ttk.Label(frame, text="HEX").grid(row=4, column=0, sticky="w", padx=(6, 0), pady=10)
    entry = ttk.Entry(frame, textvariable=value, width=12)
    entry.grid(row=4, column=1, sticky="ew", padx=10)
    size = round(28 * scale)
    preview = tk.Canvas(frame, width=size, height=size, highlightthickness=0, bd=0)
    preview.grid(row=4, column=2, padx=(0, 5))
    swatch = preview.create_oval(1, 1, size-1, size-1, outline="#888888")
    ttk.Separator(panel).grid(row=5, column=0, sticky="ew", pady=(4, 12))
    buttons = ttk.Frame(panel)
    buttons.grid(row=6, column=0, sticky="ew")
    buttons.columnconfigure((0, 1), weight=1, uniform="action")
    apply = ttk.Button(buttons, text=strings.apply, command=accept, style="Accent.TButton")
    apply.grid(row=0, column=0, sticky="ew", padx=(0, 4))
    cancel = ttk.Button(buttons, text=strings.cancel, command=window.destroy)
    cancel.grid(row=0, column=1, sticky="ew", padx=(4, 0))
    def enter(event):
        if event.widget is cancel:
            cancel.invoke()
        elif event.widget is not modes:
            accept()

    modes.bind("<<ComboboxSelected>>", mode_changed)
    window.bind("<Return>", enter)

    def apply_background(background):
        spectrum.configure(background=background)
        preview.configure(background=background)

    traces = [(channel, channel.trace_add("write", slider_changed)) for channel in channels]
    traces.append((value, value.trace_add("write", hex_changed)))
    try:
        mode_changed()
        present(window, apply_background)
    finally:
        for variable, token in traces:
            variable.trace_remove("write", token)
    return selected
