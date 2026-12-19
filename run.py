"""Ponto de entrada do executável (PyInstaller)."""
import sys

from baixador.main import main

if __name__ == "__main__":
    sys.exit(main())
