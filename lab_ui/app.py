from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from lab_ui.ui.main_window import MainWindow


def main() -> None:
    root = tk.Tk()
    # Use a ttk theme when available for a friendlier look.
    style = ttk.Style(root)
    for theme in ("clam", "vista", "xpnative", style.theme_use()):
        if theme in style.theme_names():
            style.theme_use(theme)
            break
    style.configure("TLabelframe.Label", font=("TkDefaultFont", 10, "bold"))
    MainWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
