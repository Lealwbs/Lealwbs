"""Desenho do card do perfil: hero (nome e frases) e painel (stack, Pac-Man, Activity, WakaTime).

Só recebe dados prontos e devolve SVG; quem busca os dados é o generate_dashboard.py.
Escala de texto única: 45 nome, 22 números, 15 títulos, 11.5 textos, 9.5 apoio.
As fontes vão embutidas (Inter e JetBrains Mono, licença OFL) para o card ficar igual em qualquer computador.
"""

from __future__ import annotations

import base64
import html
import math
import pathlib
import re
from typing import Any

ASSETS_DIR = pathlib.Path(__file__).resolve().parent.parent / "assets"

SANS = "LealSans, Inter, -apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif"
MONO = "LealMono, JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, monospace"
NUM, TITLE, TEXT, AUX = 22, 15, 11.5, 9.5

THEMES = {
    "dark": {
        "bg": "#131314", "card": "#1e1f20", "border": "#333537", "line": "#282a2c",
        "text": "#e3e3e3", "sub": "#c4c7c5", "muted": "#9aa0a6", "faint": "#75787b",
        "name": "#ffffff", "name_flow": ("#8fe9ff", "#3dbcff", "#4a9fff", "#a9c4ff"),
        "num_flow": ("#8fe9ff", "#42b3ff"),
        "pill_flow": ("#a5ecff", "#6fc6ff", "#a9c4ff"), "pill_text": "#06263f",
        "cells": ("#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"),
        "other": "#757b83", "langs": ("#3987e5", "#10a084", "#9b87f0", "#c08c00", "#d95590", "#e06a2c"),
    },
    "light": {
        "bg": "#f8fafd", "card": "#ffffff", "border": "#dde3ea", "line": "#e8edf3",
        "text": "#1f1f1f", "sub": "#444746", "muted": "#5f6368", "faint": "#747775",
        "name": "#12274d", "name_flow": ("#1d4fa8", "#1f7be8", "#2f9bfa", "#1c5fc4"),
        "num_flow": ("#1fb0ee", "#1583e6"),
        "pill_flow": ("#c9f1ff", "#b5dcff", "#d3e0ff"), "pill_text": "#0a3a63",
        "cells": ("#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"),
        "other": "#6d747d", "langs": ("#1f78dc", "#00916f", "#6a4ce2", "#b57a00", "#d6397f", "#d9591a"),
    },
}
# Cor fixa por linguagem (posição em "langs"); as demais usam as posições que sobrarem.
LANG_SLOT = {"Python": 0, "C": 1, "ABAP": 2, "JavaScript": 3, "TypeScript": 4, "Java": 5}
MAX_LANGS = 6

HERO_LINES = (
    "Information Systems · UFMG · 7th Sem.",
    "SAP ABAP Consultant · Seidor Brasil",
    "AI Agents, Automation & Systems Engineering",
)

# Largura média dos caracteres da Inter (milésimos de em), para posicionar os rótulos da rosca.
CHAR_W = {
    ' ': 267, '!': 304, '"': 494, '#': 639, '$': 646, '%': 993, '&': 653, "'": 313, '(': 369, ')': 369, '*': 521, '+': 667,
    ',': 303, '-': 462, '.': 303, '/': 370, '0': 646, '1': 415, '2': 616, '3': 627, '4': 656, '5': 603, '6': 630, '7': 571,
    '8': 629, '9': 630, ':': 303, ';': 315, '<': 667, '=': 667, '>': 667, '?': 527, '@': 982, 'A': 709, 'B': 657, 'C': 733,
    'D': 722, 'E': 603, 'F': 589, 'G': 748, 'H': 745, 'I': 272, 'J': 575, 'K': 688, 'L': 565, 'M': 913, 'N': 756, 'O': 767,
    'P': 642, 'Q': 769, 'R': 648, 'S': 646, 'T': 653, 'U': 740, 'V': 709, 'W': 1003, 'X': 701, 'Y': 696, 'Z': 641, '[': 369,
    '\\': 370, ']': 369, '^': 477, '_': 463, '`': 337, 'a': 568, 'b': 618, 'c': 577, 'd': 618, 'e': 587, 'f': 379, 'g': 620,
    'h': 602, 'i': 252, 'j': 252, 'k': 559, 'l': 252, 'm': 888, 'n': 602, 'o': 604, 'p': 618, 'q': 618, 'r': 387, 's': 539,
    't': 340, 'u': 602, 'v': 575, 'w': 829, 'x': 557, 'y': 575, 'z': 559, '{': 440, '|': 346, '}': 440, '~': 667,
}


