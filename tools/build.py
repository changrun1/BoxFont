"""產生 BoxFont.ttf。遊戲邏輯全在 GSUB（ccmp 特性），流程：

  mark     任意可列印 ASCII 字元開始第 1 關（數字仍可選關）；之後標記 WASD 及其他無操作的字元
  load     起始鍵 -> 一張起始地圖（一對多替換，50 個字形）
  回合 x ROUNDS，每回合吃掉一個按鍵，就地改同一張地圖：
    absorb   地圖尾格 + 按鍵 -> 帶方向的尾格（連字）
    relay    尾格的方向沿最左欄由下往上逐列接力（反向連鎖替換，每次 7 格）
    aim      人看右邊最近的接力格，得知方向 -> 帶方向的人
    decide   前方是空格，或前方是箱子且再前方是空格 -> 可以走；否則留在原地
    push     空格，來向是箱子、再過去是要走的人 -> 箱子
    enter    來向是要走的人 -> 人；地圖尾格在此檢查是否已沒有目標外的箱子 -> 過關
    leave    要走的人原本的格子 -> 地板或目標
  tail     過關後多打的按鍵隱藏；超過回合上限的按鍵還原成字母
  place    第 k 格換成畫在第 k 個位置的字形

規則只描述「自己與同方向一、兩格」，與關卡、位置無關；每回合引用的是同一組查表。
這裡沒有執行遊戲，也沒有列舉任何棋盤狀態。

一張地圖 = 7x7 格 + 尾格。8x8 的最右欄、最下列必為外牆，不參與計算，由關卡編號字形畫出；
越界讀到的是下一列的左牆或地圖外的字，都不是空格，效果等同外牆。
緩衝區永遠只有一張地圖：Word 的輸出一旦超過約 max(512, 3 x 字數) 個字形就會放棄整段塑形。"""
import struct, sys
from pathlib import Path
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import newTable, TTFont
from fontTools.ttLib.tables.DefaultTable import DefaultTable
from fontTools.ttLib.tables import otTables as ot
from fontTools.otlLib.builder import buildCoverage, buildSingleSubstSubtable, buildMultipleSubstSubtable, buildLigatureSubstSubtable, buildLookup

ROOT = Path(__file__).resolve().parent.parent
W = H = 7                 # 參與計算的格數
SIZE = 8                  # 畫面格數
N = W * H + 1
ROUNDS = 400              # 一局最多幾步
PX = 128                  # 一個像素
CELL = 8 * PX             # 一格 = 1em
DIRS = {'w': -W, 'a': -1, 's': W, 'd': 1}

# ---------- 美術 ----------
ART = {
 'wall':  "11111110 11111110 11111110 00000000 11101111 11101111 11101111 00000000",
 'floor': "0 0 0 0 0 0 0 0", 'void': "0 0 0 0 0 0 0 0",
 'goal':  "00000000 00000000 00011000 00100100 00100100 00011000 00000000 00000000",
 'box':   "11111111 10000001 10100101 10011001 10011001 10100101 10000001 11111111",
 'boxg':  "11111111 11111111 11011011 11100111 11100111 11011011 11111111 11111111",
 'man':   "00011000 00111100 00011000 01111110 01011010 00011000 00100100 01100110",
 'mang':  "10011001 00111100 00011000 01111110 01011010 00011000 10100101 11100111",
}
ART = {k: [r.zfill(8) for r in v.split()] for k, v in ART.items()}
FONT5X7 = bytes.fromhex(
 "0000000000 00005F0000 0007000700 147F147F14 242A7F2A12 2313086462 3649562050 0008070300 001C224100 0041221C00"
 "2A1C7F1C2A 08083E0808 0080703000 0808080808 0000606000 2010080402 3E5149453E 00427F4000 7249494946 2141494D33"
 "1814127F10 2745454539 3C4A494931 4121110907 3649494936 464949291E 0000140000 0040340000 0008142241 1414141414"
 "0041221408 0201590906 3E415D594E 7C1211127C 7F49494936 3E41414122 7F4141413E 7F49494941 7F09090901 3E41415173"
 "7F0808087F 00417F4100 2040413F01 7F08142241 7F40404040 7F021C027F 7F0408107F 3E4141413E 7F09090906 3E4151215E"
 "7F09192946 2649494932 03017F0103 3F4040403F 1F2040201F 3F4038403F 6314081463 0304780403 6159494D43 007F414141"
 "0204081020 004141417F 0402010204 4040404040 0003070800 2054547840 7F28444438 3844444428 384444287F 3854545418"
 "00087E0902 18A4A49C78 7F08040478 00447D4000 2040403D00 7F10284400 00417F4000 7C04780478 7C08040478 3844444438"
 "FC18242418 18242418FC 7C08040408 4854545424 04043F4424 3C4040207C 1C2040201C 3C4030403C 4428102844 4C9090907C"
 "4464544C44 0008364100 0000770000 0041360800 0201020402")

