"""Gera um Reel 1080x1920 da vinka.ia: cenas com texto animado (slide + fade), uma mp4 por cena, concat no fim.
Uso: python3 reel.py roteiro.json saida.mp4
roteiro.json: lista de cenas {"say", "tag", "title", "body", "items": [...], "logo": "intro"|"outro", "secs"}
"""
import json, subprocess, sys, os
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
BOLD = "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"
REG = "/usr/share/fonts/truetype/google-fonts/Poppins-Regular.ttf"
if not os.path.exists(REG):
    REG = BOLD
# identidade vinka (marca/logo.png): azul-marinho + degradê azul -> ciano, fundo branco
NAVY, BLUE, CYAN = (1, 25, 81), (20, 90, 240), (0, 191, 253)
GRAY, WHITE = (70, 84, 120), (255, 255, 255)
LOGO = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "marca", "logo.png")).convert("RGBA")


def lerp(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def background():
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    for y in range(H):  # leve azulado embaixo
        d.line([(0, y), (W, y)], fill=lerp(WHITE, (232, 240, 255), y / H))
    for x in range(W):  # faixa degradê no rodapé
        d.line([(x, H - 14), (x, H)], fill=lerp(BLUE, CYAN, x / W))
    return img


BASE = background()


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def wrap_px(d, text, font, maxw):
    lines, cur = [], ""
    for w in text.split():
        nxt = (cur + " " + w).strip()
        if cur and d.textlength(nxt, font=font) > maxw:
            lines.append(cur)
            cur = w
        else:
            cur = nxt
    return lines + [cur]


def paste_logo(img, size, cy, a, small=False):
    lg = LOGO.resize((size, size))
    if a < 1:
        lg.putalpha(lg.getchannel("A").point(lambda v: int(v * a)))
    img.paste(lg, ((W - size) // 2, cy - size // 2), lg)


def frame(scene, t, n, total):
    img = BASE.copy()
    d = ImageDraw.Draw(img, "RGBA")

    if scene.get("logo") == "intro":  # logo cresce e aparece
        a = ease(t / 0.9)
        paste_logo(img, int(560 + 160 * a), H // 2 - 40, a)
        return img

    # progresso + marca no topo
    d.rounded_rectangle([80, 120, W - 80, 130], 5, fill=NAVY + (25,))
    x2 = 80 + int((W - 160) * (n + 1) / total)
    for x in range(80, x2):
        d.line([(x, 120), (x, 130)], fill=lerp(BLUE, CYAN, (x - 80) / (W - 160)))
    small = LOGO.resize((110, 110))
    img.paste(small, (68, 150), small)
    d.text((180, 182), "vinka.ia", font=ImageFont.truetype(BOLD, 40), fill=NAVY)

    def block(text, font, color, y, delay, center=False):
        a = ease((t - delay) / 0.5)
        off = int((1 - a) * 80)
        lines = wrap_px(d, text, font, W - 160)
        for i, ln in enumerate(lines):
            x = (W - d.textlength(ln, font=font)) // 2 if center else 80
            d.text((x, y + off + i * int(font.size * 1.25)), ln, font=font, fill=color + (int(255 * a),))
        return y + len(lines) * int(font.size * 1.25)

    if scene.get("logo") == "outro":
        a = ease(t / 0.6)
        paste_logo(img, 620, 700, a)
        y = 1080
        y = block(scene.get("title", ""), ImageFont.truetype(BOLD, 64), NAVY, y, 0.3, center=True) + 50
        if scene.get("body"):
            f = ImageFont.truetype(BOLD, 52)
            a2 = ease((t - 0.8) / 0.5)
            tw = d.textlength(scene["body"], font=f)
            x0 = (W - tw - 80) // 2
            d.rounded_rectangle([x0, y, x0 + tw + 80, y + 100], 50, fill=BLUE + (int(255 * a2),))
            d.text((x0 + 40, y + 18), scene["body"], font=f, fill=WHITE + (int(255 * a2),))
        return img

    y = 560
    if scene.get("tag"):
        f = ImageFont.truetype(BOLD, 44)
        a = ease(t / 0.4)
        tw = d.textlength(scene["tag"], font=f)
        d.rounded_rectangle([80, y, 80 + tw + 60, y + 80], 40, fill=BLUE + (int(255 * a),))
        d.text((110, y + 10), scene["tag"], font=f, fill=WHITE + (int(255 * a),))
        y += 130
    y = block(scene["title"], ImageFont.truetype(BOLD, 88), NAVY, y, 0.15) + 40
    if scene.get("body"):
        y = block(scene["body"], ImageFont.truetype(REG, 52), GRAY, y, 0.45) + 40
    items = scene.get("items", [])
    step = (scene.get("secs", 4) - 1.2) / max(1, len(items))  # um item por vez, no ritmo da fala
    fi = ImageFont.truetype(BOLD, 50)
    for i, it in enumerate(items):
        a = ease((t - 0.5 - i * step) / 0.4)
        if a <= 0:
            break
        off = int((1 - a) * 60)
        d.ellipse([80 + off, y + 14, 112 + off, y + 46], fill=lerp(BLUE, CYAN, i / max(1, len(items) - 1)) + (int(255 * a),))
        lines = wrap_px(d, it, fi, W - 240)
        for j, ln in enumerate(lines):
            d.text((140 + off, y + j * 64), ln, font=fi, fill=NAVY + (int(255 * a),))
        y += len(lines) * 64 + 36
    return img


def render_scene(scene, n, total, out):
    secs = scene.get("secs", 4)
    frames = int(secs * FPS)
    tmp = out + ".tmp.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-vf", f"fade=in:d=0.25:c=white,fade=out:st={secs - 0.3}:d=0.3:c=white",
                          "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p", tmp],
                         stdin=subprocess.PIPE)
    for i in range(frames):
        p.stdin.write(frame(scene, i / FPS, n, total).tobytes())
    p.stdin.close()
    assert p.wait() == 0, "ffmpeg falhou"
    os.replace(tmp, out)


def main(script, out):
    import audio
    scenes = json.load(open(script, encoding="utf-8"))
    work = os.path.splitext(out)[0] + "_cenas"
    os.makedirs(work, exist_ok=True)
    falas = []
    for s in scenes:  # cena dura o tempo da fala + respiro
        f = audio.narrar(s["say"]) if s.get("say") else audio.np.zeros(0, audio.np.float32)
        falas.append(f)
        s["secs"] = round(max(s.get("secs", 3), len(f) / audio.SR + 0.8), 2)
    wav = os.path.join(work, "audio.wav")
    audio.mixar(falas, [s["secs"] for s in scenes], wav)
    parts = []
    for n, s in enumerate(scenes):
        f = os.path.join(work, f"{n:02d}.mp4")
        render_scene(s, n, len(scenes), f)
        parts.append(f)
    lst = os.path.join(work, "lista.txt")
    open(lst, "w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k",
                    "-ar", "44100", "-ac", "2", "-shortest", "-movflags", "+faststart", out], check=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
