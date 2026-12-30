"""CasaLub - Rob Run icin nisangah, ekran araclari ve Windows ayarlari.

Windows 10/11, Python 3.11+.  Kurulum:  python -m pip install pywebview pillow

Oyuna kod sokmaz; oyun bellegini okumaz, oyun dosyalarini degistirmez.
"""
import atexit
import base64
import csv
import ctypes
import io
import json
import math
import os
import queue
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zlib
from ctypes import byref, c_void_p
from pathlib import Path

APP_ADI = "CasaLub"
SURUM = "3.0"
# Topluluk configleri bu GitHub deposundan okunur. Ornek: "kullaniciadi/CasaLub"
GITHUB_DEPO = "Merttas11/CasaLub"

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "--simge":
    # EXE_yap.bat icin: gomulu simgeyi dosyaya yazar
    hedef = sys.argv[2] if len(sys.argv) > 2 else "CasaLub.ico"

    def _simge_yaz():
        Path(hedef).write_bytes(base64.b64decode(IKON_ICO))  # noqa: F821
else:
    _simge_yaz = None

if sys.platform != "win32":
    sys.exit("Bu uygulama yalnızca Windows'ta çalışır.")

import winreg  # noqa: E402

try:
    import webview
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
except ImportError:
    if _simge_yaz is None:
        ctypes.windll.user32.MessageBoxW(
            None, "Önce cmd'ye şunu yaz:\n\npython -m pip install pywebview pillow",
            "CasaLub: eksik paket", 0x10)
        sys.exit(1)

KLASOR = Path(os.environ.get("APPDATA", str(Path.home()))) / "OyunAraci"
AYAR_DOSYASI = KLASOR / "ayar.json"
YEDEK_DOSYASI = KLASOR / "yedek.json"
ROBRUN_APPID = "4262460"

DWORD, LONG, WORD = ctypes.c_uint32, ctypes.c_int32, ctypes.c_uint16


# =====================================================================
# Dosya yardimcilari
# =====================================================================
def json_oku(yol, varsayilan):
    try:
        return json.loads(Path(yol).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return varsayilan


def json_yaz(yol, veri):
    """Yarim kalan yazmada eski dosya bozulmasin diye once gecici dosyaya yazar."""
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_suffix(".tmp")
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(gecici, yol)


# =====================================================================
# Windows API
# =====================================================================
class NOKTA(ctypes.Structure):
    _fields_ = [("x", LONG), ("y", LONG)]


class BOYUT(ctypes.Structure):
    _fields_ = [("cx", LONG), ("cy", LONG)]


class DIKDORTGEN(ctypes.Structure):
    _fields_ = [("left", LONG), ("top", LONG), ("right", LONG), ("bottom", LONG)]


class MESAJ(ctypes.Structure):
    _fields_ = [("hwnd", c_void_p), ("message", ctypes.c_uint), ("wParam", c_void_p),
                ("lParam", c_void_p), ("time", DWORD), ("pt", NOKTA)]


class BLEND(ctypes.Structure):
    _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte),
                ("alpha", ctypes.c_ubyte), ("format", ctypes.c_ubyte)]


class BMPBILGI(ctypes.Structure):
    _fields_ = [("boyut", DWORD), ("en", LONG), ("boy", LONG), ("duzlem", WORD), ("bit", WORD),
                ("sikisma", DWORD), ("veri", DWORD), ("xppm", LONG), ("yppm", LONG),
                ("renk", DWORD), ("onemli", DWORD)]


class DEVMODE(ctypes.Structure):
    _fields_ = [("dmDeviceName", WORD * 32), ("dmSpecVersion", WORD),
                ("dmDriverVersion", WORD), ("dmSize", WORD), ("dmDriverExtra", WORD),
                ("dmFields", DWORD), ("dmPositionX", LONG), ("dmPositionY", LONG),
                ("dmDisplayOrientation", DWORD), ("dmDisplayFixedOutput", DWORD),
                ("dmColor", ctypes.c_int16), ("dmDuplex", ctypes.c_int16),
                ("dmYResolution", ctypes.c_int16), ("dmTTOption", ctypes.c_int16),
                ("dmCollate", ctypes.c_int16), ("dmFormName", WORD * 32),
                ("dmLogPixels", WORD), ("dmBitsPerPel", DWORD), ("dmPelsWidth", DWORD),
                ("dmPelsHeight", DWORD), ("dmDisplayFlags", DWORD),
                ("dmDisplayFrequency", DWORD), ("dmICMMethod", DWORD), ("dmICMIntent", DWORD),
                ("dmMediaType", DWORD), ("dmDitherType", DWORD), ("dmReserved1", DWORD),
                ("dmReserved2", DWORD), ("dmPanningWidth", DWORD), ("dmPanningHeight", DWORD)]


class Api32:
    """user32 / gdi32 / shell32 / kernel32, tip tanimlariyla."""

    def __init__(self):
        self.u = ctypes.WinDLL("user32")
        self.g = ctypes.WinDLL("gdi32")
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.s = ctypes.WinDLL("shell32")
        V, I, D, W = c_void_p, ctypes.c_int, DWORD, ctypes.c_wchar_p
        u, g = self.u, self.g
        for dll, ad, sonuc, girdi in (
                (u, "CreateWindowExW", V, [D, W, W, D, I, I, I, I, V, V, V, V]),
                (u, "DestroyWindow", I, [V]), (u, "ShowWindow", I, [V, I]),
                (u, "SetWindowPos", I, [V, V, I, I, I, I, ctypes.c_uint]),
                (u, "GetDC", V, [V]), (u, "ReleaseDC", I, [V, V]),
                (u, "UpdateLayeredWindow", I, [V, V, V, V, V, V, D, V, D]),
                (u, "PeekMessageW", I, [V, V, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint]),
                (u, "TranslateMessage", I, [V]), (u, "DispatchMessageW", V, [V]),
                (u, "GetForegroundWindow", V, []), (u, "SetForegroundWindow", I, [V]),
                (u, "FindWindowW", V, [W, W]), (u, "FindWindowExW", V, [V, V, W, W]),
                (u, "IsWindowVisible", I, [V]), (u, "IsIconic", I, [V]),
                (u, "GetWindowTextW", I, [V, W, I]),
                (u, "GetClientRect", I, [V, V]), (u, "ClientToScreen", I, [V, V]),
                (u, "GetSystemMetrics", I, [I]), (u, "GetAsyncKeyState", ctypes.c_short, [I]),
                (u, "EnumDisplaySettingsW", I, [W, D, V]),
                (u, "ChangeDisplaySettingsExW", LONG, [W, V, V, D, V]),
                (u, "MessageBoxW", I, [V, W, W, ctypes.c_uint]),
                (g, "CreateCompatibleDC", V, [V]), (g, "DeleteDC", I, [V]),
                (g, "CreateDIBSection", V, [V, V, ctypes.c_uint, V, V, D]),
                (g, "SelectObject", V, [V, V]), (g, "DeleteObject", I, [V]),
                (g, "GetDeviceGammaRamp", I, [V, V]), (g, "SetDeviceGammaRamp", I, [V, V])):
            f = getattr(dll, ad)
            f.restype, f.argtypes = sonuc, girdi


_API = None


def api32():
    global _API
    if _API is None:
        _API = Api32()
    return _API


def dpi_farkinda():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        pass


class Katman:
    """Tiklamayi geciren, her pikseli ayri saydam olan en ustteki pencere."""

    def __init__(self):
        a = api32()
        self.u, self.g = a.u, a.g
        # katmanli | tiklama gecirgen | en ustte | gorev cubugunda yok | odak almaz
        stil = 0x80000 | 0x20 | 0x8 | 0x80 | 0x08000000
        self.hwnd = self.u.CreateWindowExW(stil, "STATIC", None, 0x80000000,
                                           0, 0, 1, 1, None, None, None, None)

    def ciz(self, resim, x, y, opaklik=100):
        en, boy = resim.size
        r, g, b, a = resim.split()
        r, g, b = (ImageChops.multiply(k, a) for k in (r, g, b))  # on-carpilmis BGRA
        veri = Image.merge("RGBA", (b, g, r, a)).tobytes()
        ekran = self.u.GetDC(None)
        dc = self.g.CreateCompatibleDC(ekran)
        bilgi = BMPBILGI(ctypes.sizeof(BMPBILGI), en, -boy, 1, 32)
        bitler = c_void_p()
        bmp = self.g.CreateDIBSection(dc, byref(bilgi), 0, byref(bitler), None, 0)
        if bmp:
            eski = self.g.SelectObject(dc, bmp)
            ctypes.memmove(bitler, veri, len(veri))
            yer, olcu, sifir = NOKTA(int(x), int(y)), BOYUT(en, boy), NOKTA(0, 0)
            karisim = BLEND(0, 0, int(255 * opaklik / 100), 1)
            self.u.UpdateLayeredWindow(self.hwnd, ekran, byref(yer), byref(olcu), dc,
                                       byref(sifir), 0, byref(karisim), 2)
            self.g.SelectObject(dc, eski)
            self.g.DeleteObject(bmp)
        self.g.DeleteDC(dc)
        self.u.ReleaseDC(None, ekran)

    def goster(self, acik):
        self.u.ShowWindow(self.hwnd, 8 if acik else 0)

    def ustte_tut(self):
        self.u.SetWindowPos(self.hwnd, c_void_p(-1), 0, 0, 0, 0, 0x13)

    def sil(self):
        self.u.DestroyWindow(self.hwnd)


# =====================================================================
# Nisangah: veri dogrulama ve cizim
# =====================================================================
STILLER = ["Artı", "T", "X", "Nokta", "Daire", "Halka", "Kare", "Elmas", "Üçgen", "Ok",
           "Parantez", "Köşe", "Kalp", "Yıldız", "Kar", "Çam", "Piksel", "Resim"]
NISAN_VARSAYILAN = {"stil": "Artı", "renk": "#00ff66", "uzunluk": 10, "kalinlik": 2,
                    "bosluk": 4, "nokta": 0, "cerceve": 1, "cerceve_renk": "#000000",
                    "opaklik": 100, "neon": 0, "neon_renk": "", "donus": 0, "x": 0, "y": 0,
                    "piksel": None, "resim": None}
NISAN_SINIR = {"uzunluk": (1, 80), "kalinlik": (1, 15), "bosluk": (0, 40), "nokta": (0, 12),
               "cerceve": (0, 4), "opaklik": (10, 100), "neon": (0, 100), "donus": (0, 359),
               "x": (-300, 300), "y": (-300, 300)}
RENK_KODU = re.compile(r"#[0-9a-fA-F]{6}")
RESIM_EN_BUYUK = 128


def sayi(deger, alt, ust, yoksa):
    try:
        return max(alt, min(ust, int(round(float(deger)))))
    except (TypeError, ValueError, OverflowError):
        return yoksa


def piksel_temizle(p):
    """{'n': 15, 'renkler': [...], 'veri': '0012...'}  0 = bos, 1.. = renk sirasi."""
    if not isinstance(p, dict):
        return None
    n = sayi(p.get("n"), 5, 31, 0)
    renkler = p.get("renkler")
    veri = p.get("veri")
    if not (n and isinstance(renkler, list) and 1 <= len(renkler) <= 9
            and all(isinstance(r, str) and RENK_KODU.fullmatch(r) for r in renkler)
            and isinstance(veri, str) and len(veri) == n * n
            and all(h.isdigit() and int(h) <= len(renkler) for h in veri)):
        return None
    return {"n": n, "renkler": renkler, "veri": veri}


def resim_coz(b64):
    """Guvenli PNG cozme: boyut ve piksel siniri."""
    if not isinstance(b64, str) or len(b64) > 60000:
        return None
    try:
        r = Image.open(io.BytesIO(base64.b64decode(b64, validate=True)))
        if r.format != "PNG" or max(r.size) > RESIM_EN_BUYUK:
            return None
        return r.convert("RGBA")
    except Exception:
        return None