def char_rows(ch):
    col = FONT5X7[(ord(ch) - 32) * 5:][:5]
    return [''.join('1' if c >> y & 1 else '0' for c in col) for y in range(8)]

def text_rows(s, invert=False):
    rows = ['0'.join(char_rows(c)[y] for c in s) for y in range(8)]
    if invert:
        rows = ['0' * len(rows[0])] + rows
        rows = [''.join('10'[int(c)] for c in '00' + r + '00') for r in rows]
    return rows

def pixels(rows, x0=0, top=8):
    """top = 最上面那列像素的上緣（像素座標，y 向上）"""
    return {(x0 + x, top - 1 - y) for y, r in enumerate(rows) for x, c in enumerate(r) if c == '1'}

def outline(px, scale=1):
    """像素集合 -> 沿外框走的輪廓，像素之間沒有接縫"""
    nxt = {}
    for x, y in px:
        for cond, a, b in (((x, y+1), (x, y+1), (x+1, y+1)), ((x+1, y), (x+1, y+1), (x+1, y)),
                           ((x, y-1), (x+1, y), (x, y)), ((x-1, y), (x, y), (x, y+1))):
            if cond not in px: nxt.setdefault(a, []).append(b)
    pen = TTGlyphPen(None)
    while nxt:
        start = min(nxt); cur, d, pts = start, None, []
        while True:
            outs = nxt[cur]
            if d and len(outs) > 1:        # 兩像素斜角相接：右轉，輪廓各走各的
                b = next(o for o in outs if (o[0]-cur[0], o[1]-cur[1]) == (d[1], -d[0]))
            else: b = outs[0]
            outs.remove(b)
            if not outs: del nxt[cur]
            nd = (b[0]-cur[0], b[1]-cur[1])
            if nd != d: pts.append(cur)
            d, cur = nd, b
            if cur == start: break
        if len(pts) > 2:
            pen.moveTo((pts[0][0]*PX*scale, pts[0][1]*PX*scale))
            for p in pts[1:]: pen.lineTo((p[0]*PX*scale, p[1]*PX*scale))
            pen.closePath()
    return pen.glyph()

# ---------- 關卡 ----------
def load_levels(path):
    blocks, cur = [], []
    for line in Path(path).read_text(encoding='utf-8').splitlines() + ['']:
        if line.startswith(';'): continue
        if line.strip(): cur.append(line.rstrip())
        elif cur: blocks.append(cur); cur = []
    return blocks

CH = {'#': 'wall', ' ': 'floor', '.': 'goal', '$': 'box', '*': 'boxg', '@': 'man', '+': 'mang'}

def grid(rows, k):
    """8x8 的磁磚種類；外牆以外補 void"""
    assert len(rows) <= SIZE and max(map(len, rows)) <= SIZE, k
    flat = ''.join(rows)
    assert flat.count('@') + flat.count('+') == 1, k
    assert sum(map(flat.count, '$*')) == sum(map(flat.count, '.*+')), k
    out = []
    for y in range(SIZE):
        r = rows[y] if y < len(rows) else ''
        edge = [x for x, c in enumerate(r) if c == '#']
        out.append([CH[r[x]] if edge and edge[0] <= x <= edge[-1] else 'void' for x in range(SIZE)])
        for x in range(SIZE):
            if {x, y} & {0, SIZE - 1}: assert out[y][x] in ('wall', 'void'), (k, x, y)
    return out

def level_glyphs(rows, k):
    g = grid(rows, k)
    out = [g[y][x] for y in range(H) for x in range(W)]
    return [f'level{k}'] + out[1:] + ['play']

