"""Localized RGB picker for the tray menu."""

import re
import tkinter as tk
from tkinter import ttk

from .dialogs import dialog_window, show_dialog
from .spectrum import Spectrum


def choose_color(initial, strings, *, present=show_dialog, master=None):
    window = dialog_window(strings.light_color, master)
    scale = window.winfo_fpixels("1i") / 96
    frame = ttk.Frame(window, padding=(18, 10, 18, 16))
    frame.pack(fill="both", expand=True)
    value = tk.StringVar(window, "#" + initial.hex().upper())
    channels = [tk.DoubleVar(window, n) for n in initial]
    amounts = [tk.StringVar(window, str(n)) for n in initial]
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
        apply.state(["disabled"] if rgb is None else ["!disabled"])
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
        selected = read_hex()
        if selected is not None:
            window.destroy()

    spectrum = Spectrum(frame, initial, lambda rgb: value.set("#" + rgb.hex().upper()), scale)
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
    ttk.Separator(frame).grid(row=5, column=0, columnspan=3, sticky="ew", pady=(4, 12))
    buttons = ttk.Frame(frame)
    buttons.grid(row=6, column=0, columnspan=3, sticky="ew")
    buttons.columnconfigure((0, 1), weight=1, uniform="action")
    apply = ttk.Button(buttons, text=strings.apply, command=accept, style="Accent.TButton")
    apply.grid(row=0, column=0, sticky="ew", padx=(0, 4))
    cancel = ttk.Button(buttons, text=strings.cancel, command=window.destroy)
    cancel.grid(row=0, column=1, sticky="ew", padx=(4, 0))
    window.bind("<Return>", lambda event: cancel.invoke() if event.widget is cancel else accept())

    def apply_background(background):
        spectrum.configure(background=background)
        preview.configure(background=background)

    traces = [(channel, channel.trace_add("write", slider_changed)) for channel in channels]
    traces.append((value, value.trace_add("write", hex_changed)))
    try:
        hex_changed()
        present(window, apply_background)
    finally:
        for variable, token in traces:
            variable.trace_remove("write", token)
    return selected
