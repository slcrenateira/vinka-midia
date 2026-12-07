"""Reel narrado com legenda sincronizada à fala e um visual por cena (identidade vinka).

Uso: python3 falado.py roteiro.json saida.mp4 [narracao.wav]
roteiro.json: [{"visual": "chat|logo|cards|rotina|mapa|cta", "falas": ["frase 1", ...],
                "itens": [...], "revela": [indice da fala em que cada item entra]}, ...]
Sem narracao.wav: a voz local (audio.narrar) fala frase a frase, com tempos exatos.
Com narracao.wav: frases são achadas pelas pausas do áudio (uma pausa entre cada frase).
"""
import json, math, os, subprocess, sys
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont
import audio
from reel import W, H, FPS, BOLD, REG, NAVY, BLUE, CYAN, GRAY, WHITE, BASE, LOGO, ease, lerp, wrap_px

GAP_FRASE, GAP_CENA = 0.18, 0.45
F = {s: ImageFont.truetype(BOLD, s) for s in (34, 40, 46, 52, 58, 64, 76, 88)}
FR = {s: ImageFont.truetype(REG, s) for s in (40, 46)}


# ---------- tempos ----------
def tempos_voz_local(cenas):
    """Sintetiza frase a frase; devolve (áudio, [(cena, frase, ini, fim)])."""
    pedacos, marcas, t = [], [], cenas[0].get("pre", 0.6)  # silêncio antes da 1ª fala
    pedacos.append(np.zeros(int(t * audio.SR), np.float32))
    for c, cena in enumerate(cenas):
        for f, txt in enumerate(cena["falas"]):
            a = audio.narrar(txt)
            marcas.append((c, f, t, t + len(a) / audio.SR))
            gap = GAP_FRASE if f < len(cena["falas"]) - 1 else GAP_CENA
            pedacos += [a, np.zeros(int(gap * audio.SR), np.float32)]
            t += len(a) / audio.SR + gap
    pedacos.append(np.zeros(int(2.0 * audio.SR), np.float32))  # respiro no fim (CTA)
    return np.concatenate(pedacos), marcas


def tempos_por_pausas(wav, cenas):
    """Áudio externo: divide pelas pausas mais longas, uma por troca de frase."""
    a, sr = sf.read(wav, dtype="float32", always_2d=True)
    a = a.mean(1)
    if sr != audio.SR:
        import scipy.signal as ss
        a = ss.resample_poly(a, audio.SR, sr).astype(np.float32)
    hop = int(0.02 * audio.SR)
    rms = np.array([np.sqrt(np.mean(a[i:i + hop] ** 2)) for i in range(0, len(a) - hop, hop)])
    fala = rms > max(rms.max() * 0.06, 1e-4)
    seg, ini = [], None  # trechos de fala
    for i, v in enumerate(fala):
        if v and ini is None:
            ini = i
        if not v and ini is not None:
            seg.append([ini, i]); ini = None
    if ini is not None:
        seg.append([ini, len(fala)])
    frases = [f for c in cenas for f in c["falas"]]
    n = len(frases)
    assert len(seg) >= n, f"achei {len(seg)} trechos de fala no áudio, o roteiro tem {n} frases"
    # narração corrida (pausas curtas e irregulares): escolhe os n-1 cortes entre trechos de fala
    # que deixam cada frase com a duração mais próxima da esperada (texto + pontuação), preferindo
    # pausas mais longas — programação dinâmica sobre as pausas
    w = np.array([len(f) + 10 * sum(f.count(p) for p in ".,?:") for f in frases], float)
    T0, T1 = seg[0][0] * 0.02, seg[-1][1] * 0.02
    e = w / w.sum() * (T1 - T0 - 0.2 * (n - 1))
    G = [(seg[j][1] * 0.02, seg[j + 1][0] * 0.02) for j in range(len(seg) - 1)]
    m = len(G)
    custo = lambda k, s0, s1: (s1 - s0 - e[k]) ** 2 / e[k]
    bonus = lambda j: 4 * (G[j][1] - G[j][0])
    best = np.full((n, m), np.inf); prev = np.zeros((n, m), int)
    for j in range(m):
        best[0][j] = custo(0, T0, G[j][0]) - bonus(j)
    for k in range(1, n - 1):
        for j in range(k, m):
            v = [best[k - 1][i] + custo(k, G[i][1], G[j][0]) for i in range(j)]
            i = int(np.argmin(v)); best[k][j] = v[i] - bonus(j); prev[k][j] = i
    j = int(np.argmin([best[n - 2][j] + custo(n - 1, G[j][1], T1) for j in range(m)]))
    idx = [j]
    for k in range(n - 2, 0, -1):
        j = prev[k][j]; idx.append(j)
    b = [T0] + [x for j in idx[::-1] for x in G[j]] + [T1]
    seg = [[b[2 * k] / 0.02, b[2 * k + 1] / 0.02] for k in range(n)]
    marcas, k = [], 0
    for c, cena in enumerate(cenas):
        for f in range(len(cena["falas"])):
            marcas.append((c, f, seg[k][0] * 0.02, seg[k][1] * 0.02)); k += 1
    return np.concatenate([a, np.zeros(int(2.0 * audio.SR), np.float32)]), marcas