def resim_kodla(resim):
    """Yuklenen resmi en fazla 128 px PNG'ye cevirir."""
    resim = resim.convert("RGBA")
    if max(resim.size) > RESIM_EN_BUYUK:
        resim.thumbnail((RESIM_EN_BUYUK, RESIM_EN_BUYUK), Image.Resampling.LANCZOS)
    for _ in range(4):
        b = io.BytesIO()
        resim.save(b, "PNG", optimize=True)
        kod = base64.b64encode(b.getvalue()).decode()
        if len(kod) <= 60000:
            return kod
        resim.thumbnail((resim.width * 3 // 4, resim.height * 3 // 4))
    raise ValueError("Resim çok karmaşık.")


def temizle_nisan(veri, taban=None):
    """Disaridan gelen (kod, topluluk, arayuz) veriyi guvenli hale getirir."""
    a = dict(taban or NISAN_VARSAYILAN)
    if not isinstance(veri, dict):
        return a
    for ad, (alt, ust) in NISAN_SINIR.items():
        if ad in veri:
            a[ad] = sayi(veri[ad], alt, ust, a[ad])
    if veri.get("stil") in STILLER:
        a["stil"] = veri["stil"]
    for ad in ("renk", "cerceve_renk"):
        if isinstance(veri.get(ad), str) and RENK_KODU.fullmatch(veri[ad]):
            a[ad] = veri[ad]
    nr = veri.get("neon_renk")
    if nr == "" or (isinstance(nr, str) and RENK_KODU.fullmatch(nr)):
        a["neon_renk"] = nr
    if "piksel" in veri:
        a["piksel"] = piksel_temizle(veri["piksel"])
    if "resim" in veri:
        a["resim"] = veri["resim"] if resim_coz(veri["resim"]) else None
    if (a["stil"] == "Piksel" and not a["piksel"]) or (a["stil"] == "Resim" and not a["resim"]):
        a["stil"] = "Artı"
    return a


def nisan_resmi(a, yatay_olcek=1.0):
    """Ortasi tam resmin ortasi olan RGBA resim.

    Tek kalinlikta merkez bir pikselin ortasi, cift kalinlikta iki pikselin arasidir;
    boylece dort kol birebir esit olur.
    """
    u, k, g, o = a["uzunluk"], a["kalinlik"], a["bosluk"], a["cerceve"]
    stil, renk, neon = a["stil"], a["renk"], a["neon"] / 100
    h = k / 2
    ozel = None
    if stil == "Piksel":
        p = a["piksel"]
        yari = p["n"] * k / 2
    elif stil == "Resim":
        ozel = resim_coz(a["resim"])
        olcek = u / 10
        ozel = ozel.resize((max(1, round(ozel.width * olcek)), max(1, round(ozel.height * olcek))),
                           Image.Resampling.LANCZOS)
        yari = max(ozel.size) / 2
    else:
        yari = g + u + k + a["nokta"]
    if a["donus"]:
        yari *= 1.42
    N = 2 * int(math.ceil(yari + o + 3 + (16 if neon else 0)))
    parite = 0 if stil in ("Piksel", "Resim") else (k % 2) / 2
    c = N / 2 - parite
    S = 4

    if stil == "Piksel":
        p = a["piksel"]
        ana_renkli = Image.new("RGBA", (N, N), (0, 0, 0, 0))
        d = ImageDraw.Draw(ana_renkli)
        kenar = p["n"] * k
        bas = (N - kenar) // 2
        for i, h_ in enumerate(p["veri"]):
            if h_ != "0":
                x, y = bas + (i % p["n"]) * k, bas + (i // p["n"]) * k
                d.rectangle([x, y, x + k - 1, y + k - 1], fill=p["renkler"][int(h_) - 1])
        if a["donus"]:
            ana_renkli = ana_renkli.rotate(-a["donus"], resample=Image.Resampling.BICUBIC)
        maske = ana_renkli.getchannel("A")
    elif stil == "Resim":
        ana_renkli = Image.new("RGBA", (N, N), (0, 0, 0, 0))
        ana_renkli.paste(ozel, ((N - ozel.width) // 2, (N - ozel.height) // 2))
        if a["donus"]:
            ana_renkli = ana_renkli.rotate(-a["donus"], resample=Image.Resampling.BICUBIC)
        maske = ana_renkli.getchannel("A")
    else:
        m = Image.new("L", (N * S, N * S), 0)
        d = ImageDraw.Draw(m)

        def kutu(x1, y1, x2, y2, deger=255):
            if x2 > x1 and y2 > y1:
                d.rectangle([round(x1 * S), round(y1 * S), round(x2 * S) - 1,
                             round(y2 * S) - 1], fill=deger)

        def daire(r, **kw):
            d.ellipse([round((c - r) * S), round((c - r) * S), round((c + r) * S) - 1,
                       round((c + r) * S) - 1], **kw)

        def cokgen(noktalar, deger=255):
            d.polygon([(x * S, y * S) for x, y in noktalar], fill=deger)

        def cizgi(noktalar):
            d.line([(x * S, y * S) for x, y in noktalar], fill=255, width=k * S, joint="curve")
            for x, y in (noktalar[0], noktalar[-1]):
                d.ellipse([(x - h) * S, (y - h) * S, (x + h) * S, (y + h) * S], fill=255)

        def halkali(noktalar):
            """Kapali sekli k kalinliginda cizer."""
            cizgi(list(noktalar) + [noktalar[0], noktalar[1]])

        if stil in ("Artı", "T", "Halka"):
            boy = u if stil != "Halka" else max(2, u // 2)
            ic = g if stil != "Halka" else g + u - boy // 2
            kutu(c - h - ic - boy, c - h, c - h - ic, c + h)
            kutu(c + h + ic, c - h, c + h + ic + boy, c + h)
            kutu(c - h, c + h + ic, c + h, c + h + ic + boy)
            if stil != "T":
                kutu(c - h, c - h - ic - boy, c + h, c - h - ic)
            if stil == "Halka":
                daire(g + u + h, outline=255, width=k * S)
        elif stil == "X":
            # tek kol cizilip aynalanir: dort kol birebir ayni olur
            kol = Image.new("L", m.size, 0)
            ImageDraw.Draw(kol).line([((c + g) * S, (c + g) * S),
                                      ((c + g + u) * S, (c + g + u) * S)], fill=255, width=k * S)
            merkez = round(c * S)
            parca = kol.crop((merkez, merkez, N * S, N * S))
            en = parca.width
            for yatay, dikey in ((0, 0), (1, 0), (0, 1), (1, 1)):
                p = parca.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if yatay else parca
                p = p.transpose(Image.Transpose.FLIP_TOP_BOTTOM) if dikey else p
                m.paste(255, (merkez - en if yatay else merkez,
                              merkez - en if dikey else merkez), p)
        elif stil == "Daire":
            daire(g + u + h, outline=255, width=k * S)
        elif stil == "Kare":
            r = g + u
            kutu(c - r - h, c - r - h, c + r + h, c + r + h)
            kutu(c - r + h, c - r + h, c + r - h, c + r - h, 0)
        elif stil == "Elmas":
            r = g + u
            for yari_c, deger in ((r + h * 1.414, 255), (max(0, r - h * 1.414), 0)):
                cokgen([(c, c - yari_c), (c + yari_c, c), (c, c + yari_c), (c - yari_c, c)],
                       deger)
        elif stil == "Üçgen":
            r = g + u
            halkali([(c, c - r), (c + r * 0.866, c + r / 2), (c - r * 0.866, c + r / 2)])
        elif stil == "Ok":
            cizgi([(c - u * 0.707, c + g + u * 0.707), (c, c + g),
                   (c + u * 0.707, c + g + u * 0.707)])
        elif stil == "Parantez":
            yan, yuk, uc = g + u * 0.6, u * 0.7, max(2, u * 0.3)
            for yon in (-1, 1):
                x = c + yon * yan
                cizgi([(x - yon * uc, c - yuk), (x, c - yuk), (x, c + yuk),
                       (x - yon * uc, c + yuk)])
        elif stil == "Köşe":
            r, kol_boy = g + u, max(2, u * 0.45)
            for sx in (-1, 1):
                for sy in (-1, 1):
                    x, y = c + sx * r, c + sy * r
                    cizgi([(x - sx * kol_boy, y), (x, y), (x, y - sy * kol_boy)])
        elif stil == "Kalp":
            r = (g + u) / 16
            halkali([(c + r * 16 * math.sin(t / 20) ** 3,
                      c - r * (13 * math.cos(t / 20) - 5 * math.cos(2 * t / 20)
                               - 2 * math.cos(3 * t / 20) - math.cos(4 * t / 20)) - r * 2)
                     for t in range(0, 126, 3)])
        elif stil == "Yıldız":
            r = g + u
            halkali([(c + (r if i % 2 == 0 else r * 0.45) * math.sin(i * math.pi / 5),
                      c - (r if i % 2 == 0 else r * 0.45) * math.cos(i * math.pi / 5))
                     for i in range(10)])
        elif stil == "Kar":
            for i in range(6):
                t = i * math.pi / 3
                dx, dy = math.sin(t), -math.cos(t)
                cizgi([(c + dx * g, c + dy * g), (c + dx * (g + u), c + dy * (g + u))])
                ox, oy = c + dx * (g + u * 0.55), c + dy * (g + u * 0.55)
                for yon in (-1, 1):
                    t2 = t + yon * math.pi / 4
                    cizgi([(ox, oy), (ox + math.sin(t2) * u * 0.3, oy - math.cos(t2) * u * 0.3)])
        elif stil == "Çam":
            r = g + u
            halkali([(c, c - r), (c + r * .45, c - r * .35), (c + r * .2, c - r * .35),
                     (c + r * .65, c + r * .2), (c + r * .35, c + r * .2),
                     (c + r * .85, c + r * .7), (c - r * .85, c + r * .7),
                     (c - r * .35, c + r * .2), (c - r * .65, c + r * .2),
                     (c - r * .2, c - r * .35), (c - r * .45, c - r * .35)])
            cizgi([(c, c + r * .7), (c, c + r)])

        n = a["nokta"] or (k if stil == "Nokta" else 0)
        if n:
            daire(n - (k % 2) / 2, fill=255)
        if a["donus"]:
            m = m.rotate(-a["donus"], resample=Image.Resampling.BICUBIC, center=(c * S, c * S))
        maske = m.resize((N, N), Image.Resampling.BOX)
        if stil == "Elmas" and not (k % 2 or a["donus"]):  # dort yani birebir ayni
            for yon in (Image.Transpose.FLIP_LEFT_RIGHT, Image.Transpose.FLIP_TOP_BOTTOM):
                maske = Image.blend(maske, maske.transpose(yon), 0.5)
        ana_renkli = Image.new("RGBA", (N, N), renk)
        ana_renkli.putalpha(maske)

    resim = Image.new("RGBA", (N, N), (0, 0, 0, 0))

    def boya(alfa, r):
        kat = Image.new("RGBA", (N, N), r)
        kat.putalpha(alfa)
        resim.alpha_composite(kat)

    cerceve = maske.filter(ImageFilter.MaxFilter(2 * o + 1)) if o else maske
    if neon:
        hale = maske.filter(ImageFilter.MaxFilter(7)).filter(
            ImageFilter.GaussianBlur(3 + 3 * neon))
        boya(hale.point(lambda v: min(255, int(v * 1.35 * neon))), a.get("neon_renk") or renk)
    if o:
        boya(cerceve, a["cerceve_renk"])
    resim.alpha_composite(ana_renkli)
    if yatay_olcek != 1.0:
        resim = resim.resize((max(2, round(N * yatay_olcek / 2) * 2), N),
                             Image.Resampling.LANCZOS)
    return resim


def png_adresi(resim):
    b = io.BytesIO()
    resim.save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


# ---------- hazir nisangahlar ----------
def _n(stil, renk="#00ff66", u=10, k=2, g=4, nokta=0, cerceve=1, neon=0, **ek):
    return dict(NISAN_VARSAYILAN, stil=stil, renk=renk, uzunluk=u, kalinlik=k, bosluk=g,
                nokta=nokta, cerceve=cerceve, neon=neon, **ek)


PIKSEL_SEKILLERI = {
    "Piksel Kalp": [".RR...RR.", "RRRR.RRRR", "RRWRRRRRR", "RRRRRRRRR", ".RRRRRRR.",
                    "..RRRRR..", "...RRR...", "....R....", "........."],
    "Piksel Yıldız": ["....Y....", "....Y....", "...YYY...", "YYYYYYYYY", ".YYYYYYY.",
                      "..YYYYY..", "..YY.YY..", ".YY...YY.", "........."],
    "Kar Tanesi": ["....W....", ".W..W..W.", "..W.W.W..", "...WCW...", "WWWC.CWWW",
                   "...WCW...", "..W.W.W..", ".W..W..W.", "....W...."],
    "Noel Ağacı": ["....Y....", "....G....", "...GGG...", "..GRGGG..", "...GGG...",
                   "..GGGYG..", ".GGRGGGG.", "....K....", "....K...."],
    "Hediye": ["..Y...Y..", "...Y.Y...", "RRRRYRRRR", "RRRRYRRRR", "YYYYYYYYY",
               "RRRRYRRRR", "RRRRYRRRR", "RRRRYRRRR", "........."],
    "Noel Şapkası": ["......WW.", "....RRWW.", "...RRRR..", "..RRRRRR.", "..RRRRRR.",
                     ".RRRRRRRR", "WWWWWWWWW", "WWWWWWWWW", "........."],
    "Şeker Baston": ["...RWR...", "..W...W..", "..R...R..", "......W..", "......R..",
                     "......W..", "......R..", "......W..", "........."],
    "Kardan Adam": ["...KKK...", "..KKKKK..", "...WWW...", "..WKWKW..", "...WOW...",
                    "..RRRRR..", ".WWWKWWW.", ".WWWKWWW.", "..WWWWW.."],
    "Taç": [".........", "Y...Y...Y", "YY.YYY.YY", "YYYYYYYYY", "YYRYCYRYY",
            "YYYYYYYYY", ".........", ".........", "........."],
    "Yıldırım": [".....YY..", "....YY...", "...YY....", "..YYYYY..", "....YY...",
                 "...YY....", "..YY.....", "..Y......", "........."],
    "Gülen Yüz": ["..YYYYY..", ".YYYYYYY.", "YYKYYYKYY", "YYKYYYKYY", "YYYYYYYYY",
                  "YKYYYYYKY", "YYKKKKKYY", ".YYYYYYY.", "..YYYYY.."],
    "Hayalet": ["..WWWWW..", ".WWWWWWW.", "WWKWWWKWW", "WWKWWWKWW", "WWWWWWWWW",
                "WWWWKWWWW", "WWWWWWWWW", "WWWWWWWWW", "W.WW.WW.W"],
    "Pati": [".PP...PP.", ".PP...PP.", "PP.....PP", "PP.PPP.PP", "..PPPPP..",
             ".PPPPPPP.", ".PPPPPPP.", "..PP.PP..", "........."],
    "Piksel Artı": ["....G....", "....G....", "....G....", ".........", "GGG.W.GGG",
                    ".........", "....G....", "....G....", "....G...."],
}
_HARF_RENK = {"R": "#ff3b4f", "G": "#23c552", "W": "#ffffff", "Y": "#ffd23f",
              "C": "#59e0ff", "K": "#1a1a1a", "O": "#ff8c1a", "P": "#ff6fb5"}


def piksel_yap(satirlar):
    renkler, veri = [], []
    for satir in satirlar:
        for h in satir:
            if h == ".":
                veri.append("0")
                continue
            r = _HARF_RENK[h]
            if r not in renkler:
                renkler.append(r)
            veri.append(str(renkler.index(r) + 1))
    return {"n": len(satirlar), "renkler": renkler, "veri": "".join(veri)}


def hazir_nisanlar():
    liste = []

    def ekle(kategori, ad, veri):
        liste.append({"id": f"h{len(liste)}", "kategori": kategori, "ad": ad, "veri": veri})

    for ad, renk, u, k, g, nokta in (
            ("Klasik Yeşil", "#00ff66", 8, 2, 3, 0), ("Klasik Camgöbeği", "#00ffff", 8, 2, 3, 0),
            ("Minik", "#00ff66", 4, 2, 2, 0), ("Mikro Beyaz", "#ffffff", 3, 1, 2, 0),
            ("İnce Sarı", "#ffee00", 9, 1, 4, 0), ("Kalın Kırmızı", "#ff2d3f", 9, 4, 4, 0),
            ("Blok", "#ffffff", 6, 6, 4, 0), ("Uzun", "#ffffff", 22, 2, 6, 0),
            ("Geniş Boşluk", "#00ff66", 8, 2, 10, 0), ("Bitişik", "#00ffff", 7, 2, 0, 0),
            ("Noktalı Sarı", "#ffee00", 7, 2, 4, 2), ("Noktalı Pembe", "#ff4fd8", 6, 2, 4, 2),
            ("Keskin Nişancı", "#ff2d3f", 40, 1, 3, 1), ("Rekabetçi", "#00ff66", 5, 2, 2, 0),
            ("Turuncu Alev", "#ff8a00", 9, 3, 3, 0), ("Mor Gece", "#a970ff", 9, 2, 4, 2),
            ("Buz Mavisi", "#9fe8ff", 10, 2, 3, 0), ("Lime", "#b6ff00", 6, 3, 3, 0),
            ("Siyah Beyaz", "#ffffff", 8, 3, 3, 0), ("Altın", "#ffcc33", 8, 2, 3, 2)):
        ekle("Klasik", ad, _n("Artı", renk, u, k, g, nokta))
    for ad, renk, k, nokta, o in (
            ("Toz Nokta", "#ffffff", 1, 2, 1), ("Yeşil Nokta", "#00ff66", 2, 2, 1),
            ("Camgöbeği Nokta", "#00ffff", 2, 3, 1), ("Kırmızı Nokta", "#ff2d3f", 2, 3, 1),
            ("Sarı Nokta", "#ffee00", 2, 4, 1), ("Pembe Nokta", "#ff4fd8", 2, 3, 1),
            ("Büyük Beyaz", "#ffffff", 2, 6, 1), ("Neon Nokta", "#00ffff", 2, 3, 0)):
        ekle("Nokta", ad, _n("Nokta", renk, 1, k, 0, nokta, o, 60 if "Neon" in ad else 0))
    for ad, renk, u, k, g, nokta in (
            ("Halkacık", "#00ffff", 4, 1, 2, 1), ("Daire", "#00ff66", 8, 2, 2, 0),
            ("Büyük Daire", "#ffffff", 16, 2, 4, 2), ("Hedef", "#ff2d3f", 8, 2, 4, 3),
            ("Kalın Halka", "#ffee00", 7, 4, 2, 0), ("Pembe Halka", "#ff4fd8", 9, 2, 3, 2)):
        ekle("Daire", ad, _n("Daire", renk, u, k, g, nokta))
    for ad, renk, u, k, g, nokta in (
            ("Halka Artı", "#00ff66", 8, 2, 3, 1), ("Dürbün", "#ff2d3f", 16, 2, 4, 1),
            ("Av Halkası", "#ffffff", 12, 1, 3, 2), ("Turuncu Dürbün", "#ff8a00", 10, 2, 3, 0)):
        ekle("Daire", ad, _n("Halka", renk, u, k, g, nokta))
    for ad, stil, renk, u, k, g, nokta in (
            ("T Klasik", "T", "#00ff66", 10, 2, 3, 0), ("T Noktalı", "T", "#00ffff", 8, 2, 3, 2),
            ("T Kalın", "T", "#ff2d3f", 8, 4, 3, 0), ("T İnce", "T", "#ffffff", 14, 1, 4, 1),
            ("X Klasik", "X", "#ff8a00", 8, 2, 3, 0), ("X Minik", "X", "#ffffff", 4, 2, 2, 1),
            ("X Kalın", "X", "#ff2d3f", 8, 4, 3, 0), ("X Açık", "X", "#00ffff", 6, 2, 8, 2)):
        ekle("T ve X", ad, _n(stil, renk, u, k, g, nokta))
    for ad, stil, renk, u, k, g, nokta in (
            ("Kare", "Kare", "#00ff66", 7, 2, 1, 1), ("Büyük Kare", "Kare", "#ffffff", 12, 1, 3, 2),
            ("Köşeler", "Köşe", "#00ffff", 10, 2, 2, 1), ("Köşe Kalın", "Köşe", "#ffee00", 9, 3, 3, 0),
            ("Elmas", "Elmas", "#ff4fd8", 8, 2, 1, 1), ("Elmas Büyük", "Elmas", "#00ffff", 12, 1, 3, 2),
            ("Üçgen", "Üçgen", "#b6ff00", 8, 2, 2, 1), ("Ok", "Ok", "#00ff66", 9, 2, 0, 2),
            ("Ok Kalın", "Ok", "#ff2d3f", 10, 3, 2, 2), ("Parantez", "Parantez", "#00ffff", 9, 2, 3, 2),
            ("Parantez Geniş", "Parantez", "#ffffff", 14, 2, 5, 1),
            ("Kalp", "Kalp", "#ff3b6b", 9, 2, 2, 1), ("Yıldız", "Yıldız", "#ffd23f", 10, 2, 2, 0)):
        ekle("Şekiller", ad, _n(stil, renk, u, k, g, nokta))
    for ad, stil, renk, u, k, g, nokta, neon in (
            ("Kar Kristali", "Kar", "#bfefff", 10, 1, 2, 1, 0), ("Buzlu Kar", "Kar", "#59e0ff", 12, 2, 1, 1, 55),
            ("Çam Ağacı", "Çam", "#23c552", 10, 2, 2, 2, 0), ("Noel Yıldızı", "Yıldız", "#ffd23f", 9, 2, 2, 2, 60),
            ("Noel Kırmızı", "Artı", "#ff3b4f", 8, 3, 3, 2, 45), ("Noel Yeşil", "X", "#23c552", 8, 3, 3, 2, 45),
            ("Hediye Kutusu", "Kare", "#ff3b4f", 7, 3, 1, 2, 30), ("Yılbaşı Halkası", "Halka", "#ffd23f", 9, 2, 3, 2, 50)):
        ekle("Noel", ad, _n(stil, renk, u, k, g, nokta, 1, neon))
    for ad, satirlar in PIKSEL_SEKILLERI.items():
        ekle("Piksel", ad, _n("Piksel", k=2, cerceve=1, piksel=piksel_yap(satirlar)))
    for ad, renk, neon, u, k, g in (
            ("Neon Yeşil", "#00ff66", 60, 8, 2, 3), ("Neon Camgöbeği", "#00ffff", 70, 8, 2, 3),
            ("Neon Pembe", "#ff4fd8", 70, 8, 2, 3), ("Neon Mor", "#a970ff", 80, 9, 2, 3),
            ("Neon Kırmızı", "#ff2d3f", 60, 8, 3, 3), ("Neon Altın", "#ffcc33", 55, 9, 2, 3),
            ("Hafif Işık", "#ffffff", 30, 8, 2, 3)):
        ekle("Neon", ad, _n("Artı", renk, u, k, g, 0, 1, neon))
    return liste


NISAN_RENKLERI = ["#00ff66", "#00ffff", "#ffee00", "#ff2d3f", "#ff4fd8", "#ff8a00",
                  "#ffffff", "#000000", "#b6ff00", "#ffcc33", "#00b7ff", "#2f6bff",
                  "#a970ff", "#ff6fa8", "#ff7f50", "#9fe8ff", "#23c552", "#c8ffdd",
                  "#ffd1f0", "#8b0000", "#00ffaa", "#7df9ff", "#e0ff4f", "#c0c0c0"]


# =====================================================================
# Ekran renkleri (tum ekrana uygulanir; oyuna dokunmaz)
# =====================================================================
RENK_VARSAYILAN = {"doygunluk": 100, "parlaklik": 0, "kontrast": 100, "sicaklik": 0,
                   "ton": 0, "gama": 100, "kirmizi": 100, "yesil": 100, "mavi": 100}
RENK_SINIR = {"doygunluk": (0, 250), "parlaklik": (-30, 30), "kontrast": (70, 140),
              "sicaklik": (-100, 100), "ton": (-100, 100), "gama": (70, 160),
              "kirmizi": (70, 130), "yesil": (70, 130), "mavi": (70, 130)}
HAZIR_RENKLER = {
    "Normal": {},
    "Canlı": {"doygunluk": 150, "kontrast": 105},
    "Ultra Canlı": {"doygunluk": 190, "kontrast": 108},
    "Rekabetçi": {"doygunluk": 135, "parlaklik": 3, "gama": 122},
    "Gece Görüşü": {"parlaklik": 5, "gama": 140, "doygunluk": 112},
    "Gündüz": {"doygunluk": 120, "parlaklik": -2, "kontrast": 108},
    "Sıcak": {"sicaklik": 30, "doygunluk": 118},
    "Çok Sıcak": {"sicaklik": 65, "doygunluk": 120},
    "Soğuk": {"sicaklik": -30, "doygunluk": 115},
    "Buz": {"sicaklik": -65, "parlaklik": 3, "doygunluk": 105},
    "Gün Batımı": {"sicaklik": 45, "ton": 25, "doygunluk": 140, "kontrast": 104},
    "Miami": {"ton": 40, "sicaklik": -10, "doygunluk": 160},
    "Orman": {"ton": -30, "doygunluk": 135},
    "Alev": {"sicaklik": 40, "doygunluk": 170, "kontrast": 112},
    "Neon": {"doygunluk": 200, "kontrast": 115},
    "Sinema": {"doygunluk": 88, "kontrast": 115, "sicaklik": 12, "gama": 95},
    "Pastel": {"doygunluk": 80, "parlaklik": 6, "kontrast": 92},
    "Siyah Beyaz": {"doygunluk": 0, "kontrast": 108},
    "Göz Koruma": {"sicaklik": 55, "mavi": 82, "parlaklik": -3},
    "Noel": {"kirmizi": 108, "yesil": 104, "doygunluk": 135, "kontrast": 104},
}


def temizle_renk(veri, taban=None):
    r = dict(taban or RENK_VARSAYILAN)
    if isinstance(veri, dict):
        for ad, (alt, ust) in RENK_SINIR.items():
            if ad in veri:
                r[ad] = sayi(veri[ad], alt, ust, r[ad])
    return r


def renk_matrisi(r):
    """5x5 matris (satir vektoru): m[girdi][cikti], son satir sabit ekleme."""
    s, c = r["doygunluk"] / 100, r["kontrast"] / 100
    lum = (0.3086, 0.6094, 0.0820)
    sicak = (1 + r["sicaklik"] / 400, 1, 1 - r["sicaklik"] / 400)
    ton = (1 + r["ton"] / 800, 1 - r["ton"] / 400, 1 + r["ton"] / 800)
    rgb = (r["kirmizi"] / 100, r["yesil"] / 100, r["mavi"] / 100)
    kaydir = (1 - c) / 2 + r["parlaklik"] / 200
    m = [[0.0] * 5 for _ in range(5)]
    for i in range(3):
        for j in range(3):
            m[i][j] = ((1 - s) * lum[i] + (s if i == j else 0)) * c * sicak[j] * ton[j] * rgb[j]
        m[4][i] = kaydir
    m[3][3] = m[4][4] = 1.0
    return m


def ters3(a):
    (p, q, r), (s, t, u), (v, w, x) = a
    det = p * (t * x - u * w) - q * (s * x - u * v) + r * (s * w - t * v)
    if abs(det) < 1e-4:
        return None
    return [[(t * x - u * w) / det, (r * w - q * x) / det, (q * u - r * t) / det],
            [(u * v - s * x) / det, (p * x - r * v) / det, (r * s - p * u) / det],
            [(s * w - t * v) / det, (q * v - p * w) / det, (p * t - q * s) / det]]


def onizleme_filtreleri(r, ekranda_acik):
    """Arayuzdeki once/sonra icin SVG filtre adimlari.

    Efekt ekranda acikken ekranin tamami zaten degisir; o yuzden 'once' tarafina
    ters islem uygulanir ki gozle yine eski hali gorunsun.
    """
    m = renk_matrisi(r)
    A = [[m[i][j] for i in range(3)] for j in range(3)]  # sutun vektoru duzeni
    t = [m[4][j] for j in range(3)]
    g = r["gama"] / 100

    def matris(B, ek):
        satirlar = [[B[j][0], B[j][1], B[j][2], 0, ek[j]] for j in range(3)] + [[0, 0, 0, 1, 0]]
        return {"tur": "matris", "deger": [round(v, 5) for s in satirlar for v in s]}

    if not ekranda_acik:
        return {"once": [], "sonra": [matris(A, t), {"tur": "gama", "us": round(1 / g, 5)}],
                "telafi": True}
    Ai = ters3(A)
    if Ai is None:
        return {"once": [], "sonra": [], "telafi": False}
    ek = [-sum(Ai[j][i] * t[i] for i in range(3)) for j in range(3)]
    return {"once": [{"tur": "gama", "us": round(g, 5)}, matris(Ai, ek)], "sonra": [],
            "telafi": True}


class RenkMotoru:
    """Magnification API (renk matrisi) + gama rampasi. Tek is parcacigindan kullanilir."""

    def __init__(self):
        a = api32()
        try:
            self.buyutec = ctypes.WinDLL("Magnification.dll")
            self.hazir = bool(self.buyutec.MagInitialize())
        except OSError:
            self.hazir = False
        self.gdi = a.g
        self.dc = a.u.GetDC(None)
        self.bayrak = KLASOR / "gama_acik"
        if self.bayrak.exists():  # onceki sefer coktuyse rampayi duzelt
            self._dogrusal()
        self.asil = ((ctypes.c_ushort * 256) * 3)()
        self.asil_var = bool(self.gdi.GetDeviceGammaRamp(self.dc, byref(self.asil)))
        self.gama_degisti = False

    def _dogrusal(self):
        rampa = ((ctypes.c_ushort * 256) * 3)()
        for i in range(256):
            rampa[0][i] = rampa[1][i] = rampa[2][i] = min(65535, i * 257)
        self.gdi.SetDeviceGammaRamp(self.dc, byref(rampa))
        self.bayrak.unlink(missing_ok=True)

    def matris(self, m):
        if not self.hazir:
            return False
        d = ((ctypes.c_float * 5) * 5)()
        for i in range(5):
            for j in range(5):
                d[i][j] = m[i][j]
        return bool(self.buyutec.MagSetFullscreenColorEffect(byref(d)))

    def gama(self, yuzde):
        if yuzde == 100:
            return self.gama_sifirla()
        rampa = ((ctypes.c_ushort * 256) * 3)()
        for i in range(256):
            v = min(65535, int(((i / 255) ** (100 / yuzde)) * 65535 + 0.5))
            rampa[0][i] = rampa[1][i] = rampa[2][i] = v
        KLASOR.mkdir(parents=True, exist_ok=True)
        self.bayrak.write_text("1")
        tamam = bool(self.gdi.SetDeviceGammaRamp(self.dc, byref(rampa)))
        self.gama_degisti = self.gama_degisti or tamam
        return tamam

    def gama_sifirla(self):
        if self.gama_degisti and self.asil_var:
            self.gdi.SetDeviceGammaRamp(self.dc, byref(self.asil))
            self.gama_degisti = False
        self.bayrak.unlink(missing_ok=True)
        return True

    def uygula(self, r):
        return self.matris(renk_matrisi(r)), self.gama(r["gama"])

    def sifirla(self):
        self.matris(renk_matrisi(RENK_VARSAYILAN))
        self.gama_sifirla()


# =====================================================================
# Cozunurluk (basik ekran). Windows ayari; oyuna dokunmaz.
# =====================================================================
class Ekran:
    def __init__(self):
        self.bayrak = KLASOR / "ekran_degisti"
        self.asil = None  # basik moda gecmeden onceki (en, boy)
        self.aktif = None

    def _mod(self, sira):
        dm = DEVMODE()
        dm.dmSize = ctypes.sizeof(DEVMODE)
        if not api32().u.EnumDisplaySettingsW(None, sira, byref(dm)):
            return None
        return dm

    def simdiki(self):
        dm = self._mod(0xFFFFFFFF)  # ENUM_CURRENT_SETTINGS
        return (dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency) if dm else (0, 0, 0)

    def modlar(self):
        yerel_en, yerel_boy = self.asil or self.simdiki()[:2]
        hz_simdi = self.simdiki()[2]
        bulunan, i = {}, 0
        while True:
            dm = self._mod(i)
            if dm is None:
                break
            i += 1
            en, boy, hz = dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency
            if dm.dmBitsPerPel != 32 or boy < 720:
                continue
            for ad, a, b in (("4:3", 4, 3), ("5:4", 5, 4), ("16:10", 16, 10)):
                if en * b == boy * a and (en, boy) != (yerel_en, yerel_boy):
                    eski = bulunan.get((en, boy))
                    if not eski or hz > eski["hz"]:
                        bulunan[(en, boy)] = {"en": en, "boy": boy, "hz": hz, "oran": ad}
        liste = sorted(bulunan.values(), key=lambda m: (m["oran"] != "4:3", -m["boy"], -m["en"]))
        for m in liste:
            m["onerilen"] = m["oran"] == "4:3" and m["boy"] == yerel_boy
        return {"modlar": liste, "yerel": [yerel_en, yerel_boy], "hz": hz_simdi}

    def ac(self, en, boy, hz):
        u = api32().u
        dm = self._mod(0xFFFFFFFF)
        if dm is None:
            raise RuntimeError("Ekran bilgisi okunamadı.")
        if self.asil is None:
            self.asil = (dm.dmPelsWidth, dm.dmPelsHeight)
        dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency = en, boy, hz
        dm.dmDisplayFixedOutput = 1  # DMDFO_STRETCH: tum ekrana yay
        temel = 0x80000 | 0x100000 | 0x40000 | 0x400000
        for alanlar in (temel | 0x20000000, temel):
            dm.dmFields = alanlar
            if u.ChangeDisplaySettingsExW(None, byref(dm), None, 2, None) == 0:  # CDS_TEST
                KLASOR.mkdir(parents=True, exist_ok=True)
                self.bayrak.write_text("1")
                if u.ChangeDisplaySettingsExW(None, byref(dm), None, 4, None) == 0:
                    self.aktif = (en, boy, hz)
                    return
        self.kapat()
        raise RuntimeError(f"Ekran {en}x{boy} @ {hz} Hz kabul etmedi.")

    def kapat(self):
        api32().u.ChangeDisplaySettingsExW(None, None, None, 0, None)
        self.bayrak.unlink(missing_ok=True)
        self.aktif = None
        self.asil = None

    def yatay_telafi(self):
        """Basik ekranda nisangahi ezilmeden gostermek icin yatay olcek."""
        if not (self.aktif and self.asil):
            return 1.0
        return (self.aktif[0] / self.aktif[1]) / (self.asil[0] / self.asil[1])


def oyun_penceresi():
    """Rob Run (Unity) penceresi. Oyun surecine erisilmez; yalniz pencere adi okunur."""
    u = api32().u
    hwnd = None
    baslik = ctypes.create_unicode_buffer(200)
    for _ in range(50):
        hwnd = u.FindWindowExW(None, hwnd, "UnityWndClass", None)
        if not hwnd:
            return None
        u.GetWindowTextW(hwnd, baslik, 200)
        ad = re.sub(r"[^a-z]", "", baslik.value.lower())
        if "robrun" in ad and u.IsWindowVisible(hwnd):
            return hwnd
    return None


# =====================================================================
# Sistem bilgisi
# =====================================================================
class Bellek(ctypes.Structure):
    _fields_ = [("boyut", DWORD), ("yuzde", DWORD)] + [(a, ctypes.c_uint64) for a in "abcdefg"]


class Olcer:
    def __init__(self):
        self.onceki = None

    def cpu(self):
        t = [ctypes.c_uint64() for _ in range(3)]
        ctypes.windll.kernel32.GetSystemTimes(*[byref(x) for x in t])
        bos, cekirdek, kullanici = (x.value for x in t)
        simdi = (bos, cekirdek + kullanici)
        onceki, self.onceki = self.onceki, simdi
        if not onceki or simdi[1] == onceki[1]:
            return 0
        return max(0, min(100, round(100 * (1 - (bos - onceki[0]) / (simdi[1] - onceki[1])))))

    def ram(self):
        b = Bellek()
        b.boyut = ctypes.sizeof(b)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(byref(b))
        return b.yuzde


class SayacDegeri(ctypes.Structure):
    _fields_ = [("ad", ctypes.c_wchar_p), ("durum", ctypes.c_ulong), ("deger", ctypes.c_double)]


class AdaptorBilgi(ctypes.Structure):
    _fields_ = [("tutamac", ctypes.c_uint), ("luid_alt", ctypes.c_ulong),
                ("luid_ust", ctypes.c_long), ("kaynak", ctypes.c_ulong), ("bolge", ctypes.c_int)]


class AdaptorListe(ctypes.Structure):
    _fields_ = [("sayi", ctypes.c_ulong), ("liste", ctypes.c_void_p)]


class Sorgu(ctypes.Structure):
    _fields_ = [("tutamac", ctypes.c_uint), ("tur", ctypes.c_uint),
                ("veri", ctypes.c_void_p), ("boyut", ctypes.c_uint)]


class PerfVerisi(ctypes.Structure):
    _fields_ = [("sira", ctypes.c_uint32)] + [(a, ctypes.c_uint64) for a in "abcde"] + [
        ("fan", ctypes.c_ulong), ("guc", ctypes.c_ulong), ("sicaklik", ctypes.c_ulong),
        ("durum", ctypes.c_ubyte)]


class GpuOlcer:
    """Intel, AMD ve NVIDIA: Görev Yöneticisi'nin kullandığı Windows sayaçları."""

    def __init__(self):
        self.sorgu, self.sayac = ctypes.c_void_p(), ctypes.c_void_p()
        try:
            self.pdh = ctypes.WinDLL("pdh")
            V = ctypes.c_void_p
            self.pdh.PdhOpenQueryW.argtypes = [V, V, V]
            self.pdh.PdhAddEnglishCounterW.argtypes = [V, ctypes.c_wchar_p, V, V]
            self.pdh.PdhCollectQueryData.argtypes = [V]
            self.pdh.PdhGetFormattedCounterArrayW.argtypes = [V, ctypes.c_ulong, V, V, V]
            self.pdh.PdhOpenQueryW(None, None, ctypes.byref(self.sorgu))
            self.pdh.PdhAddEnglishCounterW(
                self.sorgu, r"\GPU Engine(*engtype_3D)\Utilization Percentage", None,
                ctypes.byref(self.sayac))
            self.pdh.PdhCollectQueryData(self.sorgu)
        except (OSError, AttributeError):
            self.pdh = None

    def kullanim(self):
        if not self.pdh or not self.sayac:
            return None
        self.pdh.PdhCollectQueryData(self.sorgu)
        boyut, adet = ctypes.c_ulong(0), ctypes.c_ulong(0)
        self.pdh.PdhGetFormattedCounterArrayW(
            self.sayac, 0x200, ctypes.byref(boyut), ctypes.byref(adet), None)
        if not boyut.value:
            return None
        tampon = ctypes.create_string_buffer(boyut.value)
        if self.pdh.PdhGetFormattedCounterArrayW(
                self.sayac, 0x200, ctypes.byref(boyut), ctypes.byref(adet), tampon):
            return None
        motorlar = {}
        for x in (SayacDegeri * adet.value).from_buffer(tampon):
            if x.durum in (0, 1):
                motor = x.ad[x.ad.find("luid"):]  # işlem numarasını at
                motorlar[motor] = motorlar.get(motor, 0) + x.deger
        return min(100, round(max(motorlar.values()))) if motorlar else None

    def sicaklik(self):
        """Sürücü bildirmiyorsa None (dahili Intel grafiklerde genelde böyle)."""
        try:
            gdi = ctypes.WinDLL("gdi32")
            liste = AdaptorListe(16, None)
            adaptorler = (AdaptorBilgi * 16)()
            liste.liste = ctypes.cast(adaptorler, ctypes.c_void_p)
            if gdi.D3DKMTEnumAdapters2(ctypes.byref(liste)):
                return None
            en_yuksek = 0
            for a in adaptorler[:liste.sayi]:
                veri = PerfVerisi()
                q = Sorgu(a.tutamac, 62, ctypes.cast(ctypes.pointer(veri), ctypes.c_void_p),
                          ctypes.sizeof(veri))
                if gdi.D3DKMTQueryAdapterInfo(ctypes.byref(q)) == 0:
                    en_yuksek = max(en_yuksek, veri.sicaklik)
                gdi.D3DKMTCloseAdapter(ctypes.byref(ctypes.c_uint(a.tutamac)))
            return round(en_yuksek / 10) if 0 < en_yuksek < 1500 else None
        except (OSError, AttributeError):
            return None


def ping_olc(adres):
    """TCP baglanti suresi (ms). Yanit yoksa None."""
    basla = time.perf_counter()
    try:
        socket.create_connection((adres, 443), timeout=1.5).close()
    except OSError:
        return None
    return (time.perf_counter() - basla) * 1000


# =====================================================================
# Ekran bilgisi (CPU/RAM/ping yazisi)
# =====================================================================
BILGILER = {"ping": "Ping", "cpu": "CPU kullanımı", "ram": "RAM kullanımı",
            "gsic": "Ekran kartı sıcaklığı", "gyuk": "Ekran kartı kullanımı", "saat": "Saat",
            "tarih": "Tarih"}
BILGI_RENKLERI = {"ping": "#7CFC9A", "cpu": "#59C8FF", "ram": "#FFB84D", "gsic": "#FF6B6B",
                  "gyuk": "#C99BFF", "saat": "#FFFFFF", "tarih": "#FFFFFF"}
KOSELER = ["Sol üst", "Sağ üst", "Sol alt", "Sağ alt"]
HUD_VARSAYILAN = {"acik": False, "kose": "Sağ üst", "yatay": False, "boyut": 16,
                  "secili": ["ping", "cpu", "ram", "gyuk"], "renkler": dict(BILGI_RENKLERI),
                  "opaklik": 100}


def temizle_hud(veri, taban=None):
    h = json.loads(json.dumps(taban or HUD_VARSAYILAN))
    if not isinstance(veri, dict):
        return h
    for ad in ("acik", "yatay"):
        if isinstance(veri.get(ad), bool):
            h[ad] = veri[ad]
    if veri.get("kose") in KOSELER:
        h["kose"] = veri["kose"]
    h["boyut"] = sayi(veri.get("boyut", h["boyut"]), 10, 32, h["boyut"])
    h["opaklik"] = sayi(veri.get("opaklik", h["opaklik"]), 20, 100, h["opaklik"])
    if isinstance(veri.get("secili"), list):
        h["secili"] = [a for a in BILGILER if a in veri["secili"]]
    if isinstance(veri.get("renkler"), dict):
        for ad, renk in veri["renkler"].items():
            if ad in BILGILER and isinstance(renk, str) and RENK_KODU.fullmatch(renk):
                h["renkler"][ad] = renk
    return h


def bilgi_resmi(satirlar, yatay, boyut):
    """satirlar: (yazi, renk) listesi. Arka plan tamamen saydam."""
    try:
        font = ImageFont.truetype("segoeuib.ttf", boyut)
    except OSError:
        font = ImageFont.load_default(boyut)
    genislik = [int(font.getlength(s)) + 2 for s, _ in satirlar]
    yuk, ara = int(boyut * 1.4), boyut
    if yatay:
        olcu = (sum(genislik) + ara * (len(satirlar) - 1) + 8, yuk + 6)
    else:
        olcu = (max(genislik) + 8, yuk * len(satirlar) + 6)
    resim = Image.new("RGBA", olcu, (0, 0, 0, 0))
    d = ImageDraw.Draw(resim)
    x, y = 4, 3
    for (yazi, renk), g in zip(satirlar, genislik):
        d.text((x, y), yazi, font=font, fill=renk, stroke_width=1, stroke_fill=(0, 0, 0, 160))
        if yatay:
            x += g + ara
        else:
            y += yuk
    return resim


# =====================================================================
# Paylasim kodu ve config
# =====================================================================
def temizle_ad(ad, en_cok=40, yoksa="İsimsiz"):
    if not isinstance(ad, str):
        return yoksa
    ad = "".join(h for h in ad if h.isprintable()).strip()[:en_cok]
    return ad or yoksa


def temizle_paket(veri):
    """Config veya nisangah paketini dogrular."""
    if not isinstance(veri, dict):
        raise ValueError("Geçersiz veri")
    p = {"ad": temizle_ad(veri.get("ad")), "tur": "config" if veri.get("tur") == "config" else "nisan"}
    if isinstance(veri.get("nisan"), dict):
        p["nisan"] = temizle_nisan(veri["nisan"])
    if isinstance(veri.get("renk"), dict):
        p["renk"] = temizle_renk(veri["renk"])
    if isinstance(veri.get("hud"), dict):
        p["hud"] = temizle_hud(veri["hud"])
    if not any(a in p for a in ("nisan", "renk", "hud")):
        raise ValueError("Kodda ayar yok")
    return p


def kod_uret(paket):
    ham = json.dumps(paket, ensure_ascii=False, separators=(",", ":")).encode()
    return "BH1-" + base64.urlsafe_b64encode(zlib.compress(ham, 9)).decode().rstrip("=")


def kod_coz(kod):
    if not isinstance(kod, str) or len(kod) > 100_000:
        raise ValueError("Kod çok uzun")
    kod = "".join(kod.split())
    try:
        if kod.startswith("BH1-"):
            govde = kod[4:]
            ham = base64.urlsafe_b64decode(govde + "=" * (-len(govde) % 4))
            cozucu = zlib.decompressobj()
            ham = cozucu.decompress(ham, 300_000)
            if cozucu.unconsumed_tail:
                raise ValueError("Kod çok büyük")
            return temizle_paket(json.loads(ham))
        # eski surumun "Kodumu kopyala" kodlari
        veri = json.loads(base64.urlsafe_b64decode(kod + "=" * (-len(kod) % 4)))
        return temizle_paket({"ad": "Eski kod", "nisan": veri})
    except ValueError:
        raise
    except Exception as h:
        raise ValueError("Kod okunamadı") from h


class Topluluk:
    """Kurulumsuz paylasim: liste GitHub deposundaki topluluk.json, gonderim GitHub Issue."""

    DEPO_KALIBI = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")

    @classmethod
    def depo_temizle(cls, depo):
        depo = (depo or "").strip().rstrip("/")
        depo = re.sub(r"^https?://(www\.)?github\.com/", "", depo).removesuffix(".git")
        if depo and not cls.DEPO_KALIBI.fullmatch(depo):
            raise ValueError("Depo kullaniciadi/depoadi şeklinde olmalı.")
        return depo

    @classmethod
    def listele(cls, depo):
        istek = urllib.request.Request(
            f"https://raw.githubusercontent.com/{depo}/HEAD/topluluk.json",
            headers={"User-Agent": "CasaLub"})
        with urllib.request.urlopen(istek, timeout=10) as y:
            veri = json.loads(y.read(3_000_000))
        sonuc = []
        for x in reversed(veri[-100:] if isinstance(veri, list) else []):
            try:
                paket = kod_coz(x["kod"])
                sonuc.append({"ad": temizle_ad(x.get("ad")), "tur": paket["tur"],
                              "yazar": temizle_ad(x.get("yazar"), 24, "Anonim"),
                              "kod": x["kod"], "paket": paket})
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return sonuc

    @staticmethod
    def paylasim_adresi(depo, ad, kod):
        """Hazir doldurulmus Issue sayfasi. Kod uzunsa govde bos kalir."""
        oz = {"title": "[config] " + temizle_ad(ad)}
        if len(kod) <= 5000:
            oz["body"] = kod
        return f"https://github.com/{depo}/issues/new?" + urllib.parse.urlencode(oz), "body" not in oz


def hazir_paketler():
    """Uygulamayla gelen hazir configler (baska kullanici paylasimi degildir)."""
    liste = []

    def ekle(ad, aciklama, nisan, renk=None, hud=None):
        p = {"ad": ad, "tur": "config", "nisan": nisan,
             "renk": temizle_renk(HAZIR_RENKLER[renk]) if renk else dict(RENK_VARSAYILAN)}
        if hud:
            p["hud"] = temizle_hud(hud)
        liste.append({"ad": ad, "aciklama": aciklama, "paket": p, "kod": kod_uret(p)})

    ekle("Sade", "Küçük yeşil artı, normal renkler.", _n("Artı", u=5, k=2, g=2))
    ekle("Canlı Sokak", "Camgöbeği artı ve canlı renkler.", _n("Artı", "#00ffff", 7, 2, 3, 1), "Canlı")
    ekle("Koyu Koridor", "Karanlık yerler için parlak pembe ve rekabetçi renkler.",
         _n("Artı", "#ff4fd8", 6, 2, 3, 2), "Rekabetçi")
    ekle("Tek Nokta", "Sadece nokta; ekran sade kalır.", _n("Nokta", "#00ff66", 1, 2, 0, 3))
    ekle("Noel Akşamı", "Kar tanesi nişangah, Noel renkleri.",
         _n("Kar", "#bfefff", 10, 1, 2, 1, 1, 50), "Noel")
    ekle("Sinema", "Halka nişangah ve sinema tonu.", _n("Daire", "#ffffff", 7, 2, 2, 2), "Sinema")
    ekle("Bilgi Paneli", "Ping ve CPU yan yana, sağ üstte.", _n("T", "#ffee00", 8, 2, 3),
         None, {"acik": True, "yatay": True, "secili": ["ping", "cpu", "ram", "saat"]})
    return liste

# =====================================================================
# Windows / FPS / ag islemleri (resmi ve cogu geri alinabilir ayarlar)
# =====================================================================
GIZLI = 0x08000000  # CREATE_NO_WINDOW


def calistir(komut, sure=120):
    return subprocess.run(komut, capture_output=True, text=True, errors="ignore",
                          creationflags=GIZLI, timeout=sure)


def powershell(komut, sure=120):
    return calistir(["powershell", "-NoProfile", "-Command",
                     "$ErrorActionPreference='Stop'; " + komut], sure).returncode == 0


def powershell_oku(komut):
    return calistir(["powershell", "-NoProfile", "-Command", komut]).stdout


def yedek_oku():
    y = json_oku(YEDEK_DOSYASI, {})
    for ad in ("reg", "servis", "ag"):
        y.setdefault(ad, {})
    return y


HIVE = {"HKCU": "HKEY_CURRENT_USER", "HKLM": "HKEY_LOCAL_MACHINE"}


def reg_oku(kok, yol, ad):
    try:
        with winreg.OpenKey(getattr(winreg, HIVE.get(kok, kok)), yol, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return list(winreg.QueryValueEx(k, ad))
    except OSError:
        return None


def reg_yaz(kok, yol, ad, deger):
    """Eski degeri yedekleyip yeni degeri yazar."""
    kok = HIVE.get(kok, kok)
    yedek = yedek_oku()
    anahtar = f"{kok}|{yol}|{ad}"
    if anahtar not in yedek["reg"]:
        yedek["reg"][anahtar] = reg_oku(kok, yol, ad)
        json_yaz(YEDEK_DOSYASI, yedek)
    tur = winreg.REG_DWORD if isinstance(deger, int) else winreg.REG_SZ
    with winreg.CreateKeyEx(getattr(winreg, kok), yol, 0,
                            winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as k:
        winreg.SetValueEx(k, ad, 0, tur, deger)


def paket_kaldir(*adlar):
    for ad in adlar:
        powershell(f"Get-AppxPackage -Name '{ad}' | Remove-AppxPackage")
    kalan = [a for a in adlar
             if not powershell(f"if (Get-AppxPackage -Name '{a}') {{ exit 1 }}")]
    if kalan:
        raise RuntimeError("Kaldırılamadı: " + ", ".join(kalan))


SERVISLER = ("XblAuthManager", "XblGameSave", "XboxNetApiSvc", "DiagTrack", "MapsBroker",
             "Fax", "RetailDemo")


def servis_kapat(*adlar):
    hatalar = []
    for ad in adlar:
        eski = reg_oku("HKLM", rf"SYSTEM\CurrentControlSet\Services\{ad}", "Start")
        if eski is None:
            continue  # bu bilgisayarda yok
        yedek = yedek_oku()
        yedek["servis"].setdefault(ad, eski[0])
        json_yaz(YEDEK_DOSYASI, yedek)
        if not powershell(f"Set-Service -Name '{ad}' -StartupType Disabled"):
            hatalar.append(ad)
        powershell(f"try {{ Stop-Service -Name '{ad}' -Force }} catch {{}}")
    if hatalar:
        raise RuntimeError("Kapatılamadı: " + ", ".join(hatalar))


# Degistirdigimiz her kayit burada. Geri al yalnizca bunlari yazar; boylece
# yedek dosyasi kurcalansa bile yonetici yetkisiyle baska bir yere yazilamaz.
_GDVR = r"Software\Microsoft\Windows\CurrentVersion\GameDVR"
_GCS = r"System\GameConfigStore"
_EDGE = r"SOFTWARE\Policies\Microsoft\Edge"
_GPU_TERCIH = r"Software\Microsoft\DirectX\UserGpuPreferences"
_KATMANLAR = r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers"
IZINLI_KAYITLAR = {
    ("HKEY_CURRENT_USER", _GDVR, "AppCaptureEnabled"),
    ("HKEY_CURRENT_USER", _GCS, "GameDVR_Enabled"),
    ("HKEY_CURRENT_USER", r"Software\Microsoft\GameBar", "AutoGameModeEnabled"),
    ("HKEY_CURRENT_USER", r"Software\Policies\Microsoft\Windows\WindowsCopilot",
     "TurnOffWindowsCopilot"),
    ("HKEY_LOCAL_MACHINE", _EDGE, "StartupBoostEnabled"),
    ("HKEY_LOCAL_MACHINE", _EDGE, "BackgroundModeEnabled"),
    ("HKEY_LOCAL_MACHINE", r"SOFTWARE\Policies\Microsoft\Windows\AppPrivacy",
     "LetAppsRunInBackground"),
    ("HKEY_LOCAL_MACHINE", r"SOFTWARE\Policies\Microsoft\Dsh", "AllowNewsAndInterests"),
    ("HKEY_LOCAL_MACHINE", r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode"),
    ("HKEY_LOCAL_MACHINE", r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling",
     "PowerThrottlingOff"),
    ("HKEY_CURRENT_USER", r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
     "EnableTransparency"),
    ("HKEY_CURRENT_USER", r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
     "VisualFXSetting"),
    ("HKEY_CURRENT_USER", r"Control Panel\Mouse", "MouseSpeed"),
    ("HKEY_CURRENT_USER", r"Control Panel\Mouse", "MouseThreshold1"),
    ("HKEY_CURRENT_USER", r"Control Panel\Mouse", "MouseThreshold2"),
    ("HKEY_CURRENT_USER", _GPU_TERCIH, "DirectXUserGlobalSettings"),
    ("HKEY_LOCAL_MACHINE", r"SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization",
     "DODownloadMode"),
    ("HKEY_CURRENT_USER", r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
     "SilentInstalledAppsEnabled"),
    ("HKEY_CURRENT_USER", r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
     "SubscribedContent-338389Enabled"),
    ("HKEY_CURRENT_USER", r"Software\Policies\Microsoft\Windows\Explorer",
     "DisableSearchBoxSuggestions"),
}
for _p in ("ms-gamebar", "ms-gamingoverlay"):
    for _yol, _ad in ((rf"Software\Classes\{_p}", ""), (rf"Software\Classes\{_p}", "URL Protocol"),
                      (rf"Software\Classes\{_p}", "NoOpenWith"),
                      (rf"Software\Classes\{_p}\shell\open\command", "")):
        IZINLI_KAYITLAR.add(("HKEY_CURRENT_USER", _yol, _ad))


def kayit_izinli(kok, yol, ad):
    if (kok, yol, ad) in IZINLI_KAYITLAR:
        return True
    # oyun exe'sine ozel iki ayar: deger adi exe yoludur
    return (kok == "HKEY_CURRENT_USER" and yol in (_GPU_TERCIH, _KATMANLAR)
            and ad.lower().endswith(".exe"))


def gamebar_kaldir():
    reg_yaz("HKCU", _GDVR, "AppCaptureEnabled", 0)
    reg_yaz("HKCU", _GCS, "GameDVR_Enabled", 0)
    # Kaldirinca cikan "ms-gamingoverlay" uyarisini engeller
    for protokol in ("ms-gamebar", "ms-gamingoverlay"):
        taban = rf"Software\Classes\{protokol}"
        reg_yaz("HKCU", taban, "", f"URL:{protokol}")
        reg_yaz("HKCU", taban, "URL Protocol", "")
        reg_yaz("HKCU", taban, "NoOpenWith", "")
        reg_yaz("HKCU", taban + r"\shell\open\command", "", r"%SystemRoot%\System32\systray.exe")
    paket_kaldir("Microsoft.XboxGamingOverlay")


def xbox_kaldir():
    # XboxIdentityProvider birakildi: bazi oyunlarda giris icin gerekiyor
    paket_kaldir("Microsoft.GamingApp", "Microsoft.XboxApp", "Microsoft.Xbox.TCUI",
                 "Microsoft.XboxSpeechToTextOverlay")


def copilot_kaldir():
    reg_yaz("HKCU", r"Software\Policies\Microsoft\Windows\WindowsCopilot",
            "TurnOffWindowsCopilot", 1)
    paket_kaldir("Microsoft.Copilot")


def edge_arkaplan():
    reg_yaz("HKLM", _EDGE, "StartupBoostEnabled", 0)
    reg_yaz("HKLM", _EDGE, "BackgroundModeEnabled", 0)


def edge_kaldir():
    if calistir(["winget", "uninstall", "--id", "Microsoft.Edge", "-e"], 300).returncode != 0:
        raise RuntimeError("Windows, Edge'in kaldırılmasına izin vermedi.")


def arkaplan_kapat():
    reg_yaz("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\AppPrivacy", "LetAppsRunInBackground", 2)
    reg_yaz("HKLM", r"SOFTWARE\Policies\Microsoft\Dsh", "AllowNewsAndInterests", 0)


def guc_plani():
    if calistir(["powercfg", "/setactive", "SCHEME_MIN"]).returncode != 0:
        raise RuntimeError("Bu bilgisayarda Yüksek performans planı yok. Windows Ayarlar > "
                           "Güç bölümünden 'En iyi performans'ı seç.")


def temp_temizle():
    sinir = time.time() - 86400
    for kok, klasorler, dosyalar in os.walk(tempfile.gettempdir()):
        # baglanti (junction) klasorlerine ve calisan uygulamanin dosyalarina girme
        klasorler[:] = [k for k in klasorler if not k.startswith("_MEI") and not
                        os.lstat(os.path.join(kok, k)).st_file_attributes & 0x400]
        for ad in dosyalar:
            try:
                yol = os.path.join(kok, ad)
                if os.lstat(yol).st_mtime < sinir:
                    os.remove(yol)
            except OSError:
                pass


def oyun_modu():
    reg_yaz("HKCU", r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1)


def kayit_kapat():
    reg_yaz("HKCU", _GDVR, "AppCaptureEnabled", 0)
    reg_yaz("HKCU", _GCS, "GameDVR_Enabled", 0)


def pencere_iyilestirme():
    eski = reg_oku("HKCU", _GPU_TERCIH, "DirectXUserGlobalSettings")
    parcalar = [p for p in str(eski[0] if eski else "").split(";")
                if p and not p.startswith("SwapEffectUpgradeEnable=")]
    reg_yaz("HKCU", _GPU_TERCIH, "DirectXUserGlobalSettings",
            ";".join(parcalar + ["SwapEffectUpgradeEnable=1"]) + ";")


def gpu_zamanlama():
    reg_yaz("HKLM", r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode", 2)


def guc_kisma_kapat():
    reg_yaz("HKLM", r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling",
            "PowerThrottlingOff", 1)


def saydamlik_kapat():
    reg_yaz("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            "EnableTransparency", 0)


def gorsel_efekt_kapat():
    reg_yaz("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
            "VisualFXSetting", 2)


def fare_ivmesi_kapat():
    for ad in ("MouseSpeed", "MouseThreshold1", "MouseThreshold2"):
        reg_yaz("HKCU", r"Control Panel\Mouse", ad, "0")


def teslimat_kapat():
    reg_yaz("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization",
            "DODownloadMode", 0)


def oneri_kapat():
    yol = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
    reg_yaz("HKCU", yol, "SilentInstalledAppsEnabled", 0)
    reg_yaz("HKCU", yol, "SubscribedContent-338389Enabled", 0)


def web_arama_kapat():
    reg_yaz("HKCU", r"Software\Policies\Microsoft\Windows\Explorer",
            "DisableSearchBoxSuggestions", 1)


def ag_kart_tasarrufu():
    cikti = powershell_oku(
        "Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | "
        "Get-NetAdapterAdvancedProperty | Where-Object RegistryKeyword -in "
        "'*EEE','EnableGreenEthernet' | ForEach-Object { "
        "$_.Name + '|' + $_.RegistryKeyword + '|' + $_.RegistryValue[0] }")
    satirlar = [x.split("|") for x in cikti.splitlines() if x.count("|") == 2]
    if not satirlar:
        raise RuntimeError("Bu kartta değiştirilecek güç tasarrufu ayarı yok.")
    for kart, anahtar, eski in satirlar:
        yedek = yedek_oku()
        yedek["ag"].setdefault(f"{kart}|{anahtar}", eski)
        json_yaz(YEDEK_DOSYASI, yedek)
        ag_ayarla(kart, anahtar, "0")


def ag_ayarla(kart, anahtar, deger):
    if anahtar not in ("*EEE", "EnableGreenEthernet") or not str(deger).isdigit():
        raise RuntimeError("Geçersiz ağ ayarı")
    kart = kart.replace("'", "''")
    if not powershell(f"Set-NetAdapterAdvancedProperty -Name '{kart}' "
                      f"-RegistryKeyword '{anahtar}' -RegistryValue '{deger}'"):
        raise RuntimeError(f"{kart}: {anahtar} değiştirilemedi")


def dns_temizle():
    if not powershell("Clear-DnsClientCache"):
        raise RuntimeError("DNS önbelleği temizlenemedi.")


def geri_al(yonetici):
    """yonetici=False: kullanici kayitlari; True: makine kayitlari, servis, ag."""
    yedek = yedek_oku()
    hata = 0
    for anahtar, eski in yedek["reg"].items():
        try:
            kok, yol, ad = anahtar.split("|")
        except ValueError:
            continue
        if not kayit_izinli(kok, yol, ad):
            continue
        korumali = kok == "HKEY_LOCAL_MACHINE" or yol.startswith("Software\\Policies")
        if korumali != yonetici:
            continue
        try:
            with winreg.CreateKeyEx(getattr(winreg, kok), yol, 0,
                                    winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as k:
                if eski is None:
                    try:
                        winreg.DeleteValue(k, ad)
                    except FileNotFoundError:
                        pass
                elif eski[1] in (winreg.REG_DWORD, winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                    winreg.SetValueEx(k, ad, 0, eski[1], eski[0])
        except OSError:
            hata += 1
    if yonetici:
        turler = {2: "Automatic", 3: "Manual", 4: "Disabled"}
        for ad, tur in yedek["servis"].items():
            if ad in SERVISLER and tur in turler and not powershell(
                    f"Set-Service -Name '{ad}' -StartupType {turler[tur]}"):
                hata += 1
        for anahtar, eski in yedek["ag"].items():
            try:
                ag_ayarla(*anahtar.split("|"), eski)
            except (RuntimeError, TypeError):
                hata += 1
    else:
        calistir(["powercfg", "/setactive", "SCHEME_BALANCED"])
    return hata


def _is(kimlik, grup, baslik, aciklama, islev, yonetici=False, kalici=False, onerilen=False):
    return {"id": kimlik, "grup": grup, "baslik": baslik, "aciklama": aciklama, "islev": islev,
            "yonetici": yonetici, "kalici": kalici, "onerilen": onerilen}


ISLEMLER = {i["id"]: i for i in (
    _is("oyun_modu", "fps", "Oyun Modu'nu aç", "Windows oyuna öncelik verir.", oyun_modu,
        onerilen=True),
    _is("kayit", "fps", "Arka plan oyun kaydını kapat", "Sürekli video kaydı FPS yer.",
        kayit_kapat, onerilen=True),
    _is("guc", "fps", "Yüksek performans güç planı",
        "Fişe takılıyken daha kararlı FPS. Dizüstünde pil ve ısı artar.", guc_plani,
        onerilen=True),
    _is("pencere", "fps", "Pencereli oyun iyileştirmesi",
        "Kenarlıksız pencerede gecikmeyi azaltabilir (Windows 11 ayarı).", pencere_iyilestirme,
        onerilen=True),
    _is("saydamlik", "fps", "Saydamlık efektlerini kapat", "Ekran kartına küçük bir rahatlama.",
        saydamlik_kapat, onerilen=True),
    _is("gorsel", "fps", "Windows animasyonlarını sadeleştir",
        "En iyi performans görünümü. Oturumu kapatıp açınca oturur.", gorsel_efekt_kapat),
    _is("fare", "fps", "Fare ivmesini kapat",
        "FPS artırmaz, nişan almayı tutarlı yapar. Oturumu kapatıp aç.", fare_ivmesi_kapat),
    _is("hags", "fps", "Donanım hızlandırmalı GPU zamanlaması",
        "Yeniden başlatma ister. Takılma artarsa geri al.", gpu_zamanlama, yonetici=True),
    _is("kisma", "fps", "Güç kısmayı kapat", "Windows programları yavaşlatmasın. Pil daha çabuk biter.",
        guc_kisma_kapat, yonetici=True),
    _is("temp", "fps", "Eski geçici dosyaları sil", "Geri alınamaz.", temp_temizle, kalici=True),

    _is("gamebar", "win", "Game Bar'ı kaldır", "Store'dan tekrar kurulabilir.", gamebar_kaldir,
        kalici=True),
    _is("xbox", "win", "Xbox uygulamalarını kaldır", "Giriş için gereken parça bırakılır.",
        xbox_kaldir, kalici=True),
    _is("xbox_servis", "win", "Xbox servislerini kapat", "Xbox/Game Pass oynuyorsan seçme.",
        lambda: servis_kapat("XblAuthManager", "XblGameSave", "XboxNetApiSvc"), yonetici=True),
    _is("copilot", "win", "Copilot'u kaldır ve kapat", "Store'dan tekrar kurulabilir.",
        copilot_kaldir, yonetici=True, kalici=True),
    _is("edge_arka", "win", "Edge arka planda çalışmasın", "Edge kalır, kapalıyken RAM yemez.",
        edge_arkaplan, yonetici=True, onerilen=True),
    _is("edge", "win", "Edge'i kaldırmayı dene",
        "Windows izin vermeyebilir; zorla silinmez.", edge_kaldir, yonetici=True, kalici=True),
    _is("servis", "win", "Gereksiz servisleri kapat", "Telemetri, harita, faks, demo servisi.",
        lambda: servis_kapat("DiagTrack", "MapsBroker", "Fax", "RetailDemo"), yonetici=True,
        onerilen=True),
    _is("arkaplan", "win", "Arka plan uygulamaları ve widget'lar",
        "Bazı Store uygulamalarından bildirim gelmeyebilir.", arkaplan_kapat, yonetici=True),

    _is("oneri", "win", "Reklam ve kendiliğinden uygulama kurmayı kapat",
        "Windows arkada öneri uygulaması indirmesin.", oneri_kapat, onerilen=True),
    _is("arama", "win", "Başlat menüsünde internet aramasını kapat", "Arama sadece bilgisayarında.",
        web_arama_kapat, yonetici=True),

    _is("teslimat", "ag", "Güncellemeleri başkalarına yüklemeyi kapat",
        "Windows arkada internetini paylaşmasın; ping dalgalanmasını azaltabilir.",
        teslimat_kapat, yonetici=True, onerilen=True),
    _is("kart", "ag", "Ağ kartında güç tasarrufunu kapat",
        "İnternet birkaç saniye kesilir. Kablolu bağlantıda işe yarar.", ag_kart_tasarrufu,
        yonetici=True),
    _is("dns", "ag", "DNS önbelleğini temizle", "Bağlantı sorunlarında dene.", dns_temizle),
)}


def islemleri_yap(kimlikler, atlanacak_kalici=False):
    sonuc = []
    for kimlik in kimlikler:
        i = ISLEMLER.get(kimlik)
        if not i:
            continue
        if atlanacak_kalici and i["kalici"]:
            sonuc.append([i["baslik"], False, "Geri yükleme noktası alınamadığı için atlandı."])
            continue
        try:
            i["islev"]()
            sonuc.append([i["baslik"], True, ""])
        except Exception as h:
            sonuc.append([i["baslik"], False, str(h)[:200]])
    return sonuc


class SHELLEXECUTEINFO(ctypes.Structure):
    _fields_ = [("cbSize", DWORD), ("fMask", DWORD), ("hwnd", c_void_p),
                ("lpVerb", ctypes.c_wchar_p), ("lpFile", ctypes.c_wchar_p),
                ("lpParameters", ctypes.c_wchar_p), ("lpDirectory", ctypes.c_wchar_p),
                ("nShow", ctypes.c_int), ("hInstApp", c_void_p), ("lpIDList", c_void_p),
                ("lpClass", ctypes.c_wchar_p), ("hkeyClass", c_void_p), ("dwHotKey", DWORD),
                ("hIcon", c_void_p), ("hProcess", c_void_p)]


def kendi_komutum():
    """(program, parametre listesi) - exe de .py de olsa kendini yeniden calistirir."""
    if getattr(sys, "frozen", False):
        return sys.executable, []
    w = Path(sys.executable).with_name("pythonw.exe")
    return str(w if w.exists() else sys.executable), [str(Path(__file__).resolve())]


def yonetici_calistir(istek):
    """Secilen islemler icin UAC onayiyla yardimci bir kopya calistirir ve bekler."""
    KLASOR.mkdir(parents=True, exist_ok=True)
    yol = KLASOR / "yonetici_istek.json"
    cevap = KLASOR / "yonetici_cevap.json"
    cevap.unlink(missing_ok=True)
    json_yaz(yol, istek)
    program, on = kendi_komutum()
    bilgi = SHELLEXECUTEINFO()
    bilgi.cbSize = ctypes.sizeof(bilgi)
    bilgi.fMask = 0x40  # SEE_MASK_NOCLOSEPROCESS
    bilgi.lpVerb = "runas"
    bilgi.lpFile = program
    bilgi.lpParameters = subprocess.list2cmdline(on + ["--yonetici", str(yol)])
    bilgi.nShow = 0
    kabuk = ctypes.windll.shell32
    kabuk.ShellExecuteExW.argtypes = [c_void_p]
    if not kabuk.ShellExecuteExW(byref(bilgi)) or not bilgi.hProcess:
        raise RuntimeError("Yönetici izni verilmedi.")
    cekirdek = ctypes.windll.kernel32
    cekirdek.WaitForSingleObject.argtypes = [c_void_p, DWORD]
    cekirdek.CloseHandle.argtypes = [c_void_p]
    cekirdek.WaitForSingleObject(bilgi.hProcess, 600_000)
    cekirdek.CloseHandle(bilgi.hProcess)
    sonuc = json_oku(cevap, None)
    cevap.unlink(missing_ok=True)
    if sonuc is None:
        raise RuntimeError("Yönetici işlemi sonuç döndürmedi.")
    return sonuc


def yonetici_modu(istek_yolu):
    """--yonetici ile acilan yardimci: yalnizca tanimli islemleri yapar."""
    istek = json_oku(istek_yolu, {})
    cevap = {"sonuc": [], "nokta": None, "hata": 0}
    try:
        if istek.get("geri_al"):
            cevap["hata"] = geri_al(True)
        else:
            kimlikler = [k for k in istek.get("islemler", []) if k in ISLEMLER
                         and ISLEMLER[k]["yonetici"]]
            cevap["nokta"] = powershell(
                "Enable-ComputerRestore -Drive ($env:SystemDrive + '\\'); "
                "Checkpoint-Computer -Description 'CasaLub' -RestorePointType MODIFY_SETTINGS",
                300)
            cevap["sonuc"] = islemleri_yap(kimlikler, atlanacak_kalici=not cevap["nokta"]
                                           and not istek.get("zorla"))
    finally:
        json_yaz(KLASOR / "yonetici_cevap.json", cevap)


# Kapatilabilecek bilinen arka plan programlari (oyun, Steam, anti-cheat listede yok)
AGIR = {"onedrive.exe": "OneDrive", "ms-teams.exe": "Teams", "skype.exe": "Skype",
        "spotify.exe": "Spotify", "discord.exe": "Discord", "chrome.exe": "Chrome",
        "msedge.exe": "Edge", "firefox.exe": "Firefox", "opera.exe": "Opera",
        "epicgameslauncher.exe": "Epic Games", "widgets.exe": "Widget'lar",
        "phoneexperiencehost.exe": "Telefon Bağlantısı"}


def acik_agirlar():
    s = calistir(["tasklist", "/fo", "csv", "/nh"])
    ram = {}
    for satir in csv.reader(s.stdout.splitlines()):
        if len(satir) >= 5:
            ad = satir[0].lower()
            ram[ad] = ram.get(ad, 0) + int(re.sub(r"\D", "", satir[4]) or 0)
    return [{"exe": e, "ad": ad, "mb": ram[e] // 1024} for e, ad in AGIR.items() if e in ram]


def steam_oyun_exe():
    """Steam kutuphanelerinden Rob Run'in exe yolunu bulur (yalniz dosya adlari okunur)."""
    deger = reg_oku("HKCU", r"Software\Valve\Steam", "SteamPath")
    if not deger:
        return None
    kokler = [Path(deger[0])]
    try:
        vdf = (kokler[0] / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8",
                                                                        errors="ignore")
        kokler += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf)]
    except OSError:
        pass
    for kok in kokler:
        try:
            acf = (kok / "steamapps" / f"appmanifest_{ROBRUN_APPID}.acf").read_text(
                encoding="utf-8", errors="ignore")
            klasor = re.search(r'"installdir"\s+"([^"]+)"', acf).group(1)
            oyun = kok / "steamapps" / "common" / klasor
            adaylar = [x for x in oyun.glob("*.exe") if (oyun / f"{x.stem}_Data").is_dir()]
            if adaylar:
                return str(adaylar[0])
        except (OSError, AttributeError):
            continue
    return None


# =====================================================================
# Ayarlar
# =====================================================================
TEMALAR = ["Soygun", "Noel", "Kutup", "Gece", "Orman", "Siyah"]


def ayar_yukle():
    """Eski surumlerin ayarlarini da okur."""
    v = json_oku(AYAR_DOSYASI, {})
    if not isinstance(v, dict):
        v = {}
    a = {"nisan": temizle_nisan(v.get("nisan")), "nisan_acik": v.get("nisan_acik", True) is True,
         "renk": temizle_renk(v.get("renk")), "renk_acik": False,
         "hud": temizle_hud(v.get("hud")), "configler": {},
         "oyuna_gore": v.get("oyuna_gore", True) is True,
         "adres": v.get("adres") if isinstance(v.get("adres"), str) else "1.1.1.1",
         "guvenli": v.get("guvenli") is True, "kucult": v.get("kucult") is True,
         "basik": None, "basik_mod": "kapali", "basik_telafi": v.get("basik_telafi", True) is True,
         "yapildi": [], "oyun_exe": "", "depo": "", "yazar": "Anonim", "marka": APP_ADI}
    for ad, paket in (v.get("configler") or {}).items():
        try:
            a["configler"][temizle_ad(ad)] = temizle_paket(paket)
        except ValueError:
            pass
    for ad, nisan in (v.get("profiller") or {}).items():  # eski surum profilleri
        a["configler"].setdefault(temizle_ad(ad), {"ad": temizle_ad(ad), "tur": "nisan",
                                                   "nisan": temizle_nisan(nisan)})
    b = v.get("basik")
    if isinstance(b, dict) and all(isinstance(b.get(x), int) for x in ("en", "boy", "hz")):
        a["basik"] = {x: b[x] for x in ("en", "boy", "hz")}
    if v.get("basik_mod") in ("kapali", "acikken", "onde"):
        a["basik_mod"] = v["basik_mod"]
    if isinstance(v.get("yapildi"), list):
        a["yapildi"] = [str(x)[:40] for x in v["yapildi"]][:100]
    for ad in ("oyun_exe", "depo", "yazar"):
        if isinstance(v.get(ad), str):
            a[ad] = v[ad][:300]
    g = v.get("gorunum") if isinstance(v.get("gorunum"), dict) else {}
    a["gorunum"] = {
        "tema": g.get("tema") if g.get("tema") in TEMALAR + ["Resim"] else "Soygun",
        "dosya": g.get("dosya") if isinstance(g.get("dosya"), str) else "",
        "animasyon": g.get("animasyon", True) is not False,
        "vurgu": g.get("vurgu") if isinstance(g.get("vurgu"), str)
        and RENK_KODU.fullmatch(g.get("vurgu")) else "#f5a524"}
    if v.get("marka") != APP_ADI:  # yeni gorunum bir kez uygulanir
        a["gorunum"].update(tema="Soygun", vurgu="#f5a524")
    return a


# =====================================================================
# Ekrana cizen motor (tek is parcacigi: pencereler, renk, cozunurluk, tuslar)
# =====================================================================
class Motor(threading.Thread):
    def __init__(self, ayar):
        super().__init__(daemon=True)
        self.ayar = ayar
        self.kilit = threading.RLock()
        self.kuyruk = queue.Queue()
        self.degisen = {"nisan", "renk", "hud"}
        self.bitir = threading.Event()
        self.hazir = threading.Event()
        self.kaydet_zamani = None
        self.istatistik = {"cpu": 0, "ram": 0, "gyuk": None, "gsic": None, "ping": None,
                           "pingler": []}
        self.oyun_var = False
        self.oyun_onde = False
        self.onay_bitis = None
        self.basik_elle = None  # F10 ile elle acilip kapatildiysa otomatik mod karismaz
        self.hata = ""
        self.pencere_kucult = None
        self.yatay_en_son = 1.0

    # ---- disaridan ----
    def isaretle(self, *adlar, kaydet=True):
        with self.kilit:
            self.degisen.update(adlar)
            if kaydet:
                self.kaydet_zamani = time.monotonic() + 0.8

    def yaptir(self, islev):
        """islevi motor parcaciginda calistirip sonucunu dondurur."""
        bitti, kutu = threading.Event(), {}
        self.kuyruk.put((islev, bitti, kutu))
        if not bitti.wait(20):
            raise RuntimeError("Ekran motoru yanıt vermedi.")
        if "hata" in kutu:
            raise kutu["hata"]
        return kutu.get("sonuc")

    def kaydet(self):
        with self.kilit:
            self.kaydet_zamani = None
            try:
                json_yaz(AYAR_DOSYASI, self.ayar)
            except OSError as h:
                self.hata = f"Ayarlar kaydedilemedi: {h}"

    # ---- ic ----
    def run(self):
        try:
            self._kur()
        except Exception as h:
            self.hata = f"Nişangah başlatılamadı: {h}"
            self.hazir.set()
            return
        self.hazir.set()
        sonraki = sonraki_hud = 0.0
        while not self.bitir.is_set():
            try:
                self._mesajlar()
                self._kuyruk()
                self._tuslar()
                simdi = time.monotonic()
                if self.degisen:
                    self._uygula()
                if simdi >= sonraki:
                    sonraki = simdi + 0.4
                    self._oyun()
                    self._konumla()
                if simdi >= sonraki_hud:
                    sonraki_hud = simdi + 1.0
                    self._hud()
                if self.onay_bitis and simdi > self.onay_bitis:
                    self.onay_bitis = None
                    self._basik_kapat()
                if self.kaydet_zamani and simdi >= self.kaydet_zamani:
                    self.kaydet()
            except Exception as h:  # motor hicbir hatada durmasin
                self.hata = str(h)[:200]
                time.sleep(0.5)
            time.sleep(0.015)
        self._kapat()

    def _kur(self):
        self.a = api32()
        self.nisan_kat = Katman()
        self.hud_kat = Katman()
        self.renkler = RenkMotoru()
        self.ekran = Ekran()
        if self.ekran.bayrak.exists():
            self.ekran.kapat()
        self.tus_onceki = {}
        self.resim = None
        self.hud_resim = None
        self.hud_goruluyor = False
        self.uyardi = False

    def _mesajlar(self):
        m = MESAJ()
        while self.a.u.PeekMessageW(byref(m), None, 0, 0, 1):
            self.a.u.TranslateMessage(byref(m))
            self.a.u.DispatchMessageW(byref(m))

    def _kuyruk(self):
        while not self.kuyruk.empty():
            islev, bitti, kutu = self.kuyruk.get()
            try:
                kutu["sonuc"] = islev()
            except Exception as h:
                kutu["hata"] = h
            bitti.set()

    def _tuslar(self):
        for tus, islev in ((0x77, self.nisan_degistir), (0x78, self.renk_degistir),
                           (0x79, self.basik_degistir)):  # F8, F9, F10
            basili = bool(self.a.u.GetAsyncKeyState(tus) & 0x8000)
            if basili and not self.tus_onceki.get(tus):
                islev()
            self.tus_onceki[tus] = basili

    def nisan_degistir(self):
        self.ayar["nisan_acik"] = not self.ayar["nisan_acik"]
        self.isaretle("nisan")

    def renk_degistir(self):
        self.ayar["renk_acik"] = not self.ayar["renk_acik"] and not self.ayar["guvenli"]
        self.isaretle("renk", kaydet=False)

    def basik_degistir(self):
        try:
            if self.ekran.aktif:
                self.basik_elle = False
                self._basik_kapat()
            elif self.ayar["basik"] and not self.ayar["guvenli"]:
                self.basik_elle = True
                self._basik_ac(**self.ayar["basik"])
        except RuntimeError as h:
            self.hata = str(h)

    def _basik_ac(self, en, boy, hz):
        self.ekran.ac(en, boy, hz)
        self.degisen.update(("nisan", "renk", "hud"))

    def _basik_kapat(self):
        self.onay_bitis = None
        self.ekran.kapat()
        self.degisen.update(("nisan", "renk", "hud"))

    def _uygula(self):
        with self.kilit:
            degisen, self.degisen = self.degisen, set()
            nisan = dict(self.ayar["nisan"])
        if "renk" in degisen:
            if self.ayar["renk_acik"]:
                matris, gama = self.renkler.uygula(self.ayar["renk"])
                if not matris:
                    self.hata = "Renk efekti bu bilgisayarda uygulanamadı."
                elif not gama:
                    self.hata = "Gama uygulanamadı (HDR açık olabilir)."
            else:
                self.renkler.sifirla()
        if "nisan" in degisen:
            telafi = self.ekran.yatay_telafi() if self.ayar["basik_telafi"] else 1.0
            self.resim = nisan_resmi(nisan, telafi)
            self.nisan_kat.goster(self.ayar["nisan_acik"])
            self._konumla()
        if "hud" in degisen:
            self._hud()

    def _oyun(self):
        hwnd = oyun_penceresi()
        onde = bool(hwnd) and self.a.u.GetForegroundWindow() == hwnd
        if hwnd and not self.oyun_var:
            if self.ayar["kucult"] and self.pencere_kucult:
                self.pencere_kucult()
        if not hwnd:
            self.basik_elle = None
        self.oyun_var, self.oyun_onde, self.hwnd_oyun = bool(hwnd), onde, hwnd
        mod = self.ayar["basik_mod"]
        if (mod == "kapali" or not self.ayar["basik"] or self.basik_elle is not None
                or self.onay_bitis or self.ayar["guvenli"]):
            return
        istenen = self.oyun_var if mod == "acikken" else self.oyun_onde
        try:
            if istenen and not self.ekran.aktif:
                self._basik_ac(**self.ayar["basik"])
            elif not istenen and self.ekran.aktif:
                self._basik_kapat()
        except RuntimeError as h:
            self.hata = str(h)
            self.basik_elle = False

    def _alan(self):
        """Nisangahin ve bilginin oturacagi dikdortgen: oyun penceresi ya da ekran."""
        u = self.a.u
        hwnd = getattr(self, "hwnd_oyun", None)
        if self.ayar["oyuna_gore"] and hwnd and not u.IsIconic(hwnd):
            r, p = DIKDORTGEN(), NOKTA(0, 0)
            if u.GetClientRect(hwnd, byref(r)) and u.ClientToScreen(hwnd, byref(p)):
                if r.right > u.GetSystemMetrics(0) + 8:
                    if self.ekran.aktif and not self.uyardi:
                        self.uyardi = True
                        self.hata = ("Oyun hâlâ geniş çözünürlükte, sağ taraf kesilir. "
                                     "Basık Ekran sayfasındaki başlatma seçeneğini kullan.")
                elif r.right > 300 and r.bottom > 200:
                    return p.x, p.y, r.right, r.bottom
        return 0, 0, u.GetSystemMetrics(0), u.GetSystemMetrics(1)

    def _konumla(self):
        if self.resim is not None and self.ayar["nisan_acik"]:
            x, y, en, boy = self._alan()
            n = self.ayar["nisan"]
            self.nisan_kat.ciz(self.resim, x + en // 2 - self.resim.width // 2 + n["x"],
                               y + boy // 2 - self.resim.height // 2 + n["y"], n["opaklik"])
            self.nisan_kat.ustte_tut()

    def _hud(self):
        h = self.ayar["hud"]
        i = self.istatistik
        yazi = {
            "ping": "Ping -" if i["ping"] is None else f"Ping {i['ping']} ms",
            "cpu": f"CPU %{i['cpu']}", "ram": f"RAM %{i['ram']}",
            "gsic": "GPU -°C" if i["gsic"] is None else f"GPU {i['gsic']}°C",
            "gyuk": "GPU -" if i["gyuk"] is None else f"GPU %{i['gyuk']}",
            "saat": time.strftime("%H:%M"), "tarih": time.strftime("%d.%m.%Y")}
        satirlar = [(yazi[a], h["renkler"][a]) for a in BILGILER if a in h["secili"]]
        acik = h["acik"] and bool(satirlar)
        self.hud_kat.goster(acik)
        if not acik:
            return
        resim = bilgi_resmi(satirlar, h["yatay"], h["boyut"])
        x, y, en, boy = self._alan()
        px = x + 8 if h["kose"].startswith("Sol") else x + en - resim.width - 8
        py = y + 8 if h["kose"].endswith("üst") else y + boy - resim.height - 8
        self.hud_kat.ciz(resim, px, py, h["opaklik"])
        self.hud_kat.ustte_tut()

    def _kapat(self):
        for islev in (self.renkler.sifirla,
                      lambda: self.ekran.aktif and self.ekran.kapat(),
                      self.nisan_kat.sil, self.hud_kat.sil, self.kaydet):
            try:
                islev()
            except Exception:
                pass


class Izleyici(threading.Thread):
    """CPU/RAM/GPU ve ping olcumu."""

    def __init__(self, motor):
        super().__init__(daemon=True)
        self.motor = motor

    def run(self):
        olcer = Olcer()
        try:
            gpu = GpuOlcer()
        except Exception:
            gpu = None
        threading.Thread(target=self._ping, daemon=True).start()
        sayac = 0
        while not self.motor.bitir.is_set():
            i = self.motor.istatistik
            try:
                i["cpu"], i["ram"] = olcer.cpu(), olcer.ram()
                if gpu and sayac % 2 == 0:
                    i["gyuk"] = gpu.kullanim()
                    i["gsic"] = gpu.sicaklik()
            except Exception:
                pass
            sayac += 1
            time.sleep(1)

    def _ping(self):
        while not self.motor.bitir.is_set():
            ms = ping_olc(self.motor.ayar["adres"])
            i = self.motor.istatistik
            i["ping"] = None if ms is None else round(ms)
            i["pingler"] = (i["pingler"] + [i["ping"]])[-60:]
            time.sleep(1)


# =====================================================================
# Arayuz ile Python arasindaki kopru
# =====================================================================
def api_yontemi(islev):
    """Hatalari arayuze anlasilir sekilde dondurur."""
    def sar(self, *args):
        try:
            sonuc = islev(self, *args)
            return {"ok": True, "veri": sonuc}
        except (ValueError, RuntimeError) as h:
            return {"ok": False, "hata": str(h)}
        except OSError as h:
            return {"ok": False, "hata": f"Bağlantı ya da dosya hatası: {h}"[:250]}
        except Exception as h:
            return {"ok": False, "hata": f"Beklenmeyen hata: {type(h).__name__}: {h}"[:250]}
    sar.__name__ = islev.__name__
    return sar


class Api:
    # Alt cizgili alanlar arayuze acilmaz.
    def __init__(self, motor):
        self._motor = motor
        self._pencere = None
        self._hazirlar = hazir_nisanlar()
        self._kucukler = None
        self._kilit = threading.Lock()

    @property
    def _ayar(self):
        return self._motor.ayar

    def _bilgi(self):
        a = self._ayar
        with self._motor.kilit:
            kopya = json.loads(json.dumps(a))
        kopya["arka_resim"] = self._arka_resim(a["gorunum"])
        return kopya

    @staticmethod
    def _arka_resim(g):
        if g["tema"] != "Resim" or not g["dosya"]:
            return ""
        try:
            r = Image.open(g["dosya"]).convert("RGB")
            r.thumbnail((1920, 1200))
            b = io.BytesIO()
            r.save(b, "JPEG", quality=82)
            return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
        except Exception:
            return ""

    # ---------- genel ----------
    @api_yontemi
    def baslat(self):
        if self._kucukler is None:
            self._kucukler = [dict(h, resim=png_adresi(nisan_resmi(h["veri"])))
                              for h in self._hazirlar]
        return {"ayar": self._bilgi(), "surum": SURUM, "hazirlar": self._kucukler,
                "renkler": NISAN_RENKLERI, "stiller": STILLER, "hazir_renkler": HAZIR_RENKLER,
                "renk_sinir": RENK_SINIR, "nisan_sinir": NISAN_SINIR,
                "bilgiler": BILGILER, "koseler": KOSELER, "temalar": TEMALAR,
                "paketler": hazir_paketler(), "depo_sabit": GITHUB_DEPO,
                "piksel_hazir": {ad: piksel_yap(s) for ad, s in PIKSEL_SEKILLERI.items()},
                "islemler": [{k: v for k, v in i.items() if k != "islev"}
                             for i in ISLEMLER.values()]}

    @api_yontemi
    def durum(self):
        m = self._motor
        hata, m.hata = m.hata, ""
        a = self._ayar
        return {"istatistik": m.istatistik, "oyun_var": m.oyun_var, "hata": hata,
                "nisan_acik": a["nisan_acik"], "renk_acik": a["renk_acik"],
                "basik_aktif": list(m.ekran.aktif) if hasattr(m, "ekran") and m.ekran.aktif else None,
                "onay": max(0, int(m.onay_bitis - time.monotonic()) + 1) if m.onay_bitis else 0}

    @api_yontemi
    def ayarla(self, ad, deger):
        a = self._ayar
        with self._motor.kilit:
            if ad in ("oyuna_gore", "kucult", "basik_telafi", "nisan_acik"):
                a[ad] = bool(deger)
            elif ad == "guvenli":
                a[ad] = bool(deger)
                if a[ad]:
                    a["renk_acik"], a["basik_mod"] = False, "kapali"
            elif ad == "renk_acik":
                if deger and a["guvenli"]:
                    raise ValueError("Güvenli mod açıkken renk efekti kapalı kalır.")
                a[ad] = bool(deger)
            elif ad == "basik_mod":
                if deger not in ("kapali", "acikken", "onde"):
                    raise ValueError("Geçersiz seçim")
                if deger != "kapali" and not a["basik"]:
                    raise ValueError("Önce bir çözünürlük seçip 'Dene' ve 'Kalsın' de.")
                if deger != "kapali" and a["guvenli"]:
                    raise ValueError("Güvenli mod açıkken otomatik basık ekran kapalı kalır.")
                a[ad] = deger
                self._motor.basik_elle = None
            elif ad == "adres":
                adres = str(deger).strip()
                if not re.fullmatch(r"[A-Za-z0-9.\-]{1,100}", adres):
                    raise ValueError("Geçersiz adres")
                a[ad] = adres
                self._motor.istatistik["pingler"] = []
            elif ad == "yazar":
                a[ad] = temizle_ad(deger, 24, "Anonim")
            elif ad == "depo":
                a[ad] = Topluluk.depo_temizle(str(deger))
            elif ad == "yapildi":
                a[ad] = [str(x)[:40] for x in deger][:100]
            else:
                raise ValueError("Bilinmeyen ayar")
        self._motor.isaretle("nisan", "renk", "hud")
        return self._bilgi()

    @api_yontemi
    def gorunum(self, veri):
        g = self._ayar["gorunum"]
        if veri.get("tema") in TEMALAR or (veri.get("tema") == "Resim" and g["dosya"]):
            g["tema"] = veri["tema"]
        if "animasyon" in veri:
            g["animasyon"] = bool(veri["animasyon"])
        if isinstance(veri.get("vurgu"), str) and RENK_KODU.fullmatch(veri["vurgu"]):
            g["vurgu"] = veri["vurgu"]
        self._motor.isaretle()
        return self._bilgi()

    def _dosya_sec(self, turler):
        tur = getattr(webview, "FileDialog", None)
        tur = tur.OPEN if tur else webview.OPEN_DIALOG
        yol = self._pencere.create_file_dialog(tur, file_types=turler)
        return (yol if isinstance(yol, str) else yol[0]) if yol else None

    @api_yontemi
    def arka_sec(self):
        yol = self._dosya_sec(("Resimler (*.png;*.jpg;*.jpeg;*.bmp;*.webp)",))
        if yol:
            Image.open(yol).verify()
            self._ayar["gorunum"].update(tema="Resim", dosya=yol)
            self._motor.isaretle()
        return self._bilgi()

    # ---------- nisangah ----------
    @api_yontemi
    def nisan(self, degisim):
        with self._motor.kilit:
            self._ayar["nisan"] = temizle_nisan(degisim, self._ayar["nisan"])
            sonuc = dict(self._ayar["nisan"])
        self._motor.isaretle("nisan")
        return sonuc

    @api_yontemi
    def hazir_sec(self, kimlik):
        h = next((x for x in self._hazirlar if x["id"] == kimlik), None)
        if not h:
            raise ValueError("Bulunamadı")
        with self._motor.kilit:
            eski = self._ayar["nisan"]
            yeni = temizle_nisan(h["veri"])
            yeni.update(x=eski["x"], y=eski["y"])
            self._ayar["nisan"] = yeni
            self._ayar["nisan_acik"] = True
        self._motor.isaretle("nisan")
        return yeni

    @api_yontemi
    def onizleme(self, nisan=None):
        n = temizle_nisan(nisan) if nisan else self._ayar["nisan"]
        return png_adresi(nisan_resmi(n))

    @api_yontemi
    def resim_yukle(self):
        yol = self._dosya_sec(("Resimler (*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp)",))
        if not yol:
            return None
        if os.path.getsize(yol) > 8_000_000:
            raise ValueError("Resim 8 MB'tan büyük.")
        resim = Image.open(yol)
        if resim.width * resim.height > 16_000_000:
            raise ValueError("Resim çok büyük.")
        with self._motor.kilit:
            self._ayar["nisan"] = temizle_nisan(
                {"resim": resim_kodla(resim), "stil": "Resim", "uzunluk": 10},
                self._ayar["nisan"])
            sonuc = dict(self._ayar["nisan"])
        self._motor.isaretle("nisan")
        return sonuc

    # ---------- renk ----------
    @api_yontemi
    def renk(self, degisim, hazir=None):
        with self._motor.kilit:
            if hazir in HAZIR_RENKLER:
                self._ayar["renk"] = temizle_renk(HAZIR_RENKLER[hazir])
            else:
                self._ayar["renk"] = temizle_renk(degisim, self._ayar["renk"])
            if not self._ayar["guvenli"]:
                self._ayar["renk_acik"] = True
        self._motor.isaretle("renk")
        return {"renk": self._ayar["renk"], "renk_acik": self._ayar["renk_acik"]}

    @api_yontemi
    def renk_onizleme(self):
        return onizleme_filtreleri(self._ayar["renk"], self._ayar["renk_acik"])

    # ---------- ekran bilgisi ----------
    @api_yontemi
    def hud(self, degisim):
        with self._motor.kilit:
            self._ayar["hud"] = temizle_hud(degisim, self._ayar["hud"])
        self._motor.isaretle("hud")
        return self._ayar["hud"]

    # ---------- basik ekran ----------
    @api_yontemi
    def modlar(self):
        return self._motor.yaptir(self._motor.ekran.modlar)

    @api_yontemi
    def basik_dene(self, en, boy, hz):
        if self._ayar["guvenli"]:
            raise ValueError("Güvenli mod açıkken basık ekran kapalı. Ayarlar'dan kapatabilirsin.")
        m = self._motor

        def dene():
            liste = m.ekran.modlar()["modlar"]
            if not any((x["en"], x["boy"], x["hz"]) == (en, boy, hz) for x in liste):
                raise ValueError("Bu çözünürlük listede yok.")
            m.basik_elle = True
            m._basik_ac(en, boy, hz)
            m.deneme = {"en": en, "boy": boy, "hz": hz}
            m.onay_bitis = time.monotonic() + 15
        m.yaptir(dene)

    @api_yontemi
    def basik_onayla(self):
        m = self._motor

        def onayla():
            if not (m.ekran.aktif and m.onay_bitis):
                raise ValueError("Süre doldu, tekrar dene.")
            m.onay_bitis = None
            self._ayar["basik"] = m.deneme
            m.isaretle()
        m.yaptir(onayla)
        return self._bilgi()

    @api_yontemi
    def basik_kapat(self):
        m = self._motor

        def kapat():
            m.basik_elle = False
            m._basik_kapat()
        m.yaptir(kapat)

    @api_yontemi
    def basik_ac(self):
        if not self._ayar["basik"]:
            raise ValueError("Önce Basık Ekran sayfasında bir çözünürlük onayla.")
        if self._ayar["guvenli"]:
            raise ValueError("Güvenli mod açık.")
        m = self._motor

        def ac():
            m.basik_elle = True
            m._basik_ac(**self._ayar["basik"])
        m.yaptir(ac)

    # ---------- oyun ve sistem ----------
    @api_yontemi
    def oyunu_baslat(self):
        os.startfile(f"steam://rungameid/{ROBRUN_APPID}")

    @api_yontemi
    def yap(self, kimlikler, zorla=False):
        if not self._kilit.acquire(blocking=False):
            raise RuntimeError("Önceki işlem hâlâ sürüyor.")
        try:
            secilen = [k for k in kimlikler if k in ISLEMLER]
            sonuc = islemleri_yap([k for k in secilen if not ISLEMLER[k]["yonetici"]])
            yonetici = [k for k in secilen if ISLEMLER[k]["yonetici"]]
            nokta = None
            if yonetici:
                try:
                    c = yonetici_calistir({"islemler": yonetici, "zorla": bool(zorla)})
                    sonuc += c["sonuc"]
                    nokta = c["nokta"]
                except RuntimeError as h:
                    sonuc += [[ISLEMLER[k]["baslik"], False, str(h)] for k in yonetici]
            return {"sonuc": sonuc, "nokta": nokta}
        finally:
            self._kilit.release()

    @api_yontemi
    def geri_al(self):
        if not self._kilit.acquire(blocking=False):
            raise RuntimeError("Önceki işlem hâlâ sürüyor.")
        try:
            y = yedek_oku()
            hata = geri_al(False)
            if y["servis"] or y["ag"] or any(
                    k.startswith("HKEY_LOCAL") or "|Software\\Policies" in k for k in y["reg"]):
                hata += yonetici_calistir({"geri_al": True}).get("hata", 0)
            return {"hata": hata}
        finally:
            self._kilit.release()

    @api_yontemi
    def agirlar(self):
        return acik_agirlar()

    @api_yontemi
    def program_kapat(self, exeler):
        for exe in exeler:
            if exe in AGIR:
                calistir(["taskkill", "/im", exe] + ([] if exe in ("chrome.exe", "firefox.exe",
                         "msedge.exe", "opera.exe") else ["/f"]))
        time.sleep(1.5)
        return acik_agirlar()

    @api_yontemi
    def oyun_exe_bul(self, elle=False):
        if elle:
            yol = self._dosya_sec(("Oyun (*.exe)",))
        else:
            yol = steam_oyun_exe()
            if not yol:
                raise ValueError("Rob Run bulunamadı. 'Elle seç' ile oyunun exe dosyasını göster.")
        if yol:
            self._ayar["oyun_exe"] = os.path.normpath(yol)
            self._motor.isaretle()
        return self._ayar["oyun_exe"]

    @api_yontemi
    def oyun_exe_ayari(self, tur):
        exe = self._ayar["oyun_exe"]
        if not (exe.lower().endswith(".exe") and os.path.isfile(exe)):
            raise ValueError("Önce oyunun exe dosyasını bul.")
        if tur == "gpu":
            reg_yaz("HKCU", _GPU_TERCIH, exe, "GpuPreference=2;")
        elif tur == "tamekran":
            reg_yaz("HKCU", _KATMANLAR, exe, "~ DISABLEDXMAXIMIZEDWINDOWEDMODE")
        else:
            raise ValueError("Bilinmeyen ayar")

    @api_yontemi
    def ac(self, hedef):
        """Yalnizca bu listedeki sayfa ve panelleri acar."""
        adresler = {
            "grafik": "ms-settings:display-advancedgraphics", "ekran": "ms-settings:display",
            "oyunmodu": "ms-settings:gaming-gamemode", "guc": "ms-settings:powersleep",
            "baslangic": "ms-settings:startupapps", "depolama": "ms-settings:storagesense",
            "nvidia": "shell:AppsFolder\\NVIDIACorp.NVIDIAControlPanel_56jybvy8sckqj"
                      "!NVIDIACorp.NVIDIAControlPanel",
            "intel": r"C:\Program Files\Intel\Intel Graphics Software\IntelGraphicsSoftware.exe",
            "yalitim": "windowsdefender://coreisolation",
            "kefir_overlay": "https://kefirgames.helpshift.com/hc/en/14-rob-run/faq/"
                             "1408-can-i-use-crosshair-x/",
            "kefir_ban": "https://kefirgames.helpshift.com/hc/en/14-rob-run/faq/"
                         "1384-rob-run-ban-policy/"}
        if hedef not in adresler:
            raise ValueError("Bilinmeyen sayfa")
        try:
            os.startfile(adresler[hedef])
        except OSError:
            raise RuntimeError("Açılamadı. Bu program bilgisayarda kurulu olmayabilir; "
                               "Başlat menüsünden ara.")

    # ---------- configler ve topluluk ----------
    def _simdiki_paket(self, ad, parcalar):
        p = {"ad": ad, "tur": "nisan" if list(parcalar) == ["nisan"] else "config"}
        for parca in parcalar:
            if parca in ("nisan", "renk", "hud"):
                p[parca] = self._ayar[parca]
        return temizle_paket(p)

    @api_yontemi
    def config_kaydet(self, ad, parcalar):
        ad = temizle_ad(ad)
        with self._motor.kilit:
            self._ayar["configler"][ad] = self._simdiki_paket(ad, parcalar)
        self._motor.isaretle()
        return self._bilgi()

    def _paketi_uygula(self, p):
        with self._motor.kilit:
            a = self._ayar
            if "nisan" in p:
                a["nisan"] = temizle_nisan(p["nisan"])
                a["nisan_acik"] = True
            if "renk" in p:
                a["renk"] = temizle_renk(p["renk"])
                a["renk_acik"] = a["renk"] != RENK_VARSAYILAN and not a["guvenli"]
            if "hud" in p:
                a["hud"] = temizle_hud(p["hud"])
        self._motor.isaretle("nisan", "renk", "hud")

    @api_yontemi
    def config_uygula(self, ad):
        if ad not in self._ayar["configler"]:
            raise ValueError("Config bulunamadı")
        self._paketi_uygula(self._ayar["configler"][ad])
        return self._bilgi()

    @api_yontemi
    def config_sil(self, ad):
        with self._motor.kilit:
            self._ayar["configler"].pop(ad, None)
        self._motor.isaretle()
        return self._bilgi()

    @api_yontemi
    def config_adlandir(self, ad, yeni):
        yeni = temizle_ad(yeni)
        with self._motor.kilit:
            c = self._ayar["configler"]
            if ad not in c:
                raise ValueError("Config bulunamadı")
            if yeni != ad and yeni in c:
                raise ValueError("Bu isimde bir config var.")
            c[yeni] = dict(c.pop(ad), ad=yeni)
        self._motor.isaretle()
        return self._bilgi()

    @api_yontemi
    def kod_al(self, ad=None, parcalar=None):
        if ad:
            if ad not in self._ayar["configler"]:
                raise ValueError("Config bulunamadı")
            return kod_uret(self._ayar["configler"][ad])
        return kod_uret(self._simdiki_paket("Paylaşım", parcalar or ["nisan"]))

    def _ekle(self, p):
        c = self._ayar["configler"]
        ad, i = p["ad"], 2
        while ad in c:
            ad, i = f"{p['ad'][:36]} {i}", i + 1
        c[ad] = dict(p, ad=ad)
        self._motor.isaretle()

    @api_yontemi
    def kod_yukle(self, kod, kaydet=True):
        p = kod_coz(kod)
        self._paketi_uygula(p)
        if kaydet:
            self._ekle(p)
        return self._bilgi()

    @api_yontemi
    def dosyaya_aktar(self, ad):
        p = self._ayar["configler"].get(ad)
        if not p:
            raise ValueError("Config bulunamadı")
        tur = getattr(webview, "FileDialog", None)
        tur = tur.SAVE if tur else webview.SAVE_DIALOG
        guvenli_ad = re.sub(r"[^\w\- ]", "", ad).strip() or "config"
        yol = self._pencere.create_file_dialog(tur, save_filename=f"{guvenli_ad}.casalub")
        if not yol:
            return False
        Path(yol if isinstance(yol, str) else yol[0]).write_text(kod_uret(p), encoding="utf-8")
        return True

    @api_yontemi
    def dosyadan_al(self):
        yol = self._dosya_sec(("CasaLub config (*.casalub;*.bayhub;*.txt)",))
        if yol:
            if os.path.getsize(yol) > 200_000:
                raise ValueError("Dosya çok büyük.")
            self._ekle(kod_coz(Path(yol).read_text(encoding="utf-8")))
        return self._bilgi()

    def _depo(self):
        depo = GITHUB_DEPO or self._ayar["depo"]
        if not depo:
            raise ValueError("GitHub deposu henüz ayarlanmadı (Topluluk sayfası).")
        return Topluluk.depo_temizle(depo)

    @api_yontemi
    def topluluk_listele(self):
        liste = Topluluk.listele(self._depo())
        for x in liste:
            paket = x.pop("paket")
            x["resim"] = png_adresi(nisan_resmi(paket["nisan"])) if "nisan" in paket else ""
        return liste

    @api_yontemi
    def topluluk_paylas(self, ad, config_adi=None):
        paket = (self._ayar["configler"].get(config_adi) if config_adi
                 else self._simdiki_paket(temizle_ad(ad), ["nisan", "renk", "hud"]))
        if not paket:
            raise ValueError("Config bulunamadı")
        kod = kod_uret(paket)
        url, elle = Topluluk.paylasim_adresi(self._depo(), ad, kod)
        os.startfile(url)
        return {"kod": kod if elle else ""}

    @api_yontemi
    def paket_resimleri(self):
        sonuc = {}
        for ad, p in list(self._ayar["configler"].items()):
            if "nisan" in p:
                sonuc[ad] = png_adresi(nisan_resmi(p["nisan"]))
        for x in hazir_paketler():
            sonuc["#" + x["ad"]] = png_adresi(nisan_resmi(x["paket"]["nisan"]))
        return sonuc

    @api_yontemi
    def kisayol(self):
        kisayol_yap(zorla=True)


# =====================================================================
# Baslangic
# =====================================================================
def kisayol_yap(zorla=False):
    """Masaustune Bayhub kisayolu (hedef degisirse yenilenir)."""
    program, parametre = kendi_komutum()
    parametre = subprocess.list2cmdline(parametre)
    imza = f"{program} {parametre}"
    bayrak = KLASOR / "kisayol3.txt"
    powershell("$d = [Environment]::GetFolderPath('Desktop'); "
               "Remove-Item (Join-Path $d 'Bayhub.lnk') -ErrorAction SilentlyContinue")
    try:
        if not zorla and bayrak.read_text(encoding="utf-8") == imza:
            return
    except OSError:
        pass
    KLASOR.mkdir(parents=True, exist_ok=True)
    simge = KLASOR / "CasaLub.ico"
    simge.write_bytes(base64.b64decode(IKON_ICO))

    def t(s):
        return "'" + str(s).replace("'", "''") + "'"

    tamam = powershell(
        "$k = New-Object -ComObject WScript.Shell; "
        "$l = $k.CreateShortcut((Join-Path $k.SpecialFolders('Desktop') 'CasaLub.lnk')); "
        f"$l.TargetPath = {t(program)}; $l.Arguments = {t(parametre)}; "
        f"$l.IconLocation = {t(simge)}; $l.WorkingDirectory = {t(Path(program).parent)}; $l.Save()")
    if tamam:
        bayrak.write_text(imza, encoding="utf-8")
    elif zorla:
        raise RuntimeError("Kısayol oluşturulamadı.")


def tek_ornek():
    a = api32()
    a.k.CreateMutexW.argtypes = [c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    a.k.CreateMutexW.restype = c_void_p
    kilit = a.k.CreateMutexW(None, 0, "Local\\CasaLubTekOrnek")
    if ctypes.get_last_error() == 183:  # zaten acik
        hwnd = a.u.FindWindowW(None, APP_ADI)
        if hwnd:
            a.u.ShowWindow(hwnd, 9)
            a.u.SetForegroundWindow(hwnd)
        sys.exit(0)
    return kilit


def main():
    global KLASOR, AYAR_DOSYASI, YEDEK_DOSYASI
    if len(sys.argv) > 2 and sys.argv[1] == "--yonetici":
        istek = Path(sys.argv[2]).resolve()
        KLASOR = istek.parent
        AYAR_DOSYASI, YEDEK_DOSYASI = KLASOR / "ayar.json", KLASOR / "yedek.json"
        yonetici_modu(istek)
        return
    dpi_farkinda()
    kilit = tek_ornek()  # noqa: F841 - uygulama kapanana kadar tutulur
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CasaLub.App")
    except (AttributeError, OSError):
        pass
    KLASOR.mkdir(parents=True, exist_ok=True)
    motor = Motor(ayar_yukle())
    motor.start()
    motor.hazir.wait(10)
    Izleyici(motor).start()

    def kapanis():
        motor.bitir.set()
        motor.join(5)

    atexit.register(kapanis)
    simge = KLASOR / "CasaLub.ico"
    try:
        simge.write_bytes(base64.b64decode(IKON_ICO))
    except OSError:
        pass
    api = Api(motor)
    pencere = webview.create_window(APP_ADI, html=sayfa(), js_api=api, width=1200, height=800,
                                    min_size=(940, 640), background_color="#0a1020")
    api._pencere = pencere
    motor.pencere_kucult = pencere.minimize
    threading.Thread(target=kisayol_yap, daemon=True).start()
    try:
        webview.start(gui="edgechromium", icon=str(simge))
    except Exception as h:
        ctypes.windll.user32.MessageBoxW(
            None, f"Arayüz açılamadı: {h}\n\nMicrosoft Edge WebView2 Runtime kurulu olmalı.",
            APP_ADI, 0x10)
    kapanis()


# =====================================================================
# Gomulu gorseller ve arayuz
# =====================================================================
IKON_ICO = """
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
E5MhxP8HTi3RmD7W+wUAAAAASUVORK5CYII=
""".replace("\n", "")

SAHNE_B64 = """
/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAYEBAUEBAYFBQUGBgYHCQ4JCQgICRINDQoOFRIWFhUSFBQXGiEcFxgfGRQUHScdHyIj
JSUlFhwpLCgkKyEkJST/2wBDAQYGBgkICREJCREkGBQYJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQk
JCQkJCQkJCT/wAARCAGeAuADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUF
BAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVW
V1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi
4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAEC
AxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVm
Z2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq
8vP09fb3+Pn6/9oADAMBAAIRAxEAPwD5uEpz1qQybh1qClBpDJuJB/tCmgEngUkbYarAUBuuDkYpDGxQzE/LG34irccF2eBIF9qs
wNlBUg4YGlcChdwXMMYeWRXGcetTaTY3eo+YtvPFFsxndxnNdL4h0xU8OvMkOMbH3Z7f5NZvgaUR39yjKGDRZwfY1Vugrkc/h/Vo
Y2f7RbSKoJOJB0/GsYXM2M5XH0r0ie5SVWijtwxII4wRXmrrsLIRypIpDFF1Kwx8p7ciltTLc3EcEKxCRztXIAH51DF94jGfapLR
mhvomX5SsgxntzQBsnw9rKjJNmB7yrWU09xHMYmZNyttOAMZzjrWzdTTvIWecN+HFYV0Ctw+euc8UBaw77dL/eX/AL5prXLSYLCN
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
k6EGnGkMTr1pQcCk9aXFAH//2Q==
""".replace("\n", "")

HTML = r'''<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline' 'unsafe-eval'">
<style>
:root{--vurgu:#ff4d5e;--kart:rgba(11,17,34,.76);--cizgi:rgba(190,215,255,.14);--yazi:#eef3ff;--soluk:#9fadc9;--altin:#ffd166}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;overflow:hidden}
body{font:14px/1.45 "Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;color:var(--yazi);background:#0a1020;user-select:none}
#sahne,#kar{position:fixed;inset:0;width:100%;height:100%;pointer-events:none}
#sahne{z-index:0}#kar{z-index:1}
#isiklar{position:fixed;left:0;right:0;top:-6px;height:44px;z-index:6;pointer-events:none}
#isiklar .amp{animation:yan 1.8s ease-in-out infinite}
@keyframes yan{0%,100%{opacity:1}50%{opacity:.35}}
#uyg{position:relative;z-index:2;display:flex;height:100%}
/* menu */
nav{width:218px;flex:none;display:flex;flex-direction:column;padding:34px 12px 12px;background:linear-gradient(180deg,rgba(8,12,26,.78),rgba(8,12,26,.56));border-right:1px solid var(--cizgi)}
#marka{display:flex;flex-direction:column;align-items:center;margin-bottom:10px;cursor:pointer}
#marka .rz{width:84px;height:84px;transition:transform .5s cubic-bezier(.3,1.6,.5,1)}
#marka:hover .rz{transform:rotate(-8deg) scale(1.08)}
#marka .ym{width:150px;margin-top:2px}
#marka svg{width:100%;height:100%;display:block}
#liste{position:relative;flex:1;overflow-y:auto;overflow-x:hidden}
#liste::-webkit-scrollbar{width:0}
#secim{position:absolute;left:0;right:0;height:36px;border-radius:11px;background:linear-gradient(100deg,var(--vurgu),color-mix(in srgb,var(--vurgu) 55%,#5a1030));box-shadow:0 4px 18px color-mix(in srgb,var(--vurgu) 45%,transparent);transition:top .38s cubic-bezier(.3,1.35,.45,1)}
.mn{position:relative;display:flex;align-items:center;gap:11px;width:100%;height:36px;margin-bottom:3px;padding:0 13px;border:0;background:none;color:var(--soluk);font:600 14px inherit;font-family:inherit;cursor:pointer;border-radius:11px;transition:color .2s,transform .2s}
.mn:hover{color:#fff;transform:translateX(4px)}
.mn.sec{color:#fff;transform:none}
.mn svg{width:18px;height:18px;flex:none;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
#alt{font-size:12px;color:var(--soluk);padding:9px 8px 0;border-top:1px solid var(--cizgi);display:flex;align-items:center;gap:8px}
.nokta{width:9px;height:9px;border-radius:50%;background:#6b7590;flex:none}
.nokta.on{background:#3ee08f;box-shadow:0 0 10px #3ee08f}
/* icerik */
main{flex:1;overflow-y:auto;overflow-x:hidden;padding:40px 26px 40px}
main::-webkit-scrollbar{width:10px}
main::-webkit-scrollbar-thumb{background:rgba(160,185,240,.25);border-radius:6px}
.sayfa{max-width:1080px;margin:0 auto}
.sayfa>*{animation:gir .48s cubic-bezier(.2,.9,.25,1) both}
.sayfa>:nth-child(2){animation-delay:.05s}.sayfa>:nth-child(3){animation-delay:.1s}.sayfa>:nth-child(4){animation-delay:.15s}.sayfa>:nth-child(5){animation-delay:.2s}.sayfa>:nth-child(n+6){animation-delay:.24s}
@keyframes gir{from{opacity:0;transform:translateY(20px) scale(.985)}to{opacity:1;transform:none}}
.sayfa.cik{animation:cik .14s ease-in forwards}
@keyframes cik{to{opacity:0;transform:translateX(-24px)}}
body.durgun *{animation:none!important;transition:none!important}
h1{font:800 27px/1.2 "Segoe UI Variable Display","Segoe UI",sans-serif;text-shadow:0 2px 14px rgba(0,0,0,.6)}
h1+p{color:var(--soluk);margin-top:2px;text-shadow:0 1px 6px #000}
.baslik{margin-bottom:16px}
h2{font-size:15px;font-weight:700;margin-bottom:10px;display:flex;align-items:center;gap:8px}
.kart{background:var(--kart);border:1px solid var(--cizgi);border-radius:16px;padding:16px 18px;margin-bottom:14px;box-shadow:0 10px 30px rgba(0,0,0,.28)}
.kart::-webkit-scrollbar{width:8px}
.iki{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.iki>.kart{margin:0}
.iki{margin-bottom:14px}
@media(max-width:1060px){.iki{grid-template-columns:1fr}}
.soluk{color:var(--soluk);font-size:13px}
.sira{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.ara{margin-top:12px}
button.d{border:1px solid var(--cizgi);background:rgba(120,145,210,.14);color:var(--yazi);border-radius:10px;padding:8px 14px;font:600 13px inherit;font-family:inherit;cursor:pointer;transition:transform .15s,background .2s,box-shadow .2s,border-color .2s}
button.d:hover{background:rgba(140,170,240,.26);transform:translateY(-1px)}
button.d:active{transform:scale(.96)}
button.d.ana{background:var(--vurgu);border-color:transparent;color:#fff;box-shadow:0 6px 18px color-mix(in srgb,var(--vurgu) 40%,transparent)}
button.d.sec{background:color-mix(in srgb,var(--vurgu) 28%,transparent);border-color:var(--vurgu)}
button.d.buyuk{padding:12px 22px;font-size:15px}
button.d:disabled{opacity:.5;cursor:default;transform:none}
input[type=text],select{background:rgba(2,6,18,.65);border:1px solid var(--cizgi);color:var(--yazi);border-radius:10px;padding:8px 12px;font:13px inherit;font-family:inherit;outline:none;min-width:0}
input[type=text]{user-select:text}
input[type=text]:focus,select:focus{border-color:var(--vurgu)}
select option{background:#0d1530}
input[type=color]{width:34px;height:28px;border:0;background:none;cursor:pointer;padding:0}
input[type=range]{width:100%;accent-color:var(--vurgu);cursor:pointer}
.surgu{display:grid;grid-template-columns:130px 1fr 44px;gap:10px;align-items:center;margin:7px 0}
.surgu output{text-align:right;font-variant-numeric:tabular-nums;font-weight:700}
.anahtar{display:flex;align-items:center;gap:11px;cursor:pointer;padding:6px 0}
.anahtar i{width:40px;height:22px;border-radius:20px;background:#39425c;position:relative;flex:none;transition:background .25s}
.anahtar i::after{content:"";position:absolute;width:16px;height:16px;border-radius:50%;background:#fff;top:3px;left:3px;transition:left .25s cubic-bezier(.3,1.5,.5,1)}
.anahtar.on i{background:var(--vurgu)}
.anahtar.on i::after{left:21px}
.anahtar kbd,kbd{font:700 11px inherit;font-family:inherit;border:1px solid var(--cizgi);border-radius:5px;padding:1px 6px;color:var(--soluk)}
.renkler{display:flex;flex-wrap:wrap;gap:7px;align-items:center}
.rk{width:26px;height:26px;border-radius:50%;border:2px solid rgba(255,255,255,.25);cursor:pointer;transition:transform .15s}
.rk:hover{transform:scale(1.2)}
.rk.sec{border-color:#fff;box-shadow:0 0 0 3px var(--vurgu)}
.sekme{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px}
/* izgara */
.izgara{display:grid;grid-template-columns:repeat(auto-fill,minmax(92px,1fr));gap:8px}
.kutu{border:1px solid var(--cizgi);border-radius:12px;background:rgba(3,7,18,.6);padding:6px 4px 5px;text-align:center;cursor:pointer;color:var(--soluk);font:11px inherit;font-family:inherit;transition:transform .18s cubic-bezier(.3,1.5,.5,1),border-color .2s}
.kutu:hover{transform:translateY(-3px) scale(1.04);border-color:var(--altin);color:#fff}
.kutu.sec{border-color:var(--vurgu);box-shadow:0 0 0 2px var(--vurgu) inset;color:#fff}
.kutu .r{height:56px;display:flex;align-items:center;justify-content:center;overflow:hidden}
.kutu img{max-width:100%;max-height:56px}
.kutu span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* nisangah */
.nisan-duzen{display:grid;grid-template-columns:320px minmax(0,1fr);gap:14px;align-items:start}
.nisan-duzen>div:first-child{position:sticky;top:0}
.onizle{height:240px;border-radius:12px;position:relative;overflow:hidden;background:#20263a center/cover}
.onizle img{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);image-rendering:pixelated}
.onizle.yakin img{transform:translate(-50%,-50%) scale(3)}
.cizim{display:grid;gap:1px;background:rgba(255,255,255,.12);width:min(360px,100%);aspect-ratio:1;border:1px solid var(--cizgi);touch-action:none}
.cizim b{background:#0b1022;cursor:crosshair}
.cizim b.orta{background:#1b2547}
/* renk */
.karsilastir{position:relative;width:100%;max-width:720px;margin:0 auto;aspect-ratio:16/9;border-radius:12px;overflow:hidden;cursor:ew-resize;touch-action:none}
.karsilastir img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;pointer-events:none}
.karsilastir .cg{position:absolute;top:0;bottom:0;width:2px;background:#fff;box-shadow:0 0 8px #000;pointer-events:none}
.karsilastir .cg::after{content:"◂ ▸";position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);background:#fff;color:#111;border-radius:20px;padding:3px 7px;font-size:11px;white-space:nowrap}
.etiket{position:absolute;top:8px;background:rgba(0,0,0,.65);border-radius:7px;padding:2px 9px;font-weight:700;font-size:12px;pointer-events:none}
/* listeler */
.is{display:flex;gap:12px;align-items:flex-start;padding:9px 10px;border-radius:11px;cursor:pointer;transition:background .2s}
.is:hover{background:rgba(140,170,240,.1)}
.is input{width:17px;height:17px;accent-color:var(--vurgu);margin-top:2px;flex:none}
.is b{display:block;font-weight:600}
.roz{display:inline-block;font-size:10.5px;font-weight:700;border-radius:20px;padding:1px 8px;margin-left:6px;vertical-align:1px}
.roz.y{background:rgba(62,224,143,.18);color:#6ff0ae}.roz.s{background:rgba(255,209,102,.18);color:var(--altin)}.roz.k{background:rgba(255,77,94,.2);color:#ff8d99}.roz.m{background:rgba(110,160,255,.2);color:#a9c6ff}
table{border-collapse:collapse;width:100%}
td{padding:5px 8px;border-bottom:1px solid var(--cizgi)}
ol{padding-left:20px}ol li{margin:4px 0}
.cfg{display:flex;gap:12px;align-items:center;padding:10px 0;border-bottom:1px solid var(--cizgi);flex-wrap:wrap}
.cfg:last-child{border:0}
.cfg .kc{width:56px;height:56px;border-radius:10px;background:#050a18;display:flex;align-items:center;justify-content:center;overflow:hidden;flex:none}
.cfg .kc img{max-width:52px;max-height:52px}
.cfg .ad{flex:1;min-width:130px}
/* pano */
.kahraman{display:flex;align-items:center;gap:22px;padding:22px 24px;background:linear-gradient(110deg,rgba(122,58,14,.85),rgba(40,20,48,.78) 60%,rgba(14,12,30,.78));position:relative;overflow:hidden}
.kahraman .rz{width:148px;height:148px;flex:none;filter:drop-shadow(0 8px 18px rgba(0,0,0,.5));animation:suzul 5s ease-in-out infinite}
.kahraman .ym{width:330px;max-width:100%}
.kahraman svg{width:100%;height:auto;display:block}
@keyframes suzul{50%{transform:translateY(-7px) rotate(3deg)}}
.olcerler{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:14px}
.olcer{margin:0;display:flex;flex-direction:column;align-items:center;padding:12px}
.olcer svg{width:92px;height:92px}
.olcer circle{fill:none;stroke-width:9;stroke:rgba(160,185,240,.16)}
.olcer circle.dolu{stroke-linecap:round;transition:stroke-dashoffset .6s,stroke .4s;transform:rotate(-90deg);transform-origin:50% 50%}
.olcer text{fill:#fff;font:800 19px "Segoe UI",sans-serif;text-anchor:middle}
#tost{position:fixed;right:18px;bottom:18px;z-index:30;display:flex;flex-direction:column;gap:8px;align-items:flex-end}
.tost{background:#141d3a;border:1px solid var(--cizgi);border-left:4px solid var(--vurgu);border-radius:10px;padding:10px 16px;max-width:380px;box-shadow:0 8px 24px rgba(0,0,0,.5);animation:gir .3s both}
#perde{position:fixed;inset:0;z-index:20;background:rgba(2,5,14,.72);display:none;align-items:center;justify-content:center;padding:20px}
#perde.on{display:flex}
#perde .kart{background:#111a36;width:460px;max-width:100%;max-height:90vh;overflow:auto;margin:0;animation:gir .3s both}
</style>
</head>
<body>
<svg id="sahne" preserveAspectRatio="xMidYMax slice" viewBox="0 0 1600 1000"></svg>
<canvas id="kar"></canvas>
<svg id="isiklar"></svg>
<svg width="0" height="0" style="position:absolute"><defs id="suzgecler"></defs></svg>
<div id="uyg">
 <nav>
  <div id="marka"><div class="rz"><svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 256 256'>
<circle cx='128' cy='128' r='122' fill='#1a1028' stroke='#f5a524' stroke-width='9'/>
<circle cx='128' cy='128' r='106' fill='#3a1b34'/>
<path d='M88 98C88 48 168 48 168 98' fill='none' stroke='#14100c' stroke-width='15' stroke-linecap='round'/>
<path d='M70 94L86 68 112 88 128 60 148 88 174 72 188 98Z' fill='#4fbf6b' stroke='#1d5c30' stroke-width='4' stroke-linejoin='round'/>
<rect x='30' y='92' width='196' height='108' rx='34' fill='#5a4a32' stroke='#14100c' stroke-width='8'/>
<path d='M34 120Q128 138 222 120' fill='none' stroke='#14100c' stroke-width='5'/>
<path d='M62 96V196M194 96V196' stroke='#2f2619' stroke-width='13'/>
<rect x='56' y='136' width='144' height='46' rx='9' fill='#14100c' stroke='#f5a524' stroke-width='3'/>
<text x='128' y='169' text-anchor='middle' font-family='Segoe UI Black,Arial Black,Arial,sans-serif' font-weight='900' font-size='29' fill='#ffd166' textLength='128' lengthAdjust='spacingAndGlyphs'>CasaLub</text>
<g stroke='#fff' stroke-width='5' stroke-linecap='round'><path d='M128 209v10M128 229v10M108 224h10M138 224h10'/></g></svg></div><div class="ym"><svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 420 110'><text x='210' y='82' text-anchor='middle' font-family='Segoe UI Black,Arial Black,Arial,sans-serif' font-weight='900' font-size='82' textLength='400' lengthAdjust='spacingAndGlyphs' stroke='#14100c' stroke-width='10' paint-order='stroke' fill='#fff'>Casa<tspan fill='#f5a524'>Lub</tspan></text></svg></div></div>
  <div id="liste"><div id="secim"></div></div>
  <div id="alt"><span class="nokta" id="oyunNokta"></span><span id="oyunYazi">Rob Run kapalı</span></div>
 </nav>
 <main id="ana"></main>
</div>
<div id="perde"></div><div id="tost"></div>
<script>
"use strict";
const SAHNE_RESMI="data:image/jpeg;base64,{{SAHNE}}";
let D,A,S={istatistik:{pingler:[]}},suanki="pano";
const yenile={};  // acik sayfanin canli guncelleyicisi
const $=(s,k=document)=>k.querySelector(s);

/* ---------- kucuk yardimcilar ---------- */
function h(etiket,oz={},...cocuk){
  const e=document.createElement(etiket);
  for(const [k,v] of Object.entries(oz||{})){
    if(v===null||v===undefined||v===false)continue;
    if(k.startsWith("on"))e.addEventListener(k.slice(2),v);
    else if(k==="class")e.className=v;
    else if(k==="style")e.style.cssText=v;
    else if(k in e&&typeof v!=="string")e[k]=v;
    else e.setAttribute(k,v);
  }
  for(const c of cocuk.flat(9))if(c!==null&&c!==undefined&&c!==false)e.append(c.nodeType?c:document.createTextNode(String(c)));
  return e;
}
function tost(m){const t=h("div",{class:"tost"},m);$("#tost").append(t);setTimeout(()=>t.remove(),4200)}
async function api(ad,...v){
  const r=await window.pywebview.api[ad](...v);
  if(!r.ok){tost(r.hata);throw new Error(r.hata)}
  return r.veri;
}
const sessiz=p=>p.catch(()=>{});
function kopyala(metin){
  const t=h("textarea",{style:"position:fixed;opacity:0"});t.value=metin;document.body.append(t);
  t.select();const ok=document.execCommand("copy");t.remove();
  tost(ok?"Kopyalandı.":"Kopyalanamadı.");
}
function pencere(baslik,govde,dugmeler){
  const p=$("#perde");p.replaceChildren(h("div",{class:"kart"},h("h2",{},baslik),govde,
    h("div",{class:"sira ara",style:"justify-content:flex-end"},dugmeler.map(([ad,fn,ana])=>
      h("button",{class:"d"+(ana?" ana":""),onclick:()=>{kapatPencere();fn&&fn()}},ad)))));
  p.classList.add("on");
}
const kapatPencere=()=>$("#perde").classList.remove("on");
const onayla=(metin,fn)=>pencere("Emin misin?",h("p",{},metin),[["Vazgeç"],["Devam et",fn,true]]);
function anahtar(ad,acik,degis,tus){
  const e=h("div",{class:"anahtar"+(acik?" on":""),onclick:()=>degis(!e.classList.contains("on"))},h("i"),h("span",{},ad),tus?h("kbd",{},tus):null);
  e.ayarla=v=>e.classList.toggle("on",!!v);
  return e;
}
/* art arda gelen istekleri siraya koyar: yalnizca son deger gonderilir */
function sirali(fn){let mesgul=false,bekleyen=null;return async function f(v){
  if(mesgul){bekleyen=Object.assign(bekleyen||{},v);return}
  mesgul=true;try{await fn(v)}catch(e){}mesgul=false;
  if(bekleyen){const b=bekleyen;bekleyen=null;f(b)}}}
function surgu(ad,[alt,ust],deger,degis){
  const c=h("output",{},deger);
  const r=h("input",{type:"range",min:alt,max:ust,oninput:()=>{c.textContent=r.value;degis(+r.value)}});
  r.value=deger;
  const e=h("div",{class:"surgu"},h("span",{},ad),r,c);
  e.ayarla=v=>{r.value=v;c.textContent=v};
  return e;
}
const baslik=(ad,alt)=>h("div",{class:"baslik"},h("h1",{},ad),h("p",{},alt));
const kart=(ad,...ic)=>h("div",{class:"kart"},ad?h("h2",{},ad):null,...ic);
const rozet=(tur,ad)=>h("span",{class:"roz "+tur},ad);
function sekmeler(liste,kap){
  const bar=h("div",{class:"sekme"});let dugme=[];
  liste.forEach(([ad,fn],i)=>{const b=h("button",{class:"d",onclick:()=>{dugme.forEach(x=>x.classList.remove("sec"));b.classList.add("sec");kap.replaceChildren(h("div",{class:"sayfa"},fn()))}},ad);dugme.push(b);bar.append(b)});
  dugme[0].click();return bar;
}

/* ---------- arka plan ---------- */
const TEMA={
 Soygun:{gok:["#0d0b1a","#2a1630","#7a3320"],soygun:true},
 Noel:{gok:["#0b1030","#1b2350","#4a1f3f"],dag:["#2b3566","#1c2448"],cam:["#14423a","#0c2e29"],kar:"#dfe9ff",ev:true},
 Kutup:{gok:["#04141f","#0b3a4a","#1b6a6e"],dag:["#3b6b80","#224a60"],cam:["#12394a","#0a2835"],kar:"#e8fbff",kutup:true},
 Gece:{gok:["#04061a","#10143a","#2a2560"],dag:["#242a58","#171b3e"],cam:["#121a38","#0a1026"],kar:"#b9c4ee"},
 Orman:{gok:["#06150f","#0f2a1f","#24533a"],dag:["#1f4636","#153326"],cam:["#0f3324","#082218"],kar:"#d6eadc"},
 Siyah:{gok:["#000000","#050507","#0b0b10"]}};
let taneler=[];
function sahneCiz(){
  const g=A.gorunum,s=$("#sahne");let t=TEMA[g.tema]||TEMA.Noel;
  if(g.tema==="Resim"&&A.arka_resim){s.innerHTML="";s.style.background="#000";
    const i=document.createElementNS("http://www.w3.org/2000/svg","image");
    i.setAttribute("href",A.arka_resim);i.setAttribute("width",1600);i.setAttribute("height",1000);
    i.setAttribute("preserveAspectRatio","xMidYMid slice");i.setAttribute("opacity",".8");s.append(i);return}
  let tohum=7;const rs=()=>(tohum=(tohum*16807)%2147483647)/2147483647;
  let o=`<defs><linearGradient id="gk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${t.gok[0]}"/><stop offset=".6" stop-color="${t.gok[1]}"/><stop offset="1" stop-color="${t.gok[2]}"/></linearGradient><radialGradient id="ay"><stop offset="0" stop-color="#fff6d8" stop-opacity=".55"/><stop offset="1" stop-color="#fff6d8" stop-opacity="0"/></radialGradient></defs><rect width="1600" height="1000" fill="url(#gk)"/>`;
  if(t.dag){
    for(let i=0;i<130;i++)o+=`<circle cx="${rs()*1600|0}" cy="${rs()*560|0}" r="${(rs()*1.5+.4).toFixed(1)}" fill="#fff" opacity="${(rs()*.7+.2).toFixed(2)}"/>`;
    o+=`<circle cx="1330" cy="170" r="150" fill="url(#ay)"/><circle cx="1330" cy="170" r="52" fill="#fdf1cc"/><circle cx="1312" cy="158" r="11" fill="#e9d9a8"/><circle cx="1350" cy="190" r="7" fill="#e9d9a8"/>`;
    if(t.kutup)o+=`<path d="M0 300 C300 120 500 380 820 230 S1350 120 1600 260 L1600 330 C1300 200 1100 340 820 310 S300 220 0 390Z" fill="#4dffb0" opacity=".18"/><path d="M0 390 C340 230 640 450 900 320 S1400 240 1600 360 L1600 400 C1300 300 1150 410 900 400 S340 330 0 450Z" fill="#7aa8ff" opacity=".14"/>`;
    o+=`<path d="M0 760 L180 560 300 660 470 470 690 700 860 590 1010 700 1220 500 1420 690 1600 580V1000H0Z" fill="${t.dag[0]}" opacity=".85"/><path d="M430 513 L470 470 515 517 492 510 470 528 452 508Z M1180 540 L1220 500 1262 540 1240 534 1220 552 1200 532Z" fill="${t.kar}" opacity=".7"/>`;
    o+=`<path d="M0 820 Q260 700 520 800 T1050 790 T1600 770V1000H0Z" fill="${t.dag[1]}"/>`;
    const cam=(x,y,b,r)=>`<path d="M${x} ${y-b}l${b*.24} ${b*.32}h-${b*.1}l${b*.26} ${b*.3}h-${b*.12}l${b*.3} ${b*.32}H${x-b*.38}l${b*.3}-${b*.32}h-${b*.12}l${b*.26}-${b*.3}h-${b*.1}z" fill="${r}"/><path d="M${x} ${y-b}l${b*.13} ${b*.17}q-${b*.13} -${b*.05} -${b*.26} 0z" fill="${t.kar}" opacity=".8"/>`;
    for(let i=0;i<34;i++){const x=rs()*1600|0;o+=cam(x,850+rs()*60|0,60+rs()*80|0,t.cam[0])}
    o+=`<path d="M0 930 Q300 860 640 925 T1250 915 T1600 905V1000H0Z" fill="${t.kar}" opacity=".9"/>`;
    if(t.ev)o+=`<g transform="translate(1160 835)"><rect x="0" y="40" width="120" height="70" fill="#5b2b2b"/><path d="M-14 46 60-8l74 54z" fill="#3a1c24"/><path d="M-14 46 60-8l74 54-10 4L60 6-4 50z" fill="${t.kar}"/><rect x="92" y="2" width="13" height="28" fill="#3a1c24"/><rect x="16" y="58" width="30" height="28" fill="#ffd36b"/><rect x="74" y="58" width="30" height="28" fill="#ffd36b"/><path d="M31 58v28M16 72h30M89 58v28M74 72h30" stroke="#7a3b2b" stroke-width="3"/></g>`;
    for(const [x,y,b] of [[90,975,230],[240,990,140],[1520,985,260],[1390,995,130]])o+=cam(x,y,b,t.cam[1]);
    if(g.tema==="Noel")for(const [x,y,b] of [[90,975,230],[1520,985,260]]){o+=`<path d="M${x} ${y-b-20}l6 14 15 1-12 10 4 15-13-8-13 8 4-15-12-10 15-1z" fill="#ffd166"/>`;
      for(let i=0;i<9;i++){const k=.28+i*.075;o+=`<circle cx="${x+(rs()-.5)*b*k*.7|0}" cy="${y-b+b*k|0}" r="5" fill="${["#ff4d5e","#ffd166","#59c8ff"][i%3]}"/>`}}
  }
  if(t.soygun){
    for(let i=0;i<70;i++)o+=`<circle cx="${rs()*1600|0}" cy="${rs()*420|0}" r="${(rs()*1.3+.3).toFixed(1)}" fill="#fff" opacity="${(rs()*.5+.15).toFixed(2)}"/>`;
    o+=`<circle cx="1180" cy="620" r="230" fill="#ff9d3c" opacity=".35"/><circle cx="1180" cy="620" r="140" fill="#ffc25c" opacity=".55"/>`;
    o+=`<path d="M260 900L40 60 190 40Z M1380 900L1420 30 1570 70Z" fill="#fff3c4" opacity=".07"/>`;
    for(const [renk,taban,en,boy] of [["#241329",860,90,260],["#140b1c",930,120,230]])
      for(let x=-20;x<1600;){const w=en*.6+rs()*en|0,y=taban-80-rs()*boy|0;o+=`<rect x="${x}" y="${y}" width="${w}" height="${1000-y}" fill="${renk}"/>`;
        for(let px=x+12;px<x+w-14;px+=24)for(let py=y+16;py<taban+40;py+=30)if(rs()>.82)o+=`<rect x="${px}" y="${py}" width="9" height="13" fill="#ffc25c" opacity=".75"/>`;x+=w+6}
    o+=`<rect y="935" width="1600" height="65" fill="#0b0712"/>`;
    for(let x=0;x<1600;x+=46)o+=`<path d="M${x} 1000V925l6-12 6 12v75" fill="#05030a"/>`;
    o+=`<path d="M0 945H1600" stroke="#05030a" stroke-width="7"/>`;
  }
  s.style.background=t.gok[0];s.innerHTML=o;
}
function isikCiz(){
  const s=$("#isiklar"),w=innerWidth;if(!["Noel"].includes(A.gorunum.tema)){s.innerHTML="";return}
  let o="",yol="M0 6";const n=Math.ceil(w/150);
  for(let i=0;i<n;i++)yol+=` q75 26 150 0`;
  o+=`<path d="${yol}" fill="none" stroke="#1d4d33" stroke-width="2"/>`;
  for(let x=25,i=0;x<w;x+=37,i++){const u=(x%150)/150,y=6+2*u*(1-u)*26;
    const r=["#ff4d5e","#ffd166","#3ee08f","#59c8ff"][i%4];
    o+=`<g class="amp" style="animation-delay:${(i%4)*.45}s"><ellipse cx="${x}" cy="${y+8}" rx="4.5" ry="7" fill="${r}"/><circle cx="${x}" cy="${y+8}" r="11" fill="${r}" opacity=".18"/></g>`}
  s.innerHTML=o;
}
function karKur(){
  const c=$("#kar");c.width=innerWidth;c.height=innerHeight;
  const acik=A.gorunum.animasyon&&!["Siyah","Orman","Soygun"].includes(A.gorunum.tema);
  taneler=acik?Array.from({length:90},()=>({x:Math.random()*c.width,y:Math.random()*c.height,r:Math.random()*2.2+.7,v:Math.random()*.9+.5,f:Math.random()*6})):[];
  c.getContext("2d").clearRect(0,0,c.width,c.height);
}
let onPlanda=true,sonKare=0;
addEventListener("blur",()=>onPlanda=false);addEventListener("focus",()=>onPlanda=true);
function karDongu(t){
  requestAnimationFrame(karDongu);
  if(!onPlanda||document.hidden||!taneler.length||t-sonKare<33)return;sonKare=t;
  const c=$("#kar"),x=c.getContext("2d");x.clearRect(0,0,c.width,c.height);x.fillStyle="rgba(255,255,255,.75)";x.beginPath();
  for(const k of taneler){k.y+=k.v;k.f+=.02;k.x+=Math.sin(k.f)*.4;if(k.y>c.height){k.y=-5;k.x=Math.random()*c.width}
    x.moveTo(k.x+k.r,k.y);x.arc(k.x,k.y,k.r,0,7)}
  x.fill();
}
function gorunumUygula(){
  document.documentElement.style.setProperty("--vurgu",A.gorunum.vurgu);
  document.body.classList.toggle("durgun",!A.gorunum.animasyon);
  sahneCiz();isikCiz();karKur();
}
addEventListener("resize",()=>{if(A){isikCiz();karKur()}});

/* ---------- sayfalar ---------- */
const S_={}; // sayfa kuruculari

S_.pano=()=>{
  const halka=(ad)=>{const r=38,c=2*Math.PI*r;const e=h("div",{class:"kart olcer"});
    e.innerHTML=`<svg viewBox="0 0 92 92"><circle cx="46" cy="46" r="38"/><circle class="dolu" cx="46" cy="46" r="38" stroke-dasharray="${c}" stroke-dashoffset="${c}"/><text x="46" y="53">-</text></svg>`;
    e.append(h("b",{},ad));
    e.ayarla=(deger,oran,renk)=>{e.querySelector("text").textContent=deger;const d=e.querySelector(".dolu");d.style.strokeDashoffset=c*(1-Math.min(1,oran||0));d.style.stroke=renk};
    return e};
  const cpu=halka("CPU"),ram=halka("RAM"),gpu=halka("Ekran kartı"),ping=halka("Ping (ms)");
  const renkSec=v=>v>85?"#ff4d5e":v>60?"#ffd166":"#3ee08f";
  const nAc=anahtar("Nişangah",A.nisan_acik,v=>ayarla("nisan_acik",v),"F8");
  const rAc=anahtar("Renk güçlendirme",S.renk_acik,v=>ayarla("renk_acik",v),"F9");
  const bAc=anahtar("Ekran bilgisi",A.hud.acik,async v=>{A.hud=await api("hud",{acik:v});bAc.ayarla(v)});
  const sAc=anahtar("4:3 basık ekran",!!S.basik_aktif,v=>sessiz((async()=>{await api(v?"basik_ac":"basik_kapat")})()),"F10");
  const gAc=anahtar("Güvenli mod (sadece nişangah ve bilgi)",A.guvenli,async v=>{await ayarla("guvenli",v);gAc.ayarla(A.guvenli)});
  const img=h("img"),onz=h("div",{class:"onizle yakin",style:`height:170px;background-image:url(${SAHNE_RESMI})`},img);
  sessiz(api("onizleme").then(u=>img.src=u));
  const adlar=Object.keys(A.configler);
  yenile.sayfa=()=>{const i=S.istatistik;
    cpu.ayarla("%"+(i.cpu??0),(i.cpu||0)/100,renkSec(i.cpu));
    ram.ayarla("%"+(i.ram??0),(i.ram||0)/100,renkSec(i.ram));
    gpu.ayarla(i.gyuk==null?"-":"%"+i.gyuk,(i.gyuk||0)/100,"#59c8ff");
    ping.ayarla(i.ping??"-",(i.ping||0)/200,i.ping>100?"#ff4d5e":i.ping>60?"#ffd166":"#3ee08f");
    nAc.ayarla(S.nisan_acik);rAc.ayarla(S.renk_acik);sAc.ayarla(!!S.basik_aktif)};
  setTimeout(()=>yenile.sayfa&&yenile.sayfa(),30);
  const kah=h("div",{class:"kart kahraman"});
  const rz=h("div",{class:"rz"});rz.innerHTML=$("#marka .rz").innerHTML;
  const ym=h("div",{class:"ym"});ym.innerHTML=$("#marka .ym").innerHTML;
  kah.append(rz,h("div",{},ym,h("p",{style:"margin:6px 0 14px;font-size:15px"},"Rob Run için nişangah, ekran ve FPS araçları."),
    h("div",{class:"sira"},h("button",{class:"d ana buyuk",onclick:()=>sessiz(api("oyunu_baslat").then(()=>tost("Rob Run Steam'den açılıyor.")))},"▶  Rob Run'ı başlat"),
      h("button",{class:"d buyuk",onclick:()=>A.basik?sessiz(api("basik_ac").then(()=>api("oyunu_baslat"))):git("basik")},"4:3 ile başlat"))));
  return [kah,h("div",{class:"olcerler"},cpu,ram,gpu,ping),
    h("div",{class:"iki"},kart("Hızlı anahtarlar",nAc,rAc,bAc,sAc,gAc),
      kart("Şu anki nişangah",onz,h("div",{class:"sira ara"},h("button",{class:"d",onclick:()=>git("nisan")},"Değiştir"),h("button",{class:"d",onclick:()=>git("topluluk")},"Hazır configler")))),
    kart("Configlerim",adlar.length?h("div",{class:"sira"},adlar.slice(0,12).map(a=>h("button",{class:"d",onclick:async()=>{A=await api("config_uygula",a);tost(a+" uygulandı.");git("pano")}},a)))
      :h("p",{class:"soluk"},"Henüz config yok. Configlerim sayfasından şu anki ayarını kaydedebilirsin."))];
};

let galeriKategori="Hepsi";
S_.nisan=()=>{
  let n=A.nisan;
  const img=h("img"),onz=h("div",{class:"onizle",style:`background-image:url(${SAHNE_RESMI})`},img);
  const ciz=()=>sessiz(api("onizleme").then(u=>img.src=u));
  const gonder=sirali(async v=>{n=A.nisan=await api("nisan",v);await ciz()});
  ciz();
  const zeminler=[["Oyun",`url(${SAHNE_RESMI})`,""],["Koyu","none","#10131f"],["Açık","none","#e9eef5"],["Kar","none","#aebfd8"]];
  const sol=kart("Önizleme",onz,
    h("div",{class:"sira ara"},zeminler.map(([ad,r,c])=>h("button",{class:"d",onclick:()=>{onz.style.backgroundImage=r;onz.style.backgroundColor=c}},ad)),
      h("button",{class:"d",onclick:e=>e.target.classList.toggle("sec",onz.classList.toggle("yakin"))},"Yakınlaştır")),
    anahtar("Nişangah açık",A.nisan_acik,async v=>{await ayarla("nisan_acik",v);$(".anahtar",sol).ayarla(v)},"F8"),
    h("div",{class:"sira ara"},h("button",{class:"d ana",onclick:()=>configPenceresi(["nisan"])},"Kaydet"),
      h("button",{class:"d",onclick:()=>sessiz(api("kod_al",null,["nisan"]).then(kopyala))},"Kodu kopyala")));

  const galeri=()=>{
    const kategoriler=["Hepsi",...new Set(D.hazirlar.map(x=>x.kategori))];
    const izgara=h("div",{class:"izgara"});
    const doldur=()=>izgara.replaceChildren(...D.hazirlar.filter(x=>galeriKategori==="Hepsi"||x.kategori===galeriKategori).map(x=>{
      const b=h("button",{class:"kutu",title:x.ad,onclick:async()=>{n=A.nisan=await api("hazir_sec",x.id);A.nisan_acik=true;
        izgara.querySelectorAll(".sec").forEach(k=>k.classList.remove("sec"));b.classList.add("sec");$(".anahtar",sol).ayarla(true);ciz()}},
        h("div",{class:"r"},h("img",{src:x.resim})),h("span",{},x.ad));return b}));
    const cubuk=h("div",{class:"sekme"},kategoriler.map(k=>h("button",{class:"d"+(k===galeriKategori?" sec":""),onclick:e=>{galeriKategori=k;cubuk.querySelectorAll(".sec").forEach(x=>x.classList.remove("sec"));e.target.classList.add("sec");doldur()}},k)));
    doldur();
    return [kart(`Hazır nişangahlar (${D.hazirlar.length})`,cubuk,izgara)];
  };

  const ayarlar=()=>{
    const L=D.nisan_sinir;
    const stil=h("div",{class:"sira"},D.stiller.filter(s=>s!=="Piksel"&&s!=="Resim").map(s=>h("button",{class:"d"+(n.stil===s?" sec":""),onclick:e=>{stil.querySelectorAll(".sec").forEach(x=>x.classList.remove("sec"));e.target.classList.add("sec");gonder({stil:s})}},s)));
    const neonPalet=()=>{const k=h("div",{class:"renkler"});const sec=r=>{k.querySelectorAll(".sec").forEach(x=>x.classList.remove("sec"));k.querySelector(`[data-r="${r}"]`)?.classList.add("sec");gonder({neon_renk:r,neon:A.nisan.neon||60})};
      k.append(h("button",{class:"d"+(n.neon_renk?"":" sec"),"data-r":"",onclick:()=>sec("")},"Nişangahla aynı"),...D.renkler.map(r=>h("button",{class:"rk"+(n.neon_renk===r?" sec":""),style:`background:${r};box-shadow:0 0 9px ${r}`,"data-r":r,onclick:()=>sec(r)})),
        h("input",{type:"color",value:n.neon_renk||n.renk,oninput:e=>sec(e.target.value)}));return k};
    const palet=alan=>{const k=h("div",{class:"renkler"});const sec=r=>{k.querySelectorAll(".rk").forEach(x=>x.classList.toggle("sec",x.dataset.r===r));gonder({[alan]:r})};
      k.append(...D.renkler.map(r=>h("button",{class:"rk"+(n[alan].toLowerCase()===r?" sec":""),style:"background:"+r,"data-r":r,title:r,onclick:()=>sec(r)})),
        h("input",{type:"color",value:n[alan],title:"Özel renk",oninput:e=>sec(e.target.value)}));return k};
    const s=(ad,alan)=>surgu(ad,L[alan],n[alan],v=>gonder({[alan]:v}));
    const yer=h("b",{},`X ${n.x}  Y ${n.y}`);
    const kaydir=(dx,dy,sifir)=>sessiz(api("nisan",sifir?{x:0,y:0}:{x:A.nisan.x+dx,y:A.nisan.y+dy}).then(y=>{n=A.nisan=y;yer.textContent=`X ${y.x}  Y ${y.y}`}));
    return [kart("Şekil",stil),kart("Renk",palet("renk"),h("p",{class:"soluk ara"},"Çerçeve rengi"),palet("cerceve_renk")),kart("Neon ışık rengi",neonPalet(),surgu("Neon gücü",L.neon,n.neon,v=>gonder({neon:v}))),
      kart("Boyut ve ışık",s("Uzunluk","uzunluk"),s("Kalınlık","kalinlik"),s("Orta boşluk","bosluk"),s("Orta nokta","nokta"),s("Çerçeve","cerceve"),s("Döndürme °","donus"),s("Opaklık %","opaklik")),
      kart("Konum ince ayarı",h("div",{class:"sira"},[["←",-1,0],["→",1,0],["↑",0,-1],["↓",0,1]].map(([a,x,y])=>h("button",{class:"d",onclick:()=>kaydir(x,y)},a)),h("button",{class:"d",onclick:()=>kaydir(0,0,true)},"Tam orta"),yer),
        h("p",{class:"soluk ara"},"Tam ortada iki piksel ortası olduğu için 2, 4, 6 kalınlık birebir ortalanır."))];
  };

  const piksel=()=>{
    let p=n.piksel?{...n.piksel}:{n:11,renkler:[],veri:"0".repeat(121)};
    let renk="#00ff66",ayna=true,basili=false;
    const izgara=h("div",{class:"cizim"});
    const yolla=()=>{if(/[1-9]/.test(p.veri))gonder({piksel:p,stil:"Piksel",kalinlik:A.nisan.stil==="Piksel"?A.nisan.kalinlik:2})};
    const boya=i=>{
      let v=p.veri.split(""),deger="0";
      if(renk){const kullanilan=new Set(v.filter(x=>x!=="0").map(Number));
        let sira=p.renkler.indexOf(renk)+1;
        if(!sira){const bos=p.renkler.findIndex((_,j)=>!kullanilan.has(j+1));
          if(bos>=0){p.renkler=[...p.renkler];p.renkler[bos]=renk;sira=bos+1}
          else if(p.renkler.length<9){p.renkler=[...p.renkler,renk];sira=p.renkler.length}
          else{tost("En fazla 9 renk kullanabilirsin.");return}}
        deger=String(sira)}
      const x=i%p.n,y=i/p.n|0;
      for(const [a,b] of ayna?[[x,y],[p.n-1-x,y]]:[[x,y]])v[b*p.n+a]=deger;
      p.veri=v.join("");goster();
    };
    const goster=()=>[...izgara.children].forEach((b,i)=>b.style.background=p.veri[i]!=="0"?p.renkler[p.veri[i]-1]:"");
    const kur=()=>{izgara.style.gridTemplateColumns=`repeat(${p.n},1fr)`;const o=(p.n-1)/2;
      izgara.replaceChildren(...Array.from({length:p.n*p.n},(_,i)=>h("b",{class:(i%p.n===o||(i/p.n|0)===o)?"orta":"","data-i":i})));goster()};
    const nokta=e=>{const b=document.elementFromPoint(e.clientX,e.clientY);if(b&&b.parentNode===izgara)boya(+b.dataset.i)};
    izgara.addEventListener("pointerdown",e=>{basili=true;izgara.setPointerCapture(e.pointerId);nokta(e)});
    izgara.addEventListener("pointermove",e=>basili&&nokta(e));
    izgara.addEventListener("pointerup",()=>{basili=false;yolla()});
    kur();
    const palet=h("div",{class:"renkler"});
    const sec=(r,e)=>{renk=r;palet.querySelectorAll(".sec").forEach(x=>x.classList.remove("sec"));e&&e.classList.add("sec")};
    palet.append(...D.renkler.slice(0,16).map((r,i)=>h("button",{class:"rk"+(i===0?" sec":""),style:"background:"+r,onclick:e=>sec(r,e.target)})),
      h("input",{type:"color",value:"#00ff66",oninput:e=>sec(e.target.value)}),h("button",{class:"d",onclick:e=>sec(null,e.target)},"Silgi"));
    return [kart("Kendi nişangahını çiz",palet,h("div",{class:"sira ara"},
        h("select",{onchange:e=>{const y=+e.target.value;p={n:y,renkler:[],veri:"0".repeat(y*y)};kur()}},[9,11,15,21].map(y=>h("option",{value:y,selected:y===p.n},`${y} x ${y}`))),
        h("button",{class:"d sec",onclick:e=>e.target.classList.toggle("sec",ayna=!ayna)},"Aynalı çiz"),
        h("button",{class:"d",onclick:()=>{p={n:p.n,renkler:[],veri:"0".repeat(p.n*p.n)};goster()}},"Temizle"),
        h("select",{onchange:e=>{const s=D.piksel_hazir[e.target.value];if(s){p={...s};kur();yolla()}}},h("option",{value:""},"Hazır şekilden başla…"),Object.keys(D.piksel_hazir).map(a=>h("option",{value:a},a)))),
      h("div",{class:"ara"},izgara),surgu("Piksel boyu",[1,8],A.nisan.stil==="Piksel"?A.nisan.kalinlik:2,v=>gonder({kalinlik:v})))];
  };

  const resim=()=>[kart("Kendi resmini nişangah yap",
    h("p",{class:"soluk"},"Arka planı saydam küçük bir PNG en iyi sonucu verir. Resim en fazla 128 piksele küçültülür."),
    h("div",{class:"sira ara"},h("button",{class:"d ana",onclick:async()=>{const y=await api("resim_yukle");if(y){n=A.nisan=y;ciz();tost("Resim yüklendi.")}}},"Resim seç…")),
    surgu("Boyut",[2,40],n.uzunluk,v=>gonder({uzunluk:v})),surgu("Opaklık %",D.nisan_sinir.opaklik,n.opaklik,v=>gonder({opaklik:v})))];

  const icerik=h("div");
  const cubuk=sekmeler([["Hazırlar",galeri],["Ayarlar",ayarlar],["Piksel çiz",piksel],["Resim yükle",resim]],icerik);
  return [baslik("Nişangah","F8 ile aç/kapat. Değişiklikler anında ekrana yansır."),h("div",{class:"nisan-duzen"},h("div",{},sol),h("div",{},cubuk,icerik))];
};

S_.renk=()=>{
  const L=D.renk_sinir;
  const once=h("img",{src:SAHNE_RESMI}),sonra=h("img",{src:SAHNE_RESMI}),cg=h("div",{class:"cg"});
  let konum=50;
  const bol=()=>{once.style.clipPath=`inset(0 ${100-konum}% 0 0)`;cg.style.left=konum+"%"};
  const kutu=h("div",{class:"karsilastir"},sonra,once,cg,h("span",{class:"etiket",style:"left:8px"},"ÖNCE"),h("span",{class:"etiket",style:"right:8px"},"SONRA"));
  const surukle=e=>{const r=kutu.getBoundingClientRect();konum=Math.max(0,Math.min(100,(e.clientX-r.left)/r.width*100));bol()};
  kutu.addEventListener("pointerdown",e=>{kutu.setPointerCapture(e.pointerId);surukle(e)});
  kutu.addEventListener("pointermove",e=>e.buttons&&surukle(e));bol();
  const not=h("p",{class:"soluk ara",style:"text-align:center"});
  const filtre=(id,adimlar)=>`<filter id="${id}" color-interpolation-filters="sRGB" x="0" y="0" width="100%" height="100%">`+
    (adimlar.length?adimlar.map(a=>a.tur==="matris"?`<feColorMatrix type="matrix" values="${a.deger.join(" ")}"/>`:
      `<feComponentTransfer><feFuncR type="gamma" exponent="${a.us}"/><feFuncG type="gamma" exponent="${a.us}"/><feFuncB type="gamma" exponent="${a.us}"/></feComponentTransfer>`).join(""):`<feOffset/>`)+`</filter>`;
  let sayac=0;
  const onizle=async()=>{const f=await api("renk_onizleme");sayac++;
    $("#suzgecler").innerHTML=filtre("fo"+sayac,f.once)+filtre("fs"+sayac,f.sonra);
    once.style.filter=`url(#fo${sayac})`;sonra.style.filter=`url(#fs${sayac})`;
    not.textContent=f.telafi?"Çizgiyi sürükle. Önizleme yaklaşıktır.":"Bu ayarda (tam siyah beyaz) eski hali gösterilemiyor; F9 ile kapatıp karşılaştır."};
  const surgular={};
  const acik=anahtar("Renk güçlendirme açık",S.renk_acik,async v=>{await ayarla("renk_acik",v);acik.ayarla(A.renk_acik);S.renk_acik=A.renk_acik;sessiz(onizle())},"F9");
  const uygula=r=>{A.renk=r.renk;S.renk_acik=A.renk_acik=r.renk_acik;acik.ayarla(r.renk_acik);for(const k in surgular)surgular[k].ayarla(r.renk[k])};
  const gonder=sirali(async v=>{uygula(await api("renk",v));await onizle()});
  const hazir=h("div",{class:"sira"},Object.keys(D.hazir_renkler).map(ad=>h("button",{class:"d",onclick:async e=>{uygula(await api("renk",null,ad));hazir.querySelectorAll(".sec").forEach(x=>x.classList.remove("sec"));e.target.classList.add("sec");sessiz(onizle())}},ad)));
  const s=(ad,k)=>surgular[k]=surgu(ad,L[k],A.renk[k],v=>gonder({[k]:v}));
  let eski=S.renk_acik;
  yenile.sayfa=()=>{if(S.renk_acik!==eski){eski=S.renk_acik;acik.ayarla(eski);A.renk_acik=eski;sessiz(onizle())}};
  sessiz(onizle());
  return [baslik("Renkler","Tüm ekrana uygulanır, oyuna dokunmaz. F9 ile aç/kapat."),
    kart("Önce / Sonra",kutu,not,acik,A.guvenli?h("p",{class:"soluk"},"Güvenli mod açık: renk efekti kapalı. Ayarlar'dan değiştirebilirsin."):null),
    kart(`Hazır görünümler (${Object.keys(D.hazir_renkler).length})`,hazir),
    h("div",{class:"iki"},kart("Işık",s("Parlaklık","parlaklik"),s("Kontrast %","kontrast"),s("Gama %","gama"),s("Doygunluk %","doygunluk")),
      kart("Sıcaklık ve ton",s("Soğuk ↔ Sıcak","sicaklik"),s("Yeşil ↔ Mor","ton"),s("Kırmızı %","kirmizi"),s("Yeşil %","yesil"),s("Mavi %","mavi"))),
    h("div",{class:"sira"},h("button",{class:"d",onclick:()=>hazir.firstChild.click()},"Sıfırla"),h("button",{class:"d ana",onclick:()=>configPenceresi(["renk"])},"Bu rengi config olarak kaydet"))];
};

S_.basik=()=>{
  const liste=h("div",{class:"sira"}),durum=h("p",{class:"soluk"});
  let secili=A.basik?{...A.basik}:null;
  const etiket=m=>`${m.en} x ${m.boy} · ${m.hz} Hz`;
  const yaz=()=>durum.textContent=(S.basik_aktif?`Şu an basık: ${S.basik_aktif[0]} x ${S.basik_aktif[1]}. `:"Şu an normal çözünürlük. ")+(A.basik?`Kayıtlı: ${etiket(A.basik)}.`:"Henüz onaylanmış çözünürlük yok.");
  sessiz(api("modlar").then(v=>{
    if(!v.modlar.length){liste.append(h("p",{},"Windows bu ekran için 4:3 bir çözünürlük sunmuyor. Aşağıdaki adımlarla Intel/NVIDIA panelinden 1440 x 1080 özel çözünürlüğü ekle, sonra sayfayı yeniden aç."));return}
    if(!secili){const o=v.modlar.find(m=>m.onerilen)||v.modlar[0];secili={en:o.en,boy:o.boy,hz:o.hz}}
    liste.replaceChildren(...v.modlar.slice(0,10).map(m=>h("button",{class:"d"+(secili.en===m.en&&secili.boy===m.boy?" sec":""),onclick:e=>{secili={en:m.en,boy:m.boy,hz:m.hz};liste.querySelectorAll(".sec").forEach(x=>x.classList.remove("sec"));e.currentTarget.classList.add("sec")}},
      `${m.en} x ${m.boy} (${m.oran}) ${m.hz} Hz`,m.onerilen?rozet("y","önerilen"):null)));
  }));
  const dene=async()=>{if(!secili)return;await api("basik_dene",secili.en,secili.boy,secili.hz);
    const sn=h("b",{},"15");
    pencere("Görüntü düzgün mü?",h("p",{},"Onaylamazsan ",sn," saniye içinde eski haline döner. F10 da hemen geri alır."),
      [["Geri al",()=>sessiz(api("basik_kapat"))],["Kalsın",async()=>{A=await api("basik_onayla");yaz();tost("Kaydedildi.")},true]]);
    const z=setInterval(async()=>{const d=await api("durum");sn.textContent=d.onay;if(!d.onay){clearInterval(z);if($("#perde").classList.contains("on")&&sn.isConnected){kapatPencere()}}},500)};
  const modlar=h("div",{class:"sira"},[["kapali","Elle (F10)"],["acikken","Rob Run açıkken"],["onde","Sadece oyun öndeyken"]].map(([k,ad])=>h("button",{class:"d"+(A.basik_mod===k?" sec":""),onclick:async e=>{const b=e.target;await ayarla("basik_mod",k);modlar.querySelectorAll(".sec").forEach(x=>x.classList.remove("sec"));b.classList.add("sec")}},ad)));
  yenile.sayfa=yaz;yaz();
  return [baslik("Basık Ekran (4:3)","Windows çözünürlüğünü değiştirir; oyun dosyalarına dokunmaz."),
    kart("1. Çözünürlük seç",liste,h("div",{class:"sira ara"},h("button",{class:"d ana",onclick:()=>sessiz(dene())},"Dene"),h("button",{class:"d",onclick:()=>sessiz(api("basik_kapat"))},"Normale dön")),h("div",{class:"ara"},durum)),
    kart("2. Ne zaman açılsın?",modlar,anahtar("Basıkken nişangah ezilmesin",A.basik_telafi,async v=>{await ayarla("basik_telafi",v);git("basik")}),
      h("div",{class:"sira ara"},h("button",{class:"d ana",onclick:()=>sessiz(api("basik_ac").then(()=>api("oyunu_baslat")))},"▶  4:3 ile Rob Run'ı başlat"))),
    kart("Sağ taraf kesiliyorsa",h("p",{},"Sebep oyunun hâlâ 1920 genişlikte açılması. Oyun içinden aynı çözünürlüğü seç. Seçemiyorsan bu satırı Steam > Rob Run > Özellikler > Başlatma Seçenekleri kutusuna yapıştır:"),
      h("div",{class:"sira ara"},h("button",{class:"d ana",onclick:()=>{const c=secili||A.basik||{en:1440,boy:1080};kopyala(`-screen-width ${c.en} -screen-height ${c.boy} -screen-fullscreen 1 -window-mode exclusive`)}},"Başlatma seçeneğini kopyala")),
      h("p",{class:"soluk ara"},"Normale dönmek istersen kutuyu boşalt ve oyunda 1920 x 1080 seç.")),
    kart("3. Oyunda ve ekran kartında",h("ol",{},
      h("li",{},"Rob Run > Ayarlar: ekran çözünürlüğünü aynısı yap, tam ekran (Fullscreen) açık olsun."),
      h("li",{},"Kenarlarda siyah çubuk kalırsa Intel: Intel Graphics Software > Display > Scaling > “Scale Full Screen” ve “Override Application Settings”."),
      h("li",{},"NVIDIA: Denetim Masası > Görüntü boyutunu ayarla > Tam ekran, ölçeklemeyi GPU yapsın, oyun ayarını geçersiz kıl."),
      h("li",{},"Özel çözünürlük gerekirse aynı panelden 1440 x 1080 ekle (Intel: Display > Custom Resolutions).")),
      h("div",{class:"sira ara"},h("button",{class:"d",onclick:()=>sessiz(api("ac","intel"))},"Intel panelini aç"),h("button",{class:"d",onclick:()=>sessiz(api("ac","nvidia"))},"NVIDIA panelini aç"),h("button",{class:"d",onclick:()=>sessiz(api("ac","ekran"))},"Windows ekran ayarı"))),
    kart("Dürüst not",h("p",{},"1920 x 1080 ekranda 4:3 olunca yandaki piksellerin bir kısmı mecburen gider. 1440 x 1080 en az kayıplı seçenek: dikeyde 1080 aynen kalır, sadece yatayda 1440 piksel ekrana yayılır."))];
};

/* islem listesi: FPS, Windows ve ag sayfalari ortak */
function islemKarti(ad,grup,...ek){
  const isler=D.islemler.filter(i=>i.grup===grup),kutular={};
  const satirlar=isler.map(i=>{kutular[i.id]=h("input",{type:"checkbox"});
    return h("label",{class:"is"},kutular[i.id],h("div",{},h("b",{},i.baslik,i.yonetici?rozet("m","yönetici izni"):null,i.kalici?rozet("s","geri alınamaz/elle kurulur"):null),h("span",{class:"soluk"},i.aciklama)))});
  const dugme=h("button",{class:"d ana",onclick:()=>{
    const sec=isler.filter(i=>kutular[i.id].checked);
    if(!sec.length)return tost("Önce en az bir kutu işaretle.");
    onayla(`${sec.length} işlem yapılacak. `+(sec.some(i=>i.yonetici)?"Windows yönetici izni isteyecek. Önce geri yükleme noktası alınmaya çalışılır. ":"")+(sec.some(i=>i.kalici)?"İçlerinde “Geri al” ile dönmeyenler var.":""),async()=>{
      dugme.disabled=true;dugme.textContent="Uygulanıyor…";
      try{const c=await api("yap",sec.map(i=>i.id));
        pencere("Sonuç",h("div",{},c.nokta===false?h("p",{class:"soluk"},"Geri yükleme noktası alınamadı; geri alınamayan yönetici işlemleri atlandı."):null,
          c.sonuc.map(([a,ok,m])=>h("p",{},ok?"✅ ":"❌ ",a,m?h("span",{class:"soluk"}," · "+m):null))),[["Tamam",null,true]]);
      }catch(e){}
      dugme.disabled=false;dugme.textContent="Seçilenleri uygula"})}},"Seçilenleri uygula");
  return kart(ad,satirlar,h("div",{class:"sira ara"},dugme,
    h("button",{class:"d",onclick:()=>isler.forEach(i=>kutular[i.id].checked=i.onerilen)},"Önerilenleri işaretle"),
    h("button",{class:"d",onclick:()=>onayla("CasaLub'ın değiştirdiği ayarlar eski haline dönecek (güç planı Dengeli olur). Silinen uygulama ve dosyalar geri gelmez.",async()=>{const c=await api("geri_al");tost(c.hata?`${c.hata} ayar geri alınamadı.`:"Ayarlar geri alındı.")})},"Geri al"),...ek));
}

const POTATO=[ // [anahtar, oyundaki ad, potato, net goruntu]
 ["kalite","Graphics Quality","Low, sonra Custom","Low, sonra Custom"],["tam","Fullscreen","On","On"],["coz","Screen Resolution","Monitörün kendisi","Monitörün kendisi"],
 ["render","Render Resolution","0.8","1.0"],["vsync","VSync","Off","Off"],["fps","Frame Rate","Unlimited","Unlimited"],["aa","Anti-Aliasing","Disabled","Disabled"],
 ["post","Post-processing","Off","Off"],["hdr","HDR","Off","Off"],["mblur","Motion Blur","Off","Off"],["dof","Depth of Field","Off","Off"],["hbao","HBAO","Off","Off"],
 ["yansima","Environment Reflections","Off","Off"],["goz","Eye Adaptation","Off","Off"],["isik","Additional Light","Off","Off"],["isikg","Additional Light Shadows","Off","Off"],
 ["golge","Shadows","Disabled","Disabled"],["doku","Texture Quality","Medium","Medium"],["lod","Level of Detail","0.7","0.7"],["lodg","LOD Crossfade","Off","Off"],
 ["mesafe","Object Visibility Distance","Maximum","Maximum"],["su","Water","Low","Low"],["cim","Grass","Minimum","Minimum"],["cimm","Grass Draw Distance","Low","Low"],
 ["iskelet","Skinning","Two Bones","Two Bones"],["blur","Interface Window Blur","Off","Off"]];
let potatoMod=4;
const ULTRA={render:"İzin verilen en düşük (0.5 - 0.7)",doku:"Low (en düşük)",lod:"En düşük",mesafe:"High",hdr:"Off",fps:"Ekranın Hz değeri ya da Unlimited"};
POTATO.forEach(p=>p[4]=ULTRA[p[0]]||p[2]);

S_.fps=()=>{
  const icerik=h("div");
  const potato=()=>{
    const yapildi=new Set(A.yapildi),govde=h("table"),sayac=h("b");
    const say=()=>sayac.textContent=`${POTATO.filter(p=>yapildi.has(p[0])).length} / ${POTATO.length}`;
    const doldur=()=>govde.replaceChildren(...POTATO.map(p=>{const k=h("input",{type:"checkbox",onchange:()=>{k.checked?yapildi.add(p[0]):yapildi.delete(p[0]);say();A.yapildi=[...yapildi];sessiz(api("ayarla","yapildi",A.yapildi))}});k.checked=yapildi.has(p[0]);
      return h("tr",{},h("td",{style:"width:30px"},k),h("td",{},p[1]),h("td",{},h("b",{},p[potatoMod])))}));
    const sec=h("div",{class:"sira"},[[4,"Ultra potato"],[2,"Potato"],[3,"Net görüntü"]].map(([i,ad])=>h("button",{class:"d"+(potatoMod===i?" sec":""),onclick:e=>{potatoMod=i;sec.querySelectorAll(".sec").forEach(x=>x.classList.remove("sec"));e.target.classList.add("sec");doldur()}},ad)));
    doldur();say();
    return [kart("Takılma için",h("ol",{},h("li",{},"Farenin polling rate değerini 1000 Hz yap."),h("li",{},"Discord ve GeForce Experience overlay'lerini, Game Bar'ı kapat."),h("li",{},"NVIDIA: Low Latency Mode “Ultra”, Shader Cache Size 10 GB."),h("li",{},"Ekran kartı sürücüsünü güncelle."),h("li",{},"Daha da FPS için Basık Ekran'dan 1280 x 960 dene."))),
      kart("Rob Run oyun içi ayarlar",h("p",{class:"soluk"},"En güvenli potato yolu: oyunun kendi menüsü. Yaptıkça işaretle: ",sayac,". Liste topluluk rehberlerinden; oyun güncellenince adlar değişebilir."),h("div",{class:"ara"},sec),h("div",{class:"ara"},govde))];
  };
  const kartlar=()=>{
    const yol=h("p",{class:"soluk",style:"word-break:break-all"},A.oyun_exe||"Oyunun exe dosyası henüz seçilmedi.");
    const bul=async elle=>{const y=await api("oyun_exe_bul",elle);if(y){A.oyun_exe=y;yol.textContent=y;tost("Oyun bulundu.")}};
    const ayar=(tur,m)=>sessiz(api("oyun_exe_ayari",tur).then(()=>tost(m)));
    return [kart("Rob Run'a özel Windows ayarı",yol,h("div",{class:"sira ara"},h("button",{class:"d",onclick:()=>sessiz(bul(false))},"Steam'den bul"),h("button",{class:"d",onclick:()=>sessiz(bul(true))},"Elle seç"),
        h("button",{class:"d ana",onclick:()=>ayar("gpu","Rob Run artık güçlü ekran kartını kullanacak.")},"Yüksek performans GPU"),
        h("button",{class:"d",onclick:()=>ayar("tamekran","Tam ekran iyileştirmesi kapatıldı.")},"Tam ekran iyileştirmesini kapat"))),
      h("div",{class:"iki"},kart("Intel Arc / Intel grafik",h("ol",{},h("li",{},"Intel sürücünü güncelle."),h("li",{},"Intel Graphics Software'de Rob Run profili aç."),h("li",{},"V-Sync: “Application Choice” bırak, oyunda VSync kapalı olsun."),h("li",{},"“Endurance Gaming” gibi pil tasarrufu varsa kapat."),h("li",{},"Dizüstünde oyunu fişe takılı oyna.")),h("button",{class:"d ara",onclick:()=>sessiz(api("ac","intel"))},"Intel panelini aç")),
        kart("NVIDIA",h("ol",{},h("li",{},"3D ayarlarını yönet > Program ayarları > Rob Run."),h("li",{},"Güç yönetimi: Maksimum performansı tercih et."),h("li",{},"Düşük gecikme modu: Açık."),h("li",{},"Dikey eşitleme: Kapalı."),h("li",{},"Doku filtreleme kalitesi: Yüksek performans.")),h("button",{class:"d ara",onclick:()=>sessiz(api("ac","nvidia"))},"NVIDIA panelini aç"))),
      kart("Bellek bütünlüğü (isteğe bağlı, güvenliği azaltır)",h("p",{},"Microsoft, oyun performansı için “Bellek bütünlüğü”nün kapatılabileceğini söylüyor. Bu bir güvenlik korumasıdır; kazanç görmezsen geri aç."),h("button",{class:"d ara",onclick:()=>onayla("Windows Güvenliği sayfası açılacak. Kapatırsan bilgisayarın korunması azalır.",()=>sessiz(api("ac","yalitim")))},"Ayarı aç")),
      kart("Bilerek koymadıklarım",h("p",{},"Oyun dosyası veya kayıt düzenleme, doku/LOD hileleri ve öncelik zorlamaları yok. Bunlar anti-cheat ile ban riski taşıyabilir."))];
  };
  const programlar=()=>{
    const govde=h("div",{},h("p",{class:"soluk"},"Bakılıyor…"));let liste=[];
    const goster=v=>{liste=v;govde.replaceChildren(...(v.length?v.map(p=>{const k=h("input",{type:"checkbox","data-e":p.exe});return h("label",{class:"is"},k,h("div",{},h("b",{},p.ad),h("span",{class:"soluk"},`${p.mb} MB RAM`)))}):[h("p",{},"Kapatılacak ağır bir program görünmüyor.")]))};
    sessiz(api("agirlar").then(goster));
    return [kart("Arka planda RAM ve FPS yiyenler",govde,h("div",{class:"sira ara"},h("button",{class:"d ana",onclick:()=>{const e=[...govde.querySelectorAll("input:checked")].map(x=>x.dataset.e);if(!e.length)return tost("Program seç.");onayla("Seçilen programlar kapatılacak. Kaydetmediğin işin varsa önce kaydet.",()=>sessiz(api("program_kapat",e).then(goster)))}},"Seçilenleri kapat"),h("button",{class:"d",onclick:()=>sessiz(api("agirlar").then(goster))},"Yenile")))];
  };
  const cubuk=sekmeler([["Windows",()=>[islemKarti("FPS için Windows ayarları","fps"),h("div",{class:"sira"},h("button",{class:"d",onclick:()=>sessiz(api("ac","grafik"))},"Grafik ayarları"),h("button",{class:"d",onclick:()=>sessiz(api("ac","baslangic"))},"Başlangıç uygulamaları"))]],["Potato ayarları",potato],["Ekran kartı",kartlar],["Arka plan programları",programlar]],icerik);
  return [baslik("FPS & Potato","Önce oyun içi ayarlar, sonra Windows. Mucize değil; kazanç bilgisayara göre değişir."),h("div",{},cubuk,icerik)];
};

S_.ping=()=>{
  const buyuk=h("div",{style:"font-size:56px;font-weight:800;line-height:1.1"},"-"),ozet=h("p",{class:"soluk"});
  const c=h("canvas",{width:900,height:190,style:"width:100%;height:190px"});
  const adres=h("input",{type:"text",value:A.adres,maxlength:100});
  yenile.sayfa=()=>{const p=S.istatistik.pingler||[],v=p.filter(x=>x!=null);
    buyuk.textContent=S.istatistik.ping==null?"-":S.istatistik.ping+" ms";
    const ort=v.length?Math.round(v.reduce((a,b)=>a+b,0)/v.length):0;
    const oyn=v.length>1?Math.round(v.slice(1).reduce((a,x,i)=>a+Math.abs(x-v[i]),0)/(v.length-1)):0;
    ozet.textContent=v.length?`En düşük ${Math.min(...v)} · Ortalama ${ort} · Dalgalanma ${oyn} ms · Kayıp %${Math.round(100*(p.length-v.length)/p.length)}`:"Ölçülüyor…";
    const x=c.getContext("2d");x.clearRect(0,0,900,190);const tavan=Math.max(100,...v)*1.15;
    p.forEach((d,i)=>{const h_=d==null?190:Math.max(4,d/tavan*180);x.fillStyle=d==null?"#ff4d5e":d>100?"#ff7a59":d>60?"#ffd166":"#3ee08f";x.fillRect(i*15+2,190-h_,11,h_)})};
  yenile.sayfa();
  return [baslik("Ping","Bağlantının ne kadar kararlı olduğunu gösterir."),
    kart(null,buyuk,ozet,c,h("div",{class:"sira ara"},h("span",{},"Ölçülen adres"),adres,h("button",{class:"d",onclick:()=>sessiz(ayarla("adres",adres.value).then(()=>tost("Adres değişti.")))},"Değiştir")),
      h("p",{class:"soluk ara"},"Bu, seçtiğin adrese olan ping'dir; Rob Run sunucusunun ping'i değildir.")),
    islemKarti("Bağlantı ayarları","ag"),
    kart("Ping düşürmenin gerçek yolları",h("ol",{},h("li",{},"Wi-Fi yerine kablo kullan."),h("li",{},"Oynarken indirme, güncelleme ve video izlemeyi kapat."),h("li",{},"Oyunda sana en yakın sunucu bölgesini seç."),h("li",{},"Modemi ara sıra yeniden başlat.")))];
};

function configPenceresi(parcalar){
  const ad=h("input",{type:"text",maxlength:40,placeholder:"Config adı",style:"width:100%"});
  const k={nisan:"Nişangah",renk:"Renkler",hud:"Ekran bilgisi"},kutu={};
  pencere("Config kaydet",h("div",{},ad,h("div",{class:"ara"},Object.entries(k).map(([a,y])=>{kutu[a]=h("input",{type:"checkbox"});kutu[a].checked=parcalar.includes(a);return h("label",{class:"is"},kutu[a],h("b",{},y))}))),
    [["Vazgeç"],["Kaydet",async()=>{const p=Object.keys(k).filter(a=>kutu[a].checked);if(!p.length)return tost("En az bir şey seç.");A=await api("config_kaydet",ad.value,p);tost("Kaydedildi.");if(suanki==="config")git("config")},true]]);
  ad.focus();
}
const parcaYazi=p=>[p.nisan&&"nişangah",p.renk&&"renk",p.hud&&"bilgi"].filter(Boolean).join(" + ");

S_.config=()=>{
  const kod=h("input",{type:"text",placeholder:"BH1-… kodunu buraya yapıştır",style:"flex:1"});
  const liste=h("div");
  const adlar=Object.keys(A.configler);
  const resimler={};
  adlar.forEach(a=>{const p=A.configler[a];resimler[a]=h("img");
    liste.append(h("div",{class:"cfg"},h("div",{class:"kc"},resimler[a]),h("div",{class:"ad"},h("b",{},a),h("div",{class:"soluk"},parcaYazi(p))),
      h("button",{class:"d ana",onclick:async()=>{A=await api("config_uygula",a);tost(a+" uygulandı.")}},"Uygula"),
      h("button",{class:"d",onclick:()=>sessiz(api("kod_al",a).then(kopyala))},"Kodu kopyala"),
      h("button",{class:"d",onclick:()=>sessiz(paylas(a,a))},"Paylaş"),
      h("button",{class:"d",onclick:()=>sessiz(api("dosyaya_aktar",a).then(v=>v&&tost("Dosya kaydedildi.")))},"Dosyaya"),
      h("button",{class:"d",onclick:()=>{const y=h("input",{type:"text",value:a,maxlength:40,style:"width:100%"});pencere("Yeni ad",y,[["Vazgeç"],["Kaydet",async()=>{A=await api("config_adlandir",a,y.value);git("config")},true]])}},"Ad"),
      h("button",{class:"d",onclick:()=>onayla(`“${a}” silinsin mi?`,async()=>{A=await api("config_sil",a);git("config")})},"Sil")))});
  sessiz(api("paket_resimleri").then(r=>{for(const a of adlar)if(r[a])resimler[a].src=r[a]}));
  return [baslik("Configlerim","Nişangah, renk ve ekran bilgisi ayarlarını kaydet, paylaş, geri yükle."),
    kart("Yeni config",h("div",{class:"sira"},h("button",{class:"d ana",onclick:()=>configPenceresi(["nisan","renk","hud"])},"Şu anki ayarlarımı kaydet"),h("button",{class:"d",onclick:async()=>{A=await api("dosyadan_al");git("config")}},"Dosyadan al")),
      h("div",{class:"sira ara"},kod,h("button",{class:"d ana",onclick:async()=>{A=await api("kod_yukle",kod.value);tost("Kod yüklendi ve kaydedildi.");git("config")}},"Kodu yükle"))),
    kart(`Kayıtlı (${adlar.length})`,adlar.length?liste:h("p",{class:"soluk"},"Henüz bir şey kaydetmedin."))];
};

S_.topluluk=()=>{
  const hazirResim={};
  const paket=h("div",{class:"izgara",style:"grid-template-columns:repeat(auto-fill,minmax(210px,1fr))"},D.paketler.map(p=>{hazirResim["#"+p.ad]=h("img");
    return h("div",{class:"kutu",style:"cursor:default;padding:12px"},h("div",{class:"r"},hazirResim["#"+p.ad]),h("b",{style:"color:#fff;font-size:13px"},p.ad),h("div",{style:"min-height:34px"},p.aciklama),
      h("div",{class:"sira",style:"justify-content:center"},h("button",{class:"d ana",onclick:async()=>{A=await api("kod_yukle",p.kod,false);tost(p.ad+" uygulandı.")}},"Dene"),h("button",{class:"d",onclick:async()=>{A=await api("kod_yukle",p.kod);tost("Configlerime eklendi.")}},"Kaydet"),h("button",{class:"d",onclick:()=>kopyala(p.kod)},"Kod")))}));
  sessiz(api("paket_resimleri").then(r=>{for(const k in hazirResim)hazirResim[k].src=r[k]}));
  const liste=h("div");
  const getir=async()=>{liste.replaceChildren(h("p",{class:"soluk"},"Yükleniyor…"));
    try{const v=await api("topluluk_listele");
      liste.replaceChildren(...(v.length?v.map(x=>h("div",{class:"cfg"},h("div",{class:"kc"},x.resim?h("img",{src:x.resim}):"🎨"),h("div",{class:"ad"},h("b",{},x.ad),h("div",{class:"soluk"},`${x.yazar} · ${x.tur==="config"?"config":"nişangah"}`)),
        h("button",{class:"d ana",onclick:async()=>{A=await api("kod_yukle",x.kod,false);tost(x.ad+" uygulandı.")}},"Dene"),h("button",{class:"d",onclick:async()=>{A=await api("kod_yukle",x.kod);tost("Configlerime eklendi.")}},"Kaydet"),h("button",{class:"d",onclick:()=>kopyala(x.kod)},"Kod"))):[h("p",{},"Henüz paylaşım yok. İlk sen paylaş.")]));
    }catch(e){liste.replaceChildren(h("p",{class:"soluk"},"Liste alınamadı. Adresi ve kuralları kontrol et."))}};
  const depo=D.depo_sabit||A.depo;
  const ad=h("input",{type:"text",maxlength:40,placeholder:"Paylaşım adı"});
  let online;
  if(depo){online=kart("Online topluluk",h("div",{class:"sira"},ad,h("button",{class:"d ana",onclick:()=>paylas(ad.value||"Ayarım",null)},"Şu anki ayarımı paylaş"),h("button",{class:"d",onclick:()=>getir()},"Yenile")),
      h("p",{class:"soluk ara"},"Paylaş deyince GitHub açılır; “Create” de. Onaylanınca herkesin listesinde görünür. Listeyi görmek için hesap gerekmez."),h("div",{class:"ara"},liste));getir()}
  else{const g=h("input",{type:"text",placeholder:"kullaniciadi/CasaLub",style:"flex:1"});
    online=kart("Online topluluk",h("p",{},"Uygulamayı GitHub'a yükleyince depo adresini bir kez yaz."),h("div",{class:"sira ara"},g,h("button",{class:"d ana",onclick:async()=>{await ayarla("depo",g.value);git("topluluk")}},"Kaydet")))}
  return [baslik("Topluluk","Hazır configleri dene, kendi nişangah ve configlerini paylaş."),kart("Uygulamayla gelen paket",paket),online,
    kart("Kodla paylaş",h("p",{},"Configlerim sayfasında “Kodu kopyala” de, Discord'dan arkadaşına at. O da “Kodu yükle” ile açar."))];
};
async function paylas(ad,config){const r=await api("topluluk_paylas",ad,config);if(r.kod){kopyala(r.kod);tost("Kod uzun: kopyalandı, GitHub sayfasındaki kutuya yapıştır.")}}

S_.hud=()=>{
  const onz=h("div",{class:"onizle",style:`height:250px;background-image:url(${SAHNE_RESMI})`}),yazi=h("div",{style:"position:absolute;display:flex;font-weight:700;text-shadow:0 0 2px #000,1px 1px 2px #000"});
  onz.append(yazi);
  const ornek={ping:"Ping 34 ms",cpu:"CPU %23",ram:"RAM %61",gsic:"GPU 58°C",gyuk:"GPU %74",saat:"21:45",tarih:"29.12.2026"};
  const ciz=()=>{const u=A.hud;yazi.replaceChildren(...u.secili.map(k=>h("span",{style:"color:"+u.renkler[k]},ornek[k])));
    yazi.style.cssText+=`;flex-direction:${u.yatay?"row":"column"};gap:${u.yatay?u.boyut:0}px;font-size:${u.boyut}px;opacity:${u.opaklik/100}`;
    yazi.style.left=u.kose.startsWith("Sol")?"10px":"auto";yazi.style.right=u.kose.startsWith("Sağ")?"10px":"auto";
    yazi.style.top=u.kose.endsWith("üst")?"10px":"auto";yazi.style.bottom=u.kose.endsWith("alt")?"10px":"auto"};
  const gonder=sirali(async v=>{A.hud=await api("hud",v);ciz()});
  const hemen=v=>{Object.assign(A.hud,v);ciz();gonder(v)};
  const acik=anahtar("Ekran bilgisi açık",A.hud.acik,v=>{acik.ayarla(v);hemen({acik:v})});
  const yat=anahtar("Yan yana dizilsin",A.hud.yatay,v=>{yat.ayarla(v);hemen({yatay:v})});
  const kose=h("div",{style:"display:grid;grid-template-columns:1fr 1fr;gap:8px"},D.koseler.map(k=>h("button",{class:"d"+(A.hud.kose===k?" sec":""),onclick:e=>{kose.querySelectorAll(".sec").forEach(x=>x.classList.remove("sec"));e.target.classList.add("sec");hemen({kose:k})}},k)));
  const satir=Object.entries(D.bilgiler).map(([k,ad])=>{const kutu=h("input",{type:"checkbox",onchange:()=>{const s=new Set(A.hud.secili);kutu.checked?s.add(k):s.delete(k);hemen({secili:Object.keys(D.bilgiler).filter(x=>s.has(x))})}});kutu.checked=A.hud.secili.includes(k);
    return h("div",{class:"sira"},h("label",{class:"is",style:"flex:1"},kutu,h("b",{},ad)),h("input",{type:"color",value:A.hud.renkler[k],oninput:e=>hemen({renkler:{...A.hud.renkler,[k]:e.target.value}})}))});
  ciz();
  return [baslik("Ekran Bilgisi","Ping, CPU, RAM ve ekran kartını köşede gösterir. Arka planı tamamen saydam."),kart("Önizleme",onz),
    h("div",{class:"iki"},kart("Neler görünsün, hangi renk?",satir,h("p",{class:"soluk"},"Intel dahili grafikler sıcaklık bildirmeyebilir.")),
      kart("Yerleşim",acik,yat,h("p",{class:"soluk ara"},"Köşe"),kose,surgu("Yazı boyutu",[10,32],A.hud.boyut,v=>hemen({boyut:v})),surgu("Opaklık %",[20,100],A.hud.opaklik,v=>hemen({opaklik:v}))))];
};

S_.windows=()=>[baslik("Windows","Gereksizleri temizle. Her kutuyu sen seçersin, hiçbir şey kendiliğinden yapılmaz."),
  islemKarti("Kaldırma ve kapatma","win"),
  kart("Elle bakılacaklar",h("div",{class:"sira"},h("button",{class:"d",onclick:()=>sessiz(api("ac","baslangic"))},"Başlangıç uygulamaları"),h("button",{class:"d",onclick:()=>sessiz(api("ac","depolama"))},"Depolama"),h("button",{class:"d",onclick:()=>sessiz(api("ac","oyunmodu"))},"Oyun Modu"),h("button",{class:"d",onclick:()=>sessiz(api("ac","guc"))},"Güç ayarları")),
    h("p",{class:"soluk ara"},"Defender, Windows Update, güvenlik duvarı ve anti-cheat'e dokunulmaz."))];

S_.ayarlar=()=>{
  const g=A.gorunum;
  const uygula=async v=>{A=await api("gorunum",v);gorunumUygula();git("ayarlar")};
  const tema=h("div",{class:"sira"},D.temalar.map(t=>h("button",{class:"d"+(g.tema===t?" sec":""),onclick:()=>uygula({tema:t})},t)),
    h("button",{class:"d"+(g.tema==="Resim"?" sec":""),onclick:async()=>{A=await api("arka_sec");gorunumUygula();git("ayarlar")}},"Kendi resmim…"));
  const vurgu=h("div",{class:"renkler"},["#ff4d5e","#23c552","#ffb000","#2f9bff","#a970ff","#ff4fd8","#00c8c8"].map(r=>h("button",{class:"rk"+(g.vurgu===r?" sec":""),style:"background:"+r,onclick:()=>uygula({vurgu:r})})),h("input",{type:"color",value:g.vurgu,onchange:e=>uygula({vurgu:e.target.value})}));
  const ac=(ad,k)=>{const e=anahtar(ad,A[k],async v=>{await ayarla(k,v);e.ayarla(A[k])});return e};
  const satir=(tur,rz,metin)=>h("p",{style:"margin:6px 0"},rozet(tur,rz)," ",metin);
  return [baslik("Ayarlar",`CasaLub ${D.surum}`),
    h("div",{class:"iki"},kart("Arka plan",tema,h("p",{class:"soluk ara"},"Vurgu rengi"),vurgu,h("div",{class:"ara"},anahtar("Animasyonlar (kar, geçişler)",g.animasyon,v=>uygula({animasyon:v})))),
      kart("Davranış",ac("Güvenli mod (renk ve basık ekran kapalı)","guvenli"),ac("Nişangah oyun penceresine göre ortalansın","oyuna_gore"),ac("Oyun açılınca CasaLub küçülsün","kucult"),
        h("div",{class:"sira ara"},h("button",{class:"d",onclick:()=>sessiz(api("kisayol").then(()=>tost("Masaüstü kısayolu hazır.")))},"Masaüstü kısayolu oluştur")),
        h("p",{class:"soluk ara"},h("kbd",{},"F8")," nişangah   ",h("kbd",{},"F9")," renk   ",h("kbd",{},"F10")," basık ekran"))),
    kart("Ban riski",satir("y","düşük","Oyunun kendi ayarları, Intel/NVIDIA paneli, normal Windows ayarları."),
      satir("s","gri alan","Ekran üstü nişangah, renk filtresi, basık ekran. Oyuna dokunmaz ama haksız avantaj sayılan overlay'ler yasak; en temkinlisi Güvenli mod."),
      satir("k","yasak","Oyun dosyasını veya görselini değiştirmek. CasaLub bunu yapmaz."),
      h("p",{class:"soluk"},"Kimse “kesin ban yemezsin” diyemez. Güncel kurallar:"),
      h("div",{class:"sira ara"},h("button",{class:"d",onclick:()=>sessiz(api("ac","kefir_overlay"))},"Kefir: overlay nişangah"),h("button",{class:"d",onclick:()=>sessiz(api("ac","kefir_ban"))},"Kefir: ban politikası")))];
};

/* ---------- menu ve gecis ---------- */
const SAYFALAR=[["pano","Pano","M3 11 12 4l9 7M5 10v10h14V10M10 20v-6h4v6"],["nisan","Nişangah","M12 2v5M12 17v5M2 12h5M17 12h5M12 12h.01"],
["renk","Renkler","M12 3a9 9 0 1 0 0 18c2 0 1.5-2 1-3s0-2 2-2h3c2 0 3-1 3-3 0-6-4-10-9-10zM7.5 11h.01M11 7h.01M16 8h.01"],
["basik","Basık Ekran","M3 5h18v12H3zM8 21h8M7 11h3M7 11l2-2M7 11l2 2M17 11h-3M17 11l-2-2M17 11l-2 2"],["fps","FPS & Potato","M13 2 4 14h7l-1 8 9-12h-7z"],
["ping","Ping","M2 8.8a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0M12 20h.01"],["config","Configlerim","M5 3h11l3 3v15H5zM8 3v6h8V3M8 21v-7h8v7"],
["topluluk","Topluluk","M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2M17 3a4 4 0 0 1 0 8M22 21v-2a5 5 0 0 0-4-4.9"],
["hud","Ekran Bilgisi","M3 4h18v14H3zM7 9h4M7 12h6M8 21h8"],["windows","Windows","M3 5l8-1v7H3zM13 4l8-1v8h-8zM3 13h8v7l-8-1zM13 13h8v8l-8-1z"],
["ayarlar","Ayarlar","M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"]];
function menuKur(){
  for(const [k,ad,yol] of SAYFALAR){const b=h("button",{class:"mn","data-s":k,onclick:()=>git(k)});
    b.innerHTML=`<svg viewBox="0 0 24 24"><path d="${yol}"/></svg>`;b.append(h("span",{},ad));$("#liste").append(b)}
  $("#marka").onclick=()=>git("pano");
}
let gecis=0;
function git(k){
  const ana=$("#ana"),ayni=k===suanki&&ana.firstChild,kaydir=ana.scrollTop,no=++gecis;
  document.querySelectorAll(".mn").forEach(b=>{const s=b.dataset.s===k;b.classList.toggle("sec",s);if(s)$("#secim").style.top=b.offsetTop+"px"});
  const koy=()=>{if(no!==gecis)return;suanki=k;delete yenile.sayfa;ana.replaceChildren(h("div",{class:"sayfa"},S_[k]()));ana.scrollTop=ayni?kaydir:0};
  if(!ayni&&ana.firstChild&&A.gorunum.animasyon){ana.firstChild.classList.add("cik");setTimeout(koy,140)}else koy();
}
async function ayarla(ad,deger){A=await api("ayarla",ad,deger)}

async function yokla(){
  try{S=await api("durum");
    if(S.hata)tost(S.hata);
    A.nisan_acik=S.nisan_acik;A.renk_acik=S.renk_acik;
    $("#oyunNokta").classList.toggle("on",S.oyun_var);$("#oyunYazi").textContent=S.oyun_var?"Rob Run açık":"Rob Run kapalı";
    yenile.sayfa&&yenile.sayfa();
  }catch(e){}
  setTimeout(yokla,1000);
}
let basladi=false;
async function basla(){
  if(basladi||!(window.pywebview&&window.pywebview.api&&window.pywebview.api.baslat))return;
  basladi=true;D=await api("baslat");A=D.ayar;
  menuKur();gorunumUygula();git("pano");requestAnimationFrame(karDongu);yokla();
}
addEventListener("pywebviewready",basla);basla();
</script>
</body>
</html>
'''


def sayfa():
    return HTML.replace("{{SAHNE}}", SAHNE_B64)


if __name__ == "__main__":
    if _simge_yaz:
        _simge_yaz()
    else:
        main()
