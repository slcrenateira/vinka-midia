"""Cenas do vídeo publicitário vinka (tema escuro): gancho, problema, transformação, solução e encerramento.

Cada visual recebe (img, d, cena, t, tc, revela) como os de falado.py e pinta a tela inteira.
cena["_dur"][k] é a duração da fala k (preenchida por falado.main), usada para sincronizar palavras.
SFX[visual] lista efeitos sonoros: (tipo, fala, segundos após o início da fala; fala -1 = início da cena).
"""
import math, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from reel import W, H, BOLD, REG, NAVY, BLUE, CYAN, WHITE, ease, lerp

F = {s: ImageFont.truetype(BOLD, s) for s in (30, 34, 40, 46, 52, 58, 64, 76, 88, 110)}
FR = {s: ImageFont.truetype(REG, s) for s in (30, 34, 40)}
CARD, LINHA, CINZA, VERM = (12, 26, 66), (60, 95, 170), (140, 160, 205), (235, 70, 85)


def _fundo():
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    base = np.array([2, 8, 30], float) * (1 - y[..., None]) + np.array([1, 20, 62], float) * y[..., None]
    g1 = np.exp(-(((x - 0.15) ** 2) / 0.08 + ((y - 0.15) ** 2) / 0.05))[..., None] * np.array([20, 60, 160])
    g2 = np.exp(-(((x - 0.9) ** 2) / 0.06 + ((y - 0.85) ** 2) / 0.04))[..., None] * np.array([0, 90, 120])
    arr = np.clip(base + 0.35 * g1 + 0.3 * g2, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB").convert("RGBA")


ESCURO = _fundo()
_LOGO = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "marca", "logo.png")).convert("RGBA")
SIMBOLO = _LOGO.crop((300, 170, 940, 720))  # o "V" com a seta
_wm = _LOGO.crop((130, 760, 1130, 930))
MARCA_BRANCA = Image.new("RGBA", _wm.size, WHITE + (255,))
MARCA_BRANCA.putalpha(_wm.getchannel("A"))  # "VINKA" em branco para o fundo escuro


def _sprite(cor):
    r = np.linspace(-1, 1, 256)
    dist = np.sqrt(r[None, :] ** 2 + r[:, None] ** 2)
    a = (np.clip(1 - dist, 0, 1) ** 2 * 255).astype(np.uint8)
    im = Image.new("RGBA", (256, 256), cor + (0,))
    im.putalpha(Image.fromarray(a))
    return im


_GLOW = {}


def brilho(img, cx, cy, raio, cor, forca):
    if forca <= 0 or raio < 4:
        return
    if cor not in _GLOW:
        _GLOW[cor] = _sprite(cor)
    s = _GLOW[cor].resize((int(raio * 2), int(raio * 2)))
    if forca < 1:
        s.putalpha(s.getchannel("A").point(lambda v: int(v * forca)))
    img.alpha_composite(s, (int(cx - raio), int(cy - raio)))


def A(c, a):
    return c + (int(255 * max(0, min(1, a))),)


def txt_c(d, txt, f, y, cor, a=1.0, cx=W / 2):
    d.text((cx - d.textlength(txt, font=f) / 2, y), txt, font=f, fill=A(cor, a))


def impacto(img, txt, f, cy, cor, p, cx=W / 2):
    """Texto que 'bate' na tela: entra grande e encolhe até o tamanho final."""
    if p <= 0:
        return
    e = ease(p / 0.35)
    tw = int(ImageDraw.Draw(img).textlength(txt, font=f)) + 20
    lay = Image.new("RGBA", (tw, f.size + 40), (0, 0, 0, 0))
    ImageDraw.Draw(lay).text((10, 10), txt, font=f, fill=A(cor, e))
    s = 1 + 0.7 * (1 - e)
    lay = lay.resize((max(1, int(lay.width * s)), max(1, int(lay.height * s))))
    img.alpha_composite(lay, (int(cx - lay.width / 2), int(cy - lay.height / 2)))


def check(d, x, y, s, cor, a=1.0):
    d.line([(x, y), (x + s * 0.35, y + s * 0.35), (x + s, y - s * 0.45)], fill=A(cor, a), width=max(3, int(s * 0.18)))