# ---------- legenda ----------
def blocos_legenda(cenas, marcas, max_palavras=5):
    """Quebra cada frase em blocos curtos; palavras ganham tempo proporcional ao tamanho."""
    out = []
    for c, f, ini, fim in marcas:
        palavras = cenas[c]["falas"][f].split()
        pesos = np.array([len(p) + 2 for p in palavras], float)
        cum = np.concatenate([[0], np.cumsum(pesos)]) / pesos.sum() * (fim - ini) + ini
        n = math.ceil(len(palavras) / max_palavras)  # blocos equilibrados, sem palavra sozinha
        cortes = [round(i * len(palavras) / n) for i in range(n + 1)]
        for b, e in zip(cortes, cortes[1:]):
            out.append({"ini": cum[b], "fim": cum[e],
                        "palavras": [(palavras[i], cum[i], cum[i + 1]) for i in range(b, e)]})
    for i in range(len(out) - 1):  # bloco fica até o próximo começar (sem piscar)
        if out[i + 1]["ini"] - out[i]["fim"] < 0.6:
            out[i]["fim"] = out[i + 1]["ini"]
    return out


IMPACTO = set()  # palavras destacadas na legenda (roteiro: "impacto" na 1ª cena)
_norm = lambda w: w.strip(".,!?;:…\"'").lower()
_mostra = lambda w: w.upper() if _norm(w) in IMPACTO else w


def desenha_legenda(d, blocos, t):
    b = next((x for x in blocos if x["ini"] - 0.05 <= t < x["fim"] + 0.25), None)
    if not b:
        return
    f = F[58]
    linhas, cur = [], []
    for w in b["palavras"]:
        teste = " ".join(_mostra(x[0]) for x in cur + [w])
        if cur and d.textlength(teste, font=f) > W - 200:
            linhas.append(cur); cur = []
        cur.append(w)
    linhas.append(cur)
    y0 = 1430 - (len(linhas) - 1) * 40
    a = ease((t - b["ini"] + 0.05) / 0.15)
    largura = max(d.textlength(" ".join(_mostra(x[0]) for x in ln), font=f) for ln in linhas)
    d.rounded_rectangle([(W - largura) / 2 - 36, y0 - 22, (W + largura) / 2 + 36, y0 + len(linhas) * 80 + 6],
                        28, fill=NAVY + (int(235 * a),))
    for li, ln in enumerate(linhas):
        x = (W - d.textlength(" ".join(_mostra(w[0]) for w in ln), font=f)) / 2
        for w, wi, wf in ln:
            ativa = wi <= t < wf
            txt = _mostra(w)
            if txt != w and t >= wi:  # palavra de impacto: fundo azul elétrico
                d.rounded_rectangle([x - 8, y0 + li * 80 - 4, x + d.textlength(txt, font=f) + 8, y0 + li * 80 + 70], 14,
                                    fill=BLUE + (int(255 * a),))
                cor = WHITE
            else:
                cor = CYAN if ativa else (WHITE if t >= wi else (150, 165, 200))
            d.text((x, y0 + li * 80), txt, font=f, fill=cor + (int(255 * a),))
            x += d.textlength(txt + " ", font=f)


# ---------- visuais ----------
def centro(d, txt, f, y, cor, a=1.0):
    for i, ln in enumerate(wrap_px(d, txt, f, W - 160)):
        d.text(((W - d.textlength(ln, font=f)) / 2, y + i * f.size * 1.2), ln, font=f, fill=cor + (int(255 * a),))


