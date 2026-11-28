"""
Webový řídicí systém FUS — Fucking Unicorn Software (wattino.cz)
Čistý industriální design (Šedá / Bílá / Černá / Modrá — bez AI vizuálního balastu):
- Černá horní lišta (#09090b) s originálním Treetino SVG logem a menu všech Questů:
  1. Přehled & Mapa (/)
  2. VZ pro Treetino CZ / EU (/?brand=Treetino)
  3. Granty (/granty)
  4. Potenciální zakázky z veřejných informací (/radar)
  5. Poptávky pro Wattino (/?brand=Wattino)
  6. API (/api-pro-it) & Nastavení (/nastaveni)
- Hlavní stránka s minimem textu a interaktivní mapou všech oslovených VZ, potenciálních zakázek a poptávek Wattino (barevně rozlišených).
"""
import base64
import hashlib
import hmac
import html
import json
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime
from typing import Dict, Any, Tuple, List

from config import Config, BASE_DIR, ENV_PATH
from database import (
    get_db_connection, get_detailed_stats, link_external_quote,
    mark_offer_sent, mark_follow_up_sent, mark_lead_replied
)
from tender_scanner import TenderScanner

TREETINO_LOGO_SVG = """<svg class="logo-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 75.82"><path d="M25.78,66.53c.06.03.12.05.19.05h0,0s-.09,0-.19-.05ZM25.97,66.58l-.19-.05c1.63.87,3.6.82,5.18-.13,1.58-.95,2.55-2.66,2.55-4.51v-5.02c0-1.36-.73-2.62-1.9-3.29l-6.55-3.78c-1.99-1.15-3.45-3.05-4.04-5.27-.59-2.22-.29-4.58.86-6.57l11.01,6.35c.13.07.29.07.42,0,.13-.07.21-.21.21-.37v-23.79h8.67v12.16c0,.15.08.29.21.37.13.07.29.07.42,0l10.53-6.08c1.14,1.99,1.45,4.36.86,6.57-.6,2.22-2.05,4.12-4.05,5.27l-6.08,3.51c-1.18.68-1.9,1.94-1.9,3.29v16.65c0,4.89-2.57,9.42-6.76,11.94-4.19,2.52-9.4,2.65-13.71.36h0c-8.08-4.3-16.06-10.37-18.38-14.39-2.06-3.57-3.33-11.73-3.33-19.93s1.27-16.36,3.33-19.93c2.06-3.57,8.49-8.75,15.6-12.85C26.03,2.98,33.73,0,37.85,0s12.01,3.26,19.2,7.52c7.19,4.26,13.61,9.46,15.32,12.41,1.7,2.95,2.85,11.42,2.85,19.93s-1.15,16.98-2.85,19.93c-.78,1.36-2.46,3.17-4.82,5.08-4.38,3.54-11.35,7.81-17.47,10.81l-.05-.11c-2.03-4.19-.52-9.23,3.48-11.62,2.45-1.46,4.8-2.99,6.79-4.45,2.18-1.6,3.94-2.97,4.57-4.05.43-.74.67-2.07.93-3.71.52-3.29.77-7.59.77-11.88s-.25-8.6-.77-11.89c-.26-1.64-.5-2.97-.93-3.71-.54-.94-1.73-2.1-3.33-3.37-2.34-1.85-5.56-3.94-8.9-5.91-5.61-3.32-11.58-6.31-14.79-6.31s-9.06,2.73-14.59,5.92c-5.53,3.19-10.82,6.9-12.42,9.68s-2.17,9.21-2.17,15.6.56,12.82,2.17,15.6c1.85,3.21,8.5,7.65,14.94,11.07l.19.05Z"></path><path d="M391.87,49.66v-12.82c0-1.95-1.1-2.89-3.29-2.89h-20.51c-2.15,0-3.24.95-3.24,2.89v12.82c0,1.9,1.1,2.89,3.24,2.89h20.51c2.2,0,3.29-1,3.29-2.89ZM400,36.83v12.82c0,6.44-5.09,11.03-11.43,11.03h-20.51c-6.29,0-11.38-4.54-11.38-11.03v-12.82c0-6.44,5.09-11.08,11.38-11.08h20.51c6.34,0,11.43,4.59,11.43,11.08ZM352.85,25.75v26.95c0,4.39-3.59,7.98-7.98,7.98h-.15l-21.01-23.5v15.52c0,4.39-3.59,8.03-7.98,8.03h-.15v-26.95c0-4.39,3.59-8.03,7.98-8.03h.15l21.01,23.4v-15.37c0-4.39,3.59-8.03,7.98-8.03h.15ZM311.73,33.79v26.95h-.15c-4.39,0-7.98-3.64-7.98-8.03v-26.95h.15c4.39,0,7.98,3.64,7.98,8.03ZM276.4,60.68v-26.75h-15.72c0-4.59,3.54-8.18,7.99-8.18h31.69c0,4.64-3.59,8.18-8.03,8.18h-7.73v18.76c0,4.44-3.59,7.98-8.18,7.98ZM231.11,47.31c-.75,0-1.4.65-1.4,1.45v3.79h30.29c0,4.59-3.54,8.18-7.98,8.18h-30.44v-13.57c0-4.39,3.59-7.98,7.98-7.98h30.44c0,4.59-3.54,8.13-7.98,8.13h-20.91ZM221.58,33.94v-.15c0-4.39,3.59-8.03,7.98-8.03h30.44v.2c0,4.39-3.59,7.98-7.98,7.98h-30.44ZM188.84,47.31c-.75,0-1.4.65-1.4,1.45v3.79h30.29c0,4.59-3.54,8.18-7.98,8.18h-30.44v-13.57c0-4.39,3.59-7.98,7.99-7.98h30.44c0,4.59-3.54,8.13-7.98,8.13h-20.91ZM179.31,33.94v-.15c0-4.39,3.59-8.03,7.99-8.03h30.44v.2c0,4.39-3.59,7.98-7.98,7.98h-30.44ZM92.69,25.75h31.69c4.44,0,7.98,3.59,7.98,8.18h-15.72v18.76c0,4.44-3.59,7.98-8.18,7.98v-26.75h-7.73c-4.44,0-8.03-3.54-8.03-8.18ZM139.15,41.22h25.15c4.79,0,4.79-7.29,0-7.29h-22.7c-2.94,0-5.49-1.45-6.94-3.99l-2.3-4.19h31.94c6.49,0,11.78,5.34,11.78,11.83s-5.29,11.78-11.78,11.78h-.82l6.59,11.38h-9.43l-6.58-11.38h-6.72v11.38c-4.59,0-8.18-2.52-8.18-5.67v-5.7h0v-8.13Z"></path></svg>"""

ICON_PHONE_SVG = """<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/></svg>"""

ICON_SYNC_SVG = """<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/></svg>"""

ICON_LOCK_SVG = """<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="display:inline-block; vertical-align:-1px;"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>"""


# Přesné GPS souřadnice měst pro vykreslení na mapě
CITY_COORDS: List[Tuple[str, float, float, str]] = [
    ("dresden", 51.0504, 13.7373, "Dresden (DE)"),
    ("linz", 48.3069, 14.2858, "Linz (AT)"),
    ("katowice", 50.2649, 19.0238, "Katowice (PL)"),
    ("žilina", 49.2231, 18.7394, "Žilina (SK)"),
    ("zilina", 49.2231, 18.7394, "Žilina (SK)"),
    ("lyon", 45.7640, 4.8357, "Lyon (FR)"),
    ("orlová", 49.8453, 18.4301, "Orlová"),
    ("orlova", 49.8453, 18.4301, "Orlová"),
    ("žamberk", 50.0860, 16.4674, "Žamberk"),
    ("zamberk", 50.0860, 16.4674, "Žamberk"),
    ("litomyšl", 49.8680, 16.3129, "Litomyšl"),
    ("litomysl", 49.8680, 16.3129, "Litomyšl"),
    ("mladá boleslav", 50.4113, 14.9032, "Mladá Boleslav"),
    ("mikulov", 48.8056, 16.6378, "Mikulov / Pálava"),
    ("pálava", 48.8056, 16.6378, "Mikulov / Pálava"),
    ("olomouc", 49.5938, 17.2509, "Olomouc"),
    ("cheb", 50.0796, 12.3739, "Cheb"),
    ("praha 3", 50.0878, 14.4524, "Praha 3 – Žižkov"),
    ("žižkov", 50.0878, 14.4524, "Praha 3 – Žižkov"),
    ("praha", 50.0755, 14.4378, "Praha"),
    ("třebíč", 49.2149, 15.8817, "Třebíč"),
    ("trebic", 49.2149, 15.8817, "Třebíč"),
    ("plzeň", 49.7384, 13.3736, "Plzeň"),
    ("plzen", 49.7384, 13.3736, "Plzeň"),
    ("brno-venkov", 49.1522, 16.5645, "Brno-venkov"),
    ("brno", 49.1951, 16.6068, "Brno"),
    ("hradec králové", 50.2092, 15.8328, "Hradec Králové"),
    ("ostrava", 49.8209, 18.2625, "Ostrava"),
    ("liberec", 50.7663, 15.0543, "Liberec"),
    ("české budějovice", 48.9745, 14.4743, "České Budějovice"),
    ("pardubice", 50.0343, 15.7812, "Pardubice"),
    ("zlín", 49.2264, 17.6707, "Zlín"),
    ("jihlava", 49.3961, 15.5912, "Jihlava"),
    ("karlovy vary", 50.2325, 12.8712, "Karlovy Vary"),
    ("ústí nad labem", 50.6607, 14.0323, "Ústí nad Labem"),
    ("wien", 48.2082, 16.3738, "Wien (AT)"),
    ("münchen", 48.1351, 11.5820, "München (DE)"),
    ("berlin", 52.5200, 13.4050, "Berlin (DE)"),
    ("bratislava", 48.1486, 17.1077, "Bratislava (SK)"),
    ("warszawa", 52.2297, 21.0122, "Warszawa (PL)"),
    ("kraków", 50.0647, 19.9450, "Kraków (PL)"),
]