def pessoa(d, cx, cy, s, a=1.0, borda=CYAN):
    """Silhueta simples (cabeça e ombros), com luz de recorte."""
    d.ellipse([cx - s * 0.8, cy - s * 0.1, cx + s * 0.8, cy + s * 1.3], fill=A((18, 34, 80), a), outline=A(borda, a * 0.8), width=4)
    d.ellipse([cx - s * 0.34, cy - s * 0.85, cx + s * 0.34, cy - s * 0.17], fill=A((24, 44, 100), a), outline=A(borda, a * 0.8), width=4)


def bolha(d, x, y, txt, f, a, saida=False, maxw=420):
    linhas, cur = [], ""
    for w in txt.split():
        if cur and d.textlength(cur + " " + w, font=f) > maxw:
            linhas.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    linhas.append(cur)
    lw = max(d.textlength(l, font=f) for l in linhas) + 44
    lh = len(linhas) * (f.size + 10) + 26
    x0 = x - lw if saida else x
    d.rounded_rectangle([x0, y, x0 + lw, y + lh], 26, fill=A(BLUE if saida else (30, 50, 105), a))
    for i, l in enumerate(linhas):
        d.text((x0 + 22, y + 13 + i * (f.size + 10)), l, font=f, fill=A(WHITE, a))
    return lh


def relogio(d, cx, cy, r, ang, a=1.0, cor=WHITE):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=A(cor, a), width=6)
    for k in range(12):
        q = k * math.pi / 6
        d.line([cx + math.cos(q) * r * 0.8, cy + math.sin(q) * r * 0.8, cx + math.cos(q) * r * 0.92, cy + math.sin(q) * r * 0.92],
               fill=A(cor, a * 0.6), width=3)
    d.line([cx, cy, cx + math.sin(ang) * r * 0.75, cy - math.cos(ang) * r * 0.75], fill=A(CYAN, a), width=6)
    d.line([cx, cy, cx + math.sin(ang / 12) * r * 0.5, cy - math.cos(ang / 12) * r * 0.5], fill=A(cor, a), width=8)


def loja(d, cx, cy, s, rotulo, a=1.0, cor=BLUE):
    d.rectangle([cx - s, cy - s * 0.2, cx + s, cy + s * 0.9], fill=A((20, 38, 90), a), outline=A(cor, a), width=5)
    for k in range(5):  # toldo listrado
        x = cx - s + k * s * 0.4
        d.polygon([(x, cy - s * 0.6), (x + s * 0.4, cy - s * 0.6), (x + s * 0.4, cy - s * 0.2), (x, cy - s * 0.2)],
                  fill=A(cor if k % 2 == 0 else WHITE, a))
    d.rectangle([cx - s * 0.25, cy + s * 0.3, cx + s * 0.25, cy + s * 0.9], fill=A((8, 16, 44), a))
    txt_c(d, rotulo, F[40], cy + s * 1.05, WHITE, a, cx)


def vinheta_vermelha(img, forca):
    if forca > 0:
        brilho(img, 0, H / 2, 700, VERM, forca * 0.5)
        brilho(img, W, H / 2, 700, VERM, forca * 0.5)


# ---------- cena 1: gancho ----------
NOTIF_T = [0.0, 0.25, 0.47, 0.67, 0.85, 1.02, 1.18, 1.33, 1.47, 1.6, 1.72, 1.84]
NOTIF_TXT = ["Oi, ainda tem horário hoje?", "Qual o valor?", "Vocês entregam?", "Alguém aí?",
             "Consegue me atender agora?", "Tô esperando resposta...", "Ainda está aberto?", "Oi??"]


