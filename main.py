"""RoboArena: a robot mission simulator for students and robotics clubs."""
import math
import random
import tkinter as tk
from collections import deque

N, R = 11, 0.3
BG, CARD, INK, BLUE, SOFT, GRAY = "#e8f3fc", "#ffffff", "#1e293b", "#3b82f6", "#dbeafe", "#e5e7eb"
OK, BAD, MUTED = "#22c55e", "#ef4444", "#64748b"
ROBOTS = [
    dict(name="Sprinter", speed=2.4, turn=1.6, sensor=1.1, color="#60a5fa", note="Very fast, wide turns"),
    dict(name="Balanced", speed=1.6, turn=2.4, sensor=1.6, color="#34d399", note="Good at everything"),
    dict(name="Scanner", speed=1.0, turn=3.0, sensor=2.6, color="#fbbf24", note="Slow but sees far"),
]
CUSTOM_POINTS = 9
ROBOTS.append(dict(name="Build yours", speed=1.6, turn=2.5, sensor=1.6, color="#c084fc", note="", lv=[3, 3, 3]))
ACTIONS = [(0, 1.0), (1, 0.5), (-1, 0.5), (0, 0.3)]   # (turn direction, speed fraction)
EPISODES = 200
CHALLENGES = [("Obstacle Avoidance", "Reach the destination without hitting obstacles."),
              ("Maze Navigation", "Find the way through a maze to the exit."),
              ("Object Collection", "Reach and collect every object in the arena.")]
LEVELS = ["Easy", "Medium", "Hard"]
MV = ((1, 0), (-1, 0), (0, 1), (0, -1))


def neighbors(c):
    for dx, dy in MV:
        if 0 <= c[0] + dx < N and 0 <= c[1] + dy < N:
            yield c[0] + dx, c[1] + dy


def reach(blocks, start):
    seen, todo = {start}, deque([start])
    while todo:
        for n in neighbors(todo.popleft()):
            if n not in blocks and n not in seen:
                seen.add(n)
                todo.append(n)
    return seen


