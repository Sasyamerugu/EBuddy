"""Prints report/report_source/endterm_report.html to report/0000_endterm_report.pdf (A4) with headless Edge via Playwright.

    python report/report_source/render.py

Screenshots are reused from product/ux_design_source/shots (made by product/ux_design_source/capture.py).
"""
import os

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "endterm_report.html")
OUT = os.path.join(os.path.dirname(HERE), "0000_endterm_report.pdf")

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    pg = b.new_page()
    pg.goto("file:///" + SRC.replace(os.sep, "/"))
    pg.wait_for_load_state("networkidle")
    pg.pdf(path=OUT, format="A4", print_background=True, prefer_css_page_size=True,
           display_header_footer=True, header_template="<span></span>",
           footer_template='<div style="width:100%;font:8px Segoe UI,Arial;color:#8a929c;padding:0 15mm;display:flex;justify-content:space-between;">'
                           '<span>Ebuddy · End-term report · Team 0000</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')
    b.close()
print("wrote", OUT, os.path.getsize(OUT) // 1024, "KB")