def text_width(value: str, size: float) -> float:
    return sum(CHAR_W.get(ch, 600) for ch in value) * 1.05 * size / 1000


def font_face(*names: str) -> str:
    fonts = {
        "mono": ("LealMono", "800", "jetbrains-mono-800"),
        "sans": ("LealSans", "500 800", "inter-500-800"),
    }
    css = ""
    for name in names:
        family, weight, file = fonts[name]
        data = base64.b64encode((ASSETS_DIR / "fonts" / f"{file}.woff2").read_bytes()).decode()
        css += f"@font-face{{font-family:{family};font-weight:{weight};src:url(data:font/woff2;base64,{data})}}"
    return f"<style>{css}</style>"


def flow_gradient(grad_id: str, stops: list[tuple[int, str]], x: float, width: float) -> str:
    """Degradê que se repete e corre para a direita, sem emenda."""
    body = "".join(f'<stop offset="{o}%" stop-color="{c}"/>' for o, c in stops)
    return (
        f'<linearGradient id="{grad_id}" gradientUnits="userSpaceOnUse" x1="{x:.0f}" y1="0" x2="{x + width:.0f}" y2="0" spreadMethod="repeat">'
        f'{body}<animateTransform attributeName="gradientTransform" type="translate" from="0 0" to="{width:.0f} 0" dur="12s" repeatCount="indefinite"/>'
        f"</linearGradient>"
    )


