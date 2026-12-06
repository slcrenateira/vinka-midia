"""Gera um Reel 1080x1920 da vinka.ia: cenas com texto animado (slide + fade), uma mp4 por cena, concat no fim.
Uso: python3 reel.py roteiro.json saida.mp4
roteiro.json: [{"tag": "...", "title": "...", "body": "...", "secs": 4}, ...]  (última cena = CTA)
"""
import json, subprocess, sys, os, textwrap
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
BOLD = "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"
REG = "/usr/share/fonts/truetype/google-fonts/Poppins-Regular.ttf"
if not os.path.exists(REG):
    REG = BOLD
BG1, BG2 = (12, 14, 32), (40, 22, 90)
ACCENT = (124, 92, 255)
WHITE, SOFT = (255, 255, 255), (200, 200, 225)


def gradient():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(BG1, BG2)))
    return img


BASE = gradient()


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


def frame(scene, t, n, total):
    img = BASE.copy()
    d = ImageDraw.Draw(img, "RGBA")
    # progresso no topo
    d.rounded_rectangle([80, 120, W - 80, 132], 6, fill=(255, 255, 255, 40))
    d.rounded_rectangle([80, 120, 80 + int((W - 160) * (n + 1) / total), 132], 6, fill=ACCENT)
    d.text((80, 170), "@vinka.ia", font=ImageFont.truetype(BOLD, 40), fill=SOFT)

    def block(text, font, color, y, delay, wrap):
        a = ease((t - delay) / 0.5)
        off = int((1 - a) * 80)
        lines = wrap_px(d, text, font, W - 160)
        for i, ln in enumerate(lines):
            d.text((80, y + off + i * int(font.size * 1.25)), ln, font=font,
                   fill=color + (int(255 * a),))
        return y + len(lines) * int(font.size * 1.25)

    y = 620
    if scene.get("tag"):
        f = ImageFont.truetype(BOLD, 44)
        a = ease(t / 0.4)
        tw = d.textlength(scene["tag"], font=f)
        d.rounded_rectangle([80, y, 80 + tw + 60, y + 80], 40, fill=ACCENT[:3] + (int(255 * a),))
        d.text((110, y + 10), scene["tag"], font=f, fill=WHITE + (int(255 * a),))
        y += 130
    y = block(scene["title"], ImageFont.truetype(BOLD, 92), WHITE, y, 0.15, 18) + 40
    if scene.get("body"):
        block(scene["body"], ImageFont.truetype(REG, 54), SOFT, y, 0.45, 32)
    return img


def render_scene(scene, n, total, out):
    secs = scene.get("secs", 4)
    frames = int(secs * FPS)
    tmp = out + ".tmp.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-vf", f"fade=in:d=0.25,fade=out:st={secs - 0.3}:d=0.3",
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
