# Écran Portable pour RP2040-Zero : moteur d'interface local.
# Le Pi fournit le contenu (cartes, menus) ; tout ce qui suit la molette est
# calculé ici. Chargé par main.py V3.2 (run(hold, boot_ok, external, sha)).
import os, gc, sys, framebuf, binascii, micropython
import hashlib
from machine import Pin, I2C, SoftI2C, UART, disable_irq, enable_irq
from time import ticks_ms as now, ticks_diff as diff, sleep_ms as wait

VER = b'4.7'
SEP = b'\x1f'
ITEM = b'\x1e'

# ===== Entrées : molette et fin d'arrêt de Linux =====

PA = Pin(3, Pin.IN, Pin.PULL_UP)
PB = Pin(4, Pin.IN, Pin.PULL_UP)
BTN = Pin(5, Pin.IN, Pin.PULL_UP)  # Haut = appuyé
LIVE = Pin(11, Pin.IN, Pin.PULL_DOWN)
TR = (0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0)
ENC = [3, 0, 0, 4]  # état AB, cumul depuis le cran, crans, quarts par cran

def on_turn(pin):
    s = (PA.value() << 1) | PB.value()
    a = ENC[1] + TR[4*ENC[0] + s]
    ENC[0] = s
    # Recalé à chaque cran : un rebond perdu ne décale jamais la suite.
    if s == 3:
        if a >= 2 or (a > 0 and ENC[3] == 2):
            ENC[2] -= 1
        elif a <= -2 or (a < 0 and ENC[3] == 2):
            ENC[2] += 1
        a = 0
    elif s == 0 and ENC[3] == 2:
        if a > 0:
            ENC[2] -= 1
        elif a < 0:
            ENC[2] += 1
        a = 0
    ENC[1] = a

# Séquence de fin Linux (reprise de la V3.4). 0=repos, 1=haut, 2=bas, 3=haut final.
SIG = [0, 0, 0, 0]
def on_live(pin):
    t = now()
    d = diff(t, SIG[1])
    SIG[1] = t
    if pin.value():
        if SIG[0] == 2 and 75 <= d <= 145:
            SIG[3] = d
            SIG[0] = 3
        else:
            SIG[0] = 1 if d >= 250 else 0
    elif SIG[0] == 1 and 75 <= d <= 145:
        SIG[2] = d
        SIG[0] = 2
    else:
        SIG[0] = 0

# ===== Affichage =====

BUF = bytearray(1024)
OLD = bytearray(1024)
FB = framebuf.FrameBuffer(BUF, 128, 64, framebuf.MONO_VLSB)
PAL = framebuf.FrameBuffer(bytearray(b'\x01'), 2, 1, framebuf.MONO_HLSB)
PAL.pixel(0, 0, 1)
PAL.pixel(1, 0, 0)
F6 = binascii.a2b_base64('@@F6@@')
F5 = binascii.a2b_base64('@@F5@@')
F12 = binascii.a2b_base64('@@F12@@')
BIG = b'0123456789%:.,V-h '
G6 = {}
G5 = {}
G12 = {}

@micropython.viper
def span(a: ptr8, b: ptr8, o: int) -> int:
    # Première et dernière colonne modifiées de la page, puis copie.
    i = 0
    while i < 128 and a[o+i] == b[o+i]:
        i += 1
    if i == 128:
        return -1
    j = 127
    while a[o+j] == b[o+j]:
        j -= 1
    k = i
    while k <= j:
        b[o+k] = a[o+k]
        k += 1
    return i << 8 | j