def gsub_table(font, lookups, sequence):
    """sequence 是依序執行的查表編號，可重複。

    OpenType 依 LookupList 的順序執行，所以把 sequence 接在 LookupList 後面；
    重複的項目只是多一個 2-byte 位移，指向同一份查表。"""
    ll = ot.LookupList(); ll.Lookup = lookups; ll.LookupCount = len(lookups)
    t = ot.GSUB(); t.Version = 0x00010000; t.ScriptList = t.FeatureList = None; t.LookupList = ll
    holder = newTable('GSUB'); holder.table = t
    raw = holder.compile(font)
    raw = raw[struct.unpack_from('>H', raw, 8)[0]:]
    n = struct.unpack_from('>H', raw)[0]; assert n == len(lookups)
    offs = [o + 2 * len(sequence) for o in struct.unpack_from(f'>{n}H', raw, 2)]
    offs += [offs[i] for i in sequence]
    lookup_list = struct.pack(f'>H{len(offs)}H', len(offs), *offs) + raw[2 + 2*n:]
    tags = (b'DFLT', b'hani', b'kana', b'latn')                     # 全部共用一個預設語言系統
    langsys = 2 + 6 * len(tags)
    scripts = struct.pack('>H', len(tags)) + b''.join(t + struct.pack('>H', langsys) for t in tags) + \
        struct.pack('>HH', 4, 0) + struct.pack('>HHHH', 0, 0xFFFF, 1, 0)
    features = struct.pack('>H4sH', 1, b'ccmp', 8) + struct.pack(f'>HH{len(sequence)}H', 0, len(sequence), *range(n, n + len(sequence)))
    head = struct.pack('>HHHHH', 1, 0, 10, 10 + len(scripts), 10 + len(scripts) + len(features))
    table = DefaultTable('GSUB'); table.data = head + scripts + features + lookup_list
    return table

