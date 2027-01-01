"""出題輔助（只在設計時用）：隨機產生小地圖，用 BFS 確認有解並挑較有趣的。
結果只用來挑 levels.txt 的起始地圖；解答與狀態都不會進入字型。"""
import random, sys
from collections import deque
DIR = {'w': (0, -1), 'a': (-1, 0), 's': (0, 1), 'd': (1, 0)}

def parse(rows):
    walls, goals, boxes, man = set(), set(), set(), None
    for y, r in enumerate(rows):
        for x, c in enumerate(r):
            if c == '#': walls.add((x, y))
            if c in '.*+': goals.add((x, y))
            if c in '$*': boxes.add((x, y))
            if c in '@+': man = (x, y)
    return walls, goals, frozenset(boxes), man

def solve(rows, limit=400000):
    """最短步數解；回傳 (操作字串, 推箱次數) 或 None"""
    walls, goals, boxes, man = parse(rows)
    start = (man, boxes); prev = {start: None}; q = deque([start])
    while q:
        cur = q.popleft(); m, b = cur
        if b <= goals:
            path, pushes = '', 0
            while prev[cur]:
                cur, k, p = prev[cur]; path = k + path; pushes += p
            return path, pushes
        if len(prev) > limit: return None
        for k, (dx, dy) in DIR.items():
            n = (m[0]+dx, m[1]+dy)
            if n in walls: continue
            nb, p = b, 0
            if n in b:
                t = (n[0]+dx, n[1]+dy)
                if t in walls or t in b: continue
                nb, p = (b - {n}) | {t}, 1
            s = (n, nb)
            if s not in prev: prev[s] = (cur, k, p); q.append(s)
    return None

def candidate(rng, w, h, nbox):
    g = [['#']*w for _ in range(h)]
    inner = [(x, y) for y in range(1, h-1) for x in range(1, w-1)]
    for x, y in inner: g[y][x] = ' '
    for x, y in rng.sample(inner, int(len(inner)*rng.uniform(.15, .36))): g[y][x] = '#'
    free = [(x, y) for x, y in inner if g[y][x] == ' ']
    if len(free) < nbox*2+4: return None
    seen, st = {free[0]}, [free[0]]
    while st:
        x, y = st.pop()
        for dx, dy in DIR.values():
            n = (x+dx, y+dy)
            if g[n[1]][n[0]] == ' ' and n not in seen: seen.add(n); st.append(n)
    if len(seen) != len(free): return None
    pick = rng.sample(free, nbox*2+1)
    for i, (x, y) in enumerate(pick): g[y][x] = '$' if i < nbox else '.' if i < 2*nbox else '@'
    return [''.join(r) for r in g]

if __name__ == '__main__':
    w, h, n, seed, tries = map(int, sys.argv[1:6])
    rng = random.Random(seed); best = []
    for _ in range(tries):
        c = candidate(rng, w, h, n)
        if not c: continue
        r = solve(c)
        if not r: continue
        path, pushes = r
        turns = sum(a != b for a, b in zip(path, path[1:]))
        best.append((pushes*2 + turns, len(path), pushes, path, c))
    best.sort(key=lambda t: -t[0])
    for s, l, p, path, c in best[:5]:
        print(f'score {s} moves {l} pushes {p} {path}'); print('\n'.join(c)); print()
