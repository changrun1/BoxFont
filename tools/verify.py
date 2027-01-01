"""用 HarfBuzz 塑形 BoxFont，和獨立的推箱子模擬器逐格比對。
  verify.py play  SEED 秒數   正式字型：隨機操作 + 解答
  verify.py unseen SEED 秒數  臨時產生沒看過的關卡重建字型再比對（規則不變，只換起始地圖）
  verify.py audit             檢查 GSUB 結構：規則數與關卡無關、沒有地圖狀態表"""
import random, sys, time, tempfile, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import uharfbuzz as hb
from fontTools.ttLib import TTFont
import build as B
from design_levels import solve, candidate

class Shaper:
    def __init__(self, path):
        self.font = hb.Font(hb.Face(hb.Blob.from_file_path(str(path))))
        self.names = TTFont(path).getGlyphOrder()
    def glyphs(self, text):
        buf = hb.Buffer(); buf.add_str(text); buf.guess_segment_properties(); hb.shape(self.font, buf)
        return [self.names[i.codepoint] for i in buf.glyph_infos]
    def board(self, text):
        """-> (計算區 7x7 字串, 關卡, 是否顯示 CLEAR)"""
        g = [n for n in self.glyphs(text) if n != 'hidden']
        assert len(g) == B.N, f'{text!r}: 顯示了 {len(g)} 個字形 {g[:5]}'
        cells = []
        for k, n in enumerate(g):
            kind, at = n.split('.at'); assert int(at) == k, (text, n, k)
            cells.append(kind)
        lv, win = int(cells[0][5:]), cells.pop() == 'win'
        cells[0] = 'wall'
        sym = {'wall': '#', 'void': '#', 'floor': ' ', 'goal': '.', 'box': '$', 'boxg': '*', 'man': '@', 'mang': '+'}
        return ''.join(sym[c] for c in cells), lv, win

class Sim:
    """與字型完全無關的一般寫法"""
    def __init__(self, rows):
        self.g = [list(r.ljust(8, '#')) for r in rows] + [['#'] * 8 for _ in range(8 - len(rows))]
    def won(self): return not any('$' in r for r in self.g)
    def move(self, k):
        if self.won(): return
        dx, dy = {'w': (0, -1), 'a': (-1, 0), 's': (0, 1), 'd': (1, 0)}[k.lower()]
        y, x = next((y, x) for y in range(8) for x in range(8) if self.g[y][x] in '@+')
        def lift(y, x): self.g[y][x] = '.' if self.g[y][x] in '*+.' else ' '
        def drop(y, x, c): self.g[y][x] = {'@': '@+', '$': '$*'}[c][self.g[y][x] == '.']
        ny, nx = y + dy, x + dx
        if self.g[ny][nx] == '#': return
        if self.g[ny][nx] in '$*':
            if self.g[ny+dy][nx+dx] not in ' .': return
            lift(ny, nx); drop(ny + dy, nx + dx, '$')
        lift(y, x); drop(ny, nx, '@')
    def text(self): return ''.join(''.join(r[:7]) for r in self.g[:7])

def check(sh, levels, text):
    sim = None
    for ch in text:
        if ch in ''.join(str(i+1) for i in range(len(levels))): lv = int(ch); sim = Sim(levels[lv-1])
        elif sim is None: lv = 1; sim = Sim(levels[0])
        elif ch.lower() in 'wasd': sim.move(ch)
    got = sh.board(text); want = (sim.text(), lv, sim.won())
    assert got == want, f'不一致 {text!r}\n字型 {got}\n模擬 {want}'
    return sim.won()

def rand_keys(rng, n):
    """帶慣性的亂走，比均勻亂數更常推到箱子"""
    out, k = '', rng.choice('wasd')
    for _ in range(n):
        if rng.random() < .55: k = rng.choice('wasd')
        out += k.upper() if rng.random() < .1 else k
    return out

def exercise(sh, levels, rng, stats):
    i = rng.randrange(len(levels)); text = str(i + 1) + rand_keys(rng, rng.choice((3, 10, 30, 80, 200, B.ROUNDS - 1)))
    if rng.random() < .25: text += str(rng.randrange(len(levels)) + 1) + rand_keys(rng, rng.randrange(25))
    stats['wins'] += check(sh, levels, text); stats['cases'] += 1; stats['keys'] += len(text)

def solutions(sh, levels, rng, stats):
    for i, rows in enumerate(levels):
        path, _ = solve(rows); text = str(i + 1)
        check(sh, levels, text)
        for n, k in enumerate(path, 1):                      # 每一步都比對
            text += k; assert check(sh, levels, text) == (n == len(path))
        before = sh.board(text)
        assert sh.board(text + rand_keys(rng, 20)) == before  # 過關後凍結
        assert not sh.board(text[:-1])[2]                     # Backspace = 少一個字
        stats['solved'] += 1; stats['cases'] += len(path) + 3

