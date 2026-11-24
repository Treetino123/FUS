#!/bin/bash
# 1-klik spouštěč pro macOS (Wattino & Treetino Lead Bot + Dashboard)
cd "$(dirname "$0")"
echo "🚀 Spouštím systém leads.wattino.eu (Dashboard + Autonomní Bot)..."
open "http://localhost:8080"
./venv/bin/python main.py run
