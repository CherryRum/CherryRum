"""Render desktop and narrow layouts from one snapshot of the public GitHub calendar."""
import sys
from calendar import month_abbr
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "td" and "data-date" in data and "data-level" in data:
            self.days[date.fromisoformat(data["data-date"])] = int(data["data-level"])

    def snapshot(self):
        if len(self.days) < 350 or (max(self.days) - min(self.days)).days + 1 != len(self.days):
            raise ValueError("Incomplete calendar")
        day = min(self.days)
        sunday = day - timedelta(days=(day.weekday() + 1) % 7)
        cells = {divmod((d - sunday).days, 7): level for d, level in sorted(self.days.items())}
        return sunday, cells


def load_calendar():
    url = "https://github.com/users/CherryRum/contributions"
    parser = Calendar()
    with urlopen(Request(url, headers={"User-Agent": "CherryRum/profile"}), timeout=30) as response:
        parser.feed(response.read().decode())
    return parser.snapshot()


def route(cells):
    """Cross each week once. Find the shortest vertical sweep that eats every active day."""
    weeks = 1 + max(x for x, _ in cells)
    # A state is the row at the end of the last week. Keep the cheapest
    # path to each possible row, with a small penalty for abrupt turns.
    states = {y: (0, [y]) for y in range(7)}
    for x in range(weeks):
        food = [y for y in range(7) if cells.get((x, y), 0)]
        following = {}
        for start, (cost, rows) in states.items():
            for end in range(7):
                if any(y < min(start, end) or y > max(start, end) for y in food):
                    continue
                delta = abs(end - start)
                next_cost = cost + 10 * delta + (2 if delta else 0) + abs(end - 3) * 0.07
                if end not in following or next_cost < following[end][0]:
                    following[end] = (next_cost, rows + [end])
        states = following
    rows = min(states.values())[1]
    path = [(-1, rows[0])]
    for x, (start, end) in enumerate(zip(rows, rows[1:])):
        step = 1 if start <= end else -1
        path.extend((x, y) for y in range(start, end + step, step))
    path.append((weeks, rows[-1]))
    return path


STEP = 16
GUTTER = 36
TOP = 28
HEIGHT = 7 * STEP + 14
PITCH = TOP + HEIGHT + 8
LENGTH = 14


def labels(sunday, start, stop, top):
    """Lay out GitHub's month and weekday guides outside the moving layer."""
    for y, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        yield f'<text x="0" y="{top + 20 + STEP*y}">{name}</text>'
    # A month starts above the week containing the previous month's last day.
    month = (sunday + timedelta(weeks=start)).month
    for col in range(start, stop):
        next_month = (sunday + timedelta(weeks=col + 1)).month
        if next_month != month or (col == start and (sunday + timedelta(weeks=start+2)).month == month):
            if col + 2 <= stop:
                yield f'<text x="{GUTTER + (col-start)*STEP}" y="{top - 6}">{month_abbr[next_month]}</text>'
        month = next_month


