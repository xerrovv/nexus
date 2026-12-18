"""QSS theme generated from the palette."""
from __future__ import annotations

from app.constants import PALETTE as P


def build_qss() -> str:
    """Return the application stylesheet (Dark Graphite + Emerald)."""
    return f"""
* {{ font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif; font-size: 13px; color: {P['text']}; }}
QMainWindow, QWidget#root {{ background: {P['background']}; }}
QListWidget#nav {{ background: {P['secondary']}; border: none; padding: 8px; outline: 0; min-width: 210px; max-width: 210px; }}
QListWidget#nav::item {{ padding: 11px 14px; border-radius: 8px; color: {P['muted']}; margin: 2px 0; }}
QListWidget#nav::item:hover {{ background: {P['card']}; color: {P['text']}; }}
QListWidget#nav::item:selected {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 rgba(25,199,132,70), stop:1 rgba(25,199,132,15)); color: {P['accent']}; }}
QFrame#topbar {{ background: {P['secondary']}; border-bottom: 1px solid {P['card']}; }}
QFrame#card, QGroupBox {{ background: rgba(37,45,52,200); border: 1px solid #2f3a42; border-radius: 12px; }}
QGroupBox {{ margin-top: 14px; padding: 12px; }} QGroupBox::title {{ subcontrol-origin: margin; left: 12px; color: {P['muted']}; }}
QLabel#h1 {{ font-size: 22px; font-weight: 600; }} QLabel#muted {{ color: {P['muted']}; }}
QLabel#metric {{ font-size: 20px; font-weight: 600; color: {P['accent']}; }}
QPushButton {{ background: {P['card']}; border: 1px solid #34414a; border-radius: 8px; padding: 8px 16px; }}
QPushButton:hover {{ border-color: {P['accent']}; }} QPushButton:disabled {{ color: {P['muted']}; }}
QPushButton#primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {P['accent']}, stop:1 #12a06a); color: #06150f; font-weight: 600; border: none; }}
QPushButton#primary:disabled {{ background: #2f3a42; color: {P['muted']}; }}
QLineEdit, QComboBox, QPlainTextEdit, QTableWidget {{ background: {P['secondary']}; border: 1px solid #34414a; border-radius: 8px; padding: 6px; selection-background-color: {P['accent']}; selection-color: #06150f; }}
QHeaderView::section {{ background: {P['card']}; color: {P['muted']}; border: none; padding: 6px; }}
QTableWidget {{ gridline-color: #2f3a42; alternate-background-color: #1c2227; }}
QProgressBar {{ background: {P['secondary']}; border: none; border-radius: 4px; height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {P['accent']}; border-radius: 4px; }}
QStatusBar {{ background: {P['secondary']}; color: {P['muted']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }} QScrollBar::handle:vertical {{ background: #3a4750; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""