def icone(d, tipo, cx, cy, r, a):
    c = BLUE + (int(255 * a),)
    w = WHITE + (int(255 * a),)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
    s = r * 0.5
    if tipo == "chat":
        d.rounded_rectangle([cx - s, cy - s * 0.7, cx + s, cy + s * 0.5], 10, fill=w)
        d.polygon([(cx - s * 0.5, cy + s * 0.4), (cx - s * 0.7, cy + s), (cx - s * 0.1, cy + s * 0.4)], fill=w)
    elif tipo == "planilha":
        d.rectangle([cx - s, cy - s, cx + s, cy + s], outline=w, width=5)
        for k in (-1 / 3, 1 / 3):
            d.line([cx - s, cy + k * 2 * s, cx + s, cy + k * 2 * s], fill=w, width=4)
            d.line([cx + k * 2 * s, cy - s, cx + k * 2 * s, cy + s], fill=w, width=4)
    elif tipo == "sino":
        d.pieslice([cx - s * 0.8, cy - s, cx + s * 0.8, cy + s * 0.8], 180, 360, fill=w)
        d.rectangle([cx - s * 0.8, cy - s * 0.1, cx + s * 0.8, cy + s * 0.5], fill=w)
        d.ellipse([cx - s * 0.2, cy + s * 0.55, cx + s * 0.2, cy + s * 0.95], fill=w)
    elif tipo == "conexao":
        pts = [(cx - s, cy + s * 0.6), (cx, cy - s * 0.8), (cx + s, cy + s * 0.6)]
        d.line(pts + [pts[0]], fill=w, width=5)
        for p in pts:
            d.ellipse([p[0] - 12, p[1] - 12, p[0] + 12, p[1] + 12], fill=w)
    elif tipo == "olho":
        d.ellipse([cx - s, cy - s * 0.55, cx + s, cy + s * 0.55], outline=w, width=6)
        d.ellipse([cx - s * 0.3, cy - s * 0.3, cx + s * 0.3, cy + s * 0.3], fill=w)
    elif tipo == "maleta":
        d.rounded_rectangle([cx - s, cy - s * 0.5, cx + s, cy + s * 0.7], 8, fill=w)
        d.rectangle([cx - s * 0.35, cy - s * 0.8, cx + s * 0.35, cy - s * 0.5], outline=w, width=5)
    elif tipo == "engrenagem":
        for k in range(8):
            ang = k * math.pi / 4
            d.line([cx, cy, cx + math.cos(ang) * s, cy + math.sin(ang) * s], fill=w, width=12)
        d.ellipse([cx - s * 0.65, cy - s * 0.65, cx + s * 0.65, cy + s * 0.65], fill=w)
        d.ellipse([cx - s * 0.25, cy - s * 0.25, cx + s * 0.25, cy + s * 0.25], fill=c)
    elif tipo == "relogio":
        d.ellipse([cx - s, cy - s, cx + s, cy + s], outline=w, width=7)
        d.line([cx, cy, cx, cy - s * 0.7], fill=w, width=7)
        d.line([cx, cy, cx + s * 0.5, cy + s * 0.2], fill=w, width=7)
    elif tipo == "pino":
        d.ellipse([cx - s * 0.7, cy - s, cx + s * 0.7, cy + s * 0.4], fill=w)
        d.polygon([(cx - s * 0.6, cy - s * 0.1), (cx + s * 0.6, cy - s * 0.1), (cx, cy + s)], fill=w)
        d.ellipse([cx - s * 0.25, cy - s * 0.55, cx + s * 0.25, cy - s * 0.05], fill=c)


PERGUNTAS = ["Qual o horário de vocês?", "Tem vaga amanhã?", "Quanto custa?", "Abre sábado?",
             "Meu pedido chegou?", "Qual o horário de vocês?", "Aceita cartão?", "Tem vaga hoje?"]


def v_chat(img, d, cena, t, tc, revela):
    # celular com perguntas chegando sem parar (gancho: movimento desde o quadro 0)
    x0, y0, x1, y1 = 260, 330, 820, 1300
    d.rounded_rectangle([x0, y0, x1, y1], 60, fill=WHITE, outline=NAVY, width=10)
    d.rounded_rectangle([x0 + 10, y0 + 10, x1 - 10, y0 + 110], 50, fill=NAVY)
    d.text((x0 + 60, y0 + 38), "Clientes", font=F[46], fill=WHITE)
    n = int(tc / 0.55) + 1  # mensagens chegam sem parar durante toda a cena
    badge = min(99, n * 7)
    d.ellipse([x1 - 120, y0 + 25, x1 - 40, y0 + 95], fill=(235, 60, 60))
    tx = f"{badge}" if badge < 99 else "99+"
    d.text((x1 - 80 - d.textlength(tx, font=F[40]) / 2, y0 + 34), tx, font=F[40], fill=WHITE)
    vis = [PERGUNTAS[k % len(PERGUNTAS)] for k in range(max(0, n - 6), n)]
    for i, q in enumerate(vis):
        a = ease((tc - (max(0, n - 6) + i) * 0.55) / 0.3)
        y = y0 + 150 + i * 135 + int((1 - a) * 40)
        tw = d.textlength(q, font=F[34])
        d.rounded_rectangle([x0 + 30, y, x0 + 70 + tw, y + 95], 30, fill=(225, 233, 250))
        d.text((x0 + 50, y + 26), q, font=F[34], fill=NAVY + (int(255 * a),))
    if revela(0):  # planilha e relógio entram junto com a fala
        icone(d, "planilha", 135, 820, 75, ease(revela(1) / 0.4))
        icone(d, "sino", 945, 1000, 75, ease(revela(2) / 0.4))