def render_hero_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    base = t["name"]
    a, b, c, d = t["name_flow"]
    p1, p2, p3 = t["pill_flow"]
    name_grad = flow_gradient(
        "name", [(0, base), (14, base), (30, a), (44, b), (58, c), (72, d), (88, base), (100, base)], 285, 412
    )
    pill_grad = flow_gradient("pill", [(0, p1), (33, p2), (66, p3), (100, p1)], 254, 504)

    # 4 s por frase; uma some antes de a próxima aparecer
    timing = (
        ("1;1;0;0;1", "0;.313;.323;.990;1"),
        ("0;0;1;1;0;0", "0;.323;.333;.647;.657;1"),
        ("0;0;1;1;0;0", "0;.657;.667;.980;.990;1"),
    )
    lines = "".join(
        f'<text x="422.5" y="72.8" text-anchor="middle" font-family="{SANS}" font-size="{TEXT}" font-weight="700" fill="{t["pill_text"]}" opacity="{int(i == 0)}">'
        f'{html.escape(msg)}<animate attributeName="opacity" values="{values}" keyTimes="{times}" dur="12s" repeatCount="indefinite"/></text>'
        for i, (msg, (values, times)) in enumerate(zip(HERO_LINES, timing))
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="845" height="86" viewBox="0 0 845 86" fill="none">
  {font_face("mono", "sans")}
  <defs>{name_grad}{pill_grad}</defs>
  <text x="422.5" y="42" text-anchor="middle" font-family="{MONO}" font-size="45" font-weight="800" letter-spacing="-0.8" fill="url(#name)" stroke="url(#name)" stroke-width="2" paint-order="stroke">Ítalo Leal</text>
  <rect x="254.5" y="55" width="336" height="27" rx="13.5" fill="url(#pill)"/>
  {lines}
</svg>
'''


def sync_pacman_cells(inner: str, theme_name: str, weeks: list[dict[str, Any]]) -> str:
    """Acerta os dias que a action do Pac-Man recebeu diferentes do calendário corrigido."""
    cells = THEMES[theme_name]["cells"]
    levels = {"FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
    cols = weeks[-53:]
    wanted: dict[str, int] = {}
    for w, week in enumerate(cols):
        for day in week.get("contributionDays", []):
            count = int(day.get("contributionCount") or 0)
            level = levels.get(day.get("contributionLevel") or "", 1) if count > 0 else 0
            wanted[f"c-{w + 53 - len(cols)}-{int(day.get('weekday') or 0)}"] = level

    cell_re = re.compile(r'<rect id="(c-\d+-\d+)"([^>]*)>(.*?)</rect>', re.S)
    diff = {
        m[1] for m in cell_re.finditer(inner)
        if m[1] in wanted and ("<animate" in m[3]) != (wanted[m[1]] > 0)
    }
    # Muitas diferenças = os dois calendários estão em semanas distintas: melhor não mexer.
    if not diff or len(diff) > 10:
        return inner

    path = re.search(
        r'<path id="pacman".*?<animateTransform[^>]*type="translate"[^>]*?dur="([^"]+)"[^>]*?keyTimes="([^"]+)"[^>]*?values="([^"]+)"',
        inner, re.S,
    )
    visits: dict[tuple[int, int], str] = {}
    if path:
        for time, pos in zip(path[2].split(";"), path[3].split(";")):
            xy = re.findall(r"-?[\d.]+", pos)
            if len(xy) == 2:
                visits.setdefault((round(float(xy[0])), round(float(xy[1]))), time.strip())

    def fix(m: re.Match[str]) -> str:
        if m[1] not in diff:
            return m[0]
        empty, level = cells[0], wanted[m[1]]
        if not level:
            return f'<rect id="{m[1]}"{m[2]}></rect>'
        x, y = (int(float(re.search(rf'\b{k}="([\d.]+)"', m[2])[1])) for k in ("x", "y"))
        eaten = visits.get((x, y))
        if path and eaten and 0 < float(eaten) < 1:
            anim = f'<animate attributeName="fill" dur="{path[1]}" repeatCount="indefinite" calcMode="discrete" values="{cells[level]};{empty};{empty}" keyTimes="0;{eaten};1"/>'
            return f'<rect id="{m[1]}"{m[2]}>{anim}</rect>'
        attrs = re.sub(r'fill="[^"]+"', f'fill="{cells[level]}"', m[2])
        return f'<rect id="{m[1]}"{attrs}></rect>'

    return cell_re.sub(fix, inner)


def pacman_panel(raw: str, theme_name: str, weeks: list[dict[str, Any]]) -> str:
    if not raw:
        return ""
    inner = re.sub(r"^<svg[^>]*>", "", raw.strip())
    inner = re.sub(r"</svg>$", "", inner.strip())
    inner = re.sub(r'<rect\s+width="100%"\s+height="100%"[^/]*/>', "", inner, count=1)
    inner = re.sub(r"<metadata>.*?</metadata>", "", inner, flags=re.S)
    inner = sync_pacman_cells(inner, theme_name, weeks)
    month_size = AUX * 1166 / 801  # o desenho é reduzido de 1166 para 801
    inner = re.sub(
        r'(<text [^>]*?)font-size="10"([^>]*)>',
        lambda m: f'{m[1]}font-size="{month_size:.2f}" font-family="{SANS}" font-weight="500"{m[2]}>',
        inner,
    )
    return f'<svg x="22" y="84" width="801" height="126" viewBox="0 0 1166 184">{inner}</svg>'


def chart_items(langs: list[dict[str, Any]]) -> list[tuple[str, float]]:
    """Maiores linguagens e o resto em Other, em ordem decrescente e com Other por último. C++ entra se for a próxima da fila."""
    top = MAX_LANGS + int(len(langs) > MAX_LANGS and langs[MAX_LANGS]["name"] == "C++")
    items = sorted(((l["name"], round(l["coding_pct"], 1)) for l in langs[:top]), key=lambda it: -it[1])
    other = round(100 - sum(p for _, p in items), 1)
    if other >= 0.1:
        items.append(("Other", other))
    return items


def lang_colors(items: list[tuple[str, float]], theme_name: str) -> dict[str, str]:
    t = THEMES[theme_name]
    colors = {n: t["langs"][LANG_SLOT[n]] for n, _ in items if n in LANG_SLOT}
    free = [c for c in t["langs"] if c not in colors.values()]
    for n, _ in items:
        if n not in colors:
            colors[n] = t["other"] if n == "Other" or not free else free.pop(0)
    return colors


def donut(langs: list[dict[str, Any]], theme_name: str, cx: float, cy: float) -> str:
    items = chart_items(langs)
    colors = lang_colors(items, theme_name)
    total = sum(p for _, p in items) or 1
    ro, ri, rl = 64, 37, 72

    def middles(start: float) -> list[tuple[float, str, float]]:
        out, a = [], start
        for name, pct in items:
            out.append((a + math.pi * pct / total, name, pct))
            a += 2 * math.pi * pct / total
        return out

    def tightest(start: float) -> float:
        gaps = []
        for side in (True, False):
            ys = sorted(rl * math.sin(m) for m, _, _ in middles(start) if (math.cos(m) >= 0) == side)
            gaps += [b - a for a, b in zip(ys, ys[1:])]
        return min(gaps, default=99)

    # Menor giro anti-horário, a partir de 51 graus, em que nenhum rótulo encosta no vizinho
    starts = [-math.pi / 2 - math.radians(d) for d in range(51, 360)]
    start = next((s for s in starts if tightest(s) >= 15.5), max(starts, key=tightest))

    def point(r: float, a: float, side: int) -> str:
        a += side / r  # 2 px de respiro entre as fatias
        return f"{cx + r * math.cos(a):.2f} {cy + r * math.sin(a):.2f}"

    out, a0 = "", start
    for name, pct in items:
        a1 = a0 + 2 * math.pi * pct / total
        big = int(a1 - a0 > math.pi)
        out += (
            f'<path d="M{point(ro, a0, 1)}A{ro} {ro} 0 {big} 1 {point(ro, a1, -1)}'
            f'L{point(ri, a1, -1)}A{ri} {ri} 0 {big} 0 {point(ri, a0, 1)}Z" fill="{colors[name]}"/>'
        )
        a0 = a1

    for m, name, pct in middles(start):
        half, nudge = math.pi * pct / total, 0
        # Fatia larga no topo ou na base: leva o rótulo para a direita, sem sair do arco
        if half > math.radians(25) and abs(math.cos(m)) < 0.5:
            target = math.radians(-62 if math.sin(m) < 0 else 62)
            m_norm = math.remainder(m, 2 * math.pi)
            if math.cos(target) > math.cos(m):
                m, nudge = max(m_norm - half * 0.75, min(m_norm + half * 0.75, target)), 6
        k = max(-1.0, min(1.0, math.cos(m) * 1.5))
        x = cx + rl * math.cos(m) + k * text_width(f"{name} {pct:.1f}%", TEXT) / 2 + nudge
        y = cy + (rl + 3 * abs(math.sin(m))) * math.sin(m) + 4
        out += (
            f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="middle" font-family="{SANS}" font-size="{TEXT}" font-weight="700" fill="{colors[name]}">'
            f'{html.escape(name)} <tspan font-weight="800">{pct:.1f}%</tspan></text>'
        )
    return out


def render_card_svg(
    theme_name: str,
    stats: list[tuple[str, str, str]],
    langs: list[dict[str, Any]],
    pacman_raw: str,
    weeks: list[dict[str, Any]],
) -> str:
    """stats: seis cartões (título, valor, detalhe entre parênteses), em duas fileiras de três."""
    t = THEMES[theme_name]
    off, height = 218, 414

    def text(x: float, y: float, value: str, size: float, weight: int, color: str, font: str = SANS, extra: str = "") -> str:
        return f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{color}"{extra}>{value}</text>'

    def line(x1: float, y1: float, x2: float, y2: float) -> str:
        return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{t["line"]}"/>'

    cards = ""
    for i, (label, value, detail) in enumerate(stats):
        x, y = 26 + (i % 3) * 148, off + 42 + (i // 3) * 73
        label = html.escape(label)
        if detail:
            label += f' <tspan font-size="{AUX}" font-weight="500" fill="{t["muted"]}">({html.escape(detail)})</tspan>'
        value = re.sub(r"(?<=\d)([hmd])", r'<tspan font-size="15">\1</tspan>', html.escape(value))
        value = value.replace(" / ", f' <tspan font-weight="500" fill="{t["faint"]}">/</tspan> ')
        color = "url(#num)" if i % 3 == 0 else t["text"]
        cards += (
            f'<rect x="{x + 0.5}" y="{y + 0.5}" width="139" height="64" rx="10" fill="{t["card"]}" stroke="{t["border"]}"/>'
            + text(x + 11, y + 22, label, TEXT, 700, t["sub"])
            + text(x + 11, y + 50, value, NUM, 800, color, extra=' letter-spacing="-0.3"')
        )

    stack = (ASSETS_DIR / f"stack-{theme_name}.svg").read_text(encoding="utf-8").strip()
    stack = stack.replace("<svg ", '<svg x="26" y="17" ', 1)
    hi, lo = t["num_flow"]
    num_grad = flow_gradient("num", [(0, hi), (50, lo), (100, hi)], 36, 120)
    waka = ""
    if langs:
        waka = line(476, off + 18, 476, off + 179) + text(491, off + 29, "WakaTime", TITLE, 800, t["text"], MONO)
        waka += donut(langs, theme_name, 668, off + 106)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="845" height="{height}" viewBox="0 0 845 {height}" fill="none">
  {font_face("mono", "sans")}
  <defs>{num_grad}</defs>
  <rect x="0.5" y="0.5" width="844" height="{height - 1}" rx="16" fill="{t["bg"]}" stroke="{t["border"]}"/>
  {stack}
  {line(26, 74, 819, 74)}
  {pacman_panel(pacman_raw, theme_name, weeks)}
  {line(26, off, 819, off)}
  {text(26, off + 29, "Activity", TITLE, 800, t["text"], MONO)}
  {cards}
  {waka}
</svg>
'''