def build(levels, out, family='BoxFont'):
    nlev = len(levels); assert 1 <= nlev <= 9
    LEVEL = [f'level{k+1}' for k in range(nlev)]
    BASIC = ['wall', 'void', 'floor', 'goal', 'box', 'boxg', 'man', 'mang']
    FREE, BOX, MAN = ['floor', 'goal'], ['box', 'boxg'], ['man', 'mang']    # [平地上, 目標上]
    STATE = BASIC + LEVEL + ['play', 'win']          # play / win 是地圖尾格：過關與否
    AIM = {d: [f'{g}_aim_{d}' for g in MAN] for d in DIRS}
    GO = {d: [f'{g}_go_{d}' for g in MAN] for d in DIRS}
    PLAY = {d: f'play_{d}' for d in DIRS}            # 剛吃進一個按鍵的尾格
    flat = lambda m: [g for v in m.values() for g in v]
    RELAY = {d: [f'{g}_relay_{d}' for g in ('wall', 'void')] for d in DIRS}
    ANY = STATE + flat(AIM) + flat(GO) + list(PLAY.values()) + flat(RELAY)
    ANY.sort(key=lambda g: g != 'box')               # 字形編號連續，覆蓋表才小
    KEYS = {d: [f'key_{d}', f'key_{d.upper()}'] for d in DIRS}
    DIGITS = [f'key_{k+1}' for k in range(nlev)]
    OPS = DIGITS + flat(KEYS)
    act = lambda g: g + '.act'                       # 已確認是遊戲操作的字

    # ---- 字形 ----
    glyphs, metrics, cmap = {}, {}, {}
    def add(name, px=(), adv=0, scale=1):
        glyphs[name] = outline(set(px), scale); metrics[name] = adv
    add('.notdef', pixels(['1111111', '1000001', '1000001', '1000001', '1000001', '1000001', '1111111']), CELL)
    for c in range(32, 127):
        ch = chr(c); isk = ch.lower() in DIRS and ch.isalpha()
        name = f'key_{ch}' if isk or (ch.isdigit() and 1 <= int(ch) <= nlev) else f'char{c:02X}'
        # Ordinary characters (including font-menu previews) fill a normal proportion of the tall line.
        # Gameplay panel text is generated separately and retains its original size.
        add(name, pixels(char_rows(ch), 0, 7), 6 * PX * 7, scale=7); cmap[c] = name
    cmap[0xA0] = cmap[32]
    # Font pickers render the literal family name with the font itself. Keep that
    # single preview word readable, rather than letting it start a game.
    preview_chars = tuple(cmap[ord(c)] for c in 'BoxFont')
    preview_map = {}
    for c in 'BoxFont':
        g = cmap[ord(c)]
        if g in preview_map: continue
        preview_map[g] = g + '.preview'
        add(preview_map[g], pixels(char_rows(c), 0, 7), 6 * PX * 7, scale=7)
    printable = list(dict.fromkeys(cmap.values()))
    other = [g for g in printable if g not in OPS]
    active_ops = list(map(act, OPS)) + ['skip.act']
    add('hidden')
    for g in ANY + active_ops: add(g)

    PANEL = 8 * SIZE + 6
    top = 8 * SIZE
    help_px = set()
    for i, s in enumerate((f'1-{nlev} LEVEL', 'WASD MOVE', 'BKSP UNDO')):
        help_px |= pixels(text_rows(s), PANEL, 27 - 10 * i)
    adv = (PANEL + 9 * 6 + 6) * PX
    clear = pixels(text_rows('CLEAR!', True), PANEL, top - 16)
    def tile(kind, x, y): return pixels(ART[kind], x * 8, top - y * 8)
    POS = []              # POS[k]: 最後一張地圖的格子 -> 放在第 k 格的字形
    for k in range(N):
        m, (y, x) = {}, divmod(k, W)
        if k == 0:
            for i, g in enumerate(LEVEL):
                full, px = grid(levels[i], i + 1), pixels(text_rows(f'LEVEL {i+1}'), PANEL, top)
                for ty in range(SIZE):
                    for tx in range(SIZE):
                        if (tx, ty) == (0, 0) or SIZE - 1 in (tx, ty): px |= tile(full[ty][tx], tx, ty)
                m[g] = f'{g}.at0'; add(f'{g}.at0', px)
        elif k == N - 1:
            for g in ('play', 'win'):
                m[g] = f'{g}.at{k}'; add(m[g], help_px | (clear if g == 'win' else set()), adv)
        else:
            for g in BASIC[:2] if x == 0 or y == 0 else BASIC: m[g] = f'{g}.at{k}'; add(m[g], tile(g, x, y))
        POS.append(m)

    order = list(glyphs)
    gid = {g: i for i, g in enumerate(order)}

    # ---- GSUB ----
    lookups = []
    def simple(subtable, kind=None):
        lk = buildLookup([subtable]) if kind is None else ot.Lookup()
        if kind: lk.LookupFlag, lk.LookupType, lk.SubTable, lk.SubTableCount = 0, kind, [subtable], 1
        lookups.append(lk); return len(lookups) - 1
    single = lambda m: simple(buildSingleSubstSubtable(m))
    cov = lambda gs: buildCoverage(set(gs), gid)
    class Chain:
        """ChainContextSubst format 3：before/after 以「距離目前字形幾格」描述"""
        def __init__(self):
            self.lk = ot.Lookup(); self.lk.LookupFlag = 0; self.lk.LookupType = 6; self.lk.SubTable = []
            self.cache = {}
        def c(self, gs):
            key = frozenset(gs)
            if key not in self.cache: self.cache[key] = cov(key)
            return self.cache[key]
        def rule(self, target, action, before={}, after={}):
            st = ot.ChainContextSubst(); st.Format = 3
            st.BacktrackCoverage = [self.c(before.get(i, ANY)) for i in range(1, max(before, default=0) + 1)]
            st.InputCoverage = [self.c(target)]
            st.LookAheadCoverage = [self.c(after.get(i, ANY)) for i in range(1, max(after, default=0) + 1)]
            st.BacktrackGlyphCount, st.InputGlyphCount, st.LookAheadGlyphCount = \
                len(st.BacktrackCoverage), 1, len(st.LookAheadCoverage)
            r = ot.SubstLookupRecord(); r.SequenceIndex = 0; r.LookupListIndex = action
            st.SubstLookupRecord = [r]; st.SubstCount = 1
            self.lk.SubTable.append(st)
        def done(self):
            self.lk.SubTableCount = len(self.lk.SubTable); lookups.append(self.lk); return len(lookups) - 1

    # mark
    to_act, to_hidden = single({g: act(g) for g in OPS}), single({g: 'hidden' for g in active_ops})
    to_skip = single({g: 'skip.act' for g in other})
    default_start = single({g: act(DIGITS[0]) for g in printable if g not in DIGITS})
    preview_lookup = single(preview_map)
    c = Chain()
    c.rule([preview_chars[0]], preview_lookup, after={i: [g] for i, g in enumerate(preview_chars[1:], 1)})
    for i, g in enumerate(preview_chars[1:], 1):
        c.rule([g], preview_lookup, before={1: [preview_map[preview_chars[i-1]]]})
    c.rule(DIGITS, to_act)
    c.rule(flat(KEYS), to_act, {1: active_ops})
    c.rule(other, to_skip, {1: active_ops})
    c.rule([g for g in printable if g not in DIGITS], default_start)
    main = [c.done()]
    rev = ot.ReverseChainSingleSubst(); rev.Format = 1          # 由後往前：後面接著新關卡的整段作廢
    rev.Coverage = cov(active_ops); rev.Substitute = ['hidden'] * len(active_ops); rev.GlyphCount = len(active_ops)
    rev.BacktrackCoverage = []; rev.BacktrackGlyphCount = 0
    rev.LookAheadCoverage = [cov([*map(act, DIGITS), 'hidden'])]; rev.LookAheadGlyphCount = 1
    main.append(simple(rev, 8))
    # load
    main.append(simple(buildMultipleSubstSubtable({act(DIGITS[i]): level_glyphs(r, i + 1) for i, r in enumerate(levels)})))

    # 一個回合
    swap = lambda src, dst: single(dict(zip(src, dst)))
    to_box, back = swap(FREE, BOX), single({g: MAN[i % 2] for i, g in enumerate(flat(AIM))})
    to_man = single({**dict(zip(FREE, MAN)), **dict(zip(BOX, MAN))})
    to_win = single({g: 'win' for g in PLAY.values()})
    aim = {d: swap(MAN, AIM[d]) for d in DIRS}
    go = {d: swap(AIM[d], GO[d]) for d in DIRS}
    absorb = simple(buildLigatureSubstSubtable({
        **{('play', act(g)): PLAY[d] for d in DIRS for g in KEYS[d]},
        ('play', 'skip.act'): 'play',
    }))
    def near(ch, target, action, cells):
        """cells: {相對格數: 允許的字形}，負的在前面、正的在後面"""
        ch.rule(target, action, {-o: g for o, g in cells.items() if o < 0}, {o: g for o, g in cells.items() if o > 0})
    relay = ot.Lookup(); relay.LookupFlag, relay.LookupType, relay.SubTable = 0, 8, []
    any_cov = cov(ANY)
    for d in DIRS:
        t = ot.ReverseChainSingleSubst(); t.Format = 1; t.BacktrackCoverage = []; t.BacktrackGlyphCount = 0
        t.Coverage = cov(['wall', 'void']); t.Substitute = [g for _, g in sorted(zip(map(gid.get, ('wall', 'void')), RELAY[d]))]
        t.GlyphCount = 2
        t.LookAheadCoverage = [any_cov] * (W - 1) + [cov([PLAY[d]] + RELAY[d])]; t.LookAheadGlyphCount = W
        relay.SubTable.append(t)
    relay.SubTableCount = len(relay.SubTable); lookups.append(relay); relay = len(lookups) - 1
    # aim：人在某列第 x 欄，往右 7-x 格就是下一列的接力格（最後一列則是尾格）
    t = ot.ChainContextSubst(); t.Format = 2; t.Coverage = cov(MAN)
    def classdef(kind, m): cd = kind(); cd.classDefs = m; return cd
    t.BacktrackClassDef = classdef(ot.BacktrackClassDef, {}); t.InputClassDef = classdef(ot.InputClassDef, {})
    t.LookAheadClassDef = classdef(ot.LookAheadClassDef, {g: i + 1 for i, d in enumerate(DIRS) for g in [PLAY[d]] + RELAY[d]})
    cs = ot.ChainSubClassSet(); cs.ChainSubClassRule = []
    for dist in range(1, W):
        for i, d in enumerate(DIRS):
            rl = ot.ChainSubClassRule(); rl.Backtrack, rl.Input, rl.LookAhead = [], [], [0] * (dist - 1) + [i + 1]
            rl.BacktrackGlyphCount, rl.InputGlyphCount, rl.LookAheadGlyphCount = 0, 1, dist
            rec = ot.SubstLookupRecord(); rec.SequenceIndex, rec.LookupListIndex = 0, aim[d]
            rl.SubstLookupRecord, rl.SubstCount = [rec], 1; cs.ChainSubClassRule.append(rl)
    cs.ChainSubClassRuleCount = len(cs.ChainSubClassRule); t.ChainSubClassSet = [cs]; t.ChainSubClassSetCount = 1
    aiming = simple(t, 6)
    cDecide, cPush, cEnter = Chain(), Chain(), Chain()
    for d, v in DIRS.items():
        near(cDecide, AIM[d], go[d], {v: FREE})                  # 前方是空格
        near(cDecide, AIM[d], go[d], {v: BOX, 2 * v: FREE})      # 前方是箱子，箱子前方是空格
        near(cPush, FREE, to_box, {-v: BOX, -2 * v: GO[d]})      # 箱子被推進來
        near(cEnter, FREE + BOX, to_man, {-v: GO[d]})            # 人走進來（箱子已經在 push 移走）
    near(cDecide, flat(AIM), back, {})                           # 撞牆或推不動
    settled = [g for g in ANY if g != 'box']
    near(cEnter, list(PLAY.values()), to_win, {-i: settled for i in range(1, N)})
    leave = single({**{g: FREE[i % 2] for i, g in enumerate(flat(GO))}, **{g: 'play' for g in PLAY.values()},
                    **{g: ('wall', 'void')[i % 2] for i, g in enumerate(flat(RELAY))}})
    turn = [absorb, relay, aiming, cDecide.done(), cPush.done(), cEnter.done(), leave]
    # tail
    c = Chain()
    c.rule(active_ops, to_hidden, {1: ['win', 'hidden']})
    c.rule(active_ops, single({**{act(g): g for g in OPS}, 'skip.act': 'hidden'}))
    tail = c.done()

    # place
    spots = [single(m) for m in POS]
    c = Chain()
    c.rule(POS[0], spots[0])
    for k in range(1, N): c.rule(POS[k], spots[k], {1: list(POS[k-1].values())})
    place = c.done()

    fb = FontBuilder(CELL, isTTF=True)
    fb.setupGlyphOrder(order); fb.setupCharacterMap(cmap); fb.setupGlyf(glyphs)
    glyf = fb.font['glyf']
    fb.setupHorizontalMetrics({g: (metrics[g], getattr(glyf[g], 'xMin', 0)) for g in order})
    asc, desc = top * PX + PX, 2 * PX
    fb.setupHorizontalHeader(ascent=asc, descent=-desc)
    fb.setupOS2(sTypoAscender=asc, sTypoDescender=-desc, sTypoLineGap=0, usWinAscent=asc, usWinDescent=desc,
                sxHeight=5*PX*7, sCapHeight=7*PX*7, fsType=0, fsSelection=0x40, achVendID='BOXF',
                ulUnicodeRange1=1, ulCodePageRange1=1)
    fb.setupNameTable(dict(familyName=family, styleName='Regular', uniqueFontIdentifier=family + ' 1.2',
                           fullName=family, psName=family + '-Regular', version='Version 1.200',
                           description='Sokoban in GSUB. Type any printable key, or 1-%d to choose a level, then WASD.' % nlev))
    fb.setupPost()
    fb.font['GSUB'] = gsub_table(fb.font, lookups, main + turn * ROUNDS + [tail, place])
    fb.font['head'].created = fb.font['head'].modified = 3881692800
    fb.font.recalcTimestamp = False
    fb.save(out)
    return TTFont(out)

if __name__ == '__main__':
    src = sys.argv[1] if len(sys.argv) > 1 else ROOT / 'levels.txt'
    out = sys.argv[2] if len(sys.argv) > 2 else ROOT / 'BoxFont.ttf'
    f = build(load_levels(src), out)
    print(out, Path(out).stat().st_size, 'bytes,', len(f.getGlyphOrder()), 'glyphs')
