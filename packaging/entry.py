"""Entry point for the frozen (PyInstaller) DiskWise app.

Kept separate from desktop/diskwise_desktop.py so that file stays unchanged. The only addition is
multiprocessing.freeze_support(), which libraries such as joblib/numba need inside a frozen Windows app.
"""
import multiprocessing

from diskwise_desktop import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