def v_logo(img, d, cena, t, tc, revela):
    a = ease(tc / 0.8)
    sobe = ease(revela(1) / 0.6)  # logo sobe e abre espaço quando a fala explica o que a vinka faz
    s = int((520 + 120 * a) * (1 - 0.35 * sobe))
    lg = LOGO.resize((s, s))
    lg.putalpha(lg.getchannel("A").point(lambda v: int(v * a)))
    cy = int(640 - 250 * sobe)
    img.paste(lg, ((W - s) // 2, cy - s // 2), lg)
    if cena.get("titulo"):
        centro(d, cena["titulo"], F[76], int(1060 - 420 * sobe), NAVY, ease(revela(0) / 0.6))
    for i, (ic, txt) in enumerate([("planilha", "Organizar"), ("engrenagem", "Automatizar")]):
        b = ease((revela(1) - 0.9 * i - 0.3) / 0.45)
        if b > 0:
            x = 90 + i * 470 + int((1 - b) * 80)
            d.rounded_rectangle([x, 800, x + 430, 920], 60, fill=WHITE + (int(255 * b),), outline=BLUE + (int(255 * b),), width=5)
            icone(d, ic, x + 62, 860, 42, b)
            d.text((x + 120, 832), txt, font=F[46], fill=NAVY + (int(255 * b),))
    c = ease(revela(2) / 0.5)
    if c > 0:
        icone(d, "relogio", W // 2, 1060, 75 + int(8 * math.sin(t * 6)), c)
        centro(d, "Mais tempo para o que importa", F[52], 1160, NAVY, c)


def v_cards(img, d, cena, t, tc, revela):
    if cena.get("titulo"):
        centro(d, cena["titulo"], F[64], 330, NAVY, ease(tc / 0.5))
    itens = cena["itens"]
    for i, (ic, txt) in enumerate(itens):
        a = ease(revela(i) / 0.45)
        if a <= 0:
            continue
        y = 560 + i * 185
        off = int((1 - a) * 120)
        d.rounded_rectangle([80 + off, y, W - 80 + off, y + 155], 36, fill=WHITE + (int(255 * a),),
                            outline=lerp(BLUE, CYAN, i / max(1, len(itens) - 1)) + (int(255 * a),), width=5)
        icone(d, ic, 175 + off, y + 77, 52, a)
        for j, ln in enumerate(wrap_px(d, txt, F[46], W - 380)[:2]):
            d.text((265 + off, y + (50 if len(wrap_px(d, txt, F[46], W - 380)) == 1 else 22) + j * 56), ln,
                   font=F[46], fill=NAVY + (int(255 * a),))


def v_rotina(img, d, cena, t, tc, revela):
    a1, a2 = ease(revela(0) / 0.5), ease(revela(1) / 0.5)
    icone(d, "olho", 300, 760, 150, a1)
    centro_x = lambda txt, cx, y, a: d.text((cx - d.textlength(txt, font=F[52]) / 2, y), txt, font=F[52], fill=NAVY + (int(255 * a),))
    centro_x("1. Sua rotina", 300, 950, a1)
    if a2 > 0:
        for x in range(470, 470 + int(140 * a2)):
            d.line([(x, 752), (x, 768)], fill=lerp(BLUE, CYAN, (x - 470) / 140))
        d.polygon([(600, 730), (640, 760), (600, 790)], fill=CYAN + (int(255 * a2),))
    icone(d, "engrenagem", 790, 760, 150, a2)
    centro_x("2. Tecnologia", 790, 950, a2)


def v_mapa(img, d, cena, t, tc, revela):
    a1, a2 = ease(revela(0) / 0.5), ease(revela(1) / 0.5)
    icone(d, "pino", W // 2, 560, 170, a1)
    centro(d, "Online", F[88], 800, NAVY, a1)
    centro(d, "para todo o Brasil", F[52], 910, GRAY, a1)
    if a2 > 0:
        d.rounded_rectangle([190, 1040, W - 190, 1170], 65, fill=BLUE + (int(255 * a2),))
        centro(d, "Presencial em São Paulo", F[52], 1072, WHITE, a2)


def v_cta(img, d, cena, t, tc, revela):
    s = 380
    lg = LOGO.resize((s, s))
    img.paste(lg, ((W - s) // 2, 230), lg)
    m = ease(revela(0) / 0.5) * (1 - ease(revela(1) / 0.35))  # missão some quando a caixa de comentário entra
    if m > 0:
        centro(d, cena.get("rotulo", "NOSSA MISSÃO"), F[40], 680, BLUE, m)
        frase = cena.get("destaque", "Simplificar a rotina de pequenos negócios com automações práticas.")
        palavras = frase.split()
        n = min(len(palavras), int(revela(0) / 0.32) + 1)  # palavras surgem no ritmo da fala
        centro(d, " ".join(palavras[:n]), F[64], 750, NAVY, m)
    a = ease(revela(1) / 0.4)
    if a > 0:  # caixa de comentário digitando a palavra-chave
        y = 700
        d.rounded_rectangle([110, y, W - 110, y + 150], 75, fill=WHITE, outline=NAVY + (int(255 * a),), width=5)
        palavra = "AUTOMAÇÃO"
        n = min(len(palavra), int(max(0, revela(1) - 0.3) / 0.09))
        d.text((170, y + 42), palavra[:n] + ("|" if int(t * 2) % 2 else ""), font=F[58], fill=NAVY)
        bw = d.textlength("Enviar", font=F[40]) + 70
        d.rounded_rectangle([W - 130 - bw, y + 25, W - 130, y + 125], 50, fill=BLUE if n == len(palavra) else (190, 200, 225))
        d.text((W - 130 - bw + 35, y + 50), "Enviar", font=F[40], fill=WHITE)
        centro(d, "Comente aqui embaixo", F[52], 880, GRAY, a)
    a3 = ease(revela(3) / 0.5)
    if a3 > 0:
        centro(d, "Conecte. Automatize. Cresça.", F[64], 1060, NAVY, a3)


# ---------- visuais do reel 10/12 (planilha) ----------
RED, GREEN = (225, 45, 60), (20, 170, 110)


def tabela(d, x0, y0, cols, linhas, f, alt=86, a=1.0):
    """cols: larguras; linhas: [[(texto, cor_texto, cor_fundo|None), ...], ...] (1ª linha = cabeçalho)."""
    for r, linha in enumerate(linhas):
        x = x0
        for wcol, (txt, cor, fundo) in zip(cols, linha):
            box = [x, y0 + r * alt, x + wcol, y0 + (r + 1) * alt]
            d.rectangle(box, fill=(fundo or (NAVY if r == 0 else WHITE)) + (int(255 * a),),
                        outline=(200, 210, 232, int(255 * a)), width=2)
            d.text((x + 18, y0 + r * alt + (alt - f.size) / 2 - 4), txt, font=f, fill=cor + (int(255 * a),))
            x += wcol


def carimbo(img, txt, cx, cy, ang, a, cor=RED):
    f = F[52]
    tw = int(ImageDraw.Draw(img).textlength(txt, font=f))
    lay = Image.new("RGBA", (tw + 100, 140), (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    dl.rounded_rectangle([6, 6, tw + 94, 134], 24, outline=cor + (int(255 * a),), width=9, fill=WHITE + (int(220 * a),))
    dl.text((50, 32), txt, font=f, fill=cor + (int(255 * a),))
    s = 1 + 0.6 * (1 - a)  # bate na tela: começa grande e encolhe
    lay = lay.resize((int(lay.width * s), int(lay.height * s))).rotate(ang, expand=True, resample=Image.BICUBIC)
    img.alpha_composite(lay, (int(cx - lay.width / 2), int(cy - lay.height / 2)))


def seta(d, x, y0, y1, a, cor=BLUE):
    yb = y0 + (y1 - y0) * a
    d.line([x, y0, x, yb], fill=cor, width=10)
    if a > 0.95:
        d.polygon([(x - 28, y1 - 30), (x + 28, y1 - 30), (x, y1 + 8)], fill=cor)


def v_erro(img, d, cena, t, tc, revela):
    # gancho: digitação errada já em movimento no quadro 0
    a = ease(tc / 0.2)
    f = F[64]
    certo, errado = "R$ 15,00", "R$ 1.500,00"
    wc, we, wa = d.textlength(certo, font=f), d.textlength(errado, font=f), 110
    x = (W - wc - wa - we) / 2
    d.text((x, 300), certo, font=f, fill=NAVY + (int(255 * a),))
    d.line([x + wc + 20, 345, x + wc + wa - 25, 345], fill=GRAY, width=7)
    d.polygon([(x + wc + wa - 35, 325), (x + wc + wa - 5, 345), (x + wc + wa - 35, 365)], fill=GRAY)
    pisca = 1.0 if tc < 1.0 else 0.65 + 0.35 * abs(math.sin(t * 7))
    d.text((x + wc + wa, 300), errado, font=f, fill=RED + (int(255 * a * pisca),))

    alvo = "R$ 1500,00"
    n = min(len(alvo), int(tc / 0.09))
    erro = revela(1) > 0
    tremor = int(14 * math.sin(t * 60) * max(0, 1 - revela(1) / 0.5)) if erro else 0
    linhas = [[("Cliente", WHITE, None), ("Pedido", WHITE, None), ("Valor", WHITE, None)],
              [("Ana", NAVY, None), ("Bolo de pote", NAVY, None), ("R$ 15,00", NAVY, None)],
              [("Carlos", NAVY, None), ("Café", NAVY, None), ("R$ 6,00", NAVY, None)],
              [("Júlia", NAVY, None), ("Bolo de pote", NAVY, None),
               (alvo[:n] + ("|" if n < len(alvo) or int(t * 3) % 2 else ""), RED if erro else NAVY,
                (255, 225, 228) if erro else (230, 245, 255))]]
    if erro:
        linhas.append([("Total do dia", WHITE, RED), ("", WHITE, RED), ("R$ 1.521,00", WHITE, RED)])
    tabela(d, 95 + tremor, 470, [270, 360, 260], linhas, F[40], alt=100)
    if erro:
        carimbo(img, "O CAIXA NÃO FECHA", W / 2, 1060, 7, ease(revela(1) / 0.3))
    b = ease(revela(2) / 0.4)
    if b > 0:
        icone(d, "chat", 330, 1250, 62, b)
        d.text((W / 2 - 60, 1205), "na mão?", font=F[46], fill=RED + (int(255 * b),))
        icone(d, "planilha", 760, 1250, 62, b)
        d.line([410, 1250, 450, 1250], fill=GRAY + (int(255 * b),), width=6)
        d.line([630, 1250, 680, 1250], fill=GRAY + (int(255 * b),), width=6)


def v_problemas(img, d, cena, t, tc, revela):
    centro(d, cena["titulo"], F[64], 300, NAVY, ease(revela(0) / 0.4))
    pulso = revela(4) > 0
    for i, (txt, anim) in enumerate(cena["itens"]):
        a = ease(revela(i + 1) / 0.4)
        if a <= 0:
            continue
        y = 470 + i * 235
        off = int((1 - a) * 140)
        cor = lerp(BLUE, CYAN, i / 2)
        d.rounded_rectangle([70 + off, y, W - 70 + off, y + 205], 40, fill=WHITE + (int(255 * a),),
                            outline=cor + (int(255 * a),), width=6)
        r = 62 * (1 + (0.12 * abs(math.sin(t * 5 + i)) if pulso else 0))
        cx, cy = 170 + off, y + 102
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=cor + (int(255 * a),))
        d.text((cx - d.textlength(str(i + 1), font=F[76]) / 2, cy - 50), str(i + 1), font=F[76], fill=WHITE + (int(255 * a),))
        lns = wrap_px(d, txt, F[46], 470)[:2]
        for j, ln in enumerate(lns):
            d.text((265 + off, cy - 30 * len(lns) - 2 + j * 58), ln, font=F[46], fill=NAVY + (int(255 * a),))
        mx, my = 880 + off, cy  # mini animação à direita
        if anim == "chat":
            for k in range(3):
                fase = (tc * 0.8 + k / 3) % 1
                yy = my + 60 - fase * 120
                al = int(255 * a * math.sin(math.pi * fase))
                d.rounded_rectangle([mx - 55 + (k % 2) * 25, yy - 16, mx + 45 + (k % 2) * 25, yy + 16], 14,
                                    fill=(200, 215, 245, al))
        elif anim == "erro":
            pis = 0.4 + 0.6 * abs(math.sin(t * 6))
            d.text((mx - 70, my - 30), "1.500", font=F[46], fill=RED + (int(255 * a * pis),))
            d.line([mx - 75, my + 30, mx + 75, my + 30], fill=RED + (int(255 * a * pis),), width=5)
        else:
            d.ellipse([mx - 52, my - 52, mx + 52, my + 52], outline=NAVY + (int(255 * a),), width=7)
            ang = t * 5
            d.line([mx, my, mx + 38 * math.sin(ang), my - 38 * math.cos(ang)], fill=RED + (int(255 * a),), width=7)
            d.line([mx, my, mx + 24 * math.sin(ang / 12), my - 24 * math.cos(ang / 12)], fill=NAVY + (int(255 * a),), width=8)
    if pulso:
        centro(d, "Guarda o número!", F[52], 1210, BLUE, ease(revela(4) / 0.4))


def v_demo(img, d, cena, t, tc, revela):
    a0 = ease(tc / 0.4)
    tw = d.textlength("Com automação", font=F[52]) + 90
    d.rounded_rectangle([(W - tw) / 2, 270, (W + tw) / 2, 370], 50, fill=BLUE + (int(255 * a0),))
    centro(d, "Com automação", F[52], 288, WHITE, a0)
    a1 = ease(revela(1) / 0.4)
    if a1 > 0:  # mensagem do cliente chegando
        msg = "Oi! Quero 2 bolos de pote e 1 café"
        n = min(len(msg), int(revela(1) / 0.04))
        y = 420 + int((1 - a1) * 40)
        d.text((110, y), "Cliente · WhatsApp", font=F[34], fill=GRAY + (int(255 * a1),))
        lns = wrap_px(d, msg, F[46], 760)
        d.rounded_rectangle([90, y + 55, 110 + 60 + max(d.textlength(l, font=F[46]) for l in lns), y + 75 + 62 * len(lns) + 20],
                            34, fill=(220, 236, 255, int(255 * a1)))
        vis, k = [], n
        for l in lns:
            vis.append(l[:max(0, k)]); k -= len(l) + 1
        for j, l in enumerate(vis):
            d.text((130, y + 82 + j * 62), l, font=F[46], fill=NAVY + (int(255 * a1),))
    a2 = revela(2)
    if a2 > 0:
        seta(d, W / 2, 660, 830, ease(a2 / 0.5))
        r = 58
        d.ellipse([W / 2 - r, 690, W / 2 + r, 690 + 2 * r], fill=WHITE, outline=CYAN, width=6)
        for k in range(8):  # engrenagem girando
            ang = k * math.pi / 4 + t * 3
            d.line([W / 2, 748, W / 2 + math.cos(ang) * 38, 748 + math.sin(ang) * 38], fill=CYAN, width=11)
        d.ellipse([W / 2 - 24, 724, W / 2 + 24, 772], fill=CYAN)
        d.text((W / 2 + 80, 725), "automação", font=F[40], fill=CYAN)
    cols = [210, 470, 210]
    nova = ["Júlia", "2 bolos de pote + 1 café", "R$ 36,00"]
    linhas = [[("Cliente", WHITE, None), ("Pedido", WHITE, None), ("Valor", WHITE, None)],
              [("Ana", NAVY, None), ("Bolo de pote", NAVY, None), ("R$ 15,00", NAVY, None)],
              [("Carlos", NAVY, None), ("Café", NAVY, None), ("R$ 6,00", NAVY, None)]]
    if a2 > 0.5:
        cel = []
        for k, txt in enumerate(nova):
            ini = 0.5 + k * 0.45
            nn = min(len(txt), int(max(0, a2 - ini) / 0.03))
            flash = (210, 245, 255) if ini <= a2 < ini + 0.6 else None
            cel.append((txt[:nn], NAVY, flash))
        linhas.append(cel)
    tabela(d, 95, 870, cols, linhas, F[34], alt=88)
    if a2 > 2.0:
        b = ease((a2 - 2.0) / 0.4)
        d.rounded_rectangle([300, 1250, 780, 1340], 45, fill=GREEN + (int(255 * b),))
        centro(d, "Sem digitar nada", F[46], 1266, WHITE, b)


def v_grafico(img, d, cena, t, tc, revela):
    a0 = ease(tc / 0.4)
    centro(d, "Relatório do dia", F[64], 280, NAVY, a0)
    centro(d, "exemplo ilustrativo", F[34], 370, GRAY, a0)
    dados = [("Bolo de pote", 18), ("Brigadeiro", 12), ("Café", 9), ("Torta", 5)]
    base, hmax, x0, bw, gap = 1060, 470, 120, 170, 50
    topo = revela(1) > 0
    d.line([90, base, W - 90, base], fill=NAVY + (int(255 * a0),), width=4)
    for i, (nome, v) in enumerate(dados):
        g = ease((tc - 0.2 - i * 0.15) / 0.9)
        if g <= 0:
            continue
        h = hmax * v / 18 * g
        x = x0 + i * (bw + gap)
        dim = 1.0 if (not topo or i == 0) else 0.45
        for yy in range(int(base - h), base):
            c = lerp(CYAN, BLUE, (yy - (base - hmax)) / hmax)
            d.line([x, yy, x + bw, yy], fill=c + (int(255 * dim),))
        val = str(int(round(v * g)))
        d.text((x + (bw - d.textlength(val, font=F[52])) / 2, base - h - 70), val, font=F[52], fill=NAVY + (int(255 * dim),))
        for j, ln in enumerate(wrap_px(d, nome, F[34], bw + 30)):
            d.text((x + (bw - d.textlength(ln, font=F[34])) / 2, base + 18 + j * 42), ln, font=F[34], fill=GRAY + (int(255 * dim),))
    if topo:
        b = ease(revela(1) / 0.4)
        x = x0
        tw = d.textlength("Mais vendido", font=F[40]) + 50
        yb = base - hmax - 160 + int((1 - b) * 30)
        d.rounded_rectangle([x + bw / 2 - tw / 2, yb, x + bw / 2 + tw / 2, yb + 70], 35, fill=GREEN + (int(255 * b),))
        d.text((x + bw / 2 - tw / 2 + 25, yb + 10), "Mais vendido", font=F[40], fill=WHITE + (int(255 * b),))
    c = ease(revela(2) / 0.5)
    if c > 0:  # notificação no celular
        y = 1180 + int((1 - c) * 120)
        d.rounded_rectangle([110, y, W - 110, y + 160], 36, fill=NAVY + (int(245 * c),))
        icone(d, "sino", 200, y + 80, 48, c)
        d.text((280, y + 28), "vinka.ia · agora", font=F[34], fill=(170, 200, 255, int(255 * c)))
        d.text((280, y + 76), "Seu relatório do dia chegou", font=F[40], fill=WHITE + (int(255 * c),))


def v_enquete(img, d, cena, t, tc, revela):
    s = 230
    lg = LOGO.resize((s, s))
    img.paste(lg, ((W - s) // 2, 190), lg)
    a0 = ease(revela(0) / 0.4)
    centro(d, "Qual era o seu?", F[76], 470, NAVY, a0)
    rotulos = ["Pedido perdido", "Valor errado", "Relatório"]
    destaque = int(t * 2.2) % 3  # destaque passeia entre as opções, como quem escolhe
    for i in range(3):
        p = ease((revela(0) - 0.6 - i * 0.25) / 0.35)
        if p <= 0:
            continue
        cx, cy = 230 + i * 310, 700
        r = 92 * (0.6 + 0.4 * p) * (1.08 if i == destaque else 1)
        cor = lerp(BLUE, CYAN, i / 2)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=cor + (int(255 * p),),
                  outline=(NAVY + (255,)) if i == destaque else None, width=7)
        d.text((cx - d.textlength(str(i + 1), font=F[88]) / 2, cy - 62), str(i + 1), font=F[88], fill=WHITE + (int(255 * p),))
        d.text((cx - d.textlength(rotulos[i], font=F[34]) / 2, cy + 110), rotulos[i], font=F[34], fill=GRAY + (int(255 * p),))
    a1 = ease(revela(1) / 0.4)
    if a1 > 0 and revela(2) < 0.3:
        centro(d, "Comenta o número aqui embaixo", F[46], 900, BLUE, a1 * (1 - ease(revela(2) / 0.3)))
        bob = int(10 * math.sin(t * 6))
        d.polygon([(W / 2 - 30, 980 + bob), (W / 2 + 30, 980 + bob), (W / 2, 1020 + bob)], fill=BLUE + (int(255 * a1),))
    a2 = ease(revela(2) / 0.4)
    if a2 > 0:  # caixa de comentário digitando a palavra-chave
        y = 930
        d.rounded_rectangle([110, y, W - 110, y + 150], 75, fill=WHITE, outline=NAVY + (int(255 * a2),), width=5)
        palavra = "AUTOMAÇÃO"
        n = min(len(palavra), int(max(0, revela(2) - 1.2) / 0.09))
        d.text((170, y + 42), palavra[:n] + ("|" if int(t * 2) % 2 else ""), font=F[58], fill=NAVY)
        bw = d.textlength("Enviar", font=F[40]) + 70
        d.rounded_rectangle([W - 130 - bw, y + 25, W - 130, y + 125], 50, fill=BLUE if n == len(palavra) else (190, 200, 225))
        d.text((W - 130 - bw + 35, y + 50), "Enviar", font=F[40], fill=WHITE)
    a3 = ease(revela(3) / 0.5)
    if a3 > 0:
        centro(d, "Conecte. Automatize. Cresça.", F[58], 1150, NAVY, a3)


VISUAIS = {"chat": v_chat, "logo": v_logo, "cards": v_cards, "rotina": v_rotina, "mapa": v_mapa, "cta": v_cta,
           "erro": v_erro, "problemas": v_problemas, "demo": v_demo, "grafico": v_grafico, "enquete": v_enquete}


import publicitario  # cenas do vídeo publicitário (tema escuro)
VISUAIS.update(publicitario.VISUAIS)


# ---------- montagem ----------
def main(roteiro, saida, wav_externo=None):
    cenas = json.load(open(roteiro, encoding="utf-8"))
    voz, marcas = tempos_por_pausas(wav_externo, cenas) if wav_externo else tempos_voz_local(cenas)
    total = len(voz) / audio.SR
    # cena c vai do início da sua 1ª fala (logo antes) até o início da próxima cena
    inicio = [min(m[2] for m in marcas if m[0] == c) - 0.25 for c in range(len(cenas))]
    inicio[0] = 0.0
    fim = inicio[1:] + [total]
    falas_ini = {(c, f): i for c, f, i, _ in marcas}
    blocos = blocos_legenda(cenas, marcas)
    IMPACTO.update(_norm(w) for w in cenas[0].get("impacto", []))
    for c, f, i, e in marcas:
        cenas[c].setdefault("_dur", {})[f] = e - i

    trabalho = os.path.splitext(saida)[0] + "_tmp"
    os.makedirs(trabalho, exist_ok=True)
    wav = os.path.join(trabalho, "mix.wav")
    voz = voz / max(1e-6, np.abs(voz).max()) * 0.95
    trilha = audio.trilha_tech if cenas[0].get("trilha") == "tech" else audio.trilha
    mix = voz + 0.16 * trilha(total)[:len(voz)]
    for c, cena in enumerate(cenas):  # efeitos sonoros discretos
        for k, (tipo, fala, off) in enumerate(publicitario.SFX.get(cena["visual"], []) + [tuple(x) for x in cena.get("sfx", [])]):
            t0 = (inicio[c] if fala < 0 else falas_ini[(c, fala)]) + off
            s0 = max(0, int(t0 * audio.SR))
            fx = 0.5 * audio.efeito(tipo, seed=c * 100 + k)[:max(0, len(mix) - s0)]
            mix[s0:s0 + len(fx)] += fx
    sf.write(wav, np.clip(mix, -1, 1), audio.SR)

    video = os.path.join(trabalho, "video.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                          "-pix_fmt", "yuv420p", video + ".tmp.mp4"], stdin=subprocess.PIPE)
    anterior = None
    for k in range(int(total * FPS)):
        t = k / FPS
        c = max(i for i in range(len(cenas)) if inicio[i] <= t)
        cena = cenas[c]
        tc = t - inicio[c]
        rev = lambda i, c=c, cena=cena: max(0.0, t - falas_ini.get((c, cena.get("revela", list(range(9)))[i]), 1e9)) \
            if i < len(cena.get("revela", range(9))) else 0.0
        img = BASE.copy().convert("RGBA")
        d = ImageDraw.Draw(img, "RGBA")
        # barra de progresso e marca (as cenas ad_ pintam a tela inteira por cima)
        x2 = 80 + int((W - 160) * t / total)
        d.rounded_rectangle([80, 120, W - 80, 130], 5, fill=NAVY + (25,))
        for x in range(80, x2, 2):
            d.line([(x, 120), (x + 1, 130)], fill=lerp(BLUE, CYAN, (x - 80) / (W - 160)))
        if cena["visual"] not in ("logo", "cta", "enquete") and not cena["visual"].startswith("ad_"):
            pequeno = LOGO.resize((100, 100))
            img.paste(pequeno, (70, 150), pequeno)
            d.text((175, 178), "vinka.ia", font=F[40], fill=NAVY)
        VISUAIS[cena["visual"]](img, d, cena, t, tc, rev)
        desenha_legenda(d, blocos, t)
        if tc < 0.3 and anterior is not None:  # transição: dissolve da cena anterior
            img = Image.blend(anterior, img, ease(tc / 0.3))
        elif fim[c] - t <= 1 / FPS * 1.5:
            anterior = img.copy()
        p.stdin.write(img.convert("RGB").tobytes())
    p.stdin.close()
    assert p.wait() == 0, "ffmpeg falhou no vídeo"
    os.replace(video + ".tmp.mp4", video)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", wav, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k",
                    "-ar", "44100", "-ac", "2", "-shortest", "-movflags", "+faststart", saida + ".tmp.mp4"], check=True)
    os.replace(saida + ".tmp.mp4", saida)
    json.dump({"marcas": marcas, "inicio_cenas": inicio}, open(os.path.join(trabalho, "tempos.json"), "w"), indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
