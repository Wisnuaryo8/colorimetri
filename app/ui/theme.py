"""Colours and the Qt style sheet.

Direction: a bench instrument used with gloves under lab lighting. Light
background for glare, large type, one accent. The accent is the wine red of
the unreacted GSH-AuNP reagent; the only gradient in the app is the
calibration-range bar, drawn with the real reaction colours from 0 to 2 mM.
"""
from __future__ import annotations

INK = "#1B1C20"
PAPER = "#F3F1EC"
CARD = "#FFFFFF"
LINE = "#D3CFC6"        # card edges (decorative)
FIELD_EDGE = "#6F6B63"  # input borders, 3:1 or more against white
MUTED = "#4F4C46"
WINE = "#7A1E3A"
WINE_DARK = "#56132A"
OK = "#1E6B3A"
WARN = "#7F4B00"
FAIL = "#A3201B"
DISABLED_BG = "#DEDAD2"
DISABLED_FG = "#57534C"

TOUCH = 64  # minimum touch target height (design doc section 6)

STATE_COLOURS = {"ok": OK, "warn": WARN, "fail": FAIL, "info": INK}

FONT_FAMILIES = ["Piboto", "DejaVu Sans", "Segoe UI", "Noto Sans", "Arial"]

QSS = f"""
QWidget {{ color: {INK}; font-size: 18px; }}
QMainWindow, QStackedWidget, QWidget#screen {{ background: {PAPER}; }}
QFrame#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 8px; }}
QFrame#header {{ background: {CARD}; border-bottom: 1px solid {LINE}; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: 22px; font-weight: 600; }}
QLabel[role="muted"] {{ color: {MUTED}; font-size: 16px; }}
QLabel[role="big"] {{ font-size: 72px; font-weight: 600; }}
QLabel[role="timer"] {{ font-size: 72px; font-weight: 600; }}
QLabel[role="section"] {{ font-size: 18px; font-weight: 600; }}
QLabel[state="ok"] {{ color: {OK}; font-weight: 600; }}
QLabel[state="warn"] {{ color: {WARN}; font-weight: 600; }}
QLabel[state="fail"] {{ color: {FAIL}; font-weight: 600; }}
QLabel#banner {{ background: #FBEFD9; border: 1px solid {WARN}; border-radius: 6px;
                 padding: 6px 10px; color: {INK}; font-size: 16px; }}
QLabel#banner[state="ok"] {{ background: #E4F1E7; border-color: {OK}; color: {INK}; }}
QLabel#banner[state="fail"] {{ background: #F8E3E1; border-color: {FAIL}; color: {INK}; }}
QLabel#banner[state="info"] {{ background: {CARD}; border-color: {FIELD_EDGE}; color: {INK}; }}
QLabel#banner[state="warn"] {{ color: {INK}; }}

QPushButton {{ min-height: {TOUCH}px; padding: 0 18px; border-radius: 6px;
              background: {CARD}; border: 2px solid {FIELD_EDGE}; font-weight: 600; }}
QPushButton:hover {{ background: #ECE8E0; }}
QPushButton:pressed {{ background: #DED9CF; }}
QPushButton:focus {{ border: 3px solid {INK}; }}
QPushButton:disabled {{ background: {DISABLED_BG}; color: {DISABLED_FG};
                        border: 2px dashed {DISABLED_FG}; }}
QPushButton[role="primary"] {{ background: {WINE}; color: white; border: 2px solid {WINE}; }}
QPushButton[role="primary"]:hover {{ background: #8C2846; }}
QPushButton[role="primary"]:pressed {{ background: {WINE_DARK}; }}
QPushButton[role="primary"]:focus {{ border: 3px solid {INK}; }}
QPushButton[role="primary"]:disabled {{ background: {DISABLED_BG}; color: {DISABLED_FG};
                                        border: 2px dashed {DISABLED_FG}; }}
QPushButton[role="tile"] {{ font-size: 22px; text-align: left; padding: 0 22px; min-height: 88px; }}
QPushButton[role="tile"][accent="true"] {{ background: {WINE}; color: white; border: 2px solid {WINE}; }}
QPushButton[role="tile"][accent="true"]:hover {{ background: #8C2846; }}
QPushButton[role="tile"][accent="true"]:pressed {{ background: {WINE_DARK}; }}
QPushButton[role="tile"][accent="true"]:focus {{ border: 3px solid {INK}; }}
QPushButton[role="tile"][accent="true"]:disabled {{ background: {DISABLED_BG}; color: {DISABLED_FG};
                                               border: 2px dashed {DISABLED_FG}; }}
QPushButton[role="quiet"] {{ border: none; background: transparent; color: {INK};
                             text-decoration: underline; }}
QPushButton[role="quiet"]:hover {{ background: #ECE8E0; }}
QPushButton[role="quiet"]:focus {{ border: 3px solid {INK}; }}
QPushButton[role="choice"]:checked, QPushButton[role="tab"]:checked {{ background: {INK}; color: white;
                                                                     border-color: {INK}; }}
QPushButton[role="tab"] {{ min-height: 46px; text-align: left; padding: 0 10px; font-size: 17px; }}
QPushButton[role="key"] {{ min-height: 56px; padding: 0; font-size: 20px; }}
QPushButton[role="row"] {{ text-align: left; padding: 6px 14px; font-weight: 400; }}
QPushButton[role="chip"] {{ text-align: left; padding: 0 14px; font-weight: 400;
                           min-height: 60px; max-height: 60px; }}

QLineEdit {{ min-height: 56px; padding: 0 12px; border: 2px solid {FIELD_EDGE};
             border-radius: 6px; background: {CARD}; font-size: 20px; }}
QLineEdit:focus {{ border: 3px solid {WINE}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ width: 22px; background: {PAPER}; }}
QScrollBar::handle:vertical {{ background: {FIELD_EDGE}; border-radius: 6px; min-height: 48px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QDialog {{ background: {PAPER}; }}
"""
