from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class PlaceholderPanel(ttk.Frame):
    """Simple placeholder for phases not implemented yet."""

    def __init__(self, master: tk.Misc, title: str, description: str):
        super().__init__(master, padding=16)
        ttk.Label(self, text=title, font=("TkDefaultFont", 12, "bold")).pack(anchor="w")
        ttk.Label(self, text=description, justify="left", wraplength=700,
                  foreground="#444444").pack(anchor="w", pady=(8, 0))
        ttk.Label(self, text="(Se implementará en una fase posterior del plan.)",
                  foreground="#666666").pack(anchor="w", pady=(12, 0))
