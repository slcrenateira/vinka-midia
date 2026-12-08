"""Carrossel 1080x1350 na identidade vinka.
Uso: python3 carrossel.py roteiro.json pasta_saida
roteiro.json: [{"tipo": "capa|lista|passos|cta", "tag", "titulo", "texto", "itens": [[icone, texto], ...]}]
"""
import json, os, sys
from PIL import Image, ImageDraw
from reel import NAVY, BLUE, CYAN, GRAY, WHITE, LOGO, lerp, wrap_px
from falado import F, FR, icone

W, H = 1080, 1350


def base(n, total):
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(H):
        d.line([(0, y), (W, y)], fill=lerp(WHITE, (232, 240, 255), y / H))
    for x in range(W):
        d.line([(x, H - 14), (x, H)], fill=lerp(BLUE, CYAN, x / W))
    lg = LOGO.resize((90, 90))
    img.paste(lg, (70, 60), lg)
    d.text((170, 83), "vinka.ia", font=F[40], fill=NAVY)
    d.text((W - 70 - d.textlength(f"{n}/{total}", font=F[34]), 88), f"{n}/{total}", font=F[34], fill=GRAY)
    return img, d


def texto(d, txt, f, x, y, cor, larg=W - 160, centro=False):
    for ln in wrap_px(d, txt, f, larg):
        xx = (W - d.textlength(ln, font=f)) / 2 if centro else x
        d.text((xx, y), ln, font=f, fill=cor)
        y += int(f.size * 1.25)
    return y


def slide(s, n, total):
    img, d = base(n, total)
    y = 230
    if s.get("tag"):
        tw = d.textlength(s["tag"], font=F[40])
        d.rounded_rectangle([80, y, 80 + tw + 60, y + 72], 36, fill=BLUE)
        d.text((110, y + 10), s["tag"], font=F[40], fill=WHITE)
        y += 120
    if s["tipo"] == "capa":
        y = texto(d, s["titulo"], F[88], 80, 330, NAVY) + 30
        if s.get("texto"):
            y = texto(d, s["texto"], FR[46], 80, y, GRAY) + 40
        icone(d, s.get("icone", "chat"), 220, H - 220, 115, 1.0)
        d.rounded_rectangle([W - 420, H - 200, W - 80, H - 110], 45, fill=NAVY)
        d.text((W - 380, H - 182), "Arraste", font=F[46], fill=WHITE)
        d.polygon([(W - 175, H - 172), (W - 130, H - 155), (W - 175, H - 138)], fill=CYAN)  # seta (fonte não tem →)
        return img
    if s["tipo"] == "cta":
        lg = LOGO.resize((360, 360))
        img.paste(lg, ((W - 360) // 2, 170), lg)
        y = texto(d, s["titulo"], F[64], 0, 580, NAVY, centro=True) + 40
        d.rounded_rectangle([110, y, W - 110, y + 140], 70, fill=WHITE, outline=NAVY, width=5)
        d.text((170, y + 38), "AUTOMAÇÃO", font=F[58], fill=NAVY)
        bw = d.textlength("Enviar", font=F[40]) + 70
        d.rounded_rectangle([W - 130 - bw, y + 22, W - 130, y + 118], 48, fill=BLUE)
        d.text((W - 130 - bw + 35, y + 45), "Enviar", font=F[40], fill=WHITE)
        y += 190
        texto(d, s.get("texto", ""), F[46], 0, y, GRAY, centro=True)
        return img
    if s["tipo"] == "sinal":  # um sinal por slide, com caixinha para o leitor marcar
        icone(d, s["icone"], 150, y + 70, 70, 1.0)
        num = s["num"]
        d.text((W - 80 - d.textlength(num, font=F[88]), y + 10), num, font=F[88], fill=(215, 226, 250))
        y = texto(d, s["titulo"], F[64], 80, y + 175, NAVY) + 35
        linhas = wrap_px(d, s["exemplo"], FR[46], W - 260)
        h = 110 + len(linhas) * 58
        d.rounded_rectangle([80, y, W - 80, y + h], 32, fill=(232, 240, 255))
        d.text((120, y + 28), "Exemplo", font=F[40], fill=BLUE)
        texto(d, s["exemplo"], FR[46], 120, y + 88, NAVY, larg=W - 260)
        y = y + h + 40  # logo abaixo do exemplo, para nunca sobrepor
        assert y + 190 < H - 20, "conteúdo do sinal não cabe no slide"
        d.rounded_rectangle([80, y, W - 80, y + 130], 40, fill=WHITE, outline=NAVY, width=5)
        d.rounded_rectangle([120, y + 33, 184, y + 97], 12, outline=BLUE, width=7)
        d.text((215, y + 38), "Acontece no seu negócio?", font=F[46], fill=NAVY)
        texto(d, "Se sim, conte +1 e arraste", FR[40], 0, y + 145, GRAY, centro=True)
        return img
    if s["tipo"] == "resultado":
        y = texto(d, s["titulo"], F[64], 80, y, NAVY) + 50
        for i, (faixa, txt) in enumerate(s["itens"]):
            cor = lerp(CYAN, BLUE, i / max(1, len(s["itens"]) - 1))
            linhas = wrap_px(d, txt, F[46], W - 420)
            h = max(160, 60 + len(linhas) * 58)
            d.rounded_rectangle([80, y, W - 80, y + h], 32, fill=WHITE, outline=cor, width=5)
            d.rounded_rectangle([110, y + h / 2 - 50, 290, y + h / 2 + 50], 50, fill=cor)
            d.text((200 - d.textlength(faixa, font=F[52]) / 2, y + h / 2 - 36), faixa, font=F[52], fill=WHITE)
            ty = y + (h - len(linhas) * 58) / 2 - 4
            for ln in linhas:
                d.text((330, ty), ln, font=F[46], fill=NAVY)
                ty += 58
            y += h + 30
        return img
    y = texto(d, s["titulo"], F[64], 80, y, NAVY) + 40
    if s.get("texto"):
        y = texto(d, s["texto"], FR[46], 80, y, GRAY) + 30
    itens = s.get("itens", [])
    for i, (ic, txt) in enumerate(itens):
        linhas = wrap_px(d, txt, F[46], W - 360)
        h = max(130, 50 + len(linhas) * 58)
        cor = lerp(BLUE, CYAN, i / max(1, len(itens) - 1))
        d.rounded_rectangle([80, y, W - 80, y + h], 32, fill=WHITE, outline=cor, width=5)
        if s["tipo"] == "passos":
            d.ellipse([110, y + h / 2 - 45, 200, y + h / 2 + 45], fill=cor)
            num = str(i + 1)
            d.text((155 - d.textlength(num, font=F[52]) / 2, y + h / 2 - 34), num, font=F[52], fill=WHITE)
        else:
            icone(d, ic, 155, int(y + h / 2), 45, 1.0)
        ty = y + (h - len(linhas) * 58) / 2 - 4
        for ln in linhas:
            d.text((240, ty), ln, font=F[46], fill=NAVY)
            ty += 58
        y += h + 26
    if s.get("rodape"):
        texto(d, s["rodape"], FR[40], 80, y + 6, GRAY)
    return img


def main(roteiro, pasta):
    slides = json.load(open(roteiro, encoding="utf-8"))
    os.makedirs(pasta, exist_ok=True)
    for n, s in enumerate(slides, 1):
        slide(s, n, len(slides)).save(os.path.join(pasta, f"{n:02d}.jpg"), quality=92)


if __name__ == "__main__":
    main(*sys.argv[1:3])