def make_scenario(kind, level, seed):
    rnd = random.Random(seed)
    start, goal, blocks = (1, 1), (9, 9), set()
    if kind == 1:
        blocks = {(x, y) for x in range(N) for y in range(N)} - {start}
        stack = [start]
        while stack:
            x, y = stack[-1]
            opts = [(x + 2 * dx, y + 2 * dy, dx, dy) for dx, dy in MV
                    if 1 <= x + 2 * dx < N - 1 and 1 <= y + 2 * dy < N - 1 and (x + 2 * dx, y + 2 * dy) in blocks]
            if not opts:
                stack.pop()
                continue
            nx, ny, dx, dy = rnd.choice(opts)
            blocks -= {(x + dx, y + dy), (nx, ny)}
            stack.append((nx, ny))
        walls = [b for b in blocks if 1 <= b[0] < N - 1 and 1 <= b[1] < N - 1 and (b[0] + b[1]) % 2 == 1]
        rnd.shuffle(walls)
        blocks -= set(walls[:(12, 5, 0)[level]])
    else:
        want = ((8, 16, 26), (6, 12, 18))[kind // 2][level]
        free = [(x, y) for x in range(N) for y in range(N)
                if max(abs(x - 1), abs(y - 1)) > 1 and max(abs(x - 9), abs(y - 9)) > 1]
        rnd.shuffle(free)
        for c in free:
            if len(blocks) >= want:
                break
            if goal in reach(blocks | {c}, start):
                blocks.add(c)
    items = []
    if kind == 2:
        spots = [c for c in reach(blocks, start) if c != start]
        items = rnd.sample(spots, (3, 5, 7)[level])
    return dict(kind=kind, level=level, seed=seed, blocks=blocks, start=start, goal=goal, items=items)


class Sim:
    """Simple 2D physics: a round robot, 5 distance sensors, collisions and a controller."""

    def __init__(self, scn, rb, mult=1.0, nav=0, q=None, eps=0.0, learn=False):
        self.s, self.rb, self.mult, self.nav = scn, rb, mult, nav
        self.q, self.eps, self.learn, self.pending, self.bonus = q if q is not None else {}, eps, learn, None, 0
        self.x, self.y, self.h = scn["start"][0] + .5, scn["start"][1] + .5, math.pi / 4
        self.items = [(a + .5, b + .5) for a, b in scn["items"]]
        self.total = len(self.items)
        self.t = self.dist = self.stuck = self.cool = self.avoid_t = 0.0
        self.coll, self.avoid, self.done, self.pkey, self.wp = 0, 1, None, None, None
        self.limit = 120 if scn["kind"] == 1 else 60
        self.trail, self.rays = [(self.x, self.y)], [rb["sensor"]] * 5

    def hit(self, px, py):
        return not (0 <= px < N and 0 <= py < N) or (int(px), int(py)) in self.s["blocks"]

    def ray(self, angle):
        a, d = self.h + angle, 0.15
        while d < self.rb["sensor"]:
            if self.hit(self.x + math.cos(a) * d, self.y + math.sin(a) * d):
                return d
            d += 0.1
        return self.rb["sensor"]

    def resolve(self, x, y):
        hit = False
        for gx in range(int(x) - 1, int(x) + 2):
            for gy in range(int(y) - 1, int(y) + 2):
                if (gx, gy) in self.s["blocks"]:
                    nx, ny = min(max(x, gx), gx + 1), min(max(y, gy), gy + 1)
                    d = math.hypot(x - nx, y - ny)
                    if d < R:
                        hit, d = True, max(d, 1e-6)
                        x, y = nx + (x - nx) / d * R, ny + (y - ny) / d * R
        cx, cy = min(max(x, R), N - R), min(max(y, R), N - R)
        return cx, cy, hit or (cx, cy) != (x, y)

    def target(self):
        if self.s["kind"] == 2:
            if not self.items:
                self.done = "success"
                return self.x, self.y
            it = min(self.items, key=lambda p: math.hypot(p[0] - self.x, p[1] - self.y))
            if math.hypot(it[0] - self.x, it[1] - self.y) < 0.4:
                self.items.remove(it)
                self.bonus = 10
                return self.target()
            return it
        g = (self.s["goal"][0] + .5, self.s["goal"][1] + .5)
        if math.hypot(g[0] - self.x, g[1] - self.y) < 0.4:
            self.done, self.bonus = "success", 10
        return g

    def waypoint(self, tx, ty):
        cell, tcell = (int(self.x), int(self.y)), (int(tx), int(ty))
        if self.nav != 1 or cell == tcell:
            return tx, ty
        if (cell, tcell) != self.pkey:   # planned navigation: shortest path on the known map
            self.pkey, prev, todo = (cell, tcell), {cell: None}, deque([cell])
            while todo and tcell not in prev:
                c = todo.popleft()
                for n in neighbors(c):
                    if n not in prev and n not in self.s["blocks"]:
                        prev[n] = c
                        todo.append(n)
            self.wp = (tx, ty)
            if tcell in prev:
                c = tcell
                while prev[c] != cell:
                    c = prev[c]
                self.wp = (c[0] + .5, c[1] + .5)
        return self.wp

    def state(self, d, front, err):
        def b(v, lo, hi):
            return 0 if v < lo else 1 if v < hi else 2
        e = 0 if err < -0.8 else 1 if err < -0.15 else 2 if err < 0.15 else 3 if err < 0.8 else 4
        return b(front, .5, 1.0), b(min(d[0], d[1]), .6, 1.2), b(min(d[3], d[4]), .6, 1.2), e

    def update(self, st, final=False):
        if self.learn and self.pending:
            s0, a0, r = self.pending
            nxt = 0 if final else max(self.q.setdefault(st, [0.0] * 4))
            qv = self.q.setdefault(s0, [0.0] * 4)
            qv[a0] += 0.2 * (r + self.bonus + 0.95 * nxt - qv[a0])
            self.bonus = 0
        self.pending = None

    def step(self, dt):
        if self.done:
            return
        rb, v, rng = self.rb, self.rb["speed"] * self.mult, self.rb["sensor"]
        tx, ty = self.target()
        if self.done:
            self.update(None, True)
            return
        before = math.hypot(tx - self.x, ty - self.y)
        wx, wy = self.waypoint(tx, ty)
        self.rays = d = [self.ray(a * math.pi / 180) for a in (-60, -30, 0, 30, 60)]
        front = min([d[2]] + [x for x in (d[1], d[3]) if x < 0.7])   # 30 degree rays only block when close
        brake = min(rng * 0.8, 0.45 + 0.35 * v)   # distance at which the robot reacts
        err = (math.atan2(wy - self.y, wx - self.x) - self.h + math.pi) % (2 * math.pi) - math.pi
        if self.nav == 2:   # learned policy: a table made by trial and error
            st = self.state(d, front, err)
            self.update(st)
            qv = self.q.setdefault(st, [0.0] * 4)
            act = random.randrange(4) if random.random() < self.eps else max(range(4), key=lambda i: (qv[i], random.random()))
            turn, speed = ACTIONS[act][0], v * ACTIONS[act][1]
        elif front < brake:   # obstacle seen: slow down and turn to the freer side
            if self.avoid_t <= 0:
                self.avoid = 1 if d[3] + d[4] >= d[0] + d[1] else -1
            self.avoid_t, turn = 0.4, self.avoid
            speed = v * max(0.2, min(1, (front - 0.3) / brake))
        else:
            self.avoid_t -= dt
            turn = max(-1, min(1, err * 3))
            speed = v * (1 if abs(err) < 0.6 else 0.4)
        self.h += turn * rb["turn"] * dt
        nx, ny, hit = self.resolve(self.x + math.cos(self.h) * speed * dt, self.y + math.sin(self.h) * speed * dt)
        if self.nav == 2:
            self.pending = (st, act, 6 * (before - math.hypot(tx - nx, ty - ny)) - 0.02 - (1 if hit else 0))
        self.cool -= dt
        if hit and self.cool <= 0:
            self.coll, self.cool = self.coll + 1, 0.6
        moved = math.hypot(nx - self.x, ny - self.y)
        self.dist += moved
        self.stuck += dt if moved < 0.2 * dt else 0
        self.x, self.y, self.t = nx, ny, self.t + dt
        if math.hypot(self.trail[-1][0] - nx, self.trail[-1][1] - ny) > 0.15:
            self.trail.append((nx, ny))
        if self.t >= self.limit:
            self.done = "timeout"

    def score(self):
        if self.done == "success":
            return int(max(20, min(100, 100 - 8 * self.coll - 0.3 * self.t)))
        got = (self.total - len(self.items)) / self.total if self.total else 0
        return int(max(0, 15 * got + 5 - 3 * self.coll))

    def advice(self):
        errs, tips, rb = [], [], self.rb
        if self.coll:
            errs.append(f"{self.coll} collision(s): at {rb['speed'] * self.mult:.1f} m/s the robot "
                        f"needs more room to turn than its {rb['sensor']} m sensors give it.")
            tips.append("Reduce speed so the robot has time to turn.")
            if rb["sensor"] < 2:
                tips.append("Increase sensor range: try the Scanner robot.")
        if self.done == "timeout":
            errs.append(f"Time limit ({self.limit} s) reached before the mission was finished.")
            tips.append("Improve navigation: switch to Planned navigation." if self.nav == 0
                        else "Try another route or a robot with better turning.")
        if self.nav == 2 and self.done == "timeout":
            tips.append("Train the robot for more episodes.")
        if self.stuck > 4:
            errs.append(f"The robot was nearly stopped for {self.stuck:.0f} s (stuck against walls).")
        if self.done == "success" and not self.coll and self.t > self.limit * 0.6:
            tips.append("Increase speed to finish faster.")
        return errs or ["No errors detected."], tips or ["Great run! Try a harder level."]


class App:
    def __init__(self, win):
        self.win, self.n, self.tg, self.job = win, 0, "", None
        self.cv = tk.Canvas(win, width=960, height=640, bg=BG, highlightthickness=0)
        self.cv.pack()
        self.robot, self.challenge, self.mult, self.nav = 1, (0, 0), 1.0, 1
        self.qs, self.trained = {}, {}
        self.yaw, self.cam, self.page = 0.3, (330, 330, 34), "home"
        win.bind("a", lambda e: self.turn(-0.2))
        win.bind("e", lambda e: self.turn(0.2))
        self.home()

    # ---------- drawing helpers ----------
    def clear(self, page):
        if self.job:
            self.win.after_cancel(self.job)
            self.job = None
        self.cv.delete("all")
        self.page, self.tg = page, ""

    def rrect(self, x1, y1, x2, y2, r=18, fill=CARD, tag="", outline=""):
        p = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
             x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.cv.create_polygon(p, smooth=True, fill=fill, outline=outline, width=3, tags=tag)

    def text(self, x, y, value, size=13, color=INK, anchor="center", tag=None, bold=True, width=0):
        self.cv.create_text(x, y, text=value, fill=color, anchor=anchor, width=width,
                            state="normal" if (tag or "").startswith("b") else "disabled", justify="left" if anchor == "w" else "center",
                            font=("Segoe UI", size, "bold" if bold else "normal"), tags=self.tg if tag is None else tag)

    def button(self, x, y, w, h, label, cmd, color=BLUE, fg="white", size=13):
        self.n += 1
        tag = f"b{self.n}"
        self.rrect(x, y, x + w, y + h, min(h // 2, 22), color, tag)
        self.text(x + w / 2, y + h / 2, label, size, fg, tag=tag)
        self.cv.tag_bind(tag, "<Button-1>", lambda e: cmd())
        self.cv.tag_bind(tag, "<Enter>", lambda e: self.cv.config(cursor="hand2"))
        self.cv.tag_bind(tag, "<Leave>", lambda e: self.cv.config(cursor=""))

    def logo(self, x, y, k=1.0):
        cv = self.cv
        cv.create_oval(x - 26 * k, y - 22 * k, x + 26 * k, y + 26 * k, fill="#93c5fd", outline="")
        cv.create_oval(x - 24 * k, y - 26 * k, x + 24 * k, y + 20 * k, fill=BLUE, outline="")
        cv.create_oval(x - 16 * k, y - 15 * k, x + 16 * k, y + 8 * k, fill="white", outline="")
        for dx in (-7, 7):
            cv.create_oval(x + (dx - 3) * k, y - 9 * k, x + (dx + 3) * k, y - 1 * k, fill=INK, outline="")
        cv.create_line(x, y - 26 * k, x, y - 36 * k, fill=BLUE, width=3)
        cv.create_oval(x - 4 * k, y - 41 * k, x + 4 * k, y - 33 * k, fill="#fbbf24", outline="")

    # ---------- 3D scene ----------
    def proj(self, x, y, z=0.0):
        ox, oy, S = self.cam
        dx, dy = x - N / 2, y - N / 2
        c, n = math.cos(self.yaw), math.sin(self.yaw)
        rx, ry = dx * c - dy * n, dx * n + dy * c
        k = 20 / (20 - ry * 0.6 - z * 0.8)
        return ox + rx * S * k, oy + (ry * 0.8 - z * 0.7) * S * k

    def depth(self, x, y):
        return (x - N / 2) * math.sin(self.yaw) + (y - N / 2) * math.cos(self.yaw)

    def quad(self, pts, fill, line="#9db4cc"):
        self.cv.create_polygon([v for p in pts for v in self.proj(*p)], fill=fill, outline=line, tags=self.tg)

    def box(self, x0, y0, x1, y1, z0, z1, top, side, dark):
        sy, cy = math.sin(self.yaw), math.cos(self.yaw)
        for a, b, (nx, ny) in [((x0, y0), (x1, y0), (0, -1)), ((x1, y0), (x1, y1), (1, 0)),
                               ((x1, y1), (x0, y1), (0, 1)), ((x0, y1), (x0, y0), (-1, 0))]:
            if nx * sy + ny * cy > 0:
                self.quad([(*a, z0), (*b, z0), (*b, z1), (*a, z1)], side if ny else dark, "#7a93ad")
        self.quad([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], top, "#7a93ad")

    def robot_3d(self, sim):
        x, y, color = sim.x, sim.y, self.rb()["color"]
        if sim.cool > 0.3:
            color = "#f87171"
        self.quad([(x - .38, y - .38, 0), (x + .38, y - .38, 0), (x + .38, y + .38, 0), (x - .38, y + .38, 0)],
                  "#c3d3e3", "")
        self.box(x - .27, y - .27, x + .27, y + .27, 0.04, 0.34, color, color, "#6b7f95")
        self.box(x - .2, y - .2, x + .2, y + .2, 0.34, 0.62, "#ffffff", "#f1f5f9", "#cbd5e1")
        fx, fy = math.cos(sim.h), math.sin(sim.h)
        if fx * math.sin(self.yaw) + fy * math.cos(self.yaw) > -0.25:
            for s in (-1, 1):
                ex, ey = x + fx * .2 - fy * .08 * s, y + fy * .2 + fx * .08 * s
                px, py = self.proj(ex, ey, 0.5)
                self.cv.create_oval(px - 3, py - 3, px + 3, py + 3, fill=INK, outline="", tags=self.tg)
        ax, ay = self.proj(x, y, 0.62)
        bx, by = self.proj(x, y, 0.85)
        self.cv.create_line(ax, ay, bx, by, fill="#64748b", width=2, tags=self.tg)
        self.cv.create_oval(bx - 4, by - 4, bx + 4, by + 4, fill="#fbbf24", outline="", tags=self.tg)

    def rb(self):
        return ROBOTS[self.robot]

    def key(self):
        r = self.rb()
        return (r["name"], r["speed"], r["turn"], r["sensor"])

    def qtable(self):
        return self.qs.setdefault(self.key(), {})

    def new_sim(self, mult=None, nav=None):
        return Sim(self.scn, self.rb(), self.mult if mult is None else mult, self.nav if nav is None else nav,
                   q=self.qtable())

    def set_custom(self, i, d):
        r = ROBOTS[3]
        lv = r["lv"][:]
        lv[i] += d
        if 1 <= lv[i] <= 5 and sum(lv) <= CUSTOM_POINTS:
            r["lv"] = lv
            r["speed"], r["turn"], r["sensor"] = 0.8 + 0.4 * lv[0], 1.0 + 0.5 * lv[1], 0.6 + 0.5 * lv[2]
        self.pick_robot()

    def scene(self, sim):
        s = sim.s
        self.quad([(0, 0, 0), (N, 0, 0), (N, N, 0), (0, N, 0)], "#f4f8fc", "#9db4cc")
        for i in range(1, N):
            self.cv.create_line(*self.proj(i, 0), *self.proj(i, N), fill="#dbe6f1", tags=self.tg)
            self.cv.create_line(*self.proj(0, i), *self.proj(N, i), fill="#dbe6f1", tags=self.tg)
        for cell, col, label in ((s["start"], "#bfdbfe", "START"), (s["goal"], "#bbf7d0", "GOAL")):
            if label == "START" or s["kind"] != 2:
                a, b = cell
                self.quad([(a, b, 0), (a + 1, b, 0), (a + 1, b + 1, 0), (a, b + 1, 0)], col)
                self.text(*self.proj(a + .5, b + .5), label, 8, MUTED)
        for ang, d in zip((-60, -30, 0, 30, 60), sim.rays):
            p = self.proj(sim.x, sim.y)
            q = self.proj(sim.x + math.cos(sim.h + ang * math.pi / 180) * d,
                          sim.y + math.sin(sim.h + ang * math.pi / 180) * d)
            self.cv.create_line(*p, *q, fill="#93c5fd", dash=(3, 3), tags=self.tg)
        if len(sim.trail) > 1:
            self.cv.create_line([self.proj(px, py) for px, py in sim.trail], fill=BLUE, width=3, tags=self.tg)
        things = [(self.depth(a + .5, b + .5), "b", (a, b)) for a, b in s["blocks"]]
        things += [(self.depth(px, py), "i", (px, py)) for px, py in sim.items]
        things.append((self.depth(sim.x, sim.y), "r", None))
        for _, kind, data in sorted(things, key=lambda t: t[0]):
            if kind == "b":
                a, b = data
                self.box(a + .03, b + .03, a + .97, b + .97, 0, 0.7, "#cbd5e1", "#94a3b8", "#78889c")
            elif kind == "i":
                px, py = self.proj(*data, 0.3)
                self.cv.create_oval(px - 8, py - 8, px + 8, py + 8, fill="#fbbf24", outline="#f59e0b", width=2, tags=self.tg)
            else:
                self.robot_3d(sim)

    def turn(self, a):
        if self.page == "arena":
            self.yaw += a
            self.frame(False)
        elif self.page == "home":
            self.yaw += a
            self.home()

    # ---------- pages ----------
    def home(self):
        self.clear("home")
        self.cam = (745, 285, 22)
        self.logo(90, 80, 1.3)
        self.text(150, 78, "RoboArena", 34, BLUE, "w")
        self.text(60, 190, "Test your robot in a virtual arena\nbefore trying it in real life.", 22, INK, "w")
        self.text(60, 275, "Simulate missions, find errors, compare robot settings and improve performance. "
                  "Made for students, robotics clubs and competitions, and for any team that wants to test robots safely before the real world.",
                  13, MUTED, "w", bold=False, width=440)
        self.button(60, 335, 260, 64, "Start Simulation  ▶", self.pick_robot, BLUE, size=17)
        self.rrect(540, 100, 930, 430, 28, CARD)
        sim = Sim(make_scenario(0, 1, 5), ROBOTS[1])
        self.scene(sim)
        self.text(60, 450, "How it works", 16, INK, "w")
        for i, (t, d) in enumerate((("1  Choose a robot", "Speed, turning and sensors differ."),
                                    ("2  Pick a challenge", "Avoid obstacles, solve mazes, collect objects."),
                                    ("3  Watch and improve", "Read your results and try again."))):
            x = 60 + i * 290
            self.rrect(x, 480, x + 270, 590, 20, CARD)
            self.text(x + 18, 512, t, 14, BLUE, "w")
            self.text(x + 18, 548, d, 11, MUTED, "w", bold=False, width=235)

    def header(self, title, back):
        self.logo(60, 60, 0.8)
        self.text(110, 52, title, 26, INK, "w")
        self.button(790, 30, 140, 42, "◀ Back", back, "#94a3b8")

    def pick_robot(self):
        self.clear("robot")
        self.header("Choose or build your robot", self.home)
        for i, r in enumerate(ROBOTS):
            x = 25 + i * 235
            mid = x + 107
            self.rrect(x, 120, x + 215, 520, 26, CARD, outline=BLUE if i == self.robot else "")
            self.text(mid, 165, r["name"], 18)
            self.text(mid, 195, r["note"] or f"Points left: {CUSTOM_POINTS - sum(r['lv'])}", 11, MUTED, bold=False)
            self.cv.create_oval(mid - 33, 220, mid + 33, 286, fill=r["color"], outline="")
            self.cv.create_oval(mid - 26, 229, mid + 26, 272, fill="white", outline="")
            for dx in (-9, 9):
                self.cv.create_oval(mid + dx - 4, 243, mid + dx + 4, 252, fill=INK, outline="")
            for j, (label, val, top, unit) in enumerate((("Speed", r["speed"], 3.0, "m/s"),
                                                         ("Turning", r["turn"], 3.5, "rad/s"),
                                                         ("Sensor", r["sensor"], 3.1, "m"))):
                y = 325 + j * 50
                self.text(x + 20, y, label, 11, MUTED, "w")
                self.text(x + 195, y, f"{val:.1f} {unit}", 11, INK, "e")
                size = 120 if "lv" in r else 175
                self.rrect(x + 20, y + 14, x + 20 + size, y + 26, 6, GRAY)
                self.rrect(x + 20, y + 14, x + 20 + size * min(val / top, 1), y + 26, 6, BLUE)
                if "lv" in r:
                    self.button(x + 148, y + 8, 22, 24, "−", lambda j=j: self.set_custom(j, -1), "#94a3b8", size=11)
                    self.button(x + 174, y + 8, 22, 24, "+", lambda j=j: self.set_custom(j, 1), BLUE, size=11)
            self.button(x + 28, 470, 160, 38, "Selected ✔" if i == self.robot else "Select",
                        lambda i=i: self.choose_robot(i), OK if i == self.robot else BLUE)
        self.button(380, 550, 200, 54, "Next  ▶", self.pick_challenge, BLUE, size=15)

    def choose_robot(self, i):
        self.robot = i
        self.pick_robot()

    def pick_challenge(self):
        self.clear("challenge")
        self.header("Choose a challenge", self.pick_robot)
        for i, (name, desc) in enumerate(CHALLENGES):
            x = 50 + i * 300
            self.rrect(x, 120, x + 270, 500, 26, CARD)
            self.text(x + 135, 170, name, 18)
            self.text(x + 135, 240, desc, 12, MUTED, bold=False, width=220)
            for j, lv in enumerate(LEVELS):
                self.button(x + 45, 300 + j * 58, 180, 46, lv, lambda i=i, j=j: self.arena(i, j, random.randrange(10 ** 6)),
                            ("#4ade80", "#60a5fa", "#f87171")[j], size=14)

    def arena(self, kind, level, seed):
        self.challenge, self.seed = (kind, level), seed
        self.scn = make_scenario(kind, level, seed)
        self.sim, self.running = self.new_sim(), False
        self.clear("arena")
        self.cam = (330, 330, 34)
        self.rrect(10, 90, 660, 630, 26, CARD)
        self.text(30, 45, f"{CHALLENGES[kind][0]} · {LEVELS[level]}", 24, INK, "w")
        self.text(30, 72, f"Robot: {self.rb()['name']}   ·   scenario #{seed}", 11, MUTED, "w", bold=False)
        self.rrect(680, 90, 950, 630, 26, CARD)
        self.button(696, 104, 115, 44, "", self.toggle, OK)
        self.job = None
        self.button(824, 104, 115, 44, "↺ Reset", lambda: self.reset(), "#94a3b8")
        self.button(696, 158, 243, 40, "Restart with a new scenario", lambda: self.arena(kind, level, random.randrange(10 ** 6)), "#94a3b8", size=11)
        self.text(696, 222, "Robot speed", 12, MUTED, "w")
        self.button(696, 236, 50, 38, "−", lambda: self.set_speed(-0.25), BLUE)
        self.button(889, 236, 50, 38, "+", lambda: self.set_speed(0.25), BLUE)
        self.button(696, 340, 243, 40, "", self.toggle_nav, SOFT, INK, 12)
        self.button(696, 392, 243, 40, "Auto-tune (parameter search)", self.autotune, "#a78bfa", size=11)
        self.button(696, 496, 243, 40, "Train robot (learn by trial)", self.train, "#f472b6", size=11)
        self.button(696, 444, 115, 40, "Robot", self.pick_robot, "#94a3b8", size=11)
        self.button(824, 444, 115, 40, "Challenges", self.pick_challenge, "#94a3b8", size=11)
        self.button(560, 97, 44, 36, "⟲", lambda: self.turn(-0.2), SOFT, INK)
        self.button(610, 97, 44, 36, "⟳", lambda: self.turn(0.2), SOFT, INK)
        self.msg = "Press Start to run the mission."
        self.frame(False)

    def train(self):
        if self.running:
            return
        self.nav, self.ep = 2, 0
        self.msg = "Training..."
        self.train_step()

    def train_step(self):
        if self.page != "arena":
            return
        q, key = self.qtable(), self.key()
        for _ in range(4):
            eps = max(0.05, 0.5 * (1 - self.ep / EPISODES))
            sc = make_scenario(*self.challenge, random.randrange(10 ** 6))
            t = Sim(sc, self.rb(), 1.0, 2, q=q, eps=eps, learn=True)
            while not t.done and t.t < 25:
                t.step(0.1)
            self.ep += 1
        self.trained[key] = self.trained.get(key, 0) + 4
        if self.ep < EPISODES:
            self.msg = f"Training: episode {self.ep}/{EPISODES}. The robot learns from its crashes."
            self.reset(self.msg)
            self.job = self.win.after(5, self.train_step)
        else:
            self.reset(f"Training done ({self.trained[key]} episodes in total). Press Start.")

    def toggle(self):
        if self.nav == 2 and not self.qtable():
            self.msg = "This robot has not learned yet. Press Train robot."
            self.frame(False)
            return
        self.running = not self.running
        self.msg = "Running..." if self.running else "Paused."
        if self.running:
            self.loop()

    def reset(self, msg="Mission reset."):
        self.sim, self.running, self.msg = self.new_sim(), False, msg
        self.frame(False)

    def set_speed(self, d):
        self.mult = min(1.5, max(0.5, self.mult + d))
        self.sim.mult = self.mult
        self.frame(False)

    def toggle_nav(self):
        self.nav = (self.nav + 1) % 3
        self.sim.nav = self.nav
        self.frame(False)

    def autotune(self):
        self.msg = "Testing 10 settings..."
        best = None
        for m in (0.5, 0.75, 1.0, 1.25, 1.5):
            for nav in (0, 1):
                t = self.new_sim(m, nav)
                while not t.done:
                    t.step(1 / 20)
                if best is None or t.score() > best[0]:
                    best = (t.score(), m, nav)
        _, self.mult, self.nav = best
        self.reset()
        self.msg = f"Best found: speed {self.mult * 100:.0f}%, {('Reactive', 'Planned')[self.nav]} (score {best[0]})."
        self.frame(False)

    def loop(self):
        if self.page != "arena" or not self.running:
            return
        for _ in range(2):
            self.sim.step(1 / 60)
        self.frame(True)
        if self.sim.done:
            self.running = False
            self.job = self.win.after(900, self.results)
        else:
            self.job = self.win.after(16, self.loop)

    def frame(self, _):
        self.cv.delete("live")
        self.tg = "live"
        self.scene(self.sim)
        s = self.sim
        got = f"   Collected: {s.total - len(s.items)}/{s.total}" if s.total else ""
        self.text(30, 612, f"Time {s.t:4.1f}s   Collisions {s.coll}   Distance {s.dist:4.1f} m{got}", 12, INK, "w")
        self.text(717, 126, "▶ Start" if not self.running else "⏸ Pause", 13, "white", "w")
        self.text(816, 255, f"{self.mult * 100:.0f}%", 15, INK)
        self.text(816, 308, f"Speed: {self.rb()['speed'] * self.mult:.1f} m/s", 12, MUTED)
        self.text(816, 360, "Mode: " + ("Reactive", "Planned", "Learned")[self.nav] + "  (click)", 11, INK)
        self.cv.create_text(696, 560, text=self.msg, fill=MUTED, anchor="nw", width=240,
                            font=("Segoe UI", 10), tags="live", state="disabled")
        self.tg = ""

    def results(self):
        s = self.sim
        self.clear("results")
        ok = s.done == "success"
        self.rrect(40, 30, 920, 610, 30, CARD)
        self.text(70, 80, "Mission successful ✔" if ok else "Mission failed ✖", 28, OK if ok else BAD, "w")
        self.text(70, 118, f"{CHALLENGES[self.challenge[0]][0]} · {LEVELS[self.challenge[1]]} · {self.rb()['name']}", 12, MUTED, "w", bold=False)
        for i, (label, val) in enumerate((("Time", f"{s.t:.1f} s"), ("Collisions", str(s.coll)),
                                          ("Distance", f"{s.dist:.1f} m"), ("Score", f"{s.score()}/100"))):
            x = 70 + i * 205
            self.rrect(x, 150, x + 185, 235, 20, SOFT)
            self.text(x + 92, 175, label, 11, MUTED)
            self.text(x + 92, 207, val, 20, INK)
        errs, tips = s.advice()
        self.text(70, 275, "What went wrong", 15, BLUE, "w")
        self.text(70, 300, "\n".join("• " + e for e in errs), 11, INK, "w", bold=False, width=820)
        self.text(70, 400, "Recommendations", 15, BLUE, "w")
        self.text(70, 425, "\n".join("• " + t for t in tips), 11, INK, "w", bold=False, width=820)
        self.button(70, 530, 200, 52, "Try Again", lambda: self.arena(*self.challenge, self.seed), BLUE, size=15)
        self.button(290, 530, 200, 52, "Change robot", self.pick_robot, "#94a3b8", size=13)
        self.button(510, 530, 200, 52, "Home", self.home, "#94a3b8", size=13)


if __name__ == "__main__":
    window = tk.Tk()
    window.title("RoboArena")
    window.resizable(False, False)
    App(window)
    window.mainloop()
# Robot simulation project

# Robot simulation project