def ad_gancho(img, d, cena, t, tc, revela):
    lay = ESCURO.copy()
    dl = ImageDraw.Draw(lay, "RGBA")
    brilho(lay, 540, 950, 560, BLUE, 0.6)
    px0, py0, px1, py1 = 290, 600, 790, 1290
    dl.rounded_rectangle([px0, py0, px1, py1], 60, fill=(6, 12, 36), outline=(80, 120, 210), width=7)
    dl.rounded_rectangle([480, py0 + 18, 600, py0 + 40], 11, fill=(30, 45, 90))
    extra = int((tc - 1.84) / 0.3) if tc > 1.84 else 0  # continuam chegando
    n = sum(1 for x in NOTIF_T if tc >= x) + extra
    for i in range(min(n, 5)):  # as mais novas em cima
        k = n - 1 - i
        t0 = NOTIF_T[k] if k < len(NOTIF_T) else 1.84 + (k - len(NOTIF_T) + 1) * 0.3
        p = ease((tc - t0) / 0.18)
        y = py0 + 80 + i * 118 - int((1 - p) * 60)
        dl.rounded_rectangle([px0 + 24, y, px1 - 24, y + 100], 24, fill=A((22, 40, 92), p))
        dl.ellipse([px0 + 44, y + 26, px0 + 92, y + 74], fill=A(CYAN, p))
        dl.polygon([(px0 + 56, y + 40), (px0 + 80, y + 40), (px0 + 80, y + 58), (px0 + 62, y + 58), (px0 + 56, y + 64)], fill=A(WHITE, p))
        dl.text((px0 + 110, y + 14), "Cliente", font=F[30], fill=A(CINZA, p))
        msg = NOTIF_TXT[k % len(NOTIF_TXT)]
        while dl.textlength(msg, font=FR[30]) > px1 - px0 - 150:  # cabe no cartão
            msg = msg[:-2].rstrip() + "…"
        dl.text((px0 + 110, y + 50), msg, font=FR[30], fill=A(WHITE, p))
    if n:
        dl.ellipse([px1 - 70, py0 - 40, px1 + 40, py0 + 70], fill=VERM)
        txt_c(dl, "99+" if n * 9 > 99 else str(n * 9), F[46], py0 - 14, WHITE, 1, px1 - 15)
    pessoa(dl, 150, 1200, 150, 1.0)  # o empreendedor olhando o celular
    impacto(lay, "VOCÊ ESTÁ", F[88], 250, WHITE, tc - 0.05)
    impacto(lay, "PERDENDO", F[110], 370, CYAN, tc - 0.3)
    impacto(lay, "CLIENTES?", F[110], 495, CYAN, tc - 0.55)
    r1 = revela(1)
    if r1 > 0:
        vinheta_vermelha(lay, ease(r1 / 0.6))
        dl.rounded_rectangle([300, 1310, 780, 1380], 35, fill=A(VERM, ease(r1 / 0.3)))
        txt_c(dl, "mensagens sem resposta", F[34], 1325, WHITE, ease(r1 / 0.3))
    if tc < 0.6:  # zoom rápido de entrada
        s = 1.25 - 0.25 * ease(tc / 0.6)
        w, h = int(W / s), int(H / s)
        lay = lay.crop(((W - w) // 2, (H - h) // 2, (W - w) // 2 + w, (H - h) // 2 + h)).resize((W, H))
    img.paste(lay)
    if 0 < r1 < 0.15:  # corte com flash
        img.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(120 * (1 - r1 / 0.15)))))


