#!/bin/bash
# Startar JupyterLab för analys. Öppna länken som skrivs ut (byt 127.0.0.1 mot
# Raspberry Pi:ns adress om du öppnar från en annan dator). Avsluta med Ctrl+C.
cd "$(dirname "$0")"
source venv/bin/activate
jupyter lab --ip=0.0.0.0 --no-browser analys/topptipset_analys.ipynb
