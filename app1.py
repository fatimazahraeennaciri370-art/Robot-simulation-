"""Shows the original Tkinter interface of main.py inside Streamlit."""
import sys
import tempfile
import textwrap
import types
from html import escape
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components


class Canvas:
    """Replacement for tk.Canvas: keeps the shapes and turns them into SVG."""

    def __init__(self, win=None, **kw):
        self.items, self.clicks = [], {}

    def pack(self):
        pass

    def config(self, **kw):
        pass

    def delete(self, tag):
        self.items = [] if tag == "all" else [i for i in self.items if i[0] != tag]

    def tag_bind(self, tag, event, fn):
        if event == "<Button-1>":
            self.clicks[tag] = fn

    def _add(self, tags, svg):
        extra = f' data-tag="{tags}"' if str(tags).startswith("b") else ""
        self.items.append((tags, f"<g{extra}>{svg}</g>"))

    @staticmethod
    def _points(coords):
        flat = []

        def walk(v):
            if isinstance(v, (list, tuple)):
                for item in v:
                    walk(item)
            else:
                flat.append(v)

        walk(coords)
        return list(zip(flat[::2], flat[1::2]))

    def create_polygon(self, *c, fill="black", outline="", width=1, smooth=False, tags="", **kw):
        p = self._points(c)
        if smooth:  # same rounded curve as Tkinter
            def mid(a, b):
                return f"{(a[0] + b[0]) / 2},{(a[1] + b[1]) / 2}"
            d = "M" + mid(p[-1], p[0]) + "".join(
                f" Q{a[0]},{a[1]} {mid(a, p[(i + 1) % len(p)])}" for i, a in enumerate(p))
        else:
            d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in p)
        self._add(tags, f'<path d="{d}Z" fill="{fill or "none"}" stroke="{outline or "none"}" '
                        f'stroke-width="{width}"/>')

    def create_line(self, *c, fill="black", width=1, dash=None, tags="", **kw):
        points = " ".join(f"{x:.1f},{y:.1f}" for x, y in self._points(c))
        dashes = ' stroke-dasharray="3,3"' if dash else ""
        self._add(tags, f'<polyline points="{points}" fill="none" stroke="{fill}" '
                        f'stroke-width="{width}"{dashes}/>')

    def create_oval(self, x0, y0, x1, y1, fill="", outline="black", width=1, tags="", **kw):
        self._add(tags, f'<ellipse cx="{(x0 + x1) / 2}" cy="{(y0 + y1) / 2}" rx="{(x1 - x0) / 2}" '
                        f'ry="{(y1 - y0) / 2}" fill="{fill or "none"}" stroke="{outline or "none"}" '
                        f'stroke-width="{width}"/>')

    def create_text(self, x, y, text="", fill="black", anchor="center", width=0, font=None,
                    state="normal", tags="", **kw):
        px = font[1] * 4 / 3
        lines = []
        for part in str(text).split("\n"):
            lines += (textwrap.wrap(part, max(1, int(width / (px * 0.5)))) if width else [part]) or [""]
        step = px * 1.33
        top = y + step / 2 if anchor == "nw" else y - (len(lines) - 1) * step / 2
        align = {"w": "start", "nw": "start", "e": "end"}.get(anchor, "middle")
        spans = "".join(f'<tspan x="{x}" y="{top + i * step}">{escape(t)}</tspan>'
                        for i, t in enumerate(lines))
        clicks = ' style="pointer-events:none"' if state == "disabled" else ""
        self._add(tags, f'<text fill="{fill}" font-size="{px}" font-weight="{font[2] if len(font) > 2 else 'normal'}" '
                        f'text-anchor="{align}" dominant-baseline="central"{clicks}>{spans}</text>')


class Window:
    """Replacement for the tk.Tk window: keys and the after() timer."""

    def __init__(self):
        self.keys, self.job = {}, None

    def bind(self, key, fn):
        self.keys[key] = fn

    def after(self, ms, fn):
        self.job = (ms, fn)
        return self.job

    def after_cancel(self, job):
        self.job = None


stub = types.ModuleType("tkinter")
stub.Canvas = Canvas
sys.modules["tkinter"] = stub
from main import App  # noqa: E402

PAGE = """<!doctype html><meta charset="utf-8">
<style>body{margin:0;font-family:'Segoe UI',sans-serif;user-select:none}
svg{display:block;width:100%;background:#e8f3fc}[data-tag]{cursor:pointer}</style>
<div id="root"></div><script>
let timer, seq = Date.now();
const post = (type, data) => parent.postMessage({isStreamlitMessage: true, type, ...data}, "*");
const send = value => post("streamlit:setComponentValue",
  {value: {...value, seq: ++seq}, dataType: "json"});
addEventListener("message", e => {
  if (e.data.type !== "streamlit:render") return;
  const a = e.data.args;
  root.innerHTML = a.svg;
  post("streamlit:setFrameHeight", {height: root.offsetHeight});
  clearTimeout(timer);
  if (a.delay !== null) timer = setTimeout(() => send({tick: true}), a.delay);
});
addEventListener("pointerdown", e => {
  const el = e.target.closest("[data-tag]");
  if (el) { clearTimeout(timer); send({tag: el.dataset.tag}); }
});
addEventListener("keydown", e => send({key: e.key}));
post("streamlit:componentReady", {apiVersion: 1});
</script>"""

st.set_page_config(page_title="RoboArena", page_icon="🤖", layout="centered")
st.markdown("<style>.block-container{max-width:1000px;padding-top:3rem}</style>",
            unsafe_allow_html=True)

folder = Path(tempfile.gettempdir()) / "roboarena_ui"
folder.mkdir(exist_ok=True)
(folder / "index.html").write_text(PAGE, encoding="utf-8")
screen = components.declare_component("roboarena", path=str(folder))

ss = st.session_state
if "app" not in ss:
    ss.win = Window()
    ss.app = App(ss.win)
    ss.last, ss.n = 0, 0
win, app = ss.win, ss.app

event = ss.get("ui")
if event and event["seq"] != ss.last:
    ss.last = event["seq"]
    if "tag" in event and event["tag"] in app.cv.clicks:
        app.cv.clicks[event["tag"]](None)
    elif event.get("key") in win.keys:
        win.keys[event["key"]](None)
    elif event.get("tick"):
        for _ in range(5):  # several frames per refresh, to stay fluid online
            if not win.job:
                break
            job, win.job = win.job[1], None
            job()
            if win.job and win.job[0] > 100:
                break

ss.n += 1
delay = None if not win.job else max(win.job[0], 40)
svg = ('<svg viewBox="0 0 960 640">' + "".join(i[1] for i in app.cv.items) + "</svg>")
screen(svg=svg, delay=delay, n=ss.n, key="ui", default=None)