# ---------- cena 2: o problema ----------
def ad_problema(img, d, cena, t, tc, revela):
    img.paste(ESCURO)
    r = [revela(i) for i in range(5)]
    aA = 1 - ease(r[1] / 0.25)  # mensagem esperando
    aB = ease(r[1] / 0.25) * (1 - ease(r[2] / 0.25))  # cliente indo ao concorrente
    aC = ease(r[2] / 0.25)  # empreendedor sobrecarregado
    if aA > 0:
        brilho(img, 540, 800, 480, BLUE, 0.45 * aA)
        d.rounded_rectangle([140, 380, 940, 1240], 50, fill=A(CARD, aA), outline=A(LINHA, aA), width=4)
        pessoa(d, 230, 460, 60, aA, CINZA)
        d.text((300, 425), "Cliente", font=F[46], fill=A(WHITE, aA))
        d.line([170, 540, 910, 540], fill=A(LINHA, aA), width=2)
        bolha(d, 180, 590, "Oi! Ainda tem horário hoje?", F[46], aA, maxw=600)
        d.text((190, 750), "visto", font=FR[34], fill=A(CINZA, aA))
        m = int(1 + tc ** 1.7 * 4)  # o tempo dispara
        txt = f"Aguardando resposta há {m} min" if m < 60 else f"Aguardando resposta há {m // 60}h{m % 60:02d}"
        d.rounded_rectangle([180, 1080, 900, 1170], 45, fill=A((60, 20, 40), aA))
        txt_c(d, txt, F[40], 1100, (255, 150, 160), aA)
        relogio(d, 540, 920, 110, tc ** 2 * 6, aA)
    if aB > 0:
        rb = r[1]
        k = min(1.0, rb / 2.2) ** 0.9  # caminhada em ritmo constante
        loja(d, 250, 820, 150, "Seu negócio", aB * (1 - 0.5 * k), LINHA if k > 0.5 else BLUE)
        loja(d, 830, 820, 150, "Concorrente", aB, CYAN)
        for x in range(250, 830, 34):  # caminho tracejado
            d.line([x, 1300, x + 16, 1300], fill=A(CINZA, aB * 0.6), width=4)
        pessoa(d, 250 + (830 - 250) * k, 1190 + 6 * math.sin(rb * 14) * (1 - k), 75, aB)
        if k > 0.95:
            p = ease((rb - 2.0) / 0.3)
            d.rounded_rectangle([680, 560, 990, 640], 40, fill=A(CYAN, aB * p))
            check(d, 710, 600, 30, NAVY, aB * p)
            d.text((760, 572), "Comprou", font=F[40], fill=A(NAVY, aB * p))
    if aC > 0:
        brilho(img, 540, 900, 500, BLUE, 0.35 * aC)
        vinheta_vermelha(img, ease(r[4] / 0.6) * aC)
        pessoa(d, 540, 900, 120, aC)
        tarefas = [("Balcão", 200, 520, r[2]), ("WhatsApp", 880, 520, r[2] - 0.8),
                   ("Pedidos", 200, 1150, r[3]), ("Agenda", 880, 1150, r[3] - 0.7)]
        foco = int(tc / 0.4) % 4  # atenção pulando de uma tarefa para outra
        for i, (nome, x, y, ri) in enumerate(tarefas):
            p = ease(ri / 0.3) * aC
            if p <= 0:
                continue
            x += (8 + 10 * ease(r[4] / 0.5)) * math.sin(t * 40 + i) if r[4] > 0 else 3 * math.sin(t * 30 + i)
            cor = CYAN if i == foco else LINHA
            d.line([540, 900, x, y], fill=A(cor, p * (0.9 if i == foco else 0.3)), width=4)
            d.rounded_rectangle([x - 150, y - 75, x + 150, y + 75], 34, fill=A(CARD, p), outline=A(cor, p), width=5)
            txt_c(d, nome, F[46], y - 30, WHITE, p, x)
            d.ellipse([x + 105, y - 110, x + 175, y - 40], fill=A(VERM, p))
            txt_c(d, str(min(1 + int(max(0, ri) * 2.2), 99)), F[34], y - 98, WHITE, p, x + 140)
        relogio(d, 540, 560, 80, tc ** 2 * 3, aC)
        fila = min(7, int(max(0, r[2]) * 1.6))  # clientes aguardando
        if fila:
            txt_c(d, "clientes aguardando", F[34], 1290, CINZA, aC)
            for j in range(fila):
                pessoa(d, 540 - (fila - 1) * 45 + j * 90, 1250, 26, aC, CINZA)


# ---------- cena 3: a transformação ----------
PAINEIS = {"Mensagens": (60, 330, 520, 820), "Contatos": (560, 330, 1020, 820),
           "Agenda": (60, 1000, 520, 1340), "Tarefas": (560, 1000, 1020, 1340)}


def painel(d, nome, a):
    x0, y0, x1, y1 = PAINEIS[nome]
    d.rounded_rectangle([x0, y0, x1, y1], 34, fill=A(CARD, a), outline=A(CYAN, a * 0.7), width=3)
    d.text((x0 + 28, y0 + 22), nome, font=F[40], fill=A(WHITE, a))
    return x0, y0, x1, y1


