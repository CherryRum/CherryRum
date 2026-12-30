"""Generate the profile animation from the public GitHub contribution calendar."""
from datetime import date
from html.parser import HTMLParser
from urllib.request import Request, urlopen


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "td" and "data-date" in data and "data-level" in data:
            self.days[date.fromisoformat(data["data-date"])] = int(data["data-level"])


def load_calendar():
    url = "https://github.com/users/CherryRum/contributions"
    parser = Calendar()
    with urlopen(Request(url, headers={"User-Agent": "CherryRum/profile"}), timeout=30) as response:
        parser.feed(response.read().decode())
    if len(parser.days) < 350:
        raise ValueError("Incomplete calendar")
    start = min(parser.days)
    sunday_offset = (start.weekday() + 1) % 7
    return {divmod((day - start).days + sunday_offset, 7): level
            for day, level in sorted(parser.days.items())}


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


def draw(cells):
    path = route(cells)
    visits = {point: index for index, point in enumerate(path)}
    step, seconds = 16, 0.158
    count = len(path) - 1
    width = path[-1][0] * step
    # Begin with the whole snake visible, including when motion is disabled.
    phase = next(i for i, (x, y) in enumerate(path) if x >= 8)
    duration = count * seconds

    def pct(index):
        return f"{100 * index / count:.4f}%"

    positions, turns = [], []
    for i, (x, y) in enumerate(path):
        if i == 0 or i == count or path[i-1][0] == x or path[i+1][0] == x:
            positions.append(f"{pct(i)}{{transform:translate({x*step+8}px,{y*step+11}px)}}")
        if i < count:
            angle = 90 * (path[i+1][1] - y)
            if not i or angle != previous:
                turns.append(f"{pct(i)}{{transform:rotate({angle}deg)}}")
            previous = angle
    grid, food = [], []
    for (x, y), level in cells.items():
        tile = f'x="{x*step+2}" y="{y*step+5}" width="12" height="12" rx="3"'
        grid.append(f'<rect {tile}/>')
        if level:
            i = visits[x, y]
            # Fade back in after the tail passes so the calendar stays legible.
            delay = (i - phase) * seconds - duration
            food.append(f'<rect {tile} class="l{level}" style="animation-delay:{delay:.3f}s"/>')

    body = []
    for i in range(9, -1, -1):
        radius = round(7.5 - .51 * i, 2)
        body.append(f'<g class="move" style="animation-delay:{(i-phase)*seconds:.3f}s">')
        if i:
            body.append(f'<rect x="{-radius}" y="{-radius}" width="{radius*2}" height="{radius*2}" '
                        f'rx="{radius*.60:.1f}" fill="var(--snake)" opacity="{1-i*.075:.3f}"/>')
        else:
            body.append('''<g class="face">
<path d="M6 0h5l2-1.5M11 0l2 1.5" fill="none" stroke="#f45e79" stroke-width="1.4" stroke-linecap="round"/>
<rect x="-7.5" y="-7.5" width="15" height="15" rx="5" fill="var(--head)"/>
<circle cx="3" cy="-3" r="1.7" fill="white"/><circle cx="3" cy="3" r="1.7" fill="white"/>
<circle cx="3.6" cy="-3" r=".85" fill="#19264c"/><circle cx="3.6" cy="3" r=".85" fill="#19264c"/>
</g>''')
        body.append('</g>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="118" viewBox="0 0 {width} 118" role="img" aria-labelledby="title">
<title id="title">CherryRum 的 GitHub 贡献日历 · 贪吃蛇</title>
<style>
:root{{--empty:#ebeff3;--l1:#87df9b;--l2:#39be63;--l3:#23954d;--l4:#146437;--snake:#5455d6;--head:#3f42bd}}
@media(prefers-color-scheme:dark){{
:root{{--empty:#19222e;--l1:#17633d;--l2:#238b50;--l3:#31bc64;--l4:#63e484;--snake:#a696ff;--head:#796be8}}
}}
.l1{{fill:var(--l1)}}.l2{{fill:var(--l2)}}.l3{{fill:var(--l3)}}.l4{{fill:var(--l4)}}
@keyframes move{{{''.join(positions)}}}
@keyframes turn{{{''.join(turns)}100%{{transform:rotate(0deg)}}}}
@keyframes eat{{0%,{pct(13)}{{opacity:0}}{pct(22)},99.8%{{opacity:1}}100%{{opacity:0}}}}
.move{{animation:move {duration:.3f}s linear infinite}}
.face{{animation:turn {duration:.3f}s steps(1,end) {-phase*seconds:.3f}s infinite}}
.food rect{{animation:eat {duration:.3f}s linear infinite}}
@media(prefers-reduced-motion:reduce){{.move,.face{{animation-play-state:paused}}.food rect{{animation:none}}}}
</style>
<g fill="var(--empty)">
{chr(10).join(grid)}
</g>
<g class="food">
{chr(10).join(food)}
</g>
{chr(10).join(body)}
</svg>'''


if __name__ == "__main__":
    print(draw(load_calendar()))
