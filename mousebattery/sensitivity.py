"""Edit the DPI of the active on-board stage of the Mercury M1."""

import tkinter as tk
from tkinter import ttk

from .dialogs import dialog_window, show_dialog
from .gravastar import DPI_STEP, MAX_DPI, valid_dpi


def choose_dpi(stage, strings, *, present=show_dialog, master=None):
    window = dialog_window(strings.sensitivity, master)
    frame = ttk.Frame(window, padding=(20, 16))
    frame.pack(fill="both", expand=True)
    frame.columnconfigure((0, 1), weight=1, uniform="button")
    ttk.Label(frame, text=strings.dpi_stage.format(stage.index + 1)).grid(row=0, column=0, sticky="w")
    value = tk.StringVar(window, str(stage.dpi))
    position = tk.DoubleVar(window, stage.dpi // DPI_STEP)
    input_row = ttk.Frame(frame)
    input_row.grid(row=0, column=1, sticky="e")
    entry = ttk.Entry(input_row, textvariable=value, width=7, justify="right")
    entry.pack(side="left")
    ttk.Label(input_row, text="DPI").pack(side="left", padx=(5, 0))
    selected = None

    def read_dpi():
        digits = value.get().strip().lstrip("0")
        if digits.isdecimal() and len(digits) <= len(str(MAX_DPI)):
            dpi = int(digits)
            if valid_dpi(dpi):
                return dpi
        return None

    def entry_changed(*_):
        dpi = read_dpi()
        apply.state(["disabled"] if dpi is None else ["!disabled"])
        entry.state(["invalid"] if dpi is None else ["!invalid"])
        if dpi is not None:
            # Updating the linked variable moves the slider without rewriting the draft.
            position.set(dpi // DPI_STEP)

    def slider_changed(step):
        value.set(str(round(float(step)) * DPI_STEP))

    slider = ttk.Scale(frame, from_=1, to=MAX_DPI // DPI_STEP, orient="horizontal",
                       length="260p", takefocus=True, variable=position, command=slider_changed)
    slider.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 2))
    ttk.Label(frame, text=str(DPI_STEP)).grid(row=2, column=0, sticky="w")
    ttk.Label(frame, text=strings.dpi_step.format(DPI_STEP)).grid(row=2, column=0, columnspan=2)
    ttk.Label(frame, text=str(MAX_DPI)).grid(row=2, column=1, sticky="e")
    ttk.Separator(frame).grid(row=3, column=0, columnspan=2, sticky="ew", pady=(14, 12))

    def accept():
        nonlocal selected
        selected = read_dpi()
        if selected is not None:
            window.destroy()

    apply = ttk.Button(frame, text=strings.apply, style="Accent.TButton", command=accept)
    apply.grid(row=4, column=0, sticky="ew", padx=(0, 4))
    cancel = ttk.Button(frame, text=strings.cancel, command=window.destroy)
    cancel.grid(row=4, column=1, sticky="ew", padx=(4, 0))
    for key in ("<Return>", "<KP_Enter>"):
        window.bind(key, lambda event: cancel.invoke() if event.widget is cancel else apply.invoke())
    entry.focus_set()
    entry.selection_range(0, tk.END)
    trace = value.trace_add("write", entry_changed)
    try:
        present(window)
    finally:
        value.trace_remove("write", trace)
    return selected