def ad_transforma(img, d, cena, t, tc, revela):
    img.paste(ESCURO)
    g = ease(tc / 1.2)
    brilho(img, 540, 920, 300 + 500 * g, CYAN, 0.35 * g)
    hub = (540, 910)
    for k in range(3):  # ondas saindo do centro
        f = (tc / 1.4 + k / 3) % 1
        rr = 60 + f * 520
        d.ellipse([hub[0] - rr, hub[1] - rr, hub[0] + rr, hub[1] + rr], outline=A(CYAN, (1 - f) * 0.35), width=3)
    r1, r2, r3 = revela(1), revela(2), revela(3)
    for nome, rr in [("Mensagens", r1), ("Contatos", r1 - 0.6), ("Agenda", r2), ("Tarefas", r2 - 0.6)]:
        p = ease(rr / 0.4)  # fluxo de dados do centro para cada painel
        if p <= 0:
            continue
        x0, y0, x1, y1 = PAINEIS[nome]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        d.line([hub, (cx, cy)], fill=A(LINHA, p * 0.6), width=3)
        for j in range(3):
            q = (t * 0.9 + j / 3) % 1
            qx, qy = hub[0] + (cx - hub[0]) * q, hub[1] + (cy - hub[1]) * q
            d.ellipse([qx - 7, qy - 7, qx + 7, qy + 7], fill=A(CYAN, p))
    d.ellipse([hub[0] - 62, hub[1] - 62, hub[0] + 62, hub[1] + 62], fill=(10, 30, 80), outline=CYAN, width=5)
    for k in range(8):  # engrenagem girando no centro
        q = k * math.pi / 4 + t * 2
        d.line([hub, (hub[0] + math.cos(q) * 40, hub[1] + math.sin(q) * 40)], fill=CYAN, width=12)
    d.ellipse([hub[0] - 26, hub[1] - 26, hub[0] + 26, hub[1] + 26], fill=CYAN)
    d.ellipse([hub[0] - 10, hub[1] - 10, hub[0] + 10, hub[1] + 10], fill=(10, 30, 80))

    p = ease(r1 / 0.4)
    if p > 0:  # respostas automáticas
        x0, y0, x1, y1 = painel(d, "Mensagens", p)
        pares = [("Qual o horário?", "Hoje até as 19h!"), ("Tem para amanhã?", "Tem sim, às 10h."), ("Vocês entregam?", "Entregamos, sim!")]
        q = int(r1 / 1.6) % len(pares)
        fase = (r1 % 1.6) / 1.6
        bolha(d, x0 + 24, y0 + 100, pares[q][0], F[34], p, maxw=330)
        if fase > 0.35:
            pa = ease((fase - 0.35) / 0.15) * p
            bolha(d, x1 - 24, y0 + 210, pares[q][1], F[34], pa, saida=True, maxw=330)
            check(d, x1 - 200, y0 + 330, 24, CYAN, pa)
            d.text((x1 - 165, y0 + 312), "automático", font=FR[30], fill=A(CYAN, pa))
    p = ease((r1 - 0.6) / 0.4)
    if p > 0:  # contatos organizados
        x0, y0, x1, y1 = painel(d, "Contatos", p)
        for i, (nome, st) in enumerate([("Ana", "Novo cliente"), ("Bruno", "Retornar"), ("Carla", "Agendado"), ("Diego", "Novo cliente")]):
            pi = ease((r1 - 0.8 - i * 0.45) / 0.3) * p
            if pi <= 0:
                continue
            y = y0 + 100 + i * 88
            pessoa(d, x0 + 55, y + 40, 26, pi, CYAN)
            d.text((x0 + 95, y + 14), nome, font=F[34], fill=A(WHITE, pi))
            tw = d.textlength(st, font=FR[30]) + 30
            d.rounded_rectangle([x1 - 24 - tw, y + 12, x1 - 24, y + 60], 24, fill=A(BLUE, pi))
            d.text((x1 - 9 - tw, y + 17), st, font=FR[30], fill=A(WHITE, pi))
    p = ease(r2 / 0.4)
    if p > 0:  # agenda sendo preenchida
        x0, y0, x1, y1 = painel(d, "Agenda", p)
        for c in range(5):
            txt_c(d, "STQQS"[c], F[30], y0 + 85, CINZA, p, x0 + 60 + c * 85)
        cheios = int(max(0, r2 - 0.3) / 0.18)
        ordem = [(0, 0), (2, 1), (1, 2), (3, 0), (4, 1), (0, 2), (2, 0), (1, 1), (3, 2), (4, 0), (0, 1), (3, 1)]
        for k, (c, l) in enumerate(ordem):
            bx, by = x0 + 25 + c * 85, y0 + 135 + l * 62
            d.rounded_rectangle([bx, by, bx + 70, by + 50], 10, fill=A(BLUE if k < cheios else (20, 36, 80), p))
    p = ease((r2 - 0.6) / 0.4)
    if p > 0:  # tarefas executadas sozinhas
        x0, y0, x1, y1 = painel(d, "Tarefas", p)
        for i, it in enumerate(["Confirmar horários", "Enviar lembretes", "Atualizar planilha"]):
            y = y0 + 100 + i * 72
            feito = ease((r2 - 1.0 - i * 0.6) / 0.25)
            d.rounded_rectangle([x0 + 28, y, x0 + 72, y + 44], 10, outline=A(CYAN, p), width=4,
                                fill=A(CYAN, p * feito) if feito > 0 else None)
            if feito > 0:
                check(d, x0 + 36, y + 22, 28, NAVY, p * feito)
            d.text((x0 + 92, y + 2), it, font=FR[34], fill=A(WHITE if feito < 1 else CINZA, p))
    p = ease(r3 / 0.4)
    if p > 0:  # fora do horário, continua funcionando
        d.rounded_rectangle([300, 220, 780, 300], 40, fill=A((20, 40, 100), p), outline=A(CYAN, p), width=3)
        d.ellipse([330, 238, 374, 282], fill=A((230, 230, 255), p))
        d.ellipse([346, 232, 390, 276], fill=A((20, 40, 100), p))
        d.text((400, 238), "23:47 · você offline", font=F[34], fill=A(WHITE, p))