def main():
    mode = sys.argv[1]; levels = B.load_levels(B.ROOT / 'levels.txt'); font = B.ROOT / 'BoxFont.ttf'
    stats = dict(cases=0, keys=0, wins=0, solved=0, fonts=0)
    if mode == 'audit': return audit(levels, font)
    seed, secs = int(sys.argv[2]), float(sys.argv[3]); rng = random.Random(seed); t = time.time()
    if mode == 'play':
        sh = Shaper(font); solutions(sh, levels, rng, stats)
        # Single printable keys enter level 1, except digits that select a level.
        for n in range(32, 127):
            ch = chr(n)
            for later in ('', 'ddss', '?d!s', '2aw', 'wXad'):
                check(sh, levels, ch + later); stats['cases'] += 1
        assert len(sh.glyphs('BoxFont')) == 7 and all(g.endswith('.preview') for g in sh.glyphs('BoxFont'))
        # New starts from randomly selected printable keys; include ignored keys.
        for _ in range(120):
            test_text = chr(rng.randrange(32,127)) + ''.join(rng.choice('wasdWASD!?#xyz') for _ in range(rng.randint(1,50)))
            check(sh, levels, test_text); stats['cases'] += 1
        while time.time() - t < secs: exercise(sh, levels, rng, stats)
    else:
        while time.time() - t < secs:
            lv = []
            while len(lv) < 5:
                c = candidate(rng, rng.randint(6, 8), rng.randint(6, 8), rng.randint(1, 2))
                if c and solve(c, 60000): lv.append(c)
            fd, p = tempfile.mkstemp('.ttf'); os.close(fd)
            try:
                B.build(lv, p); sh = Shaper(p); stats['fonts'] += 1
                solutions(sh, lv, rng, stats)
                for _ in range(120): exercise(sh, lv, rng, stats)
            finally: os.unlink(p)
    print('PASS', mode, 'seed', seed, stats)

def audit(levels, font):
    """逐條讀出字型裡的規則"""
    def read(path):
        t = TTFont(path)['GSUB'].table; L = t.LookupList.Lookup
        seq = t.FeatureList.FeatureRecord[0].Feature.LookupListIndex
        rules = lambda l: sum(len(s.ligatures) and sum(map(len, s.ligatures.values())) if l.LookupType == 4 else
                              len(s.mapping) if l.LookupType in (1, 2) else len(s.ChainSubClassSet[0].ChainSubClassRule) if getattr(s, 'Format', 0) == 2 else 1 for s in l.SubTable)
        return L, seq, rules
    L, seq, rules = read(font)
    names = ['absorb', 'relay', 'aim', 'decide', 'push', 'enter', 'leave']
    turn = [L[i] for i in seq[3:10]]; rounds = (len(seq) - 5) / 7
    assert rounds == B.ROUNDS
    raw = TTFont(font).getTableData('GSUB'); import struct
    lo = struct.unpack_from('>H', raw, 8)[0]; off = struct.unpack_from(f'>{len(L)}H', raw, lo + 2)
    one = [off[i] for i in seq[3:10]]
    assert all(off[i] == one[j % 7] for j, i in enumerate(seq[3:-2])), '每回合必須是同一組查表'
    print(f'{B.ROUNDS} 個回合都指向同一組 7 個查表；檔案內實際只有 {len(set(off))} 份查表')
    print('  每回合規則數:', dict(zip(names, map(rules, turn))))
    for name, l in zip(names[3:6], turn[3:6]):
        for s in l.SubTable:
            reach = (len(s.BacktrackCoverage), len(s.LookAheadCoverage))
            if name != 'enter' or reach[0] < 49: assert max(reach) <= 2 * B.W, (name, reach)
    print('  decide / push / enter 的規則只看前後 14 個字形以內（= 同方向兩格）；另有 1 條過關判定看整張地圖的「目標外箱子」')
    fd, p = tempfile.mkstemp('.ttf'); os.close(fd)
    try:
        base = None
        for n in (1, 2, 5):
            B.build(levels[:n], p); L2, s2, _ = read(p); count = [rules(L2[i]) for i in s2[3:10]]
            print(f'  只放 {n} 關重建 -> 每回合規則數 {count}'); base = base or count; assert count == base, '規則數不該隨關卡改變'
    finally: os.unlink(p)
    print('PASS audit')

if __name__ == '__main__': main()