def resolve_lead_coords(lead: Dict[str, Any]) -> Tuple[float, float, str]:
    """Vrátí (lat, lng, krátký_název_města) pro libovolnou zakázku nebo poptávku."""
    haystack = f"{lead.get('location') or ''} {lead.get('contracting_authority') or ''} {lead.get('title') or ''}".lower()
    lead_id = int(lead.get("id") or 1)
    # Drobný deterministický offset při více bodech ve stejném městě (např. Orlová 2x)
    jitter_lat = ((lead_id % 5) - 2) * 0.012
    jitter_lng = ((lead_id % 7) - 3) * 0.015

    for key, lat, lng, label in CITY_COORDS:
        if key in haystack:
            return round(lat + jitter_lat, 4), round(lng + jitter_lng, 4), label

    country = (lead.get("country") or "CZ").upper()
    fallback_by_country = {
        "CZ": (49.8175, 15.4730, "Česká republika"),
        "DE": (51.1657, 10.4515, "Německo"),
        "AT": (47.5162, 14.5501, "Rakousko"),
        "PL": (51.9194, 19.1451, "Polsko"),
        "SK": (48.6690, 19.6990, "Slovensko"),
        "FR": (46.2276, 2.2137, "Francie"),
    }
    base_lat, base_lng, base_lbl = fallback_by_country.get(country, (49.95, 14.55, country))
    return round(base_lat + jitter_lat, 4), round(base_lng + jitter_lng, 4), base_lbl


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="cs">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>FUS | Treetino & Wattino</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <style>
        :root {
            --bg-page: #f3f4f6;
            --bg-white: #ffffff;
            --bg-black: #09090b;
            --bg-subtle: #f8fafc;
            --border-gray: #d4d4d8;
            --border-light: #e4e4e7;
            --text-black: #09090b;
            --text-dark: #27272a;
            --text-gray: #52525b;
            --text-muted: #71717a;
            --blue-primary: #2563eb;
            --blue-dark: #1d4ed8;
            --blue-sky: #0284c7;
            --blue-tint: #eff6ff;
            --blue-border: #bfdbfe;
        }

        * { box-sizing: border-box; margin: 0; padding: 0; }

        body {
            font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background-color: var(--bg-page);
            color: var(--text-black);
            min-height: 100vh;
            -webkit-font-smoothing: antialiased;
        }

        /* Horní černá navigační lišta se všemi Questy */
        .topbar {
            background-color: var(--bg-black);
            color: #ffffff;
            border-bottom: 1px solid #27272a;
            position: sticky;
            top: 0;
            z-index: 1000;
        }
        .topbar-inner {
            max-width: 1400px;
            margin: 0 auto;
            padding: 0 24px;
            height: 60px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 20px;
        }
        .brand-lockup {
            display: flex;
            align-items: center;
            gap: 14px;
            text-decoration: none;
            color: #ffffff;
            flex-shrink: 0;
        }
        .logo-svg {
            height: 22px;
            width: auto;
            fill: #ffffff;
            display: block;
        }
        .brand-sep {
            width: 1px;
            height: 18px;
            background: #3f3f46;
        }
        .brand-fus {
            font-family: "JetBrains Mono", monospace;
            font-size: 12px;
            font-weight: 600;
            letter-spacing: 0.08em;
            color: #ffffff;
        }

        /* Hlavní menu — jednotlivé Questy */
        .quest-nav {
            display: flex;
            align-items: center;
            gap: 4px;
            flex-wrap: wrap;
        }
        .quest-link {
            text-decoration: none;
            color: #a1a1aa;
            font-size: 13px;
            font-weight: 500;
            padding: 8px 13px;
            border-radius: 6px;
            transition: all 0.15s ease;
            display: inline-flex;
            align-items: center;
            gap: 6px;
            white-space: nowrap;
        }
        .quest-link:hover {
            color: #ffffff;
            background: #18181b;
        }
        .quest-link.active {
            color: #ffffff;
            background: var(--blue-primary);
            font-weight: 600;
        }
        .quest-count {
            font-family: "JetBrains Mono", monospace;
            font-size: 11px;
            padding: 1px 6px;
            border-radius: 4px;
            background: rgba(255, 255, 255, 0.14);
            color: #ffffff;
        }
        .quest-link.active .quest-count {
            background: rgba(0, 0, 0, 0.25);
        }

        .nav-right {
            display: flex;
            align-items: center;
            gap: 6px;
            flex-shrink: 0;
        }
        .util-link {
            text-decoration: none;
            color: #a1a1aa;
            font-size: 12px;
            font-weight: 500;
            padding: 6px 10px;
            border-radius: 5px;
            border: 1px solid #27272a;
        }
        .util-link:hover, .util-link.active {
            color: #ffffff;
            border-color: #52525b;
            background: #18181b;
        }
        .btn-sync {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: #ffffff;
            color: #09090b;
            text-decoration: none;
            font-size: 12px;
            font-weight: 600;
            padding: 6px 12px;
            border-radius: 5px;
            border: 1px solid #ffffff;
            cursor: pointer;
        }
        .btn-sync:hover {
            background: #e4e4e7;
        }

        .container {
            max-width: 1400px;
            margin: 0 auto;
            padding: 24px 24px 56px 24px;
        }

        /* Kompaktní hlavička sekce */
        .page-bar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 18px;
            gap: 16px;
            flex-wrap: wrap;
        }
        .page-title {
            font-size: 20px;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: var(--text-black);
        }
        .page-sub {
            font-size: 12.5px;
            color: var(--text-gray);
            margin-top: 2px;
        }

        /* 6 Stručných karet Questů nahoře */
        .quest-cards {
            display: grid;
            grid-template-columns: repeat(6, 1fr);
            gap: 10px;
            margin-bottom: 18px;
        }
        .q-card {
            background: var(--bg-white);
            border: 1px solid var(--border-gray);
            border-radius: 8px;
            padding: 16px 18px;
            text-decoration: none;
            color: var(--text-black);
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
        }
        .q-card:hover {
            border-color: var(--text-black);
            box-shadow: 0 2px 8px rgba(0,0,0,0.05);
        }
        .q-card-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 8px;
        }
        .q-dot-label {
            display: inline-flex;
            align-items: center;
            gap: 7px;
            font-size: 11px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: var(--text-gray);
        }
        .q-dot {
            width: 9px;
            height: 9px;
            border-radius: 50%;
            display: inline-block;
        }
        .q-num {
            font-family: "JetBrains Mono", monospace;
            font-size: 26px;
            font-weight: 700;
            color: var(--text-black);
            line-height: 1;
        }
        .q-name {
            font-size: 14.5px;
            font-weight: 600;
            color: var(--text-black);
        }
        .q-meta {
            font-size: 12px;
            color: var(--text-muted);
            margin-top: 3px;
        }

        /* Box s interaktivní mapou */
        .map-section {
            background: var(--bg-white);
            border: 1px solid var(--border-gray);
            border-radius: 8px;
            overflow: hidden;
            margin-bottom: 18px;
        }
        .map-toolbar {
            padding: 12px 18px;
            border-bottom: 1px solid var(--border-light);
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            flex-wrap: wrap;
            background: var(--bg-white);
        }
        .map-title {
            font-size: 13.5px;
            font-weight: 600;
            color: var(--text-black);
        }
        .map-legend {
            display: flex;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
        }
        .legend-btn {
            display: inline-flex;
            align-items: center;
            gap: 7px;
            padding: 5px 11px;
            border-radius: 5px;
            border: 1px solid var(--border-gray);
            background: var(--bg-white);
            color: var(--text-dark);
            font-family: inherit;
            font-size: 12px;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.15s ease;
        }
        .legend-btn:hover {
            border-color: var(--text-black);
        }
        .legend-btn.active {
            background: var(--bg-black);
            color: #ffffff;
            border-color: var(--bg-black);
        }
        #fus-map {
            width: 100%;
            height: 500px;
            background: #dbeafe;
        }
        #fus-map .leaflet-tile-pane {
            filter: grayscale(100%) sepia(42%) hue-rotate(186deg) saturate(210%) brightness(96%) contrast(106%);
        }

        /* Vlastní štítky bodů na mapě */
        .map-pin-wrap {
            display: inline-flex;
            align-items: center;
            gap: 5px;
            white-space: nowrap;
            position: relative;
        }
        .map-pin-wrap.dir-left {
            flex-direction: row-reverse;
            transform: translateX(-100%);
        }
        .map-pin-wrap.dir-top {
            flex-direction: column-reverse;
            transform: translate(-50%, -100%);
        }
        .map-pin-wrap.dir-bottom {
            flex-direction: column;
            transform: translate(-50%, 0);
        }
        .map-pin-dot {
            width: 14px;
            height: 14px;
            border-radius: 50%;
            border: 2.5px solid #ffffff;
            box-shadow: 0 2px 5px rgba(0,0,0,0.45);
            flex-shrink: 0;
        }
        .map-pin-tag {
            font-family: "Inter", sans-serif;
            font-size: 11px;
            font-weight: 700;
            padding: 3px 8px;
            border-radius: 5px;
            box-shadow: 0 2px 6px rgba(0,0,0,0.28);
            line-height: 1.2;
        }
        .badge-yellow {
            background: #facc15;
            color: #09090b;
            border: 1px solid #eab308;
        }

        /* Kompaktní lišta fází */
        .phase-bar {
            display: grid;
            grid-template-columns: repeat(6, 1fr);
            gap: 8px;
            margin-bottom: 18px;
        }
        .phase-item {
            background: var(--bg-white);
            border: 1px solid var(--border-gray);
            border-radius: 6px;
            padding: 10px 14px;
            display: flex;
            align-items: center;
            justify-content: space-between;
        }
        .phase-lbl {
            font-size: 11.5px;
            font-weight: 500;
            color: var(--text-gray);
        }
        .phase-num {
            font-family: "JetBrains Mono", monospace;
            font-size: 16px;
            font-weight: 700;
            color: var(--text-black);
        }

        /* Tabulky */
        .table-card {
            background: var(--bg-white);
            border: 1px solid var(--border-gray);
            border-radius: 8px;
            overflow-x: auto;
        }
        .table-header-bar {
            padding: 12px 18px;
            border-bottom: 1px solid var(--border-light);
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            flex-wrap: wrap;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            text-align: left;
        }
        th {
            background: #f8fafc;
            padding: 10px 16px;
            font-size: 11px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: var(--text-gray);
            border-bottom: 1px solid var(--border-gray);
        }
        td {
            padding: 12px 16px;
            border-bottom: 1px solid var(--border-light);
            vertical-align: top;
            font-size: 13px;
            color: var(--text-dark);
        }
        tr:last-child td { border-bottom: none; }
        tr:hover td { background: #f8fafc; }

        /* Odznaky v paletě Černá / Šedá / Bílá / Modrá */
        .badge {
            display: inline-flex;
            align-items: center;
            gap: 5px;
            padding: 3px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 600;
            font-family: "JetBrains Mono", monospace;
            white-space: nowrap;
        }
        .badge-blue {
            background: var(--blue-primary);
            color: #ffffff;
        }
        .badge-black {
            background: var(--bg-black);
            color: #ffffff;
        }
        .badge-sky {
            background: var(--blue-tint);
            color: var(--blue-dark);
            border: 1px solid var(--blue-border);
        }
        .badge-gray {
            background: #f4f4f5;
            color: var(--text-dark);
            border: 1px solid var(--border-gray);
        }

        .lead-title {
            font-weight: 600;
            color: var(--text-black);
            font-size: 13.5px;
            margin-bottom: 3px;
        }
        .lead-desc {
            color: var(--text-gray);
            font-size: 12.5px;
            line-height: 1.45;
        }
        .config-box {
            margin-top: 6px;
            padding: 6px 10px;
            border-radius: 5px;
            background: var(--blue-tint);
            border: 1px solid var(--blue-border);
            color: var(--blue-dark);
            font-size: 12px;
            font-weight: 500;
        }
        .trans-box {
            margin-top: 6px;
            padding: 6px 10px;
            border-radius: 5px;
            background: #f4f4f5;
            border-left: 3px solid var(--bg-black);
            font-size: 12px;
            color: var(--text-dark);
        }
        .call-link {
            display: inline-flex;
            align-items: center;
            gap: 5px;
            margin-top: 4px;
            padding: 3px 8px;
            border-radius: 4px;
            background: #f4f4f5;
            border: 1px solid var(--border-gray);
            color: var(--text-black);
            text-decoration: none;
            font-family: "JetBrains Mono", monospace;
            font-size: 11.5px;
            font-weight: 500;
        }
        .call-link:hover {
            background: var(--bg-black);
            color: #ffffff;
        }

        .filter-row {
            display: flex;
            align-items: center;
            gap: 6px;
            flex-wrap: wrap;
        }
        .f-chip {
            text-decoration: none;
            font-size: 12px;
            font-weight: 500;
            padding: 5px 10px;
            border-radius: 5px;
            border: 1px solid var(--border-gray);
            background: var(--bg-white);
            color: var(--text-dark);
        }
        .f-chip:hover { border-color: var(--text-black); }
        .f-chip.active {
            background: var(--bg-black);
            color: #ffffff;
            border-color: var(--bg-black);
        }

        @media (max-width: 1024px) {
            .quest-cards { grid-template-columns: repeat(2, 1fr); }
            .phase-bar { grid-template-columns: repeat(3, 1fr); }
            .topbar-inner { height: auto; padding: 12px 16px; flex-wrap: wrap; }
        }
    </style>
</head>
<body>
    <header class="topbar">
        <div class="topbar-inner">
            <a href="/" class="brand-lockup">
                """ + TREETINO_LOGO_SVG + """
                <div class="brand-sep"></div>
                <div class="brand-fus">FUS</div>
            </a>

            <!-- HLAVNÍ MENU QUESTŮ -->
            <nav class="quest-nav">
                <a href="/" class="quest-link {{TAB_ACTIVE_DASHBOARD}}">
                    <span>Přehled & Mapa</span>
                </a>
                <a href="/?brand=Treetino" class="quest-link {{TAB_ACTIVE_TREETINO}}">
                    <span>VZ Treetino CZ / EU</span>
                </a>
                <a href="/radar" class="quest-link {{TAB_ACTIVE_RADAR}}">
                    <span>Potenciální zakázky</span>
                </a>
                <a href="/?brand=Wattino" class="quest-link {{TAB_ACTIVE_WATTINO}}">
                    <span>Poptávky Wattino</span>
                </a>
                <a href="/hr" class="quest-link {{TAB_ACTIVE_HR}}">
                    <span>HR oddělení</span>
                </a>
                <a href="/social" class="quest-link {{TAB_ACTIVE_SOCIAL}}">
                    <span>Sociální sítě</span>
                </a>
                <a href="/granty" class="quest-link {{TAB_ACTIVE_GRANTS}}">
                    """ + ICON_LOCK_SVG + """
                    <span>Granty</span>
                </a>
            </nav>

            <div class="nav-right">
                <a href="/api-pro-it" class="util-link {{TAB_ACTIVE_API}}">API</a>
                <a href="/nastaveni" class="util-link {{TAB_ACTIVE_SETTINGS}}">Nastavení</a>
                <a href="/api/trigger-scan" class="btn-sync">
                    """ + ICON_SYNC_SVG + """
                    <span>Synchronizovat</span>
                </a>
            </div>
        </div>
    </header>

    <main class="container">
        {{CONTENT}}
    </main>
</body>
</html>
"""


ALLOWED_SETTINGS_KEYS = {
    "EMAIL_PASSWORD",
    "NOTIFY_EMAIL",
    "TREETINO_CATALOG_URL",
    "HR_ONEPAGER_CS_URL",
    "HR_ONEPAGER_EN_URL",
    "HR_DAILY_TARGET",
    "META_ACCESS_TOKEN",
    "LINKEDIN_ACCESS_TOKEN",
    "X_API_KEY",
    "EPOPTAVKA_USER",
    "EPOPTAVKA_PASSWORD",
    "AAAPOPTAVKA_USER",
    "AAAPOPTAVKA_PASSWORD",
}

SECRET_SETTINGS_KEYS = {
    "EMAIL_PASSWORD",
    "META_ACCESS_TOKEN",
    "LINKEDIN_ACCESS_TOKEN",
    "X_API_KEY",
    "EPOPTAVKA_PASSWORD",
    "AAAPOPTAVKA_PASSWORD",
}


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _safe_return_url(url: str) -> str:
    u = (url or "/").strip()
    if u.startswith("/") and not u.startswith("//") and "\r" not in u and "\n" not in u:
        return u
    return "/"


def _safe_http_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    parsed = urllib.parse.urlparse(u)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return u
    return ""


def _is_loopback(ip: str) -> bool:
    return ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def _verify_admin_credentials(username: str, password: str) -> bool:
    expected_user = Config.ADMIN_USERNAME or "admin"
    if not hmac.compare_digest(username, expected_user):
        return False

    pw_hash = (Config.ADMIN_PASSWORD_HASH or "").strip()
    if pw_hash:
        parts = pw_hash.split("$")
        if len(parts) == 3 and parts[0] == "pbkdf2_sha256":
            salt, expected_hex = parts[1], parts[2]
            derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000).hex()
            return hmac.compare_digest(derived, expected_hex)
        return False

    if Config.ADMIN_PASSWORD:
        return hmac.compare_digest(password, Config.ADMIN_PASSWORD)

    return False


def _read_env_dict() -> Dict[str, str]:
    env: Dict[str, str] = {}
    path = ENV_PATH if ENV_PATH.exists() else BASE_DIR / ".env.example"
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def _save_env_dict(data: Dict[str, str]):
    env = _read_env_dict()
    for k, v in data.items():
        if k not in ALLOWED_SETTINGS_KEYS:
            continue
        clean_v = str(v or "").replace("\r", "").replace("\n", "").replace('"', "")
        # Prázdná hodnota u tajného pole zachová původní heslo/token
        if k in SECRET_SETTINGS_KEYS and not clean_v:
            continue
        env[k] = clean_v
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        for k, v in env.items():
            safe_v = str(v).replace("\r", "").replace("\n", "").replace('"', "")
            f.write(f'{k}="{safe_v}"\n')
    Config.reload()


def _render_reply_evaluation_box(
    source_type: str,
    item_id: int,
    reply_text: str,
    current_rating: str,
    return_url: str = "/",
    sender_label: str = "Odpověď",
) -> str:
    """Vykreslí evidovanou odpověď + 3 barevná tlačítka hodnocení (Zelená / Oranžová / Červená)."""
    if not reply_text:
        return ""

    rt = (current_rating or "").upper()
    if rt == "INTERESTED":
        status_chip = '<span style="background:#16a34a; color:#ffffff; padding:2px 8px; border-radius:4px; font-size:10.5px; font-weight:700;">ZELENÁ · MAJÍ ZÁJEM (VYŘEŠENO)</span>'
        border_col = "#16a34a"
        bg_col = "#f0fdf4"
    elif rt == "MAYBE":
        status_chip = '<span style="background:#ea580c; color:#ffffff; padding:2px 8px; border-radius:4px; font-size:10.5px; font-weight:700;">ORANŽOVÁ · HEZKÉ, ALE… (KE KONTROLE)</span>'
        border_col = "#ea580c"
        bg_col = "#fff7ed"
    elif rt == "NOT_INTERESTED":
        status_chip = '<span style="background:#dc2626; color:#ffffff; padding:2px 8px; border-radius:4px; font-size:10.5px; font-weight:700;">ČERVENÁ · NEZÁJEM (UZAVŘENO)</span>'
        border_col = "#dc2626"
        bg_col = "#fef2f2"
    else:
        status_chip = '<span style="background:#dc2626; color:#ffffff; padding:2px 8px; border-radius:4px; font-size:10.5px; font-weight:700;">HOŘÍ · ČEKÁ NA VAŠE OHODNOCENÍ</span>'
        border_col = "#dc2626"
        bg_col = "#fef2f2"

    btn_g_style = "background:#16a34a; color:#ffffff; border:2px solid #14532d;" if rt == "INTERESTED" else "background:#ffffff; color:#15803d; border:1.5px solid #16a34a;"
    btn_o_style = "background:#ea580c; color:#ffffff; border:2px solid #7c2d12;" if rt == "MAYBE" else "background:#ffffff; color:#c2410c; border:1.5px solid #ea580c;"
    btn_r_style = "background:#dc2626; color:#ffffff; border:2px solid #7f1d1d;" if rt == "NOT_INTERESTED" else "background:#ffffff; color:#b91c1c; border:1.5px solid #dc2626;"

    safe_sender = _esc(sender_label)
    safe_reply = _esc(reply_text)
    safe_return = _esc(_safe_return_url(return_url))
    safe_source = _esc(source_type)

    return f"""
    <div style="margin-top:8px; padding:10px 12px; border-radius:7px; background:{bg_col}; border:1px solid {border_col}; border-left:4px solid {border_col};">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:5px;">
            <span style="font-size:11px; font-weight:700; text-transform:uppercase; color:#09090b;">💬 {safe_sender}</span>
            {status_chip}
        </div>
        <div style="font-size:12.5px; color:#09090b; line-height:1.45; font-weight:500; margin-bottom:8px;">
            „{safe_reply}“
        </div>
        <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
            <span style="font-size:11px; font-weight:600; color:#52525b; margin-right:2px;">Ohodnotit případ:</span>
            <form method="POST" action="/api/rate-reply" style="display:inline;">
                <input type="hidden" name="source_type" value="{safe_source}">
                <input type="hidden" name="item_id" value="{int(item_id)}">
                <input type="hidden" name="rating" value="INTERESTED">
                <input type="hidden" name="return_url" value="{safe_return}">
                <button type="submit" style="{btn_g_style} padding:4px 10px; border-radius:5px; font-size:11px; font-weight:700; cursor:pointer;">
                    ● Mají zájem
                </button>
            </form>
            <form method="POST" action="/api/rate-reply" style="display:inline;">
                <input type="hidden" name="source_type" value="{safe_source}">
                <input type="hidden" name="item_id" value="{int(item_id)}">
                <input type="hidden" name="rating" value="MAYBE">
                <input type="hidden" name="return_url" value="{safe_return}">
                <button type="submit" style="{btn_o_style} padding:4px 10px; border-radius:5px; font-size:11px; font-weight:700; cursor:pointer;">
                    ● Hezké, ale...
                </button>
            </form>
            <form method="POST" action="/api/rate-reply" style="display:inline;">
                <input type="hidden" name="source_type" value="{safe_source}">
                <input type="hidden" name="item_id" value="{int(item_id)}">
                <input type="hidden" name="rating" value="NOT_INTERESTED">
                <input type="hidden" name="return_url" value="{safe_return}">
                <button type="submit" style="{btn_r_style} padding:4px 10px; border-radius:5px; font-size:11px; font-weight:700; cursor:pointer;">
                    ● Nezájem
                </button>
            </form>
        </div>
    </div>
    """


def _build_social_graphic_svg(post: Dict[str, Any], large: bool = False) -> str:
    """Vygeneruje vizuální grafiku (SVG kartu) pro náhled postu na sociální sítě."""
    brand = post.get("brand") or "Treetino"
    platform = (post.get("platform") or "LINKEDIN").upper()
    topic = (post.get("topic") or "").replace('"', "&quot;")
    short_topic = topic.split("]")[-1].strip() if "]" in topic else topic
    if len(short_topic) > 54:
        short_topic = short_topic[:52] + "…"

    is_treetino = brand == "Treetino"
    bg_main = "#09090b" if is_treetino else "#1e293b"
    accent = "#2563eb" if is_treetino else "#facc15"
    accent_txt = "#ffffff" if is_treetino else "#09090b"
    badge_txt = "TREETINO · SMART ENERGY TREE" if is_treetino else "WATTINO · ČEZ ESCO PARTNER"
    metric_left = "49,8 kW" if "49,8" in topic or "50 kW" in topic or "V1" in topic else ("99,6 kW" if "100 kW" in topic else "24 / 7")
    metric_sub = "Půdorys pouze 1 m² · FVE + Vítr" if is_treetino else "Fotovoltaika & Elektro na klíč"
    h_px = 290 if large else 155

    return f"""
    <svg viewBox="0 0 600 320" width="100%" height="{h_px}" style="display:block; background:{bg_main}; border-radius:6px;" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <pattern id="grid_{post['id']}" width="30" height="30" patternUnits="userSpaceOnUse">
                <path d="M 30 0 L 0 0 0 30" fill="none" stroke="rgba(255,255,255,0.06)" stroke-width="1"/>
            </pattern>
        </defs>
        <rect width="600" height="320" fill="url(#grid_{post['id']})" />
        <circle cx="490" cy="155" r="105" fill="{accent}" fill-opacity="0.16" stroke="{accent}" stroke-width="1.5" stroke-dasharray="5,5"/>
        <circle cx="490" cy="155" r="68" fill="{accent}" fill-opacity="0.26" />
        <!-- Architektonický symbol stromu / soláru -->
        <line x1="490" y1="225" x2="490" y2="120" stroke="#ffffff" stroke-width="5" stroke-linecap="round"/>
        <line x1="490" y1="155" x2="455" y2="125" stroke="#ffffff" stroke-width="3.5" stroke-linecap="round"/>
        <line x1="490" y1="145" x2="525" y2="115" stroke="#ffffff" stroke-width="3.5" stroke-linecap="round"/>
        <circle cx="490" cy="108" r="14" fill="{accent}" stroke="#ffffff" stroke-width="2.5"/>
        <circle cx="452" cy="122" r="10" fill="{accent}" stroke="#ffffff" stroke-width="2"/>
        <circle cx="528" cy="112" r="10" fill="{accent}" stroke="#ffffff" stroke-width="2"/>
        <rect x="462" y="225" width="56" height="8" rx="3" fill="{accent}"/>

        <!-- Horní štítek -->
        <rect x="28" y="26" width="235" height="24" rx="4" fill="{accent}"/>
        <text x="38" y="42" fill="{accent_txt}" font-family="Inter, sans-serif" font-size="10.5" font-weight="700" letter-spacing="1">{badge_txt}</text>

        <!-- Hlavní metrika -->
        <text x="28" y="118" fill="#ffffff" font-family="JetBrains Mono, monospace" font-size="52" font-weight="700">{metric_left}</text>
        <text x="28" y="146" fill="#93c5fd" font-family="Inter, sans-serif" font-size="14" font-weight="600">{metric_sub}</text>

        <!-- Téma postu -->
        <line x1="28" y1="176" x2="365" y2="176" stroke="rgba(255,255,255,0.18)" stroke-width="1"/>
        <text x="28" y="206" fill="#f4f4f5" font-family="Inter, sans-serif" font-size="14.5" font-weight="700">{short_topic}</text>
        <text x="28" y="232" fill="#a1a1aa" font-family="JetBrains Mono, monospace" font-size="11">{platform} · {post.get('scheduled_for') or ''} · {post.get('language') or 'CS'}</text>
        <text x="28" y="292" fill="#71717a" font-family="JetBrains Mono, monospace" font-size="10.5">www.treetino.eu  |  www.wattino.eu</text>
    </svg>
    """


def _render_page(active_tab: str, content_html: str) -> bytes:
    tabs = [
        "{{TAB_ACTIVE_DASHBOARD}}",
        "{{TAB_ACTIVE_TREETINO}}",
        "{{TAB_ACTIVE_RADAR}}",
        "{{TAB_ACTIVE_WATTINO}}",
        "{{TAB_ACTIVE_HR}}",
        "{{TAB_ACTIVE_SOCIAL}}",
        "{{TAB_ACTIVE_GRANTS}}",
        "{{TAB_ACTIVE_API}}",
        "{{TAB_ACTIVE_SETTINGS}}",
    ]
    page = HTML_TEMPLATE
    for t in tabs:
        page = page.replace(t, "active" if t == active_tab else "")
    page = page.replace("{{CONTENT}}", content_html)
    return page.encode("utf-8")


class DashboardHandler(BaseHTTPRequestHandler):
    def _send_json(self, status_code: int, data: Any):
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))

    def _check_api_auth(self) -> bool:
        """Ověří Bearer token pro všechny /api/v1/* endpointy (mimo /api/v1/health)."""
        expected = (Config.API_AUTH_TOKEN or "").strip()
        if not expected:
            self._send_json(503, {"error": "API_AUTH_TOKEN není nakonfigurován na serveru."})
            return False

        auth_header = self.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            self._send_json(401, {"error": "Chybí Authorization: Bearer <token>."})
            return False

        token = auth_header[7:].strip()
        if not hmac.compare_digest(token, expected):
            self._send_json(403, {"error": "Neplatný API token."})
            return False
        return True

    def _check_ui_auth(self) -> bool:
        """Ověří HTTP Basic Auth pro dashboard. Bez hesla povolí přístup pouze z localhostu."""
        has_password = bool((Config.ADMIN_PASSWORD or "").strip() or (Config.ADMIN_PASSWORD_HASH or "").strip())
        client_ip = self.client_address[0] if self.client_address else ""

        if not has_password:
            if _is_loopback(client_ip):
                return True
            self.send_response(503)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Dashboard authentication is not configured (set ADMIN_PASSWORD or ADMIN_PASSWORD_HASH).")
            return False

        auth_header = self.headers.get("Authorization", "")
        if auth_header.startswith("Basic "):
            try:
                decoded = base64.b64decode(auth_header[6:].strip()).decode("utf-8")
                if ":" in decoded:
                    user, pw = decoded.split(":", 1)
                    if _verify_admin_credentials(user, pw):
                        return True
            except Exception:
                pass

        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="FUS Dashboard"')
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Authentication required.")
        return False

    def do_OPTIONS(self):
        self._send_json(200, {"ok": True})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path.startswith("/api/v1/"):
            if not self._check_api_auth():
                return
        else:
            if not self._check_ui_auth():
                return

        if path.startswith("/api/v1/leads/") and path.endswith("/link-quote"):
            parts = path.strip("/").split("/")
            try:
                lead_id = int(parts[3])
                content_length = int(self.headers.get("Content-Length", 0))
                payload = json.loads(self.rfile.read(content_length).decode("utf-8"))

                quote_id = payload.get("quote_id") or payload.get("external_quote_id") or ""
                raw_quote_url = payload.get("quote_url", "")
                quote_url = _safe_http_url(raw_quote_url) if raw_quote_url else ""
                if raw_quote_url and not quote_url:
                    return self._send_json(400, {"error": "Neplatné quote_url (povoleno pouze http/https)."})
                amount = payload.get("quote_amount", "")
                brand = payload.get("brand", "Treetino")
                auto_send = bool(payload.get("auto_send", True))

                link_external_quote(lead_id, quote_id, quote_url, amount, brand)

                sent_now = False
                conn = get_db_connection()
                lead_row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
                conn.close()

                if lead_row and auto_send and lead_row["client_email"]:
                    from offer_generator import generate_treetino_bilingual_offer
                    from mailer import Mailer
                    from database import schedule_offer
                    lead_dict = dict(lead_row)
                    bilingual = generate_treetino_bilingual_offer(
                        client_name=lead_dict.get("client_name") or "",
                        location=lead_dict.get("location") or "",
                        title=lead_dict.get("title") or "",
                        description=lead_dict.get("description") or "",
                        country=lead_dict.get("country") or "CZ",
                        sector=lead_dict.get("sector") or "FVE",
                        quote_url=quote_url,
                        quote_amount=amount,
                        requested_kw=float(lead_dict.get("requested_kw") or 0.0)
                    )
                    schedule_offer(
                        lead_id,
                        bilingual["subject"],
                        bilingual["body_text"],
                        bilingual["body_html"],
                        datetime.now(),
                        subject_cs=bilingual["subject_cs"],
                        body_cs=bilingual["body_cs"]
                    )
                    if not Config.DRY_RUN and Mailer().send_offer(lead_dict["client_email"], bilingual["subject"], bilingual["body_text"], bilingual["body_html"], lead_id):
                        mark_offer_sent(lead_id)
                        sent_now = True

                return self._send_json(200, {
                    "success": True,
                    "lead_id": lead_id,
                    "brand": brand,
                    "offer_sent": sent_now,
                    "dry_run": Config.DRY_RUN,
                    "quote_id": quote_id
                })
            except Exception as e:
                return self._send_json(400, {"error": str(e)})

        if path == "/api/rate-reply":
            content_length = int(self.headers.get("Content-Length", 0))
            post_data = self.rfile.read(content_length).decode("utf-8")
            params = urllib.parse.parse_qs(post_data)
            source_type = params.get("source_type", ["LEAD"])[0]
            item_id = int(params.get("item_id", ["0"])[0])
            rating = params.get("rating", ["INTERESTED"])[0]
            return_url = _safe_return_url(params.get("return_url", ["/"])[0])
            if item_id > 0:
                from database import rate_reply
                rate_reply(source_type, item_id, rating)
            self.send_response(303)
            self.send_header("Location", return_url)
            self.end_headers()
            return

        if path == "/social/action":
            content_length = int(self.headers.get("Content-Length", 0))
            post_data = self.rfile.read(content_length).decode("utf-8")
            params = urllib.parse.parse_qs(post_data)
            action = params.get("action", [""])[0].upper()
            post_id = int(params.get("post_id", ["0"])[0])
            new_status = params.get("status", ["SCHEDULED"])[0]

            from database import update_social_post_status
            from social_content import SocialPublisher

            if action == "APPROVE_ALL_MONTH":
                conn = get_db_connection()
                conn.execute("UPDATE social_posts SET status = 'SCHEDULED' WHERE status = 'READY_FOR_APPROVAL'")
                conn.commit()
                conn.close()
            elif action == "PUBLISH_NOW" and post_id > 0:
                conn = get_db_connection()
                row = conn.execute("SELECT * FROM social_posts WHERE id = ?", (post_id,)).fetchone()
                conn.close()
                if row:
                    SocialPublisher.publish_post(dict(row))
            elif post_id > 0:
                update_social_post_status(post_id, new_status)

            self.send_response(303)
            self.send_header("Location", "/social")
            self.end_headers()
            return

        if path == "/ulozit-nastaveni":
            content_length = int(self.headers.get("Content-Length", 0))
            post_data = self.rfile.read(content_length).decode("utf-8")
            params = urllib.parse.parse_qs(post_data)

            save_data = {
                "EMAIL_PASSWORD": params.get("email_password", [""])[0],
                "NOTIFY_EMAIL": params.get("notify_email", [""])[0],
                "TREETINO_CATALOG_URL": params.get("treetino_catalog_url", ["https://www.treetino.eu/katalog-treetino-2026.pdf"])[0],
                "HR_ONEPAGER_CS_URL": params.get("hr_onepager_cs_url", ["https://www.treetino.eu/one-pager-obchodnici-cz.pdf"])[0],
                "HR_ONEPAGER_EN_URL": params.get("hr_onepager_en_url", ["https://www.treetino.eu/one-pager-sales-en.pdf"])[0],
                "HR_DAILY_TARGET": params.get("hr_daily_target", ["20"])[0],
                "META_ACCESS_TOKEN": params.get("meta_access_token", [""])[0],
                "LINKEDIN_ACCESS_TOKEN": params.get("linkedin_access_token", [""])[0],
                "X_API_KEY": params.get("x_api_key", [""])[0],
                "EPOPTAVKA_USER": params.get("epoptavka_user", [""])[0],
                "EPOPTAVKA_PASSWORD": params.get("epoptavka_password", [""])[0],
                "AAAPOPTAVKA_USER": params.get("aaapoptavka_user", [""])[0],
                "AAAPOPTAVKA_PASSWORD": params.get("aaapoptavka_password", [""])[0],
            }
            _save_env_dict(save_data)
            self.send_response(303)
            self.send_header("Location", "/nastaveni?ulozeno=1")
            self.end_headers()
            return

        self._send_json(404, {"error": "Neznámý koncový bod"})

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        # Public health check endpoint
        if path == "/api/v1/health":
            return self._send_json(200, {
                "status": "ACTIVE",
                "service": "FUS — Treetino & Wattino",
                "domain": "wattino.cz",
                "dry_run": Config.DRY_RUN,
                "timestamp": datetime.now().isoformat(),
            })

        if path.startswith("/api/v1/"):
            if not self._check_api_auth():
                return
        else:
            if not self._check_ui_auth():
                return

        if path == "/api/v1/stats":
            return self._send_json(200, get_detailed_stats())

        if path == "/api/v1/leads":
            conn = get_db_connection()
            cursor = conn.cursor()
            sql = "SELECT * FROM leads WHERE 1=1"
            params = []
            if "brand" in query:
                sql += " AND LOWER(brand) = LOWER(?)"
                params.append(query["brand"][0])
            if "country" in query:
                sql += " AND country = ?"
                params.append(query["country"][0].upper())
            if "sector" in query:
                sql += " AND sector = ?"
                params.append(query["sector"][0].upper())
            if "status" in query:
                sql += " AND status = ?"
                params.append(query["status"][0].upper())
            sql += " ORDER BY id DESC LIMIT 100"
            cursor.execute(sql, params)
            leads = [dict(r) for r in cursor.fetchall()]
            conn.close()
            return self._send_json(200, {"count": len(leads), "leads": leads})

        if path == "/api/trigger-scan":
            from web_radar import WebConceptRadar
            from hr_recruiter import HRRecruiter
            TenderScanner().scan_eu_tenders(limit=10)
            WebConceptRadar().scan_internet_mentions()
            HRRecruiter().run_daily_eu_outreach()
            self.send_response(303)
            self.send_header("Location", "/?scanned=1")
            self.end_headers()
            return

        # -------------------------------------------------------------
        # QUEST: SOCIÁLNÍ SÍTĚ — MĚSÍČNÍ CONTENT PLÁN & AUTO-POST (/social)
        # -------------------------------------------------------------
        if path == "/social":
            self.send_response(200)
            self.send_header("Content-type", "text/html; charset=utf-8")
            self.end_headers()

            from social_content import SocialContentEngine
            from database import get_social_posts, get_social_stats

            soc_stats = get_social_stats()
            if soc_stats["total"] < 16:
                SocialContentEngine().generate_monthly_content_plan("2026-12")
                soc_stats = get_social_stats()

            plat_filter = query.get("platform", ["ALL"])[0].upper()
            posts = get_social_posts(platform=plat_filter, limit=100)
            posts.sort(key=lambda x: x.get("scheduled_for") or "")

            platform_labels = {
                "INSTAGRAM": ("Instagram", "badge-black"),
                "LINKEDIN": ("LinkedIn", "badge-blue"),
                "X": ("X (Twitter)", "badge-black"),
                "FACEBOOK": ("Facebook stránka", "badge-sky"),
            }
            status_labels = {
                "READY_FOR_APPROVAL": ("Čeká na odsouhlasení", "badge-gray"),
                "SCHEDULED": ("Odsouhlaseno · Auto-post v termínu", "badge-blue"),
                "PUBLISHED": ("Publikováno na síť", "badge-black"),
                "REJECTED": ("Zamítnuto", "badge-gray"),
            }

            soc_rows = []
            modal_payloads = {}
            for p in posts:
                plat_name, plat_cls = platform_labels.get(p["platform"], (p["platform"], "badge-gray"))
                st_name, st_cls = status_labels.get(p["status"], (p["status"], "badge-gray"))
                brand_cls = "badge-blue" if p["brand"] == "Treetino" else "badge-yellow"

                full_copy_text = (p.get("caption") or "") + "\n\n" + (p.get("hashtags") or "")
                escaped_js = json.dumps(full_copy_text, ensure_ascii=False)

                inline_svg = _build_social_graphic_svg(p, large=False)
                large_svg = _build_social_graphic_svg(p, large=True)

                avatar_bg = "#2563eb" if p["brand"] == "Treetino" else "#facc15"
                avatar_fg = "#ffffff" if p["brand"] == "Treetino" else "#09090b"
                avatar_init = "TR" if p["brand"] == "Treetino" else "WA"
                handle_str = "@treetino.eu" if p["brand"] == "Treetino" else "@wattino.eu"

                modal_payloads[str(p["id"])] = {
                    "id": p["id"],
                    "platform": plat_name,
                    "brand": p["brand"],
                    "handle": handle_str,
                    "avatar_bg": avatar_bg,
                    "avatar_fg": avatar_fg,
                    "avatar_init": avatar_init,
                    "topic": p.get("topic") or "",
                    "caption": p.get("caption") or "",
                    "hashtags": p.get("hashtags") or "",
                    "scheduled_for": p.get("scheduled_for") or "",
                    "status_label": st_name,
                    "svg": large_svg,
                }

                preview_card_html = f"""
                <div style="border:1px solid #d4d4d8; border-radius:8px; background:#ffffff; overflow:hidden; width:290px; box-shadow:0 1px 3px rgba(0,0,0,0.06);">
                    <div style="padding:8px 10px; display:flex; align-items:center; justify-content:space-between; border-bottom:1px solid #f4f4f5;">
                        <div style="display:flex; align-items:center; gap:7px;">
                            <span style="width:22px; height:22px; border-radius:50%; background:{avatar_bg}; color:{avatar_fg}; display:inline-flex; align-items:center; justify-content:center; font-size:10px; font-weight:700;">{avatar_init}</span>
                            <div>
                                <div style="font-size:11px; font-weight:700; color:#09090b; line-height:1.1;">{p['brand']} Official</div>
                                <div style="font-size:9.5px; color:#71717a;">{plat_name} · {handle_str}</div>
                            </div>
                        </div>
                        <span class="badge {plat_cls}" style="font-size:9.5px; padding:2px 6px;">{p['platform']}</span>
                    </div>
                    <div style="padding:6px; background:#09090b; cursor:pointer;" onclick="openSocialModal('{p['id']}')">
                        {inline_svg}
                    </div>
                    <div style="padding:8px 10px; border-top:1px solid #f4f4f5; display:flex; justify-content:space-between; align-items:center; background:#f8fafc;">
                        <span style="font-size:10px; color:#52525b; font-weight:600;">♥ To se líbí · 💬 Komentář · ↗ Sdílet</span>
                        <button type="button" onclick="openSocialModal('{p['id']}')" style="background:#09090b; color:#ffffff; border:none; padding:4px 9px; border-radius:4px; font-size:10.5px; font-weight:600; cursor:pointer;">
                            🔍 Zvětšit náhled
                        </button>
                    </div>
                </div>
                """

                soc_rows.append(f"""
                <tr>
                    <td style="white-space:nowrap; width:185px;">
                        <span class="badge {plat_cls}">{plat_name}</span>
                        <div style="margin-top:5px;">
                            <span class="badge {brand_cls}">{p['brand']}</span>
                            <span class="badge badge-gray">{p['language']}</span>
                        </div>
                        <div style="margin-top:6px;">
                            <span class="badge {st_cls}">{st_name}</span>
                        </div>
                        <div style="margin-top:8px; font-family:'JetBrains Mono',monospace; font-size:11px; font-weight:600; color:#52525b;">
                            📅 {p.get('scheduled_for') or '—'}
                        </div>
                    </td>
                    <td style="width:305px;">
                        {preview_card_html}
                    </td>
                    <td>
                        <div class="lead-title">{p.get('topic') or ''}</div>
                        <div style="white-space:pre-line; font-size:12.5px; color:#27272a; line-height:1.5; margin-top:4px;">{p.get('caption') or ''}</div>
                        <div style="font-family:'JetBrains Mono',monospace; font-size:11px; color:#2563eb; margin-top:6px;">{p.get('hashtags') or ''}</div>
                        <div style="margin-top:6px; padding:6px 10px; border-radius:5px; background:#f4f4f5; border-left:3px solid #09090b; font-size:11.5px; color:#52525b;">
                            <strong>Vizuál / Média:</strong> {p.get('media_brief') or ''}
                        </div>
                    </td>
                    <td style="white-space:nowrap; text-align:right; width:250px;">
                        <div style="margin-bottom:6px;">
                            <button type="button" onclick="openSocialModal('{p['id']}')" style="width:100%; background:#eff6ff; color:#1d4ed8; border:1px solid #2563eb; padding:7px 10px; border-radius:5px; font-size:11.5px; font-weight:700; cursor:pointer;">
                                🔍 Zvětšit náhled postu
                            </button>
                        </div>
                        <form method="POST" action="/social/action" style="display:inline;">
                            <input type="hidden" name="post_id" value="{p['id']}">
                            <input type="hidden" name="status" value="SCHEDULED">
                            <button type="submit" style="background:#16a34a; color:#ffffff; border:none; padding:6px 10px; border-radius:5px; font-size:11.5px; font-weight:600; cursor:pointer;">Odsouhlasit</button>
                        </form>
                        <form method="POST" action="/social/action" style="display:inline; margin-left:3px;">
                            <input type="hidden" name="post_id" value="{p['id']}">
                            <input type="hidden" name="action" value="PUBLISH_NOW">
                            <button type="submit" style="background:#09090b; color:#ffffff; border:none; padding:6px 9px; border-radius:5px; font-size:11.5px; font-weight:600; cursor:pointer;">Postnout hned</button>
                        </form>
                        <div style="margin-top:5px;">
                            <form method="POST" action="/social/action" style="display:inline;">
                                <input type="hidden" name="post_id" value="{p['id']}">
                                <input type="hidden" name="status" value="REJECTED">
                                <button type="submit" style="background:#f4f4f5; color:#52525b; border:1px solid #d4d4d8; padding:5px 8px; border-radius:5px; font-size:11px; font-weight:500; cursor:pointer;">Zamítnout</button>
                            </form>
                            <button type="button" onclick='navigator.clipboard.writeText({escaped_js}); this.innerText="OK";' style="background:#ffffff; color:#09090b; border:1px solid #d4d4d8; padding:5px 8px; border-radius:5px; font-size:11px; font-weight:500; margin-left:4px; cursor:pointer;">Kopírovat text</button>
                        </div>
                    </td>
                </tr>
                """)

            modal_json = json.dumps(modal_payloads, ensure_ascii=False)

            social_html = f"""
            <div class="page-bar">
                <div>
                    <h1 class="page-title">Sociální sítě — Měsíční Content Plán (Prosinec 2026 · Týden 1–4)</h1>
                    <div class="page-sub">Na každý měsíc systém připraví kompletní 4týdenní plán (16 příspěvků). Po vašem odsouhlasení je automaticky postuje v naplánovaný čas.</div>
                </div>
                <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
                    <form method="POST" action="/social/action" style="display:inline;">
                        <input type="hidden" name="action" value="APPROVE_ALL_MONTH">
                        <button type="submit" style="background:#2563eb; color:#ffffff; border:none; padding:7px 14px; border-radius:6px; font-size:12px; font-weight:600; cursor:pointer;">
                            Odsouhlasit celý měsíc k auto-publikaci ({soc_stats['ready']} čeká)
                        </button>
                    </form>
                </div>
            </div>

            <!-- Přehled Měsíčního Content Plánu (Týden 1 až Týden 4) -->
            <div style="display:grid; grid-template-columns:repeat(4, 1fr); gap:10px; margin-bottom:14px;">
                <div style="background:#ffffff; border:1px solid #d4d4d8; border-radius:8px; padding:12px 14px;">
                    <div style="font-family:'JetBrains Mono',monospace; font-size:10.5px; font-weight:700; color:#2563eb;">TÝDEN 01 (1.–7. 12.)</div>
                    <div style="font-size:13px; font-weight:600; color:#09090b; margin-top:3px;">Produkt & Průmyslové haly</div>
                    <div style="font-size:11.5px; color:#52525b; margin-top:2px;">Strom V1 (49,8 kW / 1 m²), nízká statika střech, FVE pro RD (4 příspěvky)</div>
                </div>
                <div style="background:#ffffff; border:1px solid #d4d4d8; border-radius:8px; padding:12px 14px;">
                    <div style="font-family:'JetBrains Mono',monospace; font-size:10.5px; font-weight:700; color:#2563eb;">TÝDEN 02 (8.–14. 12.)</div>
                    <div style="font-size:13px; font-weight:600; color:#09090b; margin-top:3px;">Obce, Smart City & EU Expanze</div>
                    <div style="font-size:11.5px; color:#52525b; margin-top:2px;">Komunitní energetika LEX OZE II, P+R EV nabíječky, DACH partneři (4 příspěvky)</div>
                </div>
                <div style="background:#ffffff; border:1px solid #d4d4d8; border-radius:8px; padding:12px 14px;">
                    <div style="font-family:'JetBrains Mono',monospace; font-size:10.5px; font-weight:700; color:#2563eb;">TÝDEN 03 (15.–21. 12.)</div>
                    <div style="font-size:13px; font-weight:600; color:#09090b; margin-top:3px;">24/7 Provoz (ČOV) & Zimní výroba</div>
                    <div style="font-size:11.5px; color:#52525b; margin-top:2px;">Kombinace slunce + vítr v zimě, rozběh od 1,8 m/s, servis FVE (4 příspěvky)</div>
                </div>
                <div style="background:#ffffff; border:1px solid #d4d4d8; border-radius:8px; padding:12px 14px;">
                    <div style="font-family:'JetBrains Mono',monospace; font-size:10.5px; font-weight:700; color:#2563eb;">TÝDEN 04 (22.–31. 12.)</div>
                    <div style="font-size:13px; font-weight:600; color:#09090b; margin-top:3px;">Dotace 2027 & Katalog Treetino</div>
                    <div style="font-size:11.5px; color:#52525b; margin-top:2px;">Modernizační fond RES+/KOMUNERG, srovnání V1 vs. V2, Katalog 2027 (4 příspěvky)</div>
                </div>
            </div>

            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px; flex-wrap:wrap; gap:10px;">
                <div class="filter-row">
                    <a href="/social" class="f-chip {'active' if plat_filter == 'ALL' else ''}">Všech 16 příspěvků měsíce</a>
                    <a href="/social?platform=INSTAGRAM" class="f-chip {'active' if plat_filter == 'INSTAGRAM' else ''}">Instagram ({soc_stats['instagram']})</a>
                    <a href="/social?platform=LINKEDIN" class="f-chip {'active' if plat_filter == 'LINKEDIN' else ''}">LinkedIn ({soc_stats['linkedin']})</a>
                    <a href="/social?platform=X" class="f-chip {'active' if plat_filter == 'X' else ''}">X ({soc_stats['x']})</a>
                    <a href="/social?platform=FACEBOOK" class="f-chip {'active' if plat_filter == 'FACEBOOK' else ''}">Facebook stránka ({soc_stats['facebook']})</a>
                </div>
                <div style="font-size:12px; color:#52525b;">
                    Odsouhlaseno k auto-publikaci: <strong style="color:#2563eb;">{soc_stats['scheduled']}</strong> · Publikováno: <strong style="color:#09090b;">{soc_stats['published']}</strong> · Čeká na schválení: <strong>{soc_stats['ready']}</strong>
                </div>
            </div>

            <div class="table-card">
                <table>
                    <thead>
                        <tr>
                            <th>Síť / Značka / Termín</th>
                            <th>Vizuální náhled postu</th>
                            <th>Týdenní téma, Text příspěvku, Hashtagy & Vizuální zadání</th>
                            <th style="text-align:right;">Náhled & Odsouhlasení</th>
                        </tr>
                    </thead>
                    <tbody>
                        {''.join(soc_rows)}
                    </tbody>
                </table>
            </div>

            <!-- MODÁLNÍ OKNO PRO ZVĚTŠENÝ NÁHLED POSTU NA SOCIÁLNÍ SÍTĚ -->
            <div id="social-zoom-modal" onclick="if(event.target===this)closeSocialModal()" style="display:none; position:fixed; inset:0; background:rgba(9,9,11,0.78); z-index:9999; align-items:center; justify-content:center; padding:20px;">
                <div style="background:#ffffff; border:1px solid #d4d4d8; border-radius:12px; max-width:640px; width:100%; max-height:92vh; overflow-y:auto; box-shadow:0 20px 50px rgba(0,0,0,0.45);">
                    <div style="padding:14px 18px; border-bottom:1px solid #e4e4e7; display:flex; align-items:center; justify-content:space-between; background:#09090b; color:#ffffff;">
                        <div style="display:flex; align-items:center; gap:10px;">
                            <span id="m-avatar" style="width:30px; height:30px; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; font-size:12px; font-weight:700;">TR</span>
                            <div>
                                <div id="m-title" style="font-size:13.5px; font-weight:700;">Treetino Official</div>
                                <div id="m-sub" style="font-size:11px; color:#a1a1aa;">LinkedIn · Plán publikace</div>
                            </div>
                        </div>
                        <button type="button" onclick="closeSocialModal()" style="background:#27272a; color:#ffffff; border:1px solid #3f3f46; padding:5px 11px; border-radius:6px; font-size:12px; font-weight:600; cursor:pointer;">✕ Zavřít náhled</button>
                    </div>
                    <div id="m-svg-box" style="padding:12px; background:#09090b;"></div>
                    <div style="padding:18px 20px;">
                        <div id="m-topic" style="font-size:14.5px; font-weight:700; color:#09090b; margin-bottom:8px;"></div>
                        <div id="m-caption" style="white-space:pre-line; font-size:13.5px; color:#27272a; line-height:1.55;"></div>
                        <div id="m-hashtags" style="font-family:'JetBrains Mono',monospace; font-size:12px; color:#2563eb; margin-top:12px; font-weight:600;"></div>
                    </div>
                    <div style="padding:12px 20px; border-top:1px solid #e4e4e7; background:#f8fafc; display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px;">
                        <span style="font-size:12px; color:#52525b; font-weight:600;">♥ To se mi líbí &nbsp;·&nbsp; 💬 Komentovat &nbsp;·&nbsp; ↗ Sdílet příspěvek</span>
                        <div style="display:flex; gap:6px;">
                            <form method="POST" action="/social/action" style="display:inline;">
                                <input type="hidden" name="post_id" id="m-approve-id" value="">
                                <input type="hidden" name="status" value="SCHEDULED">
                                <button type="submit" style="background:#16a34a; color:#ffffff; border:none; padding:7px 14px; border-radius:6px; font-size:12px; font-weight:700; cursor:pointer;">✓ Odsouhlasit k publikaci</button>
                            </form>
                            <form method="POST" action="/social/action" style="display:inline;">
                                <input type="hidden" name="post_id" id="m-publish-id" value="">
                                <input type="hidden" name="action" value="PUBLISH_NOW">
                                <button type="submit" style="background:#09090b; color:#ffffff; border:none; padding:7px 14px; border-radius:6px; font-size:12px; font-weight:700; cursor:pointer;">Postnout hned</button>
                            </form>
                        </div>
                    </div>
                </div>
            </div>

            <script>
                const SOCIAL_POSTS = {modal_json};
                function openSocialModal(pid) {{
                    const p = SOCIAL_POSTS[String(pid)];
                    if (!p) return;
                    const av = document.getElementById('m-avatar');
                    av.style.background = p.avatar_bg;
                    av.style.color = p.avatar_fg;
                    av.innerText = p.avatar_init;
                    document.getElementById('m-title').innerText = p.brand + ' Official (' + p.platform + ')';
                    document.getElementById('m-sub').innerText = p.handle + ' · Plán: ' + p.scheduled_for + ' · ' + p.status_label;
                    document.getElementById('m-svg-box').innerHTML = p.svg;
                    document.getElementById('m-topic').innerText = p.topic;
                    document.getElementById('m-caption').innerText = p.caption;
                    document.getElementById('m-hashtags').innerText = p.hashtags;
                    document.getElementById('m-approve-id').value = p.id;
                    document.getElementById('m-publish-id').value = p.id;
                    document.getElementById('social-zoom-modal').style.display = 'flex';
                }}
                function closeSocialModal() {{
                    document.getElementById('social-zoom-modal').style.display = 'none';
                }}
            </script>
            """
            self.wfile.write(_render_page("{{TAB_ACTIVE_SOCIAL}}", social_html))
            return

        # -------------------------------------------------------------
        # QUEST: HR ODDĚLENÍ — NÁBOR OBCHODNÍKŮ NAPŘÍČ EU (/hr)
        # -------------------------------------------------------------
        if path == "/hr":
            self.send_response(200)
            self.send_header("Content-type", "text/html; charset=utf-8")
            self.end_headers()

            from hr_recruiter import HRRecruiter
            from database import get_hr_candidates, get_hr_stats

            hr_stats = get_hr_stats()
            if hr_stats["total"] == 0:
                HRRecruiter().run_daily_eu_outreach()
                hr_stats = get_hr_stats()

            hr_filter = query.get("filter", ["ALL"])[0].upper()
            candidates = get_hr_candidates(limit=150)

            hr_rows = []
            for c in candidates:
                is_replied = c.get("status") == "REPLIED"
                lang = (c.get("language") or "EN").upper()
                if hr_filter == "REPLIED" and not is_replied:
                    continue
                if hr_filter == "CS" and lang != "CS":
                    continue
                if hr_filter == "EN" and lang != "EN":
                    continue

                status_badge = (
                    '<span class="badge badge-blue">ODPOVĚDĚL → PŘEPOSLÁNO NÁM</span>'
                    if is_replied else
                    '<span class="badge badge-gray">Osloveno (tichý režim)</span>'
                )
                lang_badge = (
                    '<span class="badge badge-black">CZ One-Pager</span>'
                    if lang == "CS" else
                    '<span class="badge badge-sky">EN One-Pager</span>'
                )

                phone = c.get("phone") or ""
                clean_phone = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
                call_btn = f'<br><a href="tel:{clean_phone}" class="call-link">{ICON_PHONE_SVG}<span>{clean_phone}</span></a>' if clean_phone else ""

                reply_block = ""
                if is_replied and c.get("reply_text"):
                    reply_block = _render_reply_evaluation_box(
                        source_type="HR",
                        item_id=c["id"],
                        reply_text=c["reply_text"],
                        current_rating=c.get("reply_rating") or "",
                        return_url="/hr",
                        sender_label=f"Odpověď obchodníka ({c.get('country') or 'EU'})",
                    )

                email_preview = f"""
                <details style="margin-top:6px;">
                    <summary style="cursor:pointer; font-size:11.5px; font-weight:600; color:#52525b;">
                        Zobrazit odeslaný e-mail + One-Pager ({lang})
                    </summary>
                    <div style="background:#f8fafc; border:1px solid #d4d4d8; border-radius:6px; padding:10px; margin-top:6px;">
                        <div style="font-family:'JetBrains Mono',monospace; font-size:11px; font-weight:600; color:#09090b; margin-bottom:4px;">
                            {c.get('email_subject') or ''}
                        </div>
                        <pre style="white-space:pre-wrap; font-family:inherit; font-size:11.5px; color:#27272a; line-height:1.45;">{c.get('email_body') or ''}</pre>
                    </div>
                </details>
                """

                hr_rows.append(f"""
                <tr style="{'background:#f8faff;' if is_replied else ''}">
                    <td style="white-space:nowrap; width:215px;">
                        {status_badge}
                        <div style="margin-top:5px;">
                            <span class="badge badge-gray">{c.get('country') or 'EU'}</span>
                            {lang_badge}
                        </div>
                    </td>
                    <td>
                        <div class="lead-title">{c.get('full_name') or ''}</div>
                        <div class="lead-desc">{c.get('role_title') or ''} · {c.get('company_or_region') or ''}</div>
                        {reply_block}
                        {email_preview}
                    </td>
                    <td style="width:230px;">
                        <div style="font-size:12.5px; font-weight:500; color:#09090b;">{c.get('email') or '—'}</div>
                        {call_btn}
                    </td>
                    <td style="white-space:nowrap; font-family:'JetBrains Mono',monospace; font-size:11.5px; color:#71717a; width:130px;">
                        {(c.get('sent_at') or '')[:16].replace('T', ' ')}
                    </td>
                </tr>
                """)

            hr_html = f"""
            <div class="page-bar">
                <div>
                    <h1 class="page-title">HR oddělení — Autonomní nábor obchodníků EU</h1>
                    <div class="page-sub">Denně oslovuje min. {hr_stats['daily_target']} obchodníků napříč EU (CZ/SK → český One-Pager, zahraničí → anglický One-Pager). Týmu posílá výhradně odpovědi.</div>
                </div>
                <div class="filter-row">
                    <a href="/hr" class="f-chip {'active' if hr_filter == 'ALL' else ''}">Vše ({hr_stats['total']})</a>
                    <a href="/hr?filter=REPLIED" class="f-chip {'active' if hr_filter == 'REPLIED' else ''}">Pouze odpovědi ({hr_stats['replied']})</a>
                    <a href="/hr?filter=CS" class="f-chip {'active' if hr_filter == 'CS' else ''}">CZ / SK ({hr_stats['cs_count']})</a>
                    <a href="/hr?filter=EN" class="f-chip {'active' if hr_filter == 'EN' else ''}">EU Anglicky ({hr_stats['en_count']})</a>
                </div>
            </div>

            <div style="display:grid; grid-template-columns:repeat(4, 1fr); gap:12px; margin-bottom:16px;">
                <div style="background:#ffffff; border:1px solid #d4d4d8; border-radius:8px; padding:14px 18px;">
                    <div style="font-size:11px; font-weight:600; text-transform:uppercase; color:#52525b;">Denní cíl EU oslovení</div>
                    <div style="font-family:'JetBrains Mono',monospace; font-size:24px; font-weight:700; color:#09090b; margin-top:4px;">{hr_stats['sent_today']} / {hr_stats['daily_target']}</div>
                </div>
                <div style="background:#eff6ff; border:1px solid #2563eb; border-radius:8px; padding:14px 18px;">
                    <div style="font-size:11px; font-weight:600; text-transform:uppercase; color:#1d4ed8;">Odpověděli (Přeposláno nám)</div>
                    <div style="font-family:'JetBrains Mono',monospace; font-size:24px; font-weight:700; color:#2563eb; margin-top:4px;">{hr_stats['replied']}</div>
                </div>
                <div style="background:#ffffff; border:1px solid #d4d4d8; border-radius:8px; padding:14px 18px;">
                    <div style="font-size:11px; font-weight:600; text-transform:uppercase; color:#52525b;">Český One-Pager (CZ / SK)</div>
                    <div style="font-family:'JetBrains Mono',monospace; font-size:24px; font-weight:700; color:#09090b; margin-top:4px;">{hr_stats['cs_count']}</div>
                </div>
                <div style="background:#ffffff; border:1px solid #d4d4d8; border-radius:8px; padding:14px 18px;">
                    <div style="font-size:11px; font-weight:600; text-transform:uppercase; color:#52525b;">Anglický One-Pager (EU)</div>
                    <div style="font-family:'JetBrains Mono',monospace; font-size:24px; font-weight:700; color:#09090b; margin-top:4px;">{hr_stats['en_count']}</div>
                </div>
            </div>

            <div class="table-card">
                <table>
                    <thead>
                        <tr>
                            <th>Stav & Jazyk One-Pageru</th>
                            <th>Obchodník, role & Odpověď</th>
                            <th>Kontakt</th>
                            <th>Osloveno</th>
                        </tr>
                    </thead>
                    <tbody>
                        {''.join(hr_rows)}
                    </tbody>
                </table>
            </div>
            """
            self.wfile.write(_render_page("{{TAB_ACTIVE_HR}}", hr_html))
            return

        # -------------------------------------------------------------
        # QUEST: POTENCIÁLNÍ ZAKÁZKY Z VEŘEJNÝCH INFORMACÍ (/radar)
        # -------------------------------------------------------------
        if path == "/radar":
            self.send_response(200)
            self.send_header("Content-type", "text/html; charset=utf-8")
            self.end_headers()

            from web_radar import RADAR_TOPICS, WebConceptRadar
            conn = get_db_connection()
            cursor = conn.cursor()
            radar_leads = cursor.execute("SELECT * FROM leads WHERE portal = 'web_radar' ORDER BY id DESC").fetchall()
            if not radar_leads:
                conn.close()
                WebConceptRadar().scan_internet_mentions()
                conn = get_db_connection()
                cursor = conn.cursor()
                radar_leads = cursor.execute("SELECT * FROM leads WHERE portal = 'web_radar' ORDER BY id DESC").fetchall()
            conn.close()

            topic_chips = []
            for t_item in RADAR_TOPICS:
                topic_chips.append(f"""
                <div style="background:#ffffff; border:1px solid #d4d4d8; border-radius:6px; padding:10px 12px;">
                    <div style="font-family:'JetBrains Mono',monospace; font-size:10px; font-weight:600; color:#2563eb;">{t_item['code']}</div>
                    <div style="font-size:12.5px; font-weight:600; color:#09090b; margin-top:2px;">{t_item['name']}</div>
                </div>
                """)

            radar_rows = []
            for rl in radar_leads:
                rd = dict(rl)
                req_kw = float(rd.get("requested_kw") or 0.0)
                has_kw = req_kw > 0
                action_badge = (
                    f'<span class="badge badge-blue">NABÍDKA ({req_kw:g} kW)</span>'
                    if has_kw else
                    '<span class="badge badge-black">ODESLÁN KATALOG</span>'
                )

                phone = rd.get("client_phone") or ""
                clean_phone = "".join(c for c in phone if c.isdigit() or c == "+")
                call_btn = f'<br><a href="tel:{clean_phone}" class="call-link">{ICON_PHONE_SVG}<span>{clean_phone}</span></a>' if clean_phone else ""

                offer_preview = ""
                if rd.get("offer_body_text"):
                    offer_preview = f"""
                    <details style="margin-top:6px;">
                        <summary style="cursor:pointer; font-size:11.5px; font-weight:600; color:#2563eb;">
                            Zobrazit odeslaný e-mail ({'Cenová nabídka dle kW' if has_kw else 'Katalog Treetino'})
                        </summary>
                        <div style="background:#f8fafc; border:1px solid #d4d4d8; border-radius:6px; padding:10px; margin-top:6px;">
                            <div style="font-family:'JetBrains Mono',monospace; font-size:11px; font-weight:600; color:#09090b; margin-bottom:4px;">
                                {rd.get('offer_subject') or ''}
                            </div>
                            <pre style="white-space:pre-wrap; font-family:inherit; font-size:12px; color:#27272a; line-height:1.45;">{rd.get('offer_body_text')}</pre>
                        </div>
                    </details>
                    """

                radar_reply_block = _render_reply_evaluation_box(
                    source_type="LEAD",
                    item_id=rd["id"],
                    reply_text=rd.get("client_reply_text") or "",
                    current_rating=rd.get("reply_rating") or "",
                    return_url="/radar",
                    sender_label=f"Odpověď ({rd.get('contracting_authority') or ''})",
                )

                radar_rows.append(f"""
                <tr>
                    <td style="white-space:nowrap; width:160px;">
                        {action_badge}
                        <div style="font-size:11px; color:#52525b; margin-top:5px;">{rd.get('location') or ''}</div>
                    </td>
                    <td>
                        <div style="font-size:11px; font-weight:600; color:#2563eb; margin-bottom:2px;">{rd.get('cpv_code') or ''}</div>
                        <div class="lead-title">{rd.get('title') or ''}</div>
                        <div class="lead-desc">{rd.get('description') or ''}</div>
                        <div class="config-box">{rd.get('recommended_config_cs') or ''}</div>
                        {radar_reply_block}
                        {offer_preview}
                    </td>
                    <td style="width:250px;">
                        <div style="font-weight:600; color:#09090b;">{rd.get('contracting_authority') or ''}</div>
                        <div style="font-size:12px; color:#27272a; margin-top:2px;">{rd.get('client_name') or ''}</div>
                        <div style="font-size:12px; color:#52525b;">{rd.get('client_email') or ''}</div>
                        {call_btn}
                    </td>
                    <td style="white-space:nowrap; font-family:'JetBrains Mono',monospace; font-size:11.5px; color:#71717a; width:130px;">
                        {(rd.get('received_at') or '')[:16].replace('T', ' ')}
                    </td>
                </tr>
                """)

            radar_html = f"""
            <div class="page-bar">
                <div>
                    <h1 class="page-title">Potenciální zakázky z veřejných informací</h1>
                    <div class="page-sub">Monitoring obcí, měst a firem (10 témat). Pokud je uveden výkon (kW) → posílá rovnou nabídku; bez výkonu → posílá katalog Treetino.</div>
                </div>
            </div>

            <div style="display:grid; grid-template-columns:repeat(5, 1fr); gap:8px; margin-bottom:16px;">
                {''.join(topic_chips)}
            </div>

            <div class="table-card">
                <table>
                    <thead>
                        <tr>
                            <th>Akce & Lokalita</th>
                            <th>Záměr obce / města / firmy & Navržené řešení</th>
                            <th>Subjekt & Odpovědná osoba</th>
                            <th>Datum</th>
                        </tr>
                    </thead>
                    <tbody>
                        {''.join(radar_rows)}
                    </tbody>
                </table>
            </div>
            """
            self.wfile.write(_render_page("{{TAB_ACTIVE_RADAR}}", radar_html))
            return

        # -------------------------------------------------------------
        # QUEST: GRANTY (/granty)
        # -------------------------------------------------------------
        if path == "/granty":
            self.send_response(200)
            self.send_header("Content-type", "text/html; charset=utf-8")
            self.end_headers()

            grants_data = [
                {
                    "code": "EIC-2026-ACC",
                    "program": "HORIZON EUROPE · EIC ACCELERATOR",
                    "title": "EIC Accelerator — Clean Energy & DeepTech Hardware (Treetino Smart Energy Trees)",
                    "deadline": "2026-12-18",
                    "amount": "2 500 000 EUR + až 10M EUR Equity",
                },
                {
                    "code": "INNOVFUND-2026-SSC",
                    "program": "EU INNOVATION FUND",
                    "title": "Innovation Fund — Small-scale Renewable Energy & Hybrid Wind-Solar Systems",
                    "deadline": "2027-01-20",
                    "amount": "Až 7 500 000 EUR (60 % CAPEX)",
                },
                {
                    "code": "LIFE-2026-CET",
                    "program": "LIFE CLEAN ENERGY TRANSITION",
                    "title": "LIFE — Decentralizovaná energetika pro evropské municipality",
                    "deadline": "2027-02-10",
                    "amount": "1 850 000 EUR (95 % dotace)",
                },
                {
                    "code": "MODFOND-RES-2026",
                    "program": "MODERNIZAČNÍ FOND ČR & EU · RES+",
                    "title": "Modernizační fond RES+ — Nové obnovitelné zdroje energie (FVE & VTE) a akumulace",
                    "deadline": "2027-01-15",
                    "amount": "Až 50 000 000 CZK (2M EUR)",
                },
                {
                    "code": "INTERREG-CE-2026",
                    "program": "INTERREG CENTRAL EUROPE",
                    "title": "Interreg Central Europe — Přeshraniční energetické inovace (CZ · DE · AT · PL · SK)",
                    "deadline": "2026-12-30",
                    "amount": "2 200 000 EUR (80 % dotace)",
                }
            ]

            grant_rows = []
            for g in grants_data:
                grant_rows.append(f"""
                <tr>
                    <td style="width:160px;">
                        <span class="badge badge-gray">{g['code']}</span>
                        <div style="font-size:10.5px; color:#71717a; margin-top:4px;">{g['program']}</div>
                    </td>
                    <td>
                        <div class="lead-title">{g['title']}</div>
                    </td>
                    <td style="white-space:nowrap; width:140px;">
                        <div style="font-family:'JetBrains Mono',monospace; font-size:13px; font-weight:700; color:#09090b;">{g['deadline']}</div>
                    </td>
                    <td style="width:230px;">
                        <div style="font-family:'JetBrains Mono',monospace; font-size:13px; font-weight:700; color:#2563eb;">{g['amount']}</div>
                    </td>
                    <td style="white-space:nowrap; text-align:right; width:270px;">
                        <button type="button" disabled style="background:#2563eb; color:#ffffff; border:none; padding:7px 12px; border-radius:5px; font-size:12px; font-weight:600; opacity:0.65; cursor:not-allowed;">
                            {ICON_LOCK_SVG} Chci se přihlásit
                        </button>
                        <button type="button" disabled style="background:#f4f4f5; color:#52525b; border:1px solid #d4d4d8; padding:7px 12px; border-radius:5px; font-size:12px; font-weight:500; margin-left:6px; cursor:not-allowed;">
                            Nepřihlašovat
                        </button>
                    </td>
                </tr>
                """)

            grants_html = f"""
            <div class="page-bar">
                <div>
                    <h1 class="page-title">Granty (EU & Modernizační fond)</h1>
                    <div class="page-sub">Připravený modul pro AI vyplňování žádostí — prozatím uzamčeno.</div>
                </div>
                <span class="badge badge-black">{ICON_LOCK_SVG} UZAMČENO (PŘÍPRAVA)</span>
            </div>

            <div class="table-card">
                <table>
                    <thead>
                        <tr>
                            <th>Kód & Program</th>
                            <th>Grantová výzva</th>
                            <th>Do kdy je termín</th>
                            <th>O kolik se hraje</th>
                            <th style="text-align:right;">Rozhodnutí</th>
                        </tr>
                    </thead>
                    <tbody>
                        {''.join(grant_rows)}
                    </tbody>
                </table>
            </div>
            """
            self.wfile.write(_render_page("{{TAB_ACTIVE_GRANTS}}", grants_html))
            return

        # -------------------------------------------------------------
        # API DOKUMENTACE PRO IT (/api-pro-it)
        # -------------------------------------------------------------
        if path == "/api-pro-it":
            self.send_response(200)
            self.send_header("Content-type", "text/html; charset=utf-8")
            self.end_headers()

            api_html = """
            <div class="page-bar">
                <div>
                    <h1 class="page-title">REST API pro IT experta (Treetino Quotes)</h1>
                    <div class="page-sub">Endpointy pro načítání VZ/záměrů Treetino a párování PDF cenových nabídek.</div>
                </div>
            </div>

            <div class="table-card" style="padding:24px;">
                <h3 style="font-size:13px; text-transform:uppercase; color:#09090b; margin-bottom:8px;">1. Načtení zakázek Treetino (FVE i VTE)</h3>
                <code style="display:block; font-family:'JetBrains Mono',monospace; background:#f4f4f5; border:1px solid #d4d4d8; padding:12px 16px; border-radius:6px; color:#09090b; font-size:12.5px; margin-bottom:20px;">
                    GET https://wattino.cz/api/v1/leads?brand=Treetino
                </code>

                <h3 style="font-size:13px; text-transform:uppercase; color:#09090b; margin-bottom:8px;">2. Spárování a odeslání cenové nabídky Treetino</h3>
                <code style="display:block; font-family:'JetBrains Mono',monospace; background:#f4f4f5; border:1px solid #d4d4d8; padding:12px 16px; border-radius:6px; color:#09090b; font-size:12.5px;">
                    POST https://wattino.cz/api/v1/leads/{id}/link-quote<br>
                    Content-Type: application/json<br><br>
                    {"quote_id": "TREETINO-2026-0042", "quote_url": "https://www.treetino.eu/quotes/0042.pdf", "quote_amount": "220 000 EUR", "auto_send": true}
                </code>
            </div>
            """
            self.wfile.write(_render_page("{{TAB_ACTIVE_API}}", api_html))
            return

        # -------------------------------------------------------------
        # NASTAVENÍ (/nastaveni)
        # -------------------------------------------------------------
        if path == "/nastaveni":
            self.send_response(200)
            self.send_header("Content-type", "text/html; charset=utf-8")
            self.end_headers()

            env = _read_env_dict()
            saved_alert = '<div style="background:#eff6ff; border:1px solid #bfdbfe; color:#1d4ed8; padding:10px 14px; border-radius:6px; margin-bottom:16px; font-size:13px; font-weight:600;">Nastavení bylo uloženo a načteno do běžící konfigurace.</div>' if "ulozeno" in query else ""

            def _secret_placeholder(key: str) -> str:
                return "Nastaveno (ponechte prázdné pro zachování)" if env.get(key) else "Nenastaveno"

            settings_html = f"""
            <div class="page-bar">
                <div>
                    <h1 class="page-title">Nastavení & Katalog Treetino</h1>
                    <div class="page-sub">Správa e-mailu portaly@wattino.eu, přístupů na portály a odkazu na PDF katalog Treetino.</div>
                </div>
            </div>

            <div class="table-card" style="padding:24px; max-width:720px;">
                {saved_alert}
                <form method="POST" action="/ulozit-nastaveni">
                    <div style="margin-bottom:14px;">
                        <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">Odkaz na PDF Katalog Treetino (pro potenciální zakázky bez vyčísleného výkonu)</label>
                        <input type="text" name="treetino_catalog_url" value="{_esc(env.get('TREETINO_CATALOG_URL', 'https://www.treetino.eu/katalog-treetino-2026.pdf'))}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-bottom:14px;">
                        <div>
                            <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">HR One-Pager CZ (PDF pro české/slovenské obchodníky)</label>
                            <input type="text" name="hr_onepager_cs_url" value="{_esc(env.get('HR_ONEPAGER_CS_URL', 'https://www.treetino.eu/one-pager-obchodnici-cz.pdf'))}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                        </div>
                        <div>
                            <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">HR One-Pager EN (PDF pro zahraniční EU obchodníky)</label>
                            <input type="text" name="hr_onepager_en_url" value="{_esc(env.get('HR_ONEPAGER_EN_URL', 'https://www.treetino.eu/one-pager-sales-en.pdf'))}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                        </div>
                    </div>
                    <div style="margin-bottom:14px;">
                        <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">HR oddělení — Minimální denní počet oslovených obchodníků v EU</label>
                        <input type="number" name="hr_daily_target" value="{_esc(env.get('HR_DAILY_TARGET', '20'))}" min="1" max="200" style="width:160px; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:10px; margin-bottom:14px;">
                        <div>
                            <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">Meta Token (IG + FB stránka)</label>
                            <input type="password" name="meta_access_token" value="" placeholder="{_secret_placeholder('META_ACCESS_TOKEN')}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                        </div>
                        <div>
                            <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">LinkedIn Access Token</label>
                            <input type="password" name="linkedin_access_token" value="" placeholder="{_secret_placeholder('LINKEDIN_ACCESS_TOKEN')}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                        </div>
                        <div>
                            <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">X (Twitter) API Key</label>
                            <input type="password" name="x_api_key" value="" placeholder="{_secret_placeholder('X_API_KEY')}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                        </div>
                    </div>
                    <div style="margin-bottom:14px;">
                        <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">Notifikační e-mail (alarm při odpovědi)</label>
                        <input type="text" name="notify_email" value="{_esc(env.get('NOTIFY_EMAIL', 'info@wattino.eu'))}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                    </div>
                    <div style="margin-bottom:14px;">
                        <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">Heslo k portaly@wattino.eu</label>
                        <input type="password" name="email_password" value="" placeholder="{_secret_placeholder('EMAIL_PASSWORD')}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-bottom:14px;">
                        <div>
                            <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">ePoptávka.cz — Login</label>
                            <input type="text" name="epoptavka_user" value="{_esc(env.get('EPOPTAVKA_USER', ''))}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                        </div>
                        <div>
                            <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">ePoptávka.cz — Heslo</label>
                            <input type="password" name="epoptavka_password" value="" placeholder="{_secret_placeholder('EPOPTAVKA_PASSWORD')}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                        </div>
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-bottom:20px;">
                        <div>
                            <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">AAAPoptávka.cz — Login</label>
                            <input type="text" name="aaapoptavka_user" value="{_esc(env.get('AAAPOPTAVKA_USER', ''))}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                        </div>
                        <div>
                            <label style="display:block; font-size:12px; font-weight:600; margin-bottom:6px; color:#09090b;">AAAPoptávka.cz — Heslo</label>
                            <input type="password" name="aaapoptavka_password" value="" placeholder="{_secret_placeholder('AAAPOPTAVKA_PASSWORD')}" style="width:100%; padding:9px 12px; background:#ffffff; border:1px solid #d4d4d8; color:#09090b; border-radius:6px; font-family:inherit;">
                        </div>
                    </div>
                    <button type="submit" style="background:#09090b; color:#ffffff; border:none; padding:10px 20px; border-radius:6px; font-size:13px; font-weight:600; cursor:pointer;">Uložit konfiguraci</button>
                </form>
            </div>
            """
            self.wfile.write(_render_page("{{TAB_ACTIVE_SETTINGS}}", settings_html))
            return

        # -------------------------------------------------------------
        # HLAVNÍ STRÁNKA (/) NEBO QUESTY: VZ TREETINO / POPTÁVKY WATTINO
        # -------------------------------------------------------------
        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.end_headers()

        brand_filter = query.get("brand", [None])[0]
        sector_filter = query.get("sector", [None])[0]
        country_filter = query.get("country", [None])[0]

        conn = get_db_connection()
        cursor = conn.cursor()

        all_leads_rows = cursor.execute("SELECT * FROM leads ORDER BY id DESC").fetchall()
        all_leads = [dict(r) for r in all_leads_rows]

        treetino_tenders_cnt = sum(1 for x in all_leads if x.get("brand") == "Treetino" and x.get("portal") != "web_radar")
        treetino_fve_cnt = sum(1 for x in all_leads if x.get("brand") == "Treetino" and x.get("sector") == "FVE" and x.get("portal") != "web_radar")
        treetino_vte_cnt = sum(1 for x in all_leads if x.get("brand") == "Treetino" and x.get("sector") == "VTE" and x.get("portal") != "web_radar")
        radar_cnt = sum(1 for x in all_leads if x.get("portal") == "web_radar")
        wattino_private_cnt = sum(1 for x in all_leads if x.get("brand") == "Wattino")

        stats = get_detailed_stats()
        status_map = stats.get("status", {})
        country_map = stats.get("countries", {})

        # 1. HLAVNÍ STRÁNKA (/): STRUČNÝ PŘEHLED + SEMAFOR NOTIFIKACÍ + CHAT ODPOVĚDÍ + MAPA
        if not brand_filter and not sector_filter and not country_filter:
            conn.close()
            from database import get_hr_stats, get_social_stats, get_quest_traffic_lights, get_all_replies_feed
            hr_stats = get_hr_stats()
            soc_stats = get_social_stats()
            tl = get_quest_traffic_lights()
            replies_feed = get_all_replies_feed()

            # Připravíme body pro mapu (JSON)
            map_points = []
            compact_rows = []
            for item in all_leads:
                lat, lng, city_lbl = resolve_lead_coords(item)
                if item.get("portal") == "web_radar":
                    cat_key = "RADAR"
                    cat_label = "Potenciální zakázka (Veřejné info)"
                    cat_color = "#09090b"  # Černá
                    tag_bg = "#09090b"
                    tag_fg = "#ffffff"
                    tag_border = "#ffffff"
                    badge_html = '<span class="badge badge-black">Potenciální zakázka</span>'
                    link_url = "/radar"
                elif item.get("brand") == "Treetino":
                    cat_key = "VZ_TREETINO"
                    cat_label = f"VZ pro Treetino ({item.get('country') or 'CZ'} · {item.get('sector') or 'FVE'})"
                    cat_color = "#2563eb"  # Modrá
                    tag_bg = "#2563eb"
                    tag_fg = "#ffffff"
                    tag_border = "#ffffff"
                    badge_html = f'<span class="badge badge-blue">VZ Treetino · {item.get("country") or "CZ"}</span>'
                    link_url = "/?brand=Treetino"
                else:
                    cat_key = "WATTINO"
                    cat_label = "Poptávka pro Wattino"
                    cat_color = "#facc15"  # Žlutá
                    tag_bg = "#facc15"
                    tag_fg = "#09090b"
                    tag_border = "#09090b"
                    badge_html = '<span class="badge badge-yellow">Poptávka Wattino</span>'
                    link_url = "/?brand=Wattino"

                req_kw = float(item.get("requested_kw") or 0.0)
                kw_tag = f" · {req_kw:g} kW" if req_kw > 0 else ""
                sol_text = item.get("recommended_config_cs") or ("Nabídka Wattino FVE" if cat_key == "WATTINO" else "Stromy Treetino V1/V2")
                if len(sol_text) > 62:
                    sol_text = sol_text[:60] + "…"

                status_code = item.get("status") or "CONTACT_FOUND"
                st_short = "Odesláno" if status_code == "OFFER_SENT" else "Kontakt dohledán"

                # Směr štítku na mapě proti překrývání v ČR
                dir_map = {
                    "Cheb": "dir-left",
                    "Plzeň": "dir-left",
                    "Praha 3 – Žižkov": "dir-left",
                    "Mladá Boleslav": "dir-top",
                    "Hradec Králové": "dir-top",
                    "Žamberk": "dir-right",
                    "Litomyšl": "dir-left",
                    "Třebíč": "dir-left",
                    "Brno-venkov": "dir-bottom",
                    "Mikulov / Pálava": "dir-bottom",
                    "Olomouc": "dir-right",
                    "Orlová": "dir-top",
                    "Katowice (PL)": "dir-top",
                    "Žilina (SK)": "dir-right",
                    "Linz (AT)": "dir-bottom",
                    "Dresden (DE)": "dir-top",
                }
                pin_dir = dir_map.get(city_lbl, "dir-right")
                if item.get("id") == 21:
                    pin_dir = "dir-left"

                map_points.append({
                    "id": item.get("id"),
                    "lat": lat,
                    "lng": lng,
                    "city": city_lbl,
                    "cat": cat_key,
                    "cat_label": cat_label,
                    "color": cat_color,
                    "tag_bg": tag_bg,
                    "tag_fg": tag_fg,
                    "tag_border": tag_border,
                    "pin_dir": pin_dir,
                    "title": (item.get("title_cs") or item.get("title") or "")[:95],
                    "authority": item.get("contracting_authority") or city_lbl,
                    "contact": item.get("client_email") or item.get("client_name") or "",
                    "solution": sol_text,
                    "kw_tag": kw_tag,
                    "status": st_short,
                    "url": link_url
                })

                compact_rows.append(f"""
                <tr>
                    <td style="white-space:nowrap; width:170px;">{badge_html}</td>
                    <td style="font-weight:600; color:#09090b; white-space:nowrap;">{city_lbl}</td>
                    <td>
                        <div style="font-weight:500; color:#09090b;">{(item.get('title_cs') or item.get('title') or '')[:88]}</div>
                    </td>
                    <td style="font-size:12px; color:#27272a;">{sol_text}</td>
                    <td style="white-space:nowrap; font-family:'JetBrains Mono',monospace; font-size:11.5px; color:#52525b;">{st_short}</td>
                </tr>
                """)

            map_points_json = json.dumps(map_points, ensure_ascii=False)

            def _tl_pill(q_key: str) -> str:
                info = tl.get(q_key, {"color": "#16a34a", "badge": "VŠE OK"})
                return f"""
                <div style="margin-top:10px; padding:5px 9px; border-radius:5px; background:{info['color']}; color:#ffffff; font-size:10.5px; font-weight:700; display:flex; align-items:center; justify-content:space-between; letter-spacing:0.02em;">
                    <span>● {info['badge']}</span>
                    <span>→</span>
                </div>
                """

            # Vykreslíme položky do živého Chatu & Evidence odpovědí
            chat_items_html = []
            unrated_total = sum(1 for r in replies_feed if not r.get("reply_rating"))
            for rep in replies_feed:
                rt = (rep.get("reply_rating") or "").upper()
                if rt == "INTERESTED":
                    card_border = "#16a34a"
                    card_bg = "#f0fdf4"
                    rt_badge = '<span style="background:#16a34a; color:#ffffff; padding:3px 9px; border-radius:4px; font-size:11px; font-weight:700;">ZELENÁ · MAJÍ ZÁJEM</span>'
                elif rt == "MAYBE":
                    card_border = "#ea580c"
                    card_bg = "#fff7ed"
                    rt_badge = '<span style="background:#ea580c; color:#ffffff; padding:3px 9px; border-radius:4px; font-size:11px; font-weight:700;">ORANŽOVÁ · HEZKÉ, ALE…</span>'
                elif rt == "NOT_INTERESTED":
                    card_border = "#dc2626"
                    card_bg = "#fef2f2"
                    rt_badge = '<span style="background:#dc2626; color:#ffffff; padding:3px 9px; border-radius:4px; font-size:11px; font-weight:700;">ČERVENÁ · NEZÁJEM</span>'
                else:
                    card_border = "#dc2626"
                    card_bg = "#fff5f5"
                    rt_badge = '<span style="background:#dc2626; color:#ffffff; padding:3px 9px; border-radius:4px; font-size:11px; font-weight:700;">🔥 HOŘÍ · NOVÁ ODPOVĚĎ K OHODNOCENÍ</span>'

                phone = rep.get("sender_phone") or ""
                clean_phone = "".join(c for c in phone if c.isdigit() or c == "+")
                phone_link = f'<a href="tel:{clean_phone}" class="call-link" style="margin-top:0;">{ICON_PHONE_SVG}<span>{clean_phone}</span></a>' if clean_phone else ""

                btn_g = "background:#16a34a; color:#ffffff; border:2px solid #14532d;" if rt == "INTERESTED" else "background:#ffffff; color:#15803d; border:1.5px solid #16a34a;"
                btn_o = "background:#ea580c; color:#ffffff; border:2px solid #7c2d12;" if rt == "MAYBE" else "background:#ffffff; color:#c2410c; border:1.5px solid #ea580c;"
                btn_r = "background:#dc2626; color:#ffffff; border:2px solid #7f1d1d;" if rt == "NOT_INTERESTED" else "background:#ffffff; color:#b91c1c; border:1.5px solid #dc2626;"

                chat_items_html.append(f"""
                <div style="background:{card_bg}; border:1.5px solid {card_border}; border-left:5px solid {card_border}; border-radius:8px; padding:14px 16px;">
                    <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:8px;">
                        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                            <a href="{rep['quest_url']}" class="badge badge-black" style="text-decoration:none;">{rep['quest_name']}</a>
                            <span style="font-size:13.5px; font-weight:700; color:#09090b;">{rep['sender_name']}</span>
                            <span style="font-size:12px; color:#52525b;">({rep['sender_org']})</span>
                            {phone_link}
                        </div>
                        <div style="display:flex; align-items:center; gap:8px;">
                            <span style="font-family:'JetBrains Mono',monospace; font-size:11px; color:#52525b;">{rep['replied_at']}</span>
                            {rt_badge}
                        </div>
                    </div>

                    <!-- Bublina s textem odpovědi klienta / obchodníka -->
                    <div style="background:#ffffff; border:1px solid #d4d4d8; border-radius:7px; padding:10px 14px; margin-bottom:10px;">
                        <div style="font-size:11px; font-weight:700; color:#2563eb; margin-bottom:3px;">
                            Předmět: {rep['subject']} · E-mail: {rep['sender_email']}
                        </div>
                        <div style="font-size:13px; color:#09090b; font-weight:500; line-height:1.5;">
                            💬 „{rep['reply_text']}“
                        </div>
                    </div>

                    <!-- 3 Tlačítka pro ohodnocení případu (Zelená / Oranžová / Červená) -->
                    <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px;">
                        <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                            <span style="font-size:11.5px; font-weight:700; color:#09090b; margin-right:4px;">Ohodnotit odpověď:</span>
                            <form method="POST" action="/api/rate-reply" style="display:inline;">
                                <input type="hidden" name="source_type" value="{rep['source_type']}">
                                <input type="hidden" name="item_id" value="{rep['id']}">
                                <input type="hidden" name="rating" value="INTERESTED">
                                <input type="hidden" name="return_url" value="/#chat-odpovedi">
                                <button type="submit" style="{btn_g} padding:5px 12px; border-radius:5px; font-size:11.5px; font-weight:700; cursor:pointer;">
                                    ● Zelená: Mají zájem
                                </button>
                            </form>
                            <form method="POST" action="/api/rate-reply" style="display:inline;">
                                <input type="hidden" name="source_type" value="{rep['source_type']}">
                                <input type="hidden" name="item_id" value="{rep['id']}">
                                <input type="hidden" name="rating" value="MAYBE">
                                <input type="hidden" name="return_url" value="/#chat-odpovedi">
                                <button type="submit" style="{btn_o} padding:5px 12px; border-radius:5px; font-size:11.5px; font-weight:700; cursor:pointer;">
                                    ● Oranžová: Hezké, ale...
                                </button>
                            </form>
                            <form method="POST" action="/api/rate-reply" style="display:inline;">
                                <input type="hidden" name="source_type" value="{rep['source_type']}">
                                <input type="hidden" name="item_id" value="{rep['id']}">
                                <input type="hidden" name="rating" value="NOT_INTERESTED">
                                <input type="hidden" name="return_url" value="/#chat-odpovedi">
                                <button type="submit" style="{btn_r} padding:5px 12px; border-radius:5px; font-size:11.5px; font-weight:700; cursor:pointer;">
                                    ● Červená: Nezájem
                                </button>
                            </form>
                        </div>
                        <a href="{rep['quest_url']}" style="font-size:12px; font-weight:600; color:#2563eb; text-decoration:none;">Otevřít v Questu →</a>
                    </div>
                </div>
                """)

            home_html = f"""
            <!-- LEGENDA SEMAFORU NOTIFIKACÍ -->
            <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px; margin-bottom:12px; background:#ffffff; border:1px solid #d4d4d8; border-radius:8px; padding:10px 16px;">
                <div style="font-size:12.5px; font-weight:700; color:#09090b;">
                    Semafor notifikací jednotlivých Questů:
                </div>
                <div style="display:flex; align-items:center; gap:14px; flex-wrap:wrap; font-size:12px; font-weight:600;">
                    <span style="display:inline-flex; align-items:center; gap:6px; color:#16a34a;"><span style="width:10px; height:10px; border-radius:50%; background:#16a34a; display:inline-block;"></span>Zelená = Vše OK a vyřešeno</span>
                    <span style="display:inline-flex; align-items:center; gap:6px; color:#ea580c;"><span style="width:10px; height:10px; border-radius:50%; background:#ea580c; display:inline-block;"></span>Oranžová = Potřeba zkontrolovat</span>
                    <span style="display:inline-flex; align-items:center; gap:6px; color:#dc2626;"><span style="width:10px; height:10px; border-radius:50%; background:#dc2626; display:inline-block;"></span>Červená = Hoří! Nová odpověď k řešení</span>
                </div>
            </div>

            <!-- 1. STRUČNÝ PŘEHLED QUESTŮ SE SEMAFOREM NOTIFIKACÍ (ZELENÁ / ORANŽOVÁ / ČERVENÁ) -->
            <div class="quest-cards">
                <a href="/?brand=Treetino" class="q-card" style="border-top:4px solid {tl['VZ_TREETINO']['color']}; background:{tl['VZ_TREETINO']['bg']};">
                    <div class="q-card-top">
                        <span class="q-dot-label"><span class="q-dot" style="background:#2563eb;"></span>QUEST 01</span>
                        <span class="q-num">{treetino_tenders_cnt}</span>
                    </div>
                    <div>
                        <div class="q-name">VZ pro Treetino CZ / EU</div>
                        <div class="q-meta">{treetino_fve_cnt}× FVE · {treetino_vte_cnt}× Větrné</div>
                        {_tl_pill('VZ_TREETINO')}
                    </div>
                </a>

                <a href="/radar" class="q-card" style="border-top:4px solid {tl['RADAR']['color']}; background:{tl['RADAR']['bg']};">
                    <div class="q-card-top">
                        <span class="q-dot-label"><span class="q-dot" style="background:#09090b;"></span>QUEST 02</span>
                        <span class="q-num">{radar_cnt}</span>
                    </div>
                    <div>
                        <div class="q-name">Potenciální zakázky</div>
                        <div class="q-meta">Obce, města & firmy (Nabídka / Katalog)</div>
                        {_tl_pill('RADAR')}
                    </div>
                </a>

                <a href="/?brand=Wattino" class="q-card" style="border-top:4px solid {tl['WATTINO']['color']}; background:{tl['WATTINO']['bg']};">
                    <div class="q-card-top">
                        <span class="q-dot-label"><span class="q-dot" style="background:#facc15; border:1.5px solid #09090b;"></span>QUEST 03</span>
                        <span class="q-num">{wattino_private_cnt}</span>
                    </div>
                    <div>
                        <div class="q-name">Poptávky pro Wattino</div>
                        <div class="q-meta">Soukromé poptávky (ePoptávka / AAA)</div>
                        {_tl_pill('WATTINO')}
                    </div>
                </a>

                <a href="/hr" class="q-card" style="border-top:4px solid {tl['HR']['color']}; background:{tl['HR']['bg']};">
                    <div class="q-card-top">
                        <span class="q-dot-label"><span class="q-dot" style="background:#52525b;"></span>QUEST 04</span>
                        <span class="q-num">{hr_stats['sent_today']}<span style="font-size:13px; color:#71717a;">/den</span></span>
                    </div>
                    <div>
                        <div class="q-name">HR oddělení (EU)</div>
                        <div class="q-meta">{hr_stats['replied']} odpovědi · CZ/EN One-Pager</div>
                        {_tl_pill('HR')}
                    </div>
                </a>

                <a href="/social" class="q-card" style="border-top:4px solid {tl['SOCIAL']['color']}; background:{tl['SOCIAL']['bg']};">
                    <div class="q-card-top">
                        <span class="q-dot-label"><span class="q-dot" style="background:#2563eb;"></span>QUEST 05</span>
                        <span class="q-num">{soc_stats['total']}</span>
                    </div>
                    <div>
                        <div class="q-name">Sociální sítě</div>
                        <div class="q-meta">IG · LinkedIn · X · FB stránka</div>
                        {_tl_pill('SOCIAL')}
                    </div>
                </a>

                <a href="/granty" class="q-card" style="border-top:4px solid {tl['GRANTS']['color']}; background:{tl['GRANTS']['bg']};">
                    <div class="q-card-top">
                        <span class="q-dot-label">{ICON_LOCK_SVG} QUEST 06</span>
                        <span class="q-num">5</span>
                    </div>
                    <div>
                        <div class="q-name">Granty</div>
                        <div class="q-meta">EU výzvy · Uzamčeno</div>
                        {_tl_pill('GRANTS')}
                    </div>
                </a>
            </div>

            <!-- 2. ŽIVÝ CHAT & EVIDENCE PŘÍCHOZÍCH ODPOVĚDÍ (S 3-BAREVNÝM HODNOCENÍM PŘÍPADU) -->
            <div id="chat-odpovedi" class="table-card" style="margin-bottom:18px; border:1.5px solid {'#dc2626' if unrated_total > 0 else '#d4d4d8'};">
                <div class="table-header-bar" style="background:#09090b; color:#ffffff;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        <span style="font-size:14px; font-weight:700;">💬 Živý Chat & Evidence příchozích odpovědí ({len(replies_feed)})</span>
                        <span style="background:{'#dc2626' if unrated_total > 0 else '#16a34a'}; color:#ffffff; padding:3px 9px; border-radius:4px; font-size:11px; font-weight:700;">
                            {f'HOŘÍ: {unrated_total} čeká na vaše ohodnocení' if unrated_total > 0 else 'Všechny odpovědi vyhodnoceny'}
                        </span>
                    </div>
                    <div style="font-size:11.5px; color:#a1a1aa;">
                        Každou odpověď ohodnoťte: <strong style="color:#4ade80;">Zelená (Mají zájem)</strong> · <strong style="color:#fb923c;">Oranžová (Hezké, ale...)</strong> · <strong style="color:#f87171;">Červená (Nezájem)</strong>
                    </div>
                </div>
                <div style="padding:14px 16px; display:flex; flex-direction:column; gap:12px;">
                    {''.join(chat_items_html) if chat_items_html else '<div style="color:#52525b; font-size:13px;">Zatím žádné příchozí odpovědi.</div>'}
                </div>
            </div>

            <!-- 2. INTERAKTIVNÍ MAPA VŠECH OSLOVENÝCH ZAKÁZEK A POPTÁVEK (BAREVNĚ ROZLIŠENO) -->
            <div class="map-section">
                <div class="map-toolbar">
                    <div class="map-title">Mapa oslovených VZ, potenciálních zakázek a poptávek ({len(map_points)} lokalit)</div>
                    <div class="map-legend">
                        <button type="button" class="legend-btn active" onclick="filterMap('ALL', this)">
                            Vše ({len(map_points)})
                        </button>
                        <button type="button" class="legend-btn" onclick="filterMap('VZ_TREETINO', this)">
                            <span class="q-dot" style="background:#2563eb;"></span>
                            <span>VZ pro Treetino CZ / EU ({treetino_tenders_cnt})</span>
                        </button>
                        <button type="button" class="legend-btn" onclick="filterMap('RADAR', this)">
                            <span class="q-dot" style="background:#09090b;"></span>
                            <span>Potenciální zakázky ({radar_cnt})</span>
                        </button>
                        <button type="button" class="legend-btn" onclick="filterMap('WATTINO', this)">
                            <span class="q-dot" style="background:#facc15; border:1.5px solid #09090b;"></span>
                            <span>Poptávky pro Wattino ({wattino_private_cnt})</span>
                        </button>
                        <button type="button" class="legend-btn" onclick="focusCZ()">
                            Detail ČR
                        </button>
                        <button type="button" class="legend-btn" onclick="focusEU()">
                            Celá EU
                        </button>
                    </div>
                </div>
                <div id="fus-map"></div>
            </div>

            <!-- 3. KOMPAKTNÍ LIŠTA FÁZÍ -->
            <div class="phase-bar">
                <div class="phase-item"><span class="phase-lbl">01 Vyhledáno</span><span class="phase-num">{status_map.get('DISCOVERED', 0)}</span></div>
                <div class="phase-item"><span class="phase-lbl">02 Kontakt</span><span class="phase-num">{status_map.get('CONTACT_FOUND', 0)}</span></div>
                <div class="phase-item"><span class="phase-lbl">03 Odesláno</span><span class="phase-num">{status_map.get('OFFER_SENT', 0)}</span></div>
                <div class="phase-item"><span class="phase-lbl">04 Čeká</span><span class="phase-num">{status_map.get('WAITING_REPLY', 0)}</span></div>
                <div class="phase-item"><span class="phase-lbl">05 Follow-up</span><span class="phase-num">{status_map.get('FOLLOW_UP_SENT', 0)}</span></div>
                <div class="phase-item"><span class="phase-lbl">06 Odpověděl</span><span class="phase-num">{status_map.get('REPLIED', 0)}</span></div>
            </div>

            <!-- 4. STRUČNÁ TABULKA VŠECH POLOŽEK -->
            <div class="table-card">
                <div class="table-header-bar">
                    <div style="font-size:13.5px; font-weight:600; color:#09090b;">Souhrnný přehled oslovených subjektů</div>
                </div>
                <table>
                    <thead>
                        <tr>
                            <th>Quest / Kategorie</th>
                            <th>Lokalita</th>
                            <th>Předmět zakázky / poptávky</th>
                            <th>Navržené řešení / Akce</th>
                            <th>Stav</th>
                        </tr>
                    </thead>
                    <tbody>
                        {''.join(compact_rows)}
                    </tbody>
                </table>
            </div>

            <script>
                const POINTS = {map_points_json};
                const map = L.map('fus-map', {{
                    zoomControl: true,
                    scrollWheelZoom: false
                }}).setView([49.65, 15.2], 6);

                L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
                    attribution: '&copy; OpenStreetMap',
                    maxZoom: 18
                }}).addTo(map);

                let activeMarkers = [];

                function renderMarkers(filterCat) {{
                    activeMarkers.forEach(m => map.removeLayer(m));
                    activeMarkers = [];

                    POINTS.forEach(pt => {{
                        if (filterCat !== 'ALL' && pt.cat !== filterCat) return;

                        const dotBorder = pt.cat === 'WATTINO' ? '#09090b' : '#ffffff';
                        const iconHtml = `
                            <div class="map-pin-wrap ${{pt.pin_dir || 'dir-right'}}">
                                <span class="map-pin-dot" style="background:${{pt.color}}; border-color:${{dotBorder}};"></span>
                                <span class="map-pin-tag" style="background:${{pt.tag_bg}}; color:${{pt.tag_fg}}; border:1.5px solid ${{pt.tag_border}};">${{pt.city}}${{pt.kw_tag}}</span>
                            </div>
                        `;
                        const customIcon = L.divIcon({{
                            html: iconHtml,
                            className: '',
                            iconSize: [14, 14],
                            iconAnchor: [7, 7]
                        }});

                        const popupHtml = `
                            <div style="font-family:Inter,sans-serif; min-width:230px; padding:2px;">
                                <div style="font-size:10.5px; font-weight:700; text-transform:uppercase; color:${{pt.color}}; margin-bottom:3px;">
                                    ${{pt.cat_label}}
                                </div>
                                <div style="font-size:13px; font-weight:700; color:#09090b; margin-bottom:4px;">
                                    ${{pt.authority}} (${{pt.city}})
                                </div>
                                <div style="font-size:12px; color:#27272a; margin-bottom:6px; line-height:1.35;">
                                    ${{pt.title}}
                                </div>
                                <div style="font-size:11.5px; background:#eff6ff; border:1px solid #bfdbfe; color:#1d4ed8; padding:5px 8px; border-radius:4px; font-weight:600; margin-bottom:6px;">
                                    ${{pt.solution}}
                                </div>
                                <div style="display:flex; justify-content:space-between; align-items:center; font-size:11px; color:#52525b;">
                                    <span>${{pt.contact}}</span>
                                    <a href="${{pt.url}}" style="color:#2563eb; font-weight:600; text-decoration:none;">Detail →</a>
                                </div>
                            </div>
                        `;

                        const marker = L.marker([pt.lat, pt.lng], {{ icon: customIcon }}).bindPopup(popupHtml);
                        marker.addTo(map);
                        activeMarkers.push(marker);
                    }});
                }}

                function filterMap(cat, btn) {{
                    document.querySelectorAll('.legend-btn').forEach(b => b.classList.remove('active'));
                    if (btn) btn.classList.add('active');
                    renderMarkers(cat);
                }}

                function focusCZ() {{
                    map.setView([49.82, 15.47], 7);
                }}

                function focusEU() {{
                    map.setView([49.2, 13.5], 5);
                }}

                renderMarkers('ALL');
            </script>
            """
            self.wfile.write(_render_page("{{TAB_ACTIVE_DASHBOARD}}", home_html))
            return

        # 2. DETAILNÍ ZOBRAZENÍ QUESTU: VZ PRO TREETINO CZ/EU NEBO POPTÁVKY PRO WATTINO
        sql = "SELECT * FROM leads WHERE portal != 'web_radar'"
        params = []
        if brand_filter:
            sql += " AND LOWER(brand) = LOWER(?)"
            params.append(brand_filter)
        if sector_filter:
            sql += " AND sector = ?"
            params.append(sector_filter.upper())
        if country_filter:
            sql += " AND country = ?"
            params.append(country_filter.upper())

        sql += " ORDER BY id DESC LIMIT 100"
        cursor.execute(sql, params)
        leads = cursor.fetchall()
        conn.close()

        from treetino_configurator import extract_requested_kw, configure_treetino_solution, translate_tender_to_czech
        from offer_generator import generate_treetino_bilingual_offer

        rows = []
        for l in leads:
            l_dict = dict(l)
            country_code = (l_dict.get("country") or "CZ").upper()
            status = l_dict.get("status") or "DISCOVERED"
            stage_labels = {
                "DISCOVERED": "01 · Vyhledáno",
                "CONTACT_FOUND": "02 · Kontakt dohledán",
                "OFFER_SCHEDULED": "02 · Příprava (5m)",
                "OFFER_SENT": "03 · Nabídka odeslána",
                "WAITING_REPLY": "04 · Čeká na reakci",
                "FOLLOW_UP_SENT": "05 · 5denní Follow-up",
                "REPLIED": "06 · Klient odpověděl",
                "MANUAL_REVIEW": "02 · Kontakt dohledán"
            }
            stage_text = stage_labels.get(status, status)

            phone = l_dict.get("client_phone") or ""
            clean_phone = "".join(c for c in phone if c.isdigit() or c == "+")
            call_btn = f'<br><a href="tel:{clean_phone}" class="call-link">{ICON_PHONE_SVG}<span>{clean_phone}</span></a>' if clean_phone else ""

            orig_title = l_dict.get("title") or ""
            orig_desc = l_dict.get("description") or ""
            title_cs = l_dict.get("title_cs") or ""
            desc_cs = l_dict.get("description_cs") or ""

            if country_code != "CZ" and (not title_cs or title_cs == orig_title):
                title_cs, desc_cs = translate_tender_to_czech(orig_title, orig_desc, country_code)

            translation_block = ""
            if country_code != "CZ":
                translation_block = f"""
                <div class="trans-box">
                    <div style="font-size:10px; font-weight:700; text-transform:uppercase; color:#52525b; margin-bottom:2px;">
                        Český překlad zadání ({country_code} → CZ)
                    </div>
                    <div style="font-weight:600; color:#09090b;">{title_cs}</div>
                    <div style="color:#52525b; margin-top:2px;">{desc_cs[:200]}</div>
                </div>
                """

            treetino_config_block = ""
            req_kw = float(l_dict.get("requested_kw") or 0.0)
            if req_kw <= 0:
                req_kw = extract_requested_kw(orig_title, orig_desc)

            if l_dict.get("brand") == "Treetino":
                cfg = configure_treetino_solution(req_kw, country_code)
                treetino_config_block = f"""
                <div class="config-box">
                    <strong>Sestava Treetino ({req_kw:g} kW → {cfg['total_kw']:g} kW):</strong> {cfg['summary_cs']}
                </div>
                """

            offer_subj_orig = l_dict.get("offer_subject") or ""
            offer_body_orig = l_dict.get("offer_body_text") or ""
            offer_subj_cs = l_dict.get("offer_subject_cs") or ""
            offer_body_cs = l_dict.get("offer_body_cs") or ""

            if l_dict.get("brand") == "Treetino" and (not offer_body_orig or not offer_body_cs or (country_code != "CZ" and offer_body_orig == offer_body_cs)):
                biling = generate_treetino_bilingual_offer(
                    client_name=l_dict.get("client_name") or "",
                    location=l_dict.get("location") or "",
                    title=orig_title,
                    description=orig_desc,
                    country=country_code,
                    sector=l_dict.get("sector") or "FVE",
                    quote_url=l_dict.get("quote_url") or "",
                    quote_amount=l_dict.get("quote_amount") or l_dict.get("estimated_budget") or "",
                    requested_kw=req_kw
                )
                offer_subj_orig = biling["subject"]
                offer_body_orig = biling["body_text"]
                offer_subj_cs = biling["subject_cs"]
                offer_body_cs = biling["body_cs"]

            offer_preview_block = ""
            if offer_body_orig:
                if country_code != "CZ":
                    offer_preview_block = f"""
                    <details style="margin-top:6px;">
                        <summary style="cursor:pointer; font-size:11.5px; font-weight:600; color:#2563eb;">
                            Zobrazit nabídku (Originál v {country_code} + Český překlad)
                        </summary>
                        <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:6px;">
                            <div style="background:#f8fafc; border:1px solid #d4d4d8; border-radius:6px; padding:10px;">
                                <div style="font-size:10.5px; font-weight:700; color:#09090b; margin-bottom:4px;">Originál ({country_code}): {offer_subj_orig}</div>
                                <pre style="white-space:pre-wrap; font-family:inherit; font-size:11.5px; color:#27272a; line-height:1.4;">{offer_body_orig}</pre>
                            </div>
                            <div style="background:#eff6ff; border:1px solid #bfdbfe; border-radius:6px; padding:10px;">
                                <div style="font-size:10.5px; font-weight:700; color:#1d4ed8; margin-bottom:4px;">Český překlad (CZ): {offer_subj_cs}</div>
                                <pre style="white-space:pre-wrap; font-family:inherit; font-size:11.5px; color:#09090b; line-height:1.4;">{offer_body_cs}</pre>
                            </div>
                        </div>
                    </details>
                    """
                else:
                    offer_preview_block = f"""
                    <details style="margin-top:6px;">
                        <summary style="cursor:pointer; font-size:11.5px; font-weight:600; color:#2563eb;">
                            Zobrazit text nabídky (CZ)
                        </summary>
                        <div style="background:#f8fafc; border:1px solid #d4d4d8; border-radius:6px; padding:10px; margin-top:6px;">
                            <div style="font-size:10.5px; font-weight:700; color:#09090b; margin-bottom:4px;">{offer_subj_orig}</div>
                            <pre style="white-space:pre-wrap; font-family:inherit; font-size:11.5px; color:#27272a; line-height:1.4;">{offer_body_orig}</pre>
                        </div>
                    </details>
                    """

            lead_reply_eval_block = _render_reply_evaluation_box(
                source_type="LEAD",
                item_id=l_dict["id"],
                reply_text=l_dict.get("client_reply_text") or "",
                current_rating=l_dict.get("reply_rating") or "",
                return_url=f"/?brand={l_dict.get('brand') or 'Treetino'}",
                sender_label=f"Odpověď zadavatele / klienta ({country_code})",
            )

            badge_cls = "badge-blue" if status == "OFFER_SENT" else "badge-gray"
            rows.append(f"""
            <tr>
                <td style="white-space:nowrap; width:150px;">
                    <span class="badge {badge_cls}">{stage_text}</span>
                </td>
                <td style="white-space:nowrap; width:120px;">
                    <span class="badge badge-black">{country_code}</span>
                    <span class="badge badge-sky">{l_dict['sector']}</span>
                </td>
                <td>
                    <div class="lead-title">{orig_title}</div>
                    <div class="lead-desc">{orig_desc[:160]}</div>
                    {translation_block}
                    {treetino_config_block}
                    {lead_reply_eval_block}
                    {offer_preview_block}
                </td>
                <td style="width:240px;">
                    <div style="font-weight:600; color:#09090b;">{l_dict.get('contracting_authority') or l_dict.get('location') or ''}</div>
                    <div style="font-size:12px; color:#27272a; margin-top:2px;">{l_dict.get('client_name') or ''}</div>
                    <div style="font-size:12px; color:#52525b;">{l_dict.get('client_email') or '—'}</div>
                    {call_btn}
                </td>
                <td style="white-space:nowrap; color:#71717a; font-family:'JetBrains Mono',monospace; font-size:11.5px; width:130px;">
                    {(l_dict.get('received_at') or '')[:16].replace('T', ' ')}
                </td>
            </tr>
            """)

        if brand_filter == "Wattino":
            page_heading = "Poptávky pro Wattino"
            page_sub = "Soukromé poptávky od běžných lidí z portálů ePoptávka.cz a AAAPoptávka.cz."
            active_tab = "{{TAB_ACTIVE_WATTINO}}"
            filter_bar_html = ""
        else:
            page_heading = "VZ pro Treetino CZ / EU"
            page_sub = "Veřejné zakázky na FVE a větrné elektrárny (originál + český překlad + kombinace Stromů V1/V2)."
            active_tab = "{{TAB_ACTIVE_TREETINO}}"
            country_chips = [f'<a href="/?brand=Treetino" class="f-chip {"active" if not country_filter and not sector_filter else ""}">Vše ({treetino_tenders_cnt})</a>']
            country_chips.append(f'<a href="/?brand=Treetino&sector=FVE" class="f-chip {"active" if sector_filter == "FVE" else ""}">FVE ({treetino_fve_cnt})</a>')
            country_chips.append(f'<a href="/?brand=Treetino&sector=VTE" class="f-chip {"active" if sector_filter == "VTE" else ""}">Větrné ({treetino_vte_cnt})</a>')
            for c_code in ["CZ", "DE", "AT", "PL", "SK", "FR"]:
                active_c = "active" if country_filter == c_code else ""
                country_chips.append(f'<a href="/?brand=Treetino&country={c_code}" class="f-chip {active_c}">{c_code}</a>')
            filter_bar_html = f'<div class="filter-row">{"".join(country_chips)}</div>'

        list_html = f"""
        <div class="page-bar">
            <div>
                <h1 class="page-title">{page_heading}</h1>
                <div class="page-sub">{page_sub}</div>
            </div>
            {filter_bar_html}
        </div>

        <div class="table-card">
            <table>
                <thead>
                    <tr>
                        <th>Stav</th>
                        <th>Země / Obor</th>
                        <th>Specifikace & Nabídka</th>
                        <th>Zadavatel & Kontakt</th>
                        <th>Datum</th>
                    </tr>
                </thead>
                <tbody>
                    {''.join(rows)}
                </tbody>
            </table>
        </div>
        """
        self.wfile.write(_render_page(active_tab, list_html))


def start_dashboard(port: int = 8080):
    import threading
    server = HTTPServer(("0.0.0.0", port), DashboardHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    print(f"[DASHBOARD] Systém FUS (wattino.cz) spuštěn na adrese: http://localhost:{port}")
    return server


def run_dashboard_server():
    server = HTTPServer(("0.0.0.0", Config.DASHBOARD_PORT), DashboardHandler)
    print(f"[DASHBOARD] Systém FUS (wattino.cz) spuštěn na adrese: http://localhost:{Config.DASHBOARD_PORT}")
    server.serve_forever()