# ---------- cena 4: a solução ----------
CHIPS = ["Mensagem respondida", "Horário agendado", "Contato salvo", "Lembrete enviado", "Pedido registrado"]


def ad_solucao(img, d, cena, t, tc, revela):
    img.paste(ESCURO)
    brilho(img, 540, 1150, 520, CYAN, 0.35)
    for k in range(int(tc / 0.7) + 1):  # processos acontecendo ao fundo
        idade = tc - k * 0.7
        if not 0 <= idade < 3.2:
            continue
        q = idade / 3.2
        x = [190, 770, 300, 680, 540][k % 5]
        y = 1120 - q * 470
        a = math.sin(math.pi * q) * 0.9
        txt = CHIPS[k % len(CHIPS)]
        tw = d.textlength(txt, font=FR[30]) + 80
        d.rounded_rectangle([x - tw / 2, y, x + tw / 2, y + 58], 29, fill=A((16, 40, 96), a), outline=A(CYAN, a * 0.8), width=2)
        check(d, x - tw / 2 + 22, y + 30, 22, CYAN, a)
        d.text((x - tw / 2 + 58, y + 11), txt, font=FR[30], fill=A(WHITE, a))
    pessoa(d, 540, 1120, 120)
    d.polygon([(380, 1260), (700, 1260), (740, 1320), (340, 1320)], fill=(40, 70, 140))  # notebook
    d.rounded_rectangle([400, 1130, 680, 1262], 10, fill=(10, 30, 80), outline=CYAN, width=4)
    brilho(img, 540, 1200, 160, CYAN, 0.4)
    for txt, y, p in [("MAIS TEMPO", 300, revela(0) - 0.1), ("MAIS ORGANIZAÇÃO", 420, revela(0) - 1.0),
                      ("MAIS OPORTUNIDADES", 540, revela(1) - 0.3)]:
        if p > 0:
            impacto(img, txt, F[76], y, CYAN if p < 0.4 else WHITE, p)


# ---------- cena 5: encerramento ----------
def _apareceu(cena, fala, revela, marcadores):
    """Se cada marcador já foi dito, estimando pela proporção de caracteres dentro da fala."""
    dur = cena.get("_dur", {}).get(fala, 3.0)
    frase = cena["falas"][fala].lower()
    return [revela(fala) > 0 and revela(fala) >= dur * frase.find(m) / len(frase) for m in marcadores]


