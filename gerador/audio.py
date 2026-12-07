"""Narração (Piper faber, pt-BR nativo; Kokoro opcional) e trilha de fundo gerada por código (sem direitos autorais)."""
import os, subprocess
import numpy as np
import soundfile as sf

SR = 24000
AQUI = os.path.dirname(os.path.abspath(__file__))
MODELO = os.path.join(AQUI, "modelo")
URLS = {
    "kokoro.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}
_k = None


def kokoro():
    global _k
    if _k is None:
        from kokoro_onnx import Kokoro
        os.makedirs(MODELO, exist_ok=True)
        for nome, url in URLS.items():
            p = os.path.join(MODELO, nome)
            if not os.path.exists(p):
                subprocess.run(["curl", "-sL", "--fail", "-o", p + ".tmp", url], check=True)
                os.replace(p + ".tmp", p)
        _k = Kokoro(os.path.join(MODELO, "kokoro.onnx"), os.path.join(MODELO, "voices.bin"))
    return _k


PIPER_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-pt_BR-{voz}.tar.bz2"
_p = {}


def piper(voz):
    """Voz nativa pt-BR (Piper via sherpa-onnx 1.12; a 2.x não traz o espeak e falha)."""
    if voz not in _p:
        import sherpa_onnx
        d = os.path.join(MODELO, "vits-piper-pt_BR-" + voz)
        if not os.path.isdir(d):
            os.makedirs(MODELO, exist_ok=True)
            tar = d + ".tar.bz2"
            subprocess.run(["curl", "-sL", "--fail", "-o", tar, PIPER_URL.format(voz=voz)], check=True)
            subprocess.run(["tar", "xjf", tar, "-C", MODELO], check=True)
            os.remove(tar)
        _p[voz] = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=f"{d}/pt_BR-{voz}.onnx", tokens=f"{d}/tokens.txt",
                                                       data_dir=f"{d}/espeak-ng-data"), num_threads=4)))
    return _p[voz]


MISTURAS = {"dora-bella": {"pf_dora": 0.6, "af_bella": 0.4}}  # voz feminina escolhida para a vinka


def narrar(texto, voz="dora-bella", velocidade=0.95):
    if voz in MISTURAS or voz.startswith(("pm_", "pf_")):  # Kokoro (voz pura ou mistura de estilos)
        estilo = sum(p * kokoro().get_voice_style(v) for v, p in MISTURAS[voz].items()) if voz in MISTURAS else voz
        a, sr = kokoro().create(texto, voice=estilo, speed=velocidade, lang="pt-br")
        assert sr == SR
        return a.astype(np.float32)
    import scipy.signal as ss
    g = piper(voz).generate(texto, sid=0, speed=velocidade)
    assert g.sample_rate == 22050 and len(g.samples), "Piper não gerou áudio"
    return ss.resample_poly(np.asarray(g.samples, np.float32), 160, 147).astype(np.float32)  # 22050 -> 24000


def trilha(segundos, bpm=92, seed=0):
    """Lo-fi suave: acordes Am-F-C-G, baixo, kick e chimbal leves."""
    rng = np.random.default_rng(seed)
    n = int(segundos * SR)
    t = np.arange(n) / SR
    out = np.zeros(n, np.float32)
    beat = 60 / bpm
    bar = 4 * beat
    acordes = [[220.0, 261.63, 329.63], [174.61, 220.0, 261.63], [261.63, 329.63, 392.0], [196.0, 246.94, 293.66]]
    for i in range(int(segundos / bar) + 1):
        s = int(i * bar * SR)
        e = min(n, int((i + 1) * bar * SR))
        if s >= n:
            break
        tt = t[s:e] - t[s]
        env = np.minimum(1, tt / 0.4) * np.exp(-tt * 0.35)
        ac = acordes[i % 4]
        for f in ac:
            out[s:e] += 0.06 * env * (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt))
        out[s:e] += 0.10 * env * np.sin(2 * np.pi * ac[0] / 2 * tt)  # baixo
    for j in range(int(segundos / beat) + 1):
        s = int(j * beat * SR)
        if s >= n:
            break
        L = min(int(0.25 * SR), n - s)
        tt = np.arange(L) / SR
        if j % 2 == 0:  # kick
            out[s:s + L] += 0.25 * np.exp(-tt * 18) * np.sin(2 * np.pi * (55 + 60 * np.exp(-tt * 30)) * tt)
        h = int(beat / 2 * SR) + s  # chimbal no contratempo
        if h < n:
            Lh = min(int(0.05 * SR), n - h)
            out[h:h + Lh] += 0.03 * rng.standard_normal(Lh) * np.exp(-np.arange(Lh) / SR * 80)
    fade = int(1.0 * SR)
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out / max(1e-6, np.abs(out).max()) * 0.9


def mixar(falas, duracoes, saida_wav, vol_trilha=0.16):
    """falas: lista de arrays (uma por cena), começando 0.3s após o início da cena."""
    total = int(sum(duracoes) * SR)
    voz = np.zeros(total, np.float32)
    pos = 0
    for f, d in zip(falas, duracoes):
        ini = pos + int(0.3 * SR)
        voz[ini:ini + len(f)] += f[: max(0, total - ini)]
        pos += int(d * SR)
    voz = voz / max(1e-6, np.abs(voz).max()) * 0.95
    mix = voz + vol_trilha * trilha(sum(duracoes))[:total]
    sf.write(saida_wav, np.clip(mix, -1, 1), SR)


def grave(a, pitch=0.93):
    """Voz um pouco mais grave sem mudar a duração (rubberband, formantes preservados)."""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        i, o = os.path.join(d, "i.wav"), os.path.join(d, "o.wav")
        sf.write(i, a, SR)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", i, "-af",
                        f"rubberband=pitch={pitch}:formant=preserved", "-ar", str(SR), o], check=True)
        b, _ = sf.read(o, dtype="float32")
    return b[:len(a)] if len(b) >= len(a) else np.pad(b, (0, len(a) - len(b)))
