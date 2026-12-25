"""Streamlit interface for RoboArena. The simulation logic stays in main.py."""
import math
import random
import sys
import time
import types

import streamlit as st
from PIL import Image, ImageDraw

# The server has no tkinter. main.py only needs it for its desktop window,
# so an empty stand-in module lets us import the simulation code.
sys.modules["tkinter"] = types.ModuleType("tkinter")
from main import (CHALLENGES, CUSTOM_POINTS, EPISODES, LEVELS, N, R, ROBOTS,
                  Sim, make_scenario)

MODES = ["Reactive", "Planned", "Learned"]
C = 50  # pixels per grid cell

st.set_page_config(page_title="RoboArena", page_icon="🤖", layout="wide")
ss = st.session_state
ss.setdefault("seed", random.randrange(10 ** 6))
ss.setdefault("qs", {})
ss.setdefault("mult", 1.0)
ss.setdefault("mode", "Planned")


def draw(sim):
    img = Image.new("RGB", (N * C, N * C), "#f4f8fc")
    d = ImageDraw.Draw(img)

    def box(x0, y0, x1, y1, **kw):
        d.rectangle([x0 * C, y0 * C, x1 * C, y1 * C], **kw)

    def circle(x, y, r, **kw):
        d.ellipse([(x - r) * C, (y - r) * C, (x + r) * C, (y + r) * C], **kw)

    for i in range(N + 1):
        d.line([(i * C, 0), (i * C, N * C)], fill="#dbe6f1")
        d.line([(0, i * C), (N * C, i * C)], fill="#dbe6f1")
    a, b = sim.s["start"]
    box(a, b, a + 1, b + 1, fill="#bfdbfe")
    if sim.s["kind"] != 2:
        a, b = sim.s["goal"]
        box(a, b, a + 1, b + 1, fill="#22c55e")
    for a, b in sim.s["blocks"]:
        box(a + .03, b + .03, a + .97, b + .97, fill="#94a3b8")
    for x, y in sim.items:
        circle(x, y, .18, fill="#fbbf24", outline="#f59e0b")
    for angle, dist in zip((-60, -30, 0, 30, 60), sim.rays):
        t = sim.h + math.radians(angle)
        d.line([(sim.x * C, sim.y * C),
                ((sim.x + math.cos(t) * dist) * C, (sim.y + math.sin(t) * dist) * C)],
               fill="#93c5fd", width=2)
    if len(sim.trail) > 1:
        d.line([(x * C, y * C) for x, y in sim.trail], fill="#3b82f6", width=3)
    circle(sim.x, sim.y, R, fill="#f87171" if sim.cool > 0.3 else sim.rb["color"],
           outline="#1e293b", width=2)
    circle(sim.x + math.cos(sim.h) * .17, sim.y + math.sin(sim.h) * .17, .07, fill="#1e293b")
    return img


st.title("🤖 RoboArena")
st.caption("Test your robot in a virtual arena before trying it in real life.")

with st.sidebar:
    st.header("Robot")
    index = st.selectbox("Choose a robot", range(len(ROBOTS)),
                         format_func=lambda i: ROBOTS[i]["name"], index=1)
    robot = dict(ROBOTS[index])  # copy, so visitors don't share changes
    if "lv" in robot:
        speed = st.slider("Speed level", 1, 5, 3)
        turn = st.slider("Turning level", 1, 5, 3)
        sensor = st.slider("Sensor level", 1, 5, 3)
        if speed + turn + sensor > CUSTOM_POINTS:
            st.error(f"Use at most {CUSTOM_POINTS} points.")
            st.stop()
        robot.update(speed=0.8 + 0.4 * speed, turn=1.0 + 0.5 * turn, sensor=0.6 + 0.5 * sensor)
    st.caption(f"Speed {robot['speed']:.1f} m/s · Turning {robot['turn']:.1f} rad/s · "
               f"Sensor {robot['sensor']:.1f} m")

    st.header("Challenge")
    kind = st.selectbox("Type", range(len(CHALLENGES)), format_func=lambda i: CHALLENGES[i][0])
    st.caption(CHALLENGES[kind][1])
    level = st.radio("Level", range(len(LEVELS)), format_func=lambda i: LEVELS[i], horizontal=True)
    if st.button("New scenario"):
        ss.seed = random.randrange(10 ** 6)

scn = make_scenario(kind, level, ss.seed)
q = ss.qs.setdefault((robot["name"], robot["speed"], robot["turn"], robot["sensor"]), {})


def autotune():
    best = None
    for m in (0.5, 0.75, 1.0, 1.25, 1.5):
        for nav in (0, 1):
            t = Sim(scn, robot, m, nav)
            while not t.done:
                t.step(1 / 20)
            if best is None or t.score() > best[0]:
                best = (t.score(), m, nav)
    ss.mult, ss.mode = best[1], MODES[best[2]]


arena, panel = st.columns([3, 2])

with panel:
    st.slider("Speed multiplier", 0.5, 1.5, step=0.25, key="mult")
    st.radio("Navigation mode", MODES, key="mode", horizontal=True)
    start = st.button("▶ Start mission", type="primary")
    st.button("Auto-tune", on_click=autotune)
    if st.button("Train robot"):
        bar = st.progress(0.0, "Training...")
        for ep in range(EPISODES):
            eps = max(0.05, 0.5 * (1 - ep / EPISODES))
            t = Sim(make_scenario(kind, level, random.randrange(10 ** 6)), robot,
                    1.0, 2, q=q, eps=eps, learn=True)
            while not t.done and t.t < 25:
                t.step(0.1)
            bar.progress((ep + 1) / EPISODES, f"Episode {ep + 1}/{EPISODES}")
        st.success("Training done. Select 'Learned' and press Start.")
    status = st.empty()

sim = Sim(scn, robot, ss.mult, MODES.index(ss.mode), q=q)
with arena:
    screen = st.empty()
    screen.image(draw(sim))

if start:
    if ss.mode == "Learned" and not q:
        status.warning("This robot has not learned yet. Press Train robot.")
        st.stop()
    while not sim.done:
        for _ in range(6):
            sim.step(1 / 60)
        screen.image(draw(sim))
        status.write(f"Time {sim.t:.1f} s · Collisions {sim.coll} · Distance {sim.dist:.1f} m")
        time.sleep(0.05)

    if sim.done == "success":
        st.success("Mission successful ✔")
    else:
        st.error("Mission failed ✖")
    for col, (label, value) in zip(st.columns(4), (
            ("Time", f"{sim.t:.1f} s"), ("Collisions", sim.coll),
            ("Distance", f"{sim.dist:.1f} m"), ("Score", f"{sim.score()}/100"))):
        col.metric(label, value)
    errors, tips = sim.advice()
    st.subheader("What went wrong")
    for line in errors:
        st.write("• " + line)
    st.subheader("Recommendations")
    for line in tips:
        st.write("• " + line)