def ad_final(img, d, cena, t, tc, revela):
    img.paste(ESCURO)
    p = ease(tc / 0.8)
    brilho(img, 540, 560, 300 + 120 * p, BLUE, 0.7 * p)
    brilho(img, 540, 560, 200, CYAN, 0.4 * p)
    s = 0.6 + 0.4 * p
    sim = SIMBOLO.resize((int(560 * s), int(560 * SIMBOLO.height / SIMBOLO.width * s)))
    sim.putalpha(sim.getchannel("A").point(lambda v: int(v * p)))
    img.alpha_composite(sim, ((W - sim.width) // 2, 560 - sim.height // 2))
    if 0.3 < tc < 1.4:  # brilho passando pelo símbolo
        x = -200 + (tc - 0.3) / 1.1 * 1400
        faixa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(faixa).polygon([(x, 300), (x + 90, 300), (x - 110, 820), (x - 200, 820)], fill=(255, 255, 255, 60))
        img.alpha_composite(faixa)
    pm = ease((tc - 0.35) / 0.6)
    if pm > 0:
        mw = int(760 * (0.9 + 0.1 * pm))
        marca = MARCA_BRANCA.resize((mw, int(mw * MARCA_BRANCA.height / MARCA_BRANCA.width)))
        marca.putalpha(marca.getchannel("A").point(lambda v: int(v * pm)))
        img.alpha_composite(marca, ((W - marca.width) // 2, 860))
    partes = ["CONECTE.", "AUTOMATIZE.", "CRESÇA."]
    f = F[52]
    x = (W - d.textlength("  ".join(partes), font=f)) / 2
    for parte, v in zip(partes, _apareceu(cena, 0, revela, ["conecta", "automatiza", "crescer"])):
        if v:
            d.text((x, 1040), parte, font=f, fill=CYAN)
        x += d.textlength(parte + "  ", font=f)
    p1 = ease(revela(1) / 0.5)
    if p1 > 0:
        txt_c(d, "Seu negócio pode ir mais longe.", F[46], 1130, WHITE, p1)
    p2 = ease(revela(2) / 0.4)
    if p2 > 0:
        toque = revela(2) - 1.6
        seguindo = toque > 0
        rot = "SEGUINDO @VINKA.IA" if seguindo else "SIGA @VINKA.IA"
        tw = d.textlength(rot, font=F[52]) + 100
        bw = tw * (1 - 0.06 * math.sin(math.pi * toque / 0.2) if 0 < toque < 0.2 else 1)
        d.rounded_rectangle([(W - bw) / 2, 1210, (W + bw) / 2, 1310], 50, fill=A(CYAN if seguindo else WHITE, p2))
        txt_c(d, rot, F[52], 1228, NAVY, p2)
        if -0.6 < toque < 0.5:  # dedo tocando o botão
            a = ease((toque + 0.6) / 0.3) * (1 - ease((toque - 0.2) / 0.3))
            fx = W / 2 + tw / 2 - 60
            d.ellipse([fx - 30, 1240, fx + 30, 1300], fill=(255, 255, 255, int(150 * a)))
            if toque > 0:
                rr = 30 + toque * 120
                d.ellipse([fx - rr, 1270 - rr, fx + rr, 1270 + rr], outline=(255, 255, 255, int(200 * (1 - toque / 0.5))), width=4)


VISUAIS = {"ad_gancho": ad_gancho, "ad_problema": ad_problema, "ad_transforma": ad_transforma,
           "ad_solucao": ad_solucao, "ad_final": ad_final}

SFX = {
    "ad_gancho": [("ding", -1, x) for x in NOTIF_T] + [("impacto", -1, 0.3), ("impacto", -1, 0.55), ("whoosh", 1, -0.1)],
    "ad_problema": [("whoosh", -1, 0.0), ("ding", 0, 0.3), ("whoosh", 1, 0.0), ("ding", 2, 0.0), ("ding", 2, 0.8),
                    ("ding", 3, 0.0), ("ding", 3, 0.7), ("ding", 4, 0.0), ("ding", 4, 0.25), ("ding", 4, 0.45)],
    "ad_transforma": [("whoosh", -1, 0.0), ("clique", 1, 0.0), ("clique", 1, 0.6), ("clique", 2, 0.0), ("clique", 2, 0.6),
                      ("clique", 2, 1.0), ("clique", 2, 1.6), ("clique", 2, 2.2)],
    "ad_solucao": [("whoosh", -1, 0.0), ("impacto", 0, 0.1), ("impacto", 0, 1.0), ("impacto", 1, 0.3)],
    "ad_final": [("whoosh", -1, 0.0), ("impacto", 0, 0.0), ("clique", 2, 1.6)],
}