def draw(sunday, cells, mobile=False):
    path = route(cells)
    count = len(path) - 1
    weeks = path[-1][0]
    columns = (weeks + 1) // 2 if mobile else weeks
    width = GUTTER + STEP * columns
    height = TOP + HEIGHT + (PITCH if mobile else 0)
    seconds = 0.155
    duration = count * seconds
    phase = next(i for i, (x, y) in enumerate(path) if x >= 10 and i >= LENGTH)
    visits = {point: i for i, point in enumerate(path)}

    def pct(i):
        return f"{100 * i / count:.4f}%"

    positions, turns = [], []
    for i, (x, y) in enumerate(path):
        if i == 0 or i == count or path[i-1][0] == x or path[i+1][0] == x:
            positions.append(f"{pct(i)}{{transform:translate({x*STEP+8}px,{y*STEP+15}px)}}")
        if i < count:
            angle = 90 * (path[i+1][1] - y)
            if not i or angle != previous:
                turns.append(f"{pct(i)}{{transform:rotate({angle}deg)}}")
            previous = angle

    grid = []
    for (x, y), level in cells.items():
        timing = ""
        if level:
            delay = (visits[x, y] - phase) * seconds - duration
            timing = f' style="animation-delay:{delay:.3f}s"'
        grid.append(f'<rect x="{x*STEP+1.25}" y="{y*STEP+8.25}" class="l{level}"{timing}/>')

    body = []
    for i in range(LENGTH - 1, -1, -1):
        body.append(f'<g class="move" style="animation-delay:{(i-phase)*seconds:.3f}s">')
        if i:
            radius = round(8.6 - 4.6 * (i / LENGTH)**1.6, 2)
            body.append(f'<rect x="{-radius}" y="{-radius}" width="{radius*2}" height="{radius*2}" '
                        f'rx="{radius*.72:.1f}" fill="var(--snake)" opacity="{1-i*.044:.3f}"/>')
        else:
            body.append('''<g class="face">
<path d="M9 0h6l3-2M15 0l3 2" fill="none" stroke="#e25948" stroke-width="1.8" stroke-linecap="round"/>
<rect x="-11" y="-10" width="22" height="20" rx="8" fill="var(--head)" stroke="var(--rim)" stroke-width="1.4"/>
<circle cx="4" cy="-4" r="2.7" fill="white"/><circle cx="4" cy="4" r="2.7" fill="white"/>
<circle cx="4.8" cy="-4" r="1.4" fill="#44211e"/><circle cx="4.8" cy="4" r="1.4" fill="#44211e"/>
</g>''')
        body.append('</g>')

    # Both narrow-screen panels are windows on the same timeline. The head
    # enters the second half while the tail is still exiting the first.
    panels = []
    for row, start in enumerate(range(0, weeks, columns)):
        top = TOP + row * PITCH
        stop = min(weeks, start + columns)
        span = (stop - start) * STEP
        panels.extend(labels(sunday, start, stop, top))
        panels.append(f'<svg x="{GUTTER}" y="{top}" width="{span}" height="{HEIGHT}" '
                      f'viewBox="{start*STEP} 0 {span} {HEIGHT}" overflow="hidden">')
        panels.append('<use href="#track"/></svg>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">
<title id="title">CherryRum 的 GitHub 公开贡献日历 · 贪吃蛇</title>
<style>
:root{{--empty:#ebeff2;--l1:#9bdfa6;--l2:#43c36b;--l3:#2b9b51;--l4:#1c693b;--snake:#cf5f42;--head:#b7402b;--rim:#fff;--label:#596960}}
@media(prefers-color-scheme:dark){{
:root{{--empty:#18212b;--l1:#0e4429;--l2:#006d32;--l3:#26a641;--l4:#39d353;--snake:#ff9972;--head:#e96548;--rim:#0d1117;--label:#b0c2b9}}
}}
text{{font:{"15" if mobile else "13"}px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;fill:var(--label)}}
.grid rect{{width:13.5px;height:13.5px;rx:3px;fill:var(--empty)}}
.grid .l1{{fill:var(--l1)}}.grid .l2{{fill:var(--l2)}}.grid .l3{{fill:var(--l3)}}.grid .l4{{fill:var(--l4)}}
@keyframes move{{{''.join(positions)}}}
@keyframes turn{{{''.join(turns)}100%{{transform:rotate(0deg)}}}}
@keyframes eat{{0%,{pct(LENGTH)}{{opacity:.62}}{pct(LENGTH+4)},99.9%{{opacity:1}}100%{{opacity:.62}}}}
.move{{animation:move {duration:.3f}s linear infinite}}
.face{{animation:turn {duration:.3f}s steps(1,end) {-phase*seconds:.3f}s infinite}}
.grid rect:not(.l0){{animation:eat {duration:.3f}s linear infinite}}
@media(prefers-reduced-motion:reduce){{.move,.face{{animation-play-state:paused}}.grid rect:not(.l0){{animation:none}}}}
</style>
<defs>
<g id="track">
<g class="grid">
{chr(10).join(grid)}
</g>
{chr(10).join(body)}
</g>
</defs>
{chr(10).join(panels)}
</svg>'''


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    snapshot = load_calendar()
    (directory / "snake.svg").write_text(draw(*snapshot), encoding="utf-8")
    (directory / "snake-mobile.svg").write_text(draw(*snapshot, mobile=True), encoding="utf-8")