def glyph(cache, data, w, h, c):
    n = w*(h//8)
    g = framebuf.FrameBuffer(bytearray(data[c*n:c*n+n]), w, h, framebuf.MONO_VLSB)
    cache[c] = g
    return g

def text(s, x, y, inv=0):
    for c in s:
        if x > 127:
            break
        if x > -6 and c != 32:
            c = c-32 if c < 127 else c-33
            g = G6.get(c) or glyph(G6, F6, 6, 16, c)
            if inv:
                FB.blit(g, x, y, 1, PAL)
            else:
                FB.blit(g, x, y, 0)
        x += 6
    return x

def small(s, x, y, inv=0):
    for c in s:
        if x > 127:
            break
        if x > -5 and c != 32:
            c = c-32 if c < 127 else c-33
            g = G5.get(c) or glyph(G5, F5, 5, 8, c)
            if inv:
                FB.blit(g, x, y, 1, PAL)
            else:
                FB.blit(g, x, y, 0)
        x += 5
    return x

def big(s, x, y):
    for c in s:
        i = BIG.find(bytes((c,)))
        if c == 58 or c == 46 or c == 44:
            x -= 3
        if i >= 0 and c != 32:
            FB.blit(G12.get(i) or glyph(G12, F12, 12, 24, i), x, y, 0)
        x += 9 if c in (58, 46, 44) else 12
    return x

def box(x, y, w, h, c=1):
    FB.fill_rect(x+1, y, w-2, h, c)
    FB.fill_rect(x, y+1, w, h-2, c)

def bar(x, y, w, h, pct):
    FB.rect(x, y, w, h, 1)
    n = (w-4)*max(0, min(100, pct))//100
    if n:
        FB.fill_rect(x+2, y+2, n, h-4, 1)

def slide(s, width, cw, t0):
    # Texte trop long : défile après une pause, puis revient.
    over = len(s)*cw - width
    if over <= 0:
        return 0
    G.moving = True
    t = diff(now(), t0) % (1600 + over*45)
    return -max(0, min(over, (t-900)//40))

def wrap(s, n):
    out = []
    for part in s.split(b'\n'):
        line = b''
        for word in part.split(b' '):
            while len(word) > n:
                if line:
                    out.append(line)
                    line = b''
                out.append(word[:n])
                word = word[n:]
            if line and len(line)+1+len(word) > n:
                out.append(line)
                line = word
            else:
                line = line + b' ' + word if line else word
        out.append(line)
    return out

def num(b, d=0):
    try:
        return int(b)
    except ValueError:
        return d

# ===== État =====

class State:
    pass
G = State()

ABC = b'\x01\x02abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -_.@!?#$%&*+=/\\:;,\'"()[]{}<>|~^`'
GROUPS = (2, 28, 54, 64)
GNAMES = (b'abc', b'ABC', b'123', b'-_@')

def reset_state():
    G.cards = {}
    G.order = []
    G.menus = {}
    G.stack = [[b'h', b'', 0, 0, 0]]  # genre, id, choix, défilement*16, surbrillance*16
    G.shift = 0        # glissement des cartes, en pixels
    G.prev = 0         # carte quittée, visible pendant le glissement
    G.left = 0         # secondes avant le retour à l'accueil
    G.toast = None
    G.busy = None
    G.wait = 0         # une réponse du Pi est attendue depuis...
    G.clock = b''
    G.wifi = -1
    G.flag = b''
    G.power = None     # message plein écran (arrêt, redémarrage)
    G.cfg = [80, 60, 300, 0, 4, 0, 1, 2, 10]
    G.rgb = None
    G.asleep = 0
    G.moving = False
    G.bat = None
    G.linked = False
    G.gap = 999
    G.last = None
    G.since = 0
    G.mark = now()     # départ du défilement des textes longs
    G.active = now()
    G.over = None      # réglette de luminosité
    G.mirror = 0
    G.dirty = True
    G.out = []         # événements non confirmés par le Pi
    G.sent = 0
    G.seq = 0
    G.rxseq = b''
    G.qr = None

# ===== Liaison =====

UA = [None]
def frame(txt):
    raw = txt.encode()
    return raw + b'*%02X\n' % (sum(raw) & 255)

def seal(body):
    return b'%04X%04X' % (sum(body) & 65535, (sum(body[:len(body)//2])*31 + len(body)) & 65535)

def emit(body):
    UA[0].write(b'\x01' + body + seal(body) + b'\n')

def event(kind, *parts):
    G.seq = (G.seq+1) % 100
    if len(G.out) < 24:
        G.out.append(b'E%02d' % G.seq + kind + SEP.join(parts))
        if len(G.out) == 1:
            G.sent = now()
            emit(G.out[0])

def ask(kind, *parts):
    G.wait = now()
    event(kind, *parts)

# ===== Navigation =====

def show_card(s, i, d):
    # La carte 0 est l'accueil, les autres tournent entre elles.
    G.prev = s[2]
    s[2] = i
    G.shift = d
    event(b'h', G.order[i])
    G.mark = now()

def top():
    return G.stack[-1]

def back():
    if len(G.stack) > 1:
        s = G.stack.pop()
        if s[0] == b'r':
            event(b'k', b'x')
    G.wait = 0
    G.mark = now()

def push(s):
    if len(G.stack) > 12:
        G.stack.pop(1)
    G.stack.append(s)
    G.mark = now()

def open_menu(mid):
    push([b'm', mid, 0, 0, 0])
    if mid not in G.menus:
        G.wait = now()
    event(b'o', mid)

def first(items, i, step):
    # Saute les lignes d'information non sélectionnables aux extrémités seulement.
    return max(0, min(len(items)-1, i))

def pace(span):
    # Un cran lent avance de 1, un cran rapide de 10 (5 sur une petite plage).
    a, b = ((0, 0), (40, 15), (60, 25), (110, 45))[G.cfg[7]]
    i = 0 if G.gap >= a else 1 if G.gap >= b else 2
    return ((1, 5, 10) if span >= 50 else (1, 2, 5))[i]

def turn(n, pressed):
    s = top()
    k = s[0]
    if k == b'h':
        if pressed:
            G.cfg[0] = max(1, min(100, G.cfg[0] + n*pace(99)))
            G.over = now()
            contrast(G.cfg[0])
            event(b'j', b'%d' % G.cfg[0])
        elif not s[2]:
            G.toast = (now(), [b'Clic : les pages'], 1500)
        elif len(G.order) > 2:
            show_card(s, (s[2]-1+n) % (len(G.order)-1) + 1, 128 if n > 0 else -128)
    elif k == b'm':
        m = G.menus.get(s[1])
        if m and m[1]:
            s[2] = first(m[1], s[2] + n*(4 if pressed else 1), n)
            G.mark = now()
    elif k == b'n':
        lo, hi, step = s[4]
        s[3] = max(lo, min(hi, s[3] + n*step*(pace(hi-lo) if step == 1 else 1)))
        s[6] = 1
    elif k == b't':
        if pressed:
            g = 0
            while g < 3 and s[2] >= GROUPS[g+1]:
                g += 1
            s[2] = GROUPS[(g + (1 if n > 0 else -1)) % 4]
        else:
            s[2] = (s[2] + n) % len(ABC)
    elif k == b'c':
        s[2] = 1 if n > 0 else 0
    elif k == b'v':
        s[2] = max(0, min(max(0, len(s[3])-5), s[2] + n))
    elif k == b'r':
        event(b'k', b'%s%d' % (b'R' if pressed else b'r', n))

def click():
    s = top()
    k = s[0]
    if k == b'h':
        if s[2]:
            open_menu(G.order[s[2] % len(G.order)])
        elif len(G.order) > 1:
            show_card(s, 1, 128)
    elif k == b'm':
        m = G.menus.get(s[1])
        if m and s[2] < len(m[1]):
            it = m[1][s[2]]
            kind = it[0][:1]
            key = it[0][1:]
            if kind == b'>':
                open_menu(it[3])
            elif kind == b'!' or kind == b'o':
                if it[3]:
                    push([b'c', s[1], 0, wrap(it[3], 21), (s[1], key)])
                else:
                    ask(b'a', s[1], key, b'')
            elif kind == b'x':
                it[2] = b'0' if it[2] == b'1' else b'1'
                ask(b'a', s[1], key, it[2])
            elif kind == b'#':
                r = it[3].split(b',')
                push([b'n', s[1], it[1], num(it[2]), (num(r[0]), num(r[1], 100), num(r[2], 1)), key, 0, num(it[2]), r[3] if len(r) > 3 else b''])
            elif kind == b'<':
                back()
            elif kind == b'T':
                push([b't', s[1], 2, bytearray(it[2]), it[3], key])
    elif k == b'n':
        it = s
        G.stack.pop()
        ask(b'a', it[1], it[5], b'%d' % it[3])
    elif k == b't':
        c = ABC[s[2]]
        if c == 1:
            G.stack.pop()
            ask(b'a', s[1], s[5], bytes(s[3]))
        elif c == 2:
            if s[3]:
                s[3] = s[3][:-1]
        elif len(s[3]) < 64:
            s[3].append(c)
    elif k == b'c':
        G.stack.pop()
        if s[2]:
            if s[1] is None:
                G.cut = now()
            else:
                ask(b'a', s[4][0], s[4][1], b'')
    elif k == b'q':
        G.qr[2] = not G.qr[2]
    elif k == b'v':
        back()
    elif k == b'r':
        event(b'k', b'c')

def long_press():
    s = top()
    if s[0] == b't' and s[3]:
        s[3] = s[3][:-1]
    elif s[0] == b'n':  # Annule : l'ancienne valeur revient
        back()
        event(b'e', s[1], s[5], b'%d' % s[7])
    elif s[0] == b'h' and s[2] and G.order:  # Accueil : première page
        show_card(s, 0, -128)
    else:
        back()

# ===== Dessin =====

def battery(x, y):
    b = G.bat
    FB.rect(x, y, 13, 7, 1)
    FB.vline(x+13, y+2, 3, 1)
    if b:
        n = min(9, (b[1]*9+500)//1000)
        if n:
            FB.fill_rect(x+2, y+2, n, 3, 1)
        p = b'%d' % ((b[1]+5)//10)
        small(p, x-1-5*len(p), y)
        return x-2-5*len(p)
    small(b'?', x+4, y)
    return x-2

def status(title):
    x = battery(114, 0)
    if G.wifi >= 0:
        x -= 10
        if G.wifi == 5:
            small(b'AP', x-1, 0)
            x -= 1
        else:
            for i in range(4):
                h = 1+i*2
                if i < G.wifi:
                    FB.fill_rect(x+i*2, 7-h, 1, h, 1)
                else:
                    FB.pixel(x+i*2, 6, 1)
        x -= 3
    if G.left:  # Décompte avant le retour à l'accueil
        c = b'%d' % G.left
        x -= 5*len(c)
        small(c, x, 0)
        x -= 3
    if G.flag:
        x = x - 5*len(G.flag)
        small(G.flag, x, 0)
        x -= 3
    if G.wait and diff(now(), G.wait) > 180:
        G.moving = True
        x -= 6
        i = diff(now(), G.wait)//90 % 4
        FB.fill_rect(x+(0, 3, 3, 0)[i], (1, 1, 4, 4)[i], 2, 2, 1)
        x -= 2
    n = max(0, x//5)
    small(title[:n], 0, 0)
    FB.hline(0, 9, 128, 1)

def card(cid, dx):
    c = G.cards.get(cid)
    if not c:
        text(b'...', dx+55, 30)
        return
    kind = c[1]
    f = c[3]
    if kind == b'a':
        big(f[0], dx, 12)
        if len(f) > 3:
            small(f[3], dx+127-5*len(f[3]), 13)
        if len(f) > 4:
            small(f[4], dx+127-5*len(f[4]), 24)
        w = f[1]
        text(w, dx+(slide(w, 128, 6, G.mark) if not dx else 0), 37)
        small(f[2][:25], dx, 52)
    elif kind == b'b':
        b = G.bat
        if b:
            big(b'%d%%' % ((b[1]+5)//10), dx, 13)
            FB.rect(dx+58, 15, 60, 19, 1)
            FB.fill_rect(dx+118, 20, 3, 9, 1)
            n = 56*min(1000, b[1])//1000
            FB.fill_rect(dx+60, 17, n, 15, 1)
        else:
            text(b'Jauge absente', dx, 18)
        text(f[0][:21], dx, 38)
        small(f[1][:25], dx, 52)
    elif kind == b'g':
        y = 12
        for i in range(0, len(f)-2, 3):
            small(f[i][:6], dx, y+1)
            bar(dx+32, y, 56, 9, num(f[i+1]))
            small(f[i+2], dx+128-5*len(f[i+2]), y+1)
            y += 12
    else:
        if c[2]:
            FB.blit(c[2], dx+1, 18, 0)
        w = f[0]
        if len(w) <= 14 or dx:
            text(w[:14], dx+40, 12)
        else:
            text(w, 40+slide(w, 88, 6, G.mark), 12)
            FB.fill_rect(34, 11, 5, 14, 0)
            if c[2]:
                FB.fill_rect(0, 11, 39, 14, 0)
                FB.blit(c[2], 1, 18, 0)
        y = 28
        for w in f[1:5]:
            small(w[:18], dx+40, y)
            y += 9

def menu(s):
    m = G.menus.get(s[1])
    if not m:
        text(b'Chargement...', 25, 30)
        return
    items = m[1]
    n = len(items)
    if not n:
        text(b'Vide', 52, 30)
        return
    s[2] = min(s[2], n-1)
    sel = s[2]
    # Défilement et surbrillance glissent vers leur cible (1/16 de pixel).
    want = s[3]
    if sel*13*16 < want:
        want = sel*13*16
    elif (sel*13+13)*16 > want + 52*16:
        want = (sel*13+13-52)*16
    want = max(0, min(want, max(0, n*13-52)*16))
    if want != s[3]:
        d = want - s[3]
        s[3] = want if abs(d) < 24 else s[3] + d*7//16
        G.moving = True
    aim = sel*13*16
    if s[4] != aim:
        d = aim - s[4]
        s[4] = aim if abs(d) < 24 else s[4] + d*9//16
        G.moving = True
    off = s[3]//16
    hy = 11 + s[4]//16 - off
    wide = 124 if n > 4 else 128
    first_row = off//13
    for i in range(first_row, min(n, first_row+6)):
        it = items[i]
        y = 11 + i*13 - off
        k = it[0][:1]
        room = wide - 6
        val = it[2]
        if k == b'x':
            room -= 20
        elif k == b'>':
            room -= 6*len(val) + (12 if val else 8)
        elif k == b'o':
            room -= 10
        elif k != b'T' and val:
            if k == b'#':
                u = it[3].split(b',')
                val = val + (u[3] if len(u) > 3 else b'')
            room -= 6*len(val) + 6
        room = max(24, room)
        t = it[1]
        if i == sel and len(t)*6 > room and s[4] == aim:
            text(t, 4+slide(t, room, 6, G.mark), y)
            FB.fill_rect(0, y, 4, 13, 0)
            FB.fill_rect(4+room, y, 128, 13, 0)
        else:
            text(t[:room//6], 4, y)
        r = wide - 3
        if k == b'x':
            on = val == b'1'
            FB.rect(r-17, y+2, 17, 9, 1)
            if on:
                FB.fill_rect(r-9, y+4, 7, 5, 1)
            else:
                FB.rect(r-15, y+4, 7, 5, 1)
        elif k == b'>':
            FB.line(r-4, y+3, r-1, y+6, 1)
            FB.line(r-1, y+6, r-4, y+9, 1)
            if val:
                text(val, r-9-6*len(val), y)
        elif k == b'o':
            FB.rect(r-8, y+2, 8, 8, 1)
            if val == b'1':
                FB.fill_rect(r-6, y+4, 4, 4, 1)
        elif k != b'T' and val:
            text(val, r-6*len(val), y)
    FB.fill_rect(0, 0, 128, 11, 0)
    invert(0, hy, wide, 13)
    if n > 4:
        h = max(6, 53*4//n)
        FB.vline(126, 11, 53, 0)
        FB.fill_rect(126, 11 + (53-h)*sel//max(1, n-1), 2, h, 1)

@micropython.viper
def flip(b: ptr8, x: int, w: int, y0: int, y1: int):
    p = y0 >> 3
    while p <= (y1-1) >> 3:
        m = 255
        if p*8 < y0:
            m &= 255 << (y0 - p*8)
        if p*8+8 > y1:
            m &= 255 >> (p*8+8-y1)
        i = p*128 + x
        e = i + w
        while i < e:
            b[i] = b[i] ^ m
            i += 1
        p += 1

def invert(x, y, w, h):
    a = max(11, y)
    b = min(64, y+h)
    if a < b:
        flip(BUF, x, w, a, b)
        for px, py in ((x, y), (x+w-1, y), (x, y+h-1), (x+w-1, y+h-1)):
            if 11 <= py < 64:
                FB.pixel(px, py, 0)

def popup(lines, h=None):
    h = len(lines)*12 + 6
    y = 64-h
    FB.fill_rect(0, y-1, 128, h+1, 0)
    FB.rect(0, y, 128, h, 1)
    for i, l in enumerate(lines):
        text(l, max(4, 64-3*len(l)), y+3+i*12)

def editor(s):
    t = bytes(s[3])
    v = t[-20:]
    x = text(v, 2, 13)
    FB.vline(x, 14, 10, 1)
    FB.hline(0, 26, 128, 1)
    n = len(ABC)
    for d in range(-5, 6):
        c = ABC[(s[2]+d) % n]
        x = 61 + d*13 + (4 if d > 0 else -4 if d < 0 else 0)
        lab = b'OK' if c == 1 else b'\x80' if c == 2 else b'_' if c == 32 else bytes((c,))
        if d == 0:
            box(54, 30, 20, 18)
            text(lab, 64-3*len(lab), 33, 1)
        else:
            text(lab, x-3*(len(lab)-1), 33)
    g = 0
    while g < 3 and s[2] >= GROUPS[g+1]:
        g += 1
    for i in range(4):
        x = 6+i*31
        if i == g and s[2] > 1:
            FB.fill_rect(x-2, 53, 19, 10, 1)
        small(GNAMES[i], x, 54, i == g and s[2] > 1)

def render():
    G.moving = False
    FB.fill(0)
    t = now()
    if G.power:
        for i, l in enumerate(G.power):
            text(l, 64-3*len(l), 18+i*13)
        if G.power_anim:
            G.moving = True
            i = diff(t, G.mark)//12 % 176
            FB.fill_rect(max(0, i-48), 60, min(48, i, 176-i), 2, 1)
        return
    s = top()
    k = s[0]
    if not G.linked and k != b'c':
        big(b'%d%%' % ((G.bat[1]+5)//10) if G.bat else b'-', 0, 0)
        lines = wrap(G.boot, 21)
        for i, l in enumerate(lines[:2]):
            text(l, 0, 28+i*12)
        i = diff(t, G.mark)//12 % 176
        FB.fill_rect(max(0, i-48), 60, min(48, i, 176-i), 2, 1)
        G.moving = True
    elif k == b'h':
        n = len(G.order)
        if n:
            s[2] %= n
            cid = G.order[s[2]]
            if G.shift:
                d = 1 if G.shift > 0 else -1
                card(cid, G.shift)
                card(G.order[G.prev % n], G.shift - 128*d)
                FB.fill_rect(0, 0, 128, 11, 0)
                G.shift = G.shift*9//16 if abs(G.shift) > 6 else 0
                if G.shift < 0 and G.shift > -7:
                    G.shift = 0
                G.moving = True
            else:
                card(cid, 0)
                FB.fill_rect(0, 0, 128, 11, 0)
            c = G.cards.get(cid)
            status(c[0] if c else b'')
            if s[2]:
                w = 128//(n-1)
                FB.hline((s[2]-1)*w, 63, w, 1)
        else:
            status(b'PiKVM')
            text(b'Chargement...', 25, 30)
    elif k == b'm':
        menu(s)
        m = G.menus.get(s[1])
        status(m[0] if m else b'')
    elif k == b'n':
        status(s[2])
        v = b'%d' % s[3]
        x = big(v, 64-6*len(v)-3*len(s[8]), 16)
        text(s[8], x+2, 26)
        lo, hi, _ = s[4]
        bar(4, 48, 120, 10, 100*(s[3]-lo)//max(1, hi-lo))
    elif k == b't':
        editor(s)
        status(s[4])
    elif k == b'c':
        for i, l in enumerate(s[3][:4]):
            text(l, 64-3*len(l), 1+i*12)
        for i, l in enumerate((b'Non', b'Oui')):
            if s[2] == i:
                box(8+i*58, 50, 54, 14)
            else:
                FB.rect(8+i*58, 50, 54, 14, 1)
            text(l, 26+i*58, 51, s[2] == i)
    elif k == b'q':
        q = G.qr
        n = q[0]
        size = n*2 if n*2 <= 64 else 64
        o = (64-size)//2
        if q[2]:
            FB.fill_rect(0, 0, 64, 64, 1)
        c = 0 if q[2] else 1
        for y in range(n):
            y0 = y*size//n
            h = (y+1)*size//n - y0
            row = q[1][y]
            for x in range(n):
                if row >> (n-1-x) & 1:
                    x0 = x*size//n
                    FB.fill_rect(o+x0, o+y0, (x+1)*size//n - x0, h, c)
        for i, l in enumerate(q[3][:7]):
            small(l[:12], 68, 1+i*9)
    elif k == b'v':
        for i, l in enumerate(s[3][s[2]:s[2]+5]):
            small(l, 0, 13+i*10)
        if len(s[3]) > 5:
            FB.fill_rect(126, 11 + 43*s[2]//(len(s[3])-5), 2, 10, 1)
        status(s[1])
    elif k == b'r':
        status(s[1])
        for i, l in enumerate(s[3][:5]):
            small(l, 0, 13+i*10)
    if G.over is not None:
        FB.fill_rect(0, 44, 128, 20, 0)
        FB.rect(0, 45, 128, 19, 1)
        small(b'Luminosit\x83', 4, 47)
        bar(4, 55, 120, 7, G.cfg[0])
    if G.busy:
        lines = wrap(G.busy[1], 20)[:2]
        FB.fill_rect(2, 14, 124, 46, 0)
        FB.rect(3, 15, 122, 44, 1)
        for i, l in enumerate(lines):
            text(l, 64-3*len(l), 18+i*12)
        if G.busy[0] >= 0:
            bar(10, 47, 108, 8, G.busy[0])
        else:
            i = diff(t, G.mark)//14 % 140
            FB.fill_rect(10+max(0, i-32), 49, min(32, i, 140-i), 3, 1)
            G.moving = True
    elif G.toast:
        popup(G.toast[1])
    if G.held > 1200:
        FB.fill_rect(0, 0, 128, 64, 0)
        if G.held >= 10000:
            text(b'Annul\x83', 46, 26)
        elif G.held >= 3000:
            text(b'Rel\x86che pour', 31, 18)
            text(b'\x83teindre', 41, 31)
        else:
            text(b'Garde appuy\x83', 31, 18)
            text(b'pour \x83teindre', 25, 31)
            bar(14, 50, 100, 8, (G.held-1200)//18)
        G.moving = True

# ===== Messages du Pi =====

def receive(kind, body):
    G.dirty = True
    if kind == b'S':
        p = body.split(SEP)
        G.dirty = (p[0], num(p[1], -1), p[2]) != (G.clock, G.wifi, G.flag)
        G.clock = p[0]
        G.wifi = num(p[1], -1)
        G.flag = p[2]
        return
    if kind != b'c' and kind != b'C' and kind != b'H':
        G.wait = 0
    if kind == b'H':
        v = [num(x) for x in body.split(b',')]
        if len(v) >= 8:
            turned = v[5] != G.cfg[5]
            G.cfg[:len(v)] = v  # Un service plus ancien en envoie moins
            ENC[3] = v[4]
            if turned:
                G.reinit = True
            contrast(v[0])
    elif kind == b'W':  # Voyant : r,v,b,effet,s'éteint avec l'écran
        G.rgb = [num(x) for x in body.split(b',')]
    elif kind == b'C':
        cur = G.order[G.stack[0][2] % len(G.order)] if G.order else None
        G.order = [x for x in body.split(SEP) if x]
        if cur in G.order:
            G.stack[0][2] = G.order.index(cur)
        for x in list(G.cards):
            if x not in G.order:
                del G.cards[x]
    elif kind == b'c':
        p = body.split(SEP)
        old = G.cards.get(p[0])
        icon = None
        if len(p[3]) == 64:
            if old and old[4] == p[3]:
                icon = old[2]
            else:
                src = framebuf.FrameBuffer(bytearray(binascii.unhexlify(p[3])), 16, 16, framebuf.MONO_VLSB)
                icon = framebuf.FrameBuffer(bytearray(128), 32, 32, framebuf.MONO_VLSB)
                for i in range(256):
                    if src.pixel(i & 15, i >> 4):
                        icon.fill_rect((i & 15)*2, (i >> 4)*2, 2, 2, 1)
        G.cards[p[0]] = (p[1], p[2], icon, p[4:], p[3])
    elif kind == b'M':
        rows = body.split(ITEM)
        mid, title = rows[0].split(SEP)
        items = []
        for r in rows[1:]:
            r = r.split(SEP)
            while len(r) < 4:
                r.append(b'')
            items.append(r)
        items.append([b'<', b'\xa0 Retour', b'', b''])
        used = [s[1] for s in G.stack] + G.order
        if mid not in G.menus and len(G.menus) > 14:
            for x in list(G.menus):
                if x not in used:
                    del G.menus[x]
                    if len(G.menus) < 12:
                        break
        old = G.menus.get(mid)
        for s in G.stack:  # Garde le même élément choisi si la liste change
            if s[0] == b'm' and s[1] == mid and old and s[2] < len(old[1]):
                key = old[1][s[2]][0][1:]
                for i, r in enumerate(items):
                    if r[0][1:] == key:
                        s[4] += (i-s[2])*13*16
                        s[2] = i
                        break
        G.menus[mid] = (title, items)
    elif kind == b'X':
        G.menus.pop(body, None)
    elif kind == b'G':
        op = body[:1]
        mid = body[1:]
        while top()[0] in (b'c', b'n', b't'):
            G.stack.pop()
        if op == b'h':
            G.stack = G.stack[:1]
        elif op == b'b':
            back()
        else:
            for i, s in enumerate(G.stack):
                if s[0] == b'm' and s[1] == mid:
                    G.stack = G.stack[:i+1]
                    break
            else:
                push([b'm', mid, 0, 0, 0])
        G.mark = now()
    elif kind == b'T':
        G.busy = None
        G.toast = (now(), wrap(body[1:], 20)[:4], 4500 if body[:1] == b'!' else 2200)
        wake()
    elif kind == b'B':
        p = body.split(SEP)
        if len(p) < 2:
            G.busy = None
        else:
            if not G.busy:
                G.mark = now()
            G.busy = (num(p[0], -1), p[1])
    elif kind == b'Q':
        p = body.split(SEP)
        n = num(p[0])
        w = (n+7)//8*2
        # Entiers par ligne : dessin rapide, sans image intermédiaire.
        G.qr = [n, [int(p[2][i*w:i*w+w], 16) >> (w*4-n) for i in range(n)], p[1] == b'1', p[3:]]
        if top()[0] != b'q':
            push([b'q', b'', 0, 0, 0])
    elif kind == b'V':
        p = body.split(ITEM)
        if top()[0] == b'v':
            G.stack.pop()
        push([b'v', p[0], 0, p[1:], 0])
    elif kind == b'R':
        p = body.split(ITEM)
        if top()[0] == b'r':
            G.stack.pop()
        push([b'r', p[0], 0, p[1:], 0])
    elif kind == b'P':
        G.power = wrap(body[1:], 21) if body else None
        G.power_anim = body[:1] == b'1'
        G.mark = now()
        wake()
    elif kind == b'L':
        G.mirror = num(body)
        G.pages = 255 if G.mirror else 0
    elif kind == b'I':
        G.inject.append(body)

def contrast(v):
    # Mesuré sur la dalle : elle reste noire sous le niveau 8, qui devient 1 %.
    G.want = 8 + (max(1, v)-1)*92//99

def wake():
    G.active = now()
    if G.asleep:
        G.asleep = 0
        contrast(G.cfg[0])
        G.dirty = True

# ===== Programme =====

def run(hold, boot_ok, external, sha):
    again = main(hold, boot_ok, external)
    while again:
        # Mise à jour à chaud : l'alimentation reste maintenue. Si la nouvelle
        # version échoue, celle-ci est encore en mémoire et reprend la main.
        try:
            os.rename('next32.py', 'trial32.py')
            os.sync()
            sys.modules.pop('trial32', None)
            trial32 = None  # Libère l'essai précédent
            gc.collect()
            import trial32
            again = trial32.main(hold, promote, 1)
        except Exception as e:
            sys.print_exception(e)
            hold.value(1)
            if isinstance(e, MemoryError) and 'trial32.py' in os.listdir():
                os.rename('trial32.py', 'next32.py')  # Essayée au prochain allumage
            again = main(hold, nothing, external)

def nothing():
    pass

def promote():
    os.rename('trial32.py', 'active32.py')
    os.sync()

def main(hold, boot_ok, external):
    from neopixel import NeoPixel
    led = NeoPixel(Pin(16, Pin.OUT), 1)
    color = [0, 0, 0]
    lit = now()
    G.want = 80
    G.reinit = False
    G.held = 0
    G.cut = None
    G.inject = []
    G.pages = 0
    G.power_anim = False
    G.boot = b'D\x83marrage du PiKVM'
    reset_state()
    ENC[0] = (PA.value() << 1) | PB.value()
    ENC[1] = ENC[2] = 0
    for p in (PA, PB):
        p.irq(handler=on_turn, trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING, hard=True)
    SIG[0] = 0
    SIG[1] = now()
    LIVE.irq(handler=on_live, trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING, hard=True)
    uart = UART(0, baudrate=115200, bits=8, parity=None, stop=1, tx=Pin(12), rx=Pin(13), timeout=0, rxbuf=4096, txbuf=2048)
    UA[0] = uart
    token = binascii.hexlify(os.urandom(3))

    # --- I2C : matériel à 400 kHz, repli logiciel si l'écran ne répond pas ---
    bus = None
    oled = None
    tries = 0
    def cmd(*args):
        bus.writeto(oled, bytes((0,)+args))
    def init():
        nonlocal bus, oled, tries
        tries += 1
        if tries % 4 == 3:
            bus = SoftI2C(sda=Pin(6), scl=Pin(7), freq=100000, timeout=5000)
        else:
            bus = I2C(1, sda=Pin(6), scl=Pin(7), freq=400000 if tries % 4 != 2 else 100000)
        for oled in (0x3c, 0x3d):
            try:
                r = G.cfg[5]
                cmd(0xae, 0xd5, 0xf0, 0xa8, 63, 0xd3, 0, 0x40, 0x8d, 0x14, 0x20, 0, 0xa0 if r else 0xa1, 0xc0 if r else 0xc8,
                    0xda, 0x12, 0x81, 80, 0xd9, 0xf1, 0xdb, 0x30, 0x2e, 0xa4, 0xa6)
                for i in range(1024):
                    OLD[i] = BUF[i] ^ 255
                return
            except OSError:
                pass
        oled = None
    def gauge():
        # MAX17043/48 en lecture seule.
        try:
            v = int.from_bytes(bus.readfrom_mem(0x36, 2, 2), 'big')*10//128
            soc = int.from_bytes(bus.readfrom_mem(0x36, 4, 2), 'big')*10//256
            ver = int.from_bytes(bus.readfrom_mem(0x36, 8, 2), 'big')
            rate = 0
            if ver & 0xfff0 == 0x10:
                rate = int.from_bytes(bus.readfrom_mem(0x36, 0x16, 2), 'big')
                rate = rate-65536 if rate > 32767 else rate
            if 2000 <= v <= 4400 and soc <= 1100:
                return v, min(1000, soc), rate, ver
        except (OSError, AttributeError):
            pass
        return None

    # --- Mises à jour et armement : mêmes commandes que la V3.4 ---
    transfer = None
    deadline = None
    reload = False
    def reply(msg):
        uart.write(frame(msg))
    def update(parts):
        nonlocal transfer, deadline, reload
        op, seq = parts[:2]
        if len(seq) != 8 or len(binascii.unhexlify(seq)) != 4:
            return
        if op == 'PING34':
            reply('PONG34,'+seq)
        elif op == 'INFO32':
            reply('STATE32,%s,%d,%d,%d,%d,%d,%d' % (seq, LIVE.value(), BTN.value(), hold.value(), deadline is not None, 1, external))
        elif op == 'ARM32':
            if (deadline is None and transfer is None and not LIVE.value()
                    and stable == 0 and not BTN.value() and diff(now(), changed) > 250):
                irq = disable_irq()
                try:
                    SIG[0] = 0
                    SIG[1] = now()
                    deadline = now()
                finally:
                    enable_irq(irq)
                reply('ARMED32,'+seq)
        elif op == 'RELOAD32':
            if deadline is None and transfer is None and 'next32.py' in os.listdir():
                reply('OK32,'+seq)
                reload = True
        elif op == 'CANCEL32':
            deadline = None
            transfer = None
            reply('OK32,'+seq)
        elif deadline is not None:
            return
        elif op == 'BEGIN32':
            size = int(parts[2])
            if not 1 <= size <= 65536 or len(parts[3]) != 64:
                return
            # Écrit directement en flash : la mémoire reste libre.
            transfer = [size, parts[3], open('new32.tmp', 'wb'), now(), 0, hashlib.sha256(), parts[4] if len(parts) > 4 else '']
            reply('OK32,'+seq)
        elif transfer is not None and op == 'DATA32':
            block = binascii.unhexlify(parts[3])
            at = int(parts[2])
            transfer[3] = now()
            if at == transfer[4] and at+len(block) <= transfer[0]:
                if at == 0 and not block.startswith(b'# PIKVM-APP32\n'):
                    transfer = None
                    return
                transfer[2].write(block)
                transfer[5].update(block)
                transfer[4] += len(block)
                G.busy = (transfer[4]*100//transfer[0], b'Mise \x84 jour')
                G.dirty = True
            elif at+len(block) != transfer[4]:  # Un bloc répété est seulement reconfirmé
                return
            reply('OK32,'+seq)
        elif transfer is not None and op == 'END32':
            size, digest, f, _, got, h, mode = transfer
            f.close()
            transfer = None
            G.busy = None
            if got != size or binascii.hexlify(h.digest()).decode() != digest:
                return
            h = hashlib.sha256()
            with open('new32.tmp', 'rb') as f:
                while 1:
                    b = f.read(512)
                    if not b:
                        break
                    h.update(b)
            if binascii.hexlify(h.digest()).decode() != digest:
                return
            os.rename('new32.tmp', 'next32.py')
            os.sync()
            reply('SAVED32,'+seq+','+digest)

    buf = b''
    sample = BTN.value()
    changed = now()
    stable = sample
    armed = not sample  # ignore l'appui qui a servi à allumer, s'il dure encore
    pressed_at = None
    used = False        # l'appui en cours a déjà servi
    measure = None
    nap = 0
    page = 8
    drawn = now()
    turned = now()
    current = -1
    confirmed = external != 1
    collected = now()
    beat = now()
    hello = None
    while True:
        t = now()
        # --- Bouton ---
        raw = BTN.value()
        if raw != sample:
            sample = raw
            changed = t
        clicked = False
        if sample != stable and diff(t, changed) >= 12:
            stable = sample
            if stable:
                pressed_at = t
                used = False
            else:
                if armed and pressed_at is not None:
                    held = diff(t, pressed_at)
                    if 3000 <= held < 10000 and G.held:
                        if G.linked:
                            G.wait = t
                            event(b'P')
                        else:
                            push([b'c', None, 0, wrap(b'Le Pi ne r\x83pond pas. Couper le courant ?', 21), None])
                    elif not used:
                        clicked = True
                armed = True
                pressed_at = None
                G.held = 0
                G.dirty = True
        # --- Coupure : seulement après la séquence de fin de Linux ---
        cut = False
        irq = disable_irq()
        try:
            if (SIG[0] == 3 and LIVE.value() and diff(now(), SIG[1]) >= 160
                    and stable == 0 and BTN.value() == 0 and diff(now(), changed) >= 40):
                SIG[0] = 4
                if deadline is not None and 0 <= diff(now(), deadline) < 180000:
                    hold.value(0)
                    cut = True
        finally:
            enable_irq(irq)
        if G.cut is not None and not G.linked and stable == 0 and diff(t, G.cut) > 400:
            hold.value(0)  # Demandée et confirmée à l'écran, Pi muet
            cut = True
        while cut:
            wait(1000)
        if deadline is not None:
            if diff(t, deadline) >= 180000:
                deadline = None
                G.power = None
            elif SIG[0] in (1, 2, 3) and diff(t, SIG[1]) < 200:
                wait(2)
                continue
        if transfer is not None and diff(t, transfer[3]) >= 15000:
            transfer[2].close()
            transfer = None
            G.busy = None
            G.dirty = True
        # --- Molette ---
        irq = disable_irq()
        steps = ENC[2]
        ENC[2] = 0
        enable_irq(irq)
        if G.cfg[3]:
            steps = -steps
        while G.inject:
            i = G.inject.pop(0)
            if i[:1] == b'r':
                steps += num(i[1:])
            elif i == b'c':
                clicked = True
            elif i == b'l':
                wake()
                long_press()
                G.dirty = True
        if steps or clicked or (stable and armed):
            if G.asleep:  # Le premier geste ne fait que réveiller
                steps = 0
                clicked = False
                used = True
            wake()
        live = G.linked or top()[0] == b'c'
        if G.power or G.busy or not live:
            steps = 0
            clicked = clicked and G.power is None and top()[0] == b'c'
        if steps:
            G.toast = None
            gap = diff(t, turned)//abs(steps)
            turned = t
            n = steps
            # Accélération : les longues listes défilent vite, un cran lent reste précis.
            G.gap = gap
            if gap < 28 and top()[0] in (b'm', b't', b'v'):
                s = top()
                if s[0] != b'm' or len(G.menus.get(s[1], (0, ()))[1]) > 9:
                    n = steps*3
            if stable:
                used = True
            turn(n, stable and armed)
            G.dirty = True
        if clicked:
            if G.toast:
                G.toast = None
            else:
                click()
            G.dirty = True
        if stable and armed and pressed_at is not None:
            held = diff(t, pressed_at)
            if held >= 500 and not used and live and not G.power:
                used = True
                long_press()
                G.dirty = True
                G.holdable = True
            if held > 1200 and not G.power and (not used or getattr(G, 'holdable', False)):
                G.held = held
                G.dirty = True
        elif not stable:
            G.holdable = False
        s = top()
        if s[0] == b'n' and s[6] and diff(t, beat) > 120:
            s[6] = 0
            beat = t
            event(b'e', s[1], s[5], b'%d' % s[3])
        # --- Liaison ---
        n = uart.any()
        if n:
            buf += uart.read(n) or b''
            while 1:
                i = buf.find(b'\n')
                if i < 0:
                    break
                line = buf[:i]
                buf = buf[i+1:]
                try:
                    if line[:1] == b'\x01':
                        body = line[1:-8]
                        if seal(body) != line[-8:]:
                            continue
                        G.last = t
                        if body[:1] == b'k':  # Le Pi confirme un événement
                            if G.out and G.out[0][1:3] == body[1:3]:
                                G.out.pop(0)
                                if G.out:
                                    G.sent = t
                                    emit(G.out[0])
                            continue
                        seq = body[:2]
                        kind = body[2:3]
                        if seq != G.rxseq or kind == b'H':
                            receive(kind, body[3:])
                            G.rxseq = seq
                        emit(b'K' + seq)
                        if not G.linked:
                            G.linked = True
                            G.since = t
                            G.power = None
                            G.dirty = True
                    else:
                        payload, check = line.split(b'*')
                        if len(payload) <= 700 and len(check) == 2 and sum(payload) & 255 == int(check, 16):
                            update(payload.decode().split(','))
                except (ValueError, UnicodeError, IndexError, OSError, KeyError, TypeError) as e:
                    print('trame', repr(e))
            if len(buf) > 6000:
                buf = b''
        if reload:
            uart.flush()
            uart.deinit()
            return True
        if G.out and diff(t, G.sent) > 250:
            G.sent = t
            emit(G.out[0])
        if hello is None or (not (G.linked and G.order) and diff(t, hello) > 1000):  # Jusqu'à recevoir les pages
            hello = t
            emit(b'N' + SEP.join((VER, b'%d' % external, token)))
        if G.linked and diff(t, G.last) > 6000 and transfer is None:
            keep = G.power
            bat = G.bat
            cfg = G.cfg
            reset_state()
            G.cfg = cfg
            G.bat = bat
            G.power = keep if deadline is not None else None
            G.boot = b'Red\x83marrage du Pi...' if keep else b'Liaison avec le Pi perdue'
            token = binascii.hexlify(os.urandom(3))
        if not confirmed and G.linked and oled is not None and diff(t, G.since) > 15000:
            confirmed = True
            boot_ok()  # Essai réussi : devient la version permanente
            external = 2
            token = binascii.hexlify(os.urandom(3))
            emit(b'N' + SEP.join((VER, b'2', token)))
        # --- Mesures et veille ---
        if measure is None or diff(t, measure) >= 2000 or G.asleep != nap:
            measure = t
            nap = G.asleep
            if oled is None or G.reinit:
                G.reinit = False
                init()
                page = 0
                current = -1
                G.first = True
            b = gauge()
            if b != G.bat:
                G.bat = b
                G.dirty = True
            if G.linked:
                emit(b'b%d,%d,%d,%d' % b if b else b'b')
                emit(b'z%d' % nap)  # L'écran dort : le Pi peut se reposer
            low = oled is None or (b is not None and b[1] < 100 and b[2] <= 0)
        # --- Voyant : le Pi donne la couleur, l'animation se fait ici ---
        if diff(t, lit) >= 30:
            lit = t
            c = G.rgb if G.linked and G.rgb else (12, 0, 0, 0, 0) if low else (0, 3, 0, 0, 0) if G.linked else (5, 2, 0, 0, 0)
            f = c[3]
            k = 256
            if not G.cfg[6] or (c[4] and G.asleep == 2):
                k = 0
            elif f == 1:
                k = t % 3000
                k = min(k, 3000-k)
                k = k*k*256//2250000
            elif f == 2:
                k = 256 if t % 800 < 400 else 0
            elif f == 3:
                m = max(c[:3])
                i = (t >> 3) % 768
                c = [0, 0, 0]
                c[i >> 8] = (255-(i & 255))*m//255
                c[((i >> 8)+1) % 3] = (i & 255)*m//255
            c = [(c[i]*k >> 8) - color[i] for i in range(3)]
            if any(c):
                for i in range(3):
                    color[i] += c[i] if abs(c[i]) < 4 else c[i]//3
                led[0] = color
                led.write()
        idle = diff(t, G.active)//1000
        s = top()
        i = 0
        if s[0] == b'h' and s[2] and G.linked and not G.busy and G.cfg[8]:
            i = max(0, G.cfg[8]-idle)
            if not i:
                show_card(s, 0, -128)
        if i != G.left:
            G.left = i
            G.dirty = True
        if G.linked and not G.busy and not G.power and s[0] not in (b'q', b'r'):
            if G.cfg[2] and idle >= G.cfg[2] and G.asleep < 2:
                G.asleep = 2
            elif G.cfg[1] and idle >= G.cfg[1] and not G.asleep:
                G.asleep = 1
                G.want = 8
        if G.toast and diff(t, G.toast[0]) > G.toast[2]:
            G.toast = None
            G.dirty = True
        if G.over is not None and diff(t, G.over) > 1200:
            G.over = None
            G.dirty = True
        if G.wait and diff(t, G.wait) > 15000:
            G.wait = 0
            G.dirty = True
        # --- Écran : une page à la fois, la molette passe toujours avant ---
        if (G.dirty or (G.moving and page > 7 and diff(t, drawn) >= 16)) and G.asleep < 2:
            G.dirty = False
            drawn = t
            render()
            page = 0
        if oled is not None:
            try:
                state = 1000 if G.asleep == 2 else G.want
                if state != current and page > 7:
                    if state == 1000:
                        cmd(0xae)
                    else:
                        # Le contraste seul ne descend pas assez : la précharge
                        # et la tension VCOMH baissent avec lui.
                        i = 1 + state*14//100
                        cmd(0xd9, i << 4 | 16-i, 0xdb, 0 if state < 15 else 0x20 if state < 40 else 0x30,
                            0x81, max(state, state*state*255//10000))
                        cmd(0xaf)
                    current = state
                while page < 8:
                    r = span(BUF, OLD, page*128)
                    if r >= 0:
                        a = r >> 8
                        b = r & 255
                        cmd(0x21, a, b, 0x22, page, page)
                        o = page*128
                        bus.writeto(oled, b'\x40' + memoryview(BUF)[o+a:o+b+1])
                        if G.mirror:
                            G.pages |= 1 << page
                        page += 1
                        break
                    page += 1
            except OSError:
                oled = None
        if page > 7:
            if G.mirror and G.pages and uart.txdone():
                for i in range(8):
                    if G.pages >> i & 1:
                        G.pages &= ~(1 << i)
                        emit(b'm%d' % i + binascii.b2a_base64(memoryview(BUF)[i*128:i*128+128])[:-1])
                        break
            elif not G.moving and not G.dirty:
                if diff(t, collected) > 3000:
                    collected = t
                    gc.collect()
                wait(3)
