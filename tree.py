import argparse
from collections import OrderedDict
from dataclasses import dataclass
import math
import os
import platform
import random
import shutil
import subprocess
import sys
import time
import pygame

# ==============================================================================
# Configuration (Cross-Platform macOS / Windows / Linux | pygame-ce 2.5+)
# ==============================================================================
LOGICAL_W = 1080
LOGICAL_H = 1920

AUTO_FIT_WINDOW = True
PREVIEW_SCALE = 0.7
FPS = 60

USE_VSYNC = False
USE_BORDERLESS = False
USE_REALTIME_CLOCK = True
SHOW_FPS_HUD = False
USE_CONVERT_ALPHA = True

CYCLE_DURATION = 30.0
ORBIT_REVS = 2

SHOW_SAFE_ZONE_GUIDE = False
SHOW_BASE_PROPS = True
SHOW_UNDERPAINT = True  # A/B toggle for subtle dark-emerald core backing

EMISSIVE_SCALE = 0.5

# Crisp ASCII Typography Sizes (D2Coding or similar monospace fallback)
MICRO_FONT_SIZE = 11
SLEIGH_FONT_SIZE = 9
PROP_FONT_SIZE = 9
GIFT_FONT_SIZE = 9
MEDALLION_DOT_SIZE = 6
TOKEN_FONT_SIZE = 30
TOKEN_BACK_FONT_SIZE = 20
CALLOUT_FONT_SIZE = 40

# High-Contrast Midnight Blue Sky Palette (Lush Emerald Foliage + Warm Practicals)
SKY_TOP_BLUE = (8, 15, 32)
SKY_MID = (10, 19, 39)
SKY_LOW_BLUE = (8, 16, 33)
HORIZON_PLUM_1 = (24, 19, 34)
HORIZON_PLUM_2 = (38, 26, 34)

PINE_SHADOW = (10, 38, 26)
PINE_DARK = (24, 92, 56)
PINE_MID = (44, 158, 92)
PINE_HIGH = (102, 224, 144)
WARM_HONEY_TINT = (232, 168, 72)

SNOW_CAP_DIM = (180, 203, 226)
SNOW_CAP_BRIGHT = (232, 242, 252)
DRIFT_CREST_LO = (210, 226, 242)
DRIFT_CREST_HI = (242, 247, 252)
DRIFT_SLOPE_LO = (74, 102, 138)
DRIFT_SLOPE_HI = (122, 152, 188)
DRIFT_BASE = (14, 23, 38)
SNOW_WARM_GOLD = (246, 206, 128)
SNOW_LANTERN_AMBER = (255, 186, 96)

CHAMPAGNE_GOLD = (242, 216, 155)
FAIRY_GOLD = (255, 217, 120)
FAIRY_AMBER = (255, 192, 92)
FAIRY_IVORY = (255, 245, 214)
FAIRY_RUBY = (224, 58, 82)
FAIRY_ICE = (168, 212, 255)

GRADES_NON_F = ["B+", "B0", "C+", "C0", "D+", "D0"]
GRADE_COLORS = {
    "B+": (212, 178, 110), "B0": (68, 172, 176), "C+": (216, 138, 82),
    "C0": (200, 104, 94), "D+": (196, 84, 128), "D0": (180, 72, 146),
    "F": (228, 36, 68),
}
GRADE_TEXT_COLORS = {
    "B+": (255, 248, 222), "B0": (220, 255, 252), "C+": (255, 238, 208),
    "C0": (255, 224, 212), "D+": (255, 220, 236), "D0": (254, 214, 242),
    "F": (255, 248, 250),
}
TRAIL_GRADE_COLORS = {
    "F": (255, 62, 92),
    "0/100": (255, 68, 98),
    "D+": (255, 98, 174),
    "D0": (226, 116, 255),
    "C+": (255, 168, 68),
    "C0": (255, 124, 106),
    "B+": (255, 224, 112),
    "B0": (90, 238, 232),
}
F_EMISSIVE = (242, 46, 78)

BG_FORMULAS = [
    "V=IR", "Q=CV", "tau=RC", "P=I^2R",
    "I=CdV/dt", "V=LdI/dt", "Z=R+jX", "e^(j*pi)+1",
    "F=qE", "KVL=0", "KCL=0", "dy/dx",
    "P=VI", "f=1/T", "w=2pi*f", "div E=0",
]

ORN_CACHE_SCALES = (0.86, 0.96, 1.06)
ORN_CACHE_ANGLES = (-4, -2, 0, 2, 4)

_SRCALPHA = pygame.SRCALPHA


@dataclass
class RenderOptions:
    show_safe_zone_guide: bool = SHOW_SAFE_ZONE_GUIDE
    show_base_props: bool = SHOW_BASE_PROPS
    show_underpaint: bool = SHOW_UNDERPAINT
    show_fps_hud: bool = SHOW_FPS_HUD
    out_dir: str = "."


def _configure_stdio_safe() -> None:
    """Prevent UnicodeEncodeError on Windows cp949 consoles when logging paths."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(errors="replace")
            except Exception:
                pass


# ==============================================================================
# Math, Color & Safe Per-Pixel Alpha Helpers (Zero .set_alpha() Calls)
# ==============================================================================
def clamp(val: float, lo: float, hi: float) -> float:
    return lo if val < lo else (hi if val > hi else val)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def scale_color(col: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    f = clamp(factor, 0.0, 1.5)
    return (min(255, int(col[0] * f)), min(255, int(col[1] * f)), min(255, int(col[2] * f)))


def lerp_color(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = clamp(t, 0.0, 1.0)
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def quantize_color(c: tuple[int, int, int]) -> tuple[int, int, int]:
    return (
        0 if c[0] <= 0 else min(255, ((c[0] + 4) // 8) * 8),
        0 if c[1] <= 0 else min(255, ((c[1] + 4) // 8) * 8),
        0 if c[2] <= 0 else min(255, ((c[2] + 4) // 8) * 8),
    )


def snapshot_filename(p: float) -> str:
    return f"snapshot_p{p:05.3f}.png".replace(".", "_", 1)


def smoothstep(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def hermite_eval(
    p0: tuple[float, float], m0: tuple[float, float],
    p1: tuple[float, float], m1: tuple[float, float], t: float,
) -> tuple[tuple[float, float], tuple[float, float]]:
    t2 = t * t
    t3 = t2 * t
    h00 = 2.0 * t3 - 3.0 * t2 + 1.0
    h10 = t3 - 2.0 * t2 + t
    h01 = -2.0 * t3 + 3.0 * t2
    h11 = t3 - t2
    dh00 = 6.0 * t2 - 6.0 * t
    dh10 = 3.0 * t2 - 4.0 * t + 1.0
    dh01 = -6.0 * t2 + 6.0 * t
    dh11 = 3.0 * t2 - 2.0 * t
    return (
        (h00 * p0[0] + h10 * m0[0] + h01 * p1[0] + h11 * m1[0],
         h00 * p0[1] + h10 * m0[1] + h01 * p1[1] + h11 * m1[1]),
        (dh00 * p0[0] + dh10 * m0[0] + dh01 * p1[0] + dh11 * m1[0],
         dh00 * p0[1] + dh10 * m0[1] + dh01 * p1[1] + dh11 * m1[1]),
    )


def eval_periodic_wind_gust(p: float, y_n: float) -> tuple[float, float]:
    ph1 = math.tau * p + 0.40
    ph2 = math.tau * p + math.tau * y_n + 1.85
    dx = 52.0 * math.sin(ph1) + 18.0 * math.sin(ph2)
    dv_dp = math.tau * (52.0 * math.cos(ph1) + 18.0 * math.cos(ph2))
    vx_norm = clamp(dv_dp / (math.tau * 70.0), -1.0, 1.0)
    return dx, vx_norm


def _is_srcalpha32(surf: pygame.Surface) -> bool:
    return bool(
        (surf.get_flags() & _SRCALPHA)
        and surf.get_bitsize() == 32
        and surf.get_masks()[3]
    )


def safe_convert(surf: pygame.Surface) -> pygame.Surface:
    """Convert an opaque surface to the display format safely (headless-aware)."""
    if pygame.display.get_surface() is None:
        return surf
    try:
        return surf.convert()
    except pygame.error:
        return surf


def ensure_srcalpha(surf: pygame.Surface) -> pygame.Surface:
    """Guarantee a 32-bit per-pixel SRCALPHA surface with a fast-path check."""
    if _is_srcalpha32(surf):
        return surf
    out = pygame.Surface(surf.get_size(), _SRCALPHA)
    out.fill((0, 0, 0, 0))
    out.blit(surf, (0, 0))
    return out


def to_alpha_surf(surf: pygame.Surface) -> pygame.Surface:
    """Convert to a display-optimized 32-bit SRCALPHA surface when safe."""
    src = ensure_srcalpha(surf)
    if not USE_CONVERT_ALPHA or pygame.display.get_surface() is None:
        return src
    try:
        conv = src.convert_alpha()
    except pygame.error:
        return src
    return conv if _is_srcalpha32(conv) else src


def apply_rgba_alpha(src: pygame.Surface, alpha: int) -> pygame.Surface:
    """Return a 32-bit SRCALPHA copy with alpha multiplied without redundant copies."""
    a = 0 if alpha < 0 else (255 if alpha > 255 else int(alpha))
    if a == 0:
        out = pygame.Surface(src.get_size(), _SRCALPHA)
        out.fill((0, 0, 0, 0))
        return out
    if _is_srcalpha32(src):
        tmp = src.copy()
    else:
        tmp = pygame.Surface(src.get_size(), _SRCALPHA)
        tmp.fill((0, 0, 0, 0))
        tmp.blit(src, (0, 0))
    if a < 255:
        tmp.fill((255, 255, 255, a), special_flags=pygame.BLEND_RGBA_MULT)
    return tmp


def scale_rgb_brightness(src: pygame.Surface, intensity: int) -> pygame.Surface:
    v = 0 if intensity < 0 else (255 if intensity > 255 else int(intensity))
    tmp = src.copy()
    tmp.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
    return tmp


def blit_rgba_alpha(
    dst: pygame.Surface, src: pygame.Surface,
    dest: tuple[int, int] | pygame.Rect, alpha: int, area: pygame.Rect | None = None,
) -> None:
    if alpha <= 2:
        return
    if alpha >= 253:
        dst.blit(ensure_srcalpha(src), dest, area=area)
        return
    dst.blit(apply_rgba_alpha(src, alpha), dest, area=area)


class AlphaSurfaceCache:
    def __init__(self, max_entries: int = 1024, quant_step: int = 8) -> None:
        self._max = max(1, int(max_entries))
        self._step = max(1, int(quant_step))
        self._half = self._step // 2
        self._cache: OrderedDict[tuple[object, int], pygame.Surface] = OrderedDict()

    def clear(self) -> None:
        self._cache.clear()

    def quantize(self, alpha: int) -> int:
        if alpha <= 2:
            return 0
        if alpha >= 253:
            return 255
        q = ((int(alpha) + self._half) // self._step) * self._step
        return 0 if q < 0 else (255 if q > 255 else q)

    def get_rgba(self, key: object, src: pygame.Surface, alpha: int) -> tuple[pygame.Surface, int]:
        aq = self.quantize(alpha)
        if aq <= 2:
            return src, 0
        if aq >= 253:
            return ensure_srcalpha(src), 255
        ck = (key, aq)
        hit = self._cache.get(ck)
        if hit is not None:
            self._cache.move_to_end(ck)
            return hit, aq
        out = apply_rgba_alpha(src, aq)
        while len(self._cache) >= self._max:
            self._cache.popitem(last=False)
        self._cache[ck] = out
        return out, aq

    def blit_rgba(
        self, dst: pygame.Surface, src: pygame.Surface,
        dest: tuple[int, int] | pygame.Rect, alpha: int, cache_key: object,
        area: pygame.Rect | None = None,
    ) -> None:
        surf, aq = self.get_rgba(cache_key, src, alpha)
        if aq <= 2:
            return
        dst.blit(surf, dest, area=area)


def _alpha_test_pixel(use_conv: bool) -> tuple[bool, str]:
    try:
        bg = safe_convert(pygame.Surface((4, 4)))
        bg.fill((255, 0, 0))
        src = pygame.Surface((4, 4), _SRCALPHA)
        src.fill((0, 0, 0, 0))
        src.set_at((1, 1), (0, 0, 255, 255))
        if use_conv:
            if pygame.display.get_surface() is None:
                return False, "no_display_surface"
            src = src.convert_alpha()
        blit_rgba_alpha(bg, src, (0, 0), 128)
        corner = tuple(bg.get_at((0, 0))[:3])
        mid = tuple(bg.get_at((1, 1))[:3])
    except pygame.error as exc:
        return False, f"pygame_error({exc})"
    ok = (
        corner[0] >= 250 and corner[1] <= 5 and corner[2] <= 5
        and 100 <= mid[0] <= 155 and mid[1] <= 10 and 100 <= mid[2] <= 155
    )
    return ok, f"corner={corner} mid={mid}"


def _alpha_test_font_glyph(use_conv: bool, test_font: pygame.font.Font | None) -> tuple[bool, str]:
    if test_font is None:
        return True, "skipped(no_font)"
    try:
        bg_col = (200, 30, 50)
        raw = ensure_srcalpha(test_font.render("M", True, (255, 255, 255)))
        gw, gh = raw.get_size()
        if gw <= 0 or gh <= 0:
            return False, f"empty_glyph({gw}x{gh})"
        padded = pygame.Surface((gw + 4, gh + 4), _SRCALPHA)
        padded.fill((0, 0, 0, 0))
        padded.blit(raw, (2, 2))
        if use_conv:
            if pygame.display.get_surface() is None:
                return False, "no_display_surface"
            src = padded.convert_alpha()
        else:
            src = padded
        bg = safe_convert(pygame.Surface((gw + 4, gh + 4)))
        bg.fill(bg_col)
        faded = apply_rgba_alpha(src, 128)
        bg.blit(faded, (0, 0))

        border_ok = True
        bad_border = None
        for x in range(gw + 4):
            for y in (0, gh + 3):
                px = tuple(bg.get_at((x, y))[:3])
                if abs(px[0] - bg_col[0]) > 4 or abs(px[1] - bg_col[1]) > 4 or abs(px[2] - bg_col[2]) > 4:
                    border_ok = False
                    bad_border = ((x, y), px)
                    break
            if not border_ok:
                break

        trans_ok = True
        bad_trans = None
        blend_checked = 0
        blend_ok = True
        bad_blend = None
        for y in range(gh + 4):
            for x in range(gw + 4):
                a0 = padded.get_at((x, y))[3]
                px = tuple(bg.get_at((x, y))[:3])
                if a0 == 0:
                    if abs(px[0] - bg_col[0]) > 4 or abs(px[1] - bg_col[1]) > 4 or abs(px[2] - bg_col[2]) > 4:
                        trans_ok = False
                        bad_trans = ((x, y), px)
                        break
                elif a0 >= 245 and blend_checked < 4:
                    blend_checked += 1
                    if not (210 <= px[0] <= 248 and 110 <= px[1] <= 178 and 120 <= px[2] <= 188):
                        blend_ok = False
                        bad_blend = ((x, y), px)
            if not trans_ok:
                break
    except pygame.error as exc:
        return False, f"pygame_error({exc})"

    ok = border_ok and trans_ok and (blend_checked > 0 and blend_ok)
    detail = (
        f"border={border_ok}"
        + (f"({bad_border})" if bad_border else "")
        + f" trans={trans_ok}"
        + (f"({bad_trans})" if bad_trans else "")
        + f" blend={blend_ok}(n={blend_checked})"
        + (f"({bad_blend})" if bad_blend else "")
    )
    return ok, detail


def _alpha_test_cut_mask(use_conv: bool) -> tuple[bool, str]:
    try:
        bg_col = (20, 40, 80)
        core_col = (0, 120, 255, 255)
        bg = safe_convert(pygame.Surface((8, 8)))
        bg.fill(bg_col)
        core = pygame.Surface((8, 8), _SRCALPHA)
        core.fill((0, 0, 0, 0))
        core.fill(core_col, (1, 1, 6, 6))
        cut = pygame.Surface((8, 8), _SRCALPHA)
        cut.fill((0, 0, 0, 0))
        cut.fill((0, 0, 0, 255), (3, 3, 3, 3))
        if use_conv:
            if pygame.display.get_surface() is None:
                return False, "no_display_surface"
            core = core.convert_alpha()
            cut = cut.convert_alpha()
        core = ensure_srcalpha(core)
        cut = ensure_srcalpha(cut)
        core.blit(cut, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
        bg.blit(core, (0, 0))

        outside = tuple(bg.get_at((0, 0))[:3])
        uncut = tuple(bg.get_at((2, 2))[:3])
        cut_pt = tuple(bg.get_at((4, 4))[:3])
    except pygame.error as exc:
        return False, f"pygame_error({exc})"

    outside_ok = all(abs(outside[i] - bg_col[i]) <= 3 for i in range(3))
    uncut_ok = all(abs(uncut[i] - core_col[i]) <= 5 for i in range(3))
    cut_ok = all(abs(cut_pt[i] - bg_col[i]) <= 3 for i in range(3))
    ok = outside_ok and uncut_ok and cut_ok
    return ok, f"outside={outside} uncut={uncut} cut={cut_pt}"


def run_alpha_self_test(test_font: pygame.font.Font | None = None) -> bool:
    """Validate SRCALPHA pixel blend, font glyph fade, and BLEND_RGBA_SUB cut mask."""
    global USE_CONVERT_ALPHA

    def _run_suite(use_conv: bool) -> tuple[bool, list[tuple[str, bool, str]]]:
        p_ok, p_info = _alpha_test_pixel(use_conv)
        f_ok, f_info = _alpha_test_font_glyph(use_conv, test_font)
        c_ok, c_info = _alpha_test_cut_mask(use_conv)
        results = [
            ("pixel", p_ok, p_info),
            ("font", f_ok, f_info),
            ("cut_mask", c_ok, c_info),
        ]
        return (p_ok and f_ok and c_ok), results

    if pygame.display.get_surface() is not None:
        ok_conv, res_conv = _run_suite(True)
    else:
        ok_conv = False
        res_conv = [("display", False, "no_display_surface")]

    if ok_conv:
        USE_CONVERT_ALPHA = True
        summary = " | ".join(f"{k}={'PASS' if v else 'FAIL'}({d})" for k, v, d in res_conv)
        print(f"[Alpha] self-test: PASS (convert_alpha=True) | {summary}", flush=True)
        return True

    ok_raw, res_raw = _run_suite(False)
    USE_CONVERT_ALPHA = False
    conv_summary = " | ".join(f"{k}={'PASS' if v else 'FAIL'}({d})" for k, v, d in res_conv)
    raw_summary = " | ".join(f"{k}={'PASS' if v else 'FAIL'}({d})" for k, v, d in res_raw)
    if ok_raw:
        print("[Alpha] self-test: PASS (convert_alpha=False fallback)", flush=True)
        print(f"[Alpha]   conv=True  -> {conv_summary}", flush=True)
        print(f"[Alpha]   conv=False -> {raw_summary}", flush=True)
        return True

    print("[Alpha] self-test: WARN (both modes had failures; using convert_alpha=False)", flush=True)
    print(f"[Alpha]   conv=True  -> {conv_summary}", flush=True)
    print(f"[Alpha]   conv=False -> {raw_summary}", flush=True)
    return False


# ==============================================================================
# Cross-Platform Font Manager (D2Coding -> Similar Dev Mono -> OS Mono -> Fallback)
# ==============================================================================
def _normalize_font_stem(filename: str) -> str:
    return os.path.splitext(os.path.basename(filename))[0].lower()


def _tokenize_font_name(stem: str) -> list[str]:
    out: list[str] = []
    cur: list[str] = []
    for ch in stem:
        if ch.isalnum():
            cur.append(ch)
        elif cur:
            out.append("".join(cur))
            cur.clear()
    if cur:
        out.append("".join(cur))
    return out


def _compact_font_name(stem: str) -> str:
    return "".join(ch for ch in stem if ch.isalnum())


def _match_font_family(filename: str) -> str | None:
    stem = _normalize_font_stem(filename)
    tokens = _tokenize_font_name(stem)
    compact = _compact_font_name(stem)
    if not tokens:
        return None
    if "d2coding" in compact:
        return "d2coding"
    if "cascadiamono" in compact or compact.startswith("cascmon"):
        return "cascadiamono"
    if "cascadiacode" in compact or compact.startswith("casccod"):
        return "cascadiacode"
    if "jetbrainsmono" in compact:
        return "jetbrainsmono"
    if "firacode" in compact:
        return "firacode"
    if tokens[0] == "hack" or compact.startswith("hacknerd"):
        return "hack"
    if "sourcecodepro" in compact:
        return "sourcecodepro"
    if "ibmplexmono" in compact:
        return "ibmplexmono"
    if "robotomono" in compact:
        return "robotomono"
    if "notosansmono" in compact:
        return "notosansmono"
    if "ubuntumono" in compact:
        return "ubuntumono"
    if "dejavusansmono" in compact:
        return "dejavusansmono"
    if "liberationmono" in compact:
        return "liberationmono"
    if tokens[0] == "menlo":
        return "menlo"
    if tokens[0] == "monaco":
        return "monaco"
    if "sfmono" in compact or "sfnsmono" in compact:
        return "sfmono"
    if compact in ("consola", "consolab", "consolai", "consolaz") or "consolas" in compact:
        return "consolas"
    if compact == "lucon" or "lucidaconsole" in compact:
        return "lucidaconsole"
    if compact in ("cour", "courbd", "couri", "courbi") or "couriernew" in compact:
        return "couriernew"
    return None


def _font_weight_score(filename: str) -> int:
    """0=Bold, 1=Regular, 2=SemiBold/Medium, 3=Other non-italic, 9=Italic/Oblique."""
    stem = _normalize_font_stem(filename)
    tokens = _tokenize_font_name(stem)
    compact = _compact_font_name(stem)
    if compact in ("consolai", "consolaz", "couri", "courbi"):
        return 9
    if any(t in ("italic", "oblique", "slanted") for t in tokens):
        return 9
    if compact in ("consolab", "courbd"):
        return 0
    if any(t in ("bold", "bd", "extrabold", "heavy") for t in tokens) or ("bold" in compact and "semi" not in compact and "demi" not in compact):
        return 0
    if any(t in ("regular", "reg", "normal", "book") for t in tokens) or compact in ("consola", "cour", "lucon", "menlo", "monaco"):
        return 1
    if any(t in ("semibold", "demibold", "medium", "med", "semi", "demi") for t in tokens):
        return 2
    if any(t in ("light", "extralight", "ultralight", "thin", "hairline", "black") for t in tokens):
        return 3
    return 1


def _is_font_renderable(font: pygame.font.Font) -> bool:
    try:
        surf = font.render("M", True, (255, 255, 255))
        return surf is not None and surf.get_width() > 0 and surf.get_height() > 0
    except Exception:
        return False


class FontManager:
    def __init__(self) -> None:
        self._resolved_path: str | None = None
        self._sysfont_spec: tuple[str, bool] | None = None
        self._use_default_font: bool = False
        self._selected_label: str = ""
        self._cache: dict[int, pygame.font.Font] = {}
        self._select_primary_font()
        print(f"[Font] Selected: {self._selected_label}", flush=True)

    def _ordered_families(self) -> list[str]:
        tier1 = ["d2coding"]
        tier2 = [
            "cascadiamono", "cascadiacode", "jetbrainsmono", "firacode",
            "hack", "sourcecodepro", "ibmplexmono", "robotomono",
            "notosansmono", "ubuntumono", "dejavusansmono", "liberationmono",
        ]
        sys_name = platform.system()
        if sys_name == "Darwin":
            tier3 = ["menlo", "monaco", "sfmono", "couriernew", "consolas", "lucidaconsole"]
        elif sys_name == "Windows":
            tier3 = ["consolas", "lucidaconsole", "couriernew", "menlo", "monaco", "sfmono"]
        else:
            tier3 = [
                "dejavusansmono", "liberationmono", "notosansmono", "ubuntumono",
                "couriernew", "menlo", "monaco", "consolas", "lucidaconsole",
            ]
        ordered: list[str] = []
        for fam in tier1 + tier2 + tier3:
            if fam not in ordered:
                ordered.append(fam)
        return ordered

    def _match_font_names(self) -> list[str]:
        sys_name = platform.system()
        names = [
            "d2coding",
            "cascadia mono", "cascadia code", "jetbrains mono", "fira code",
            "hack", "source code pro", "ibm plex mono", "roboto mono",
            "noto sans mono", "ubuntu mono", "dejavu sans mono", "liberation mono",
        ]
        if sys_name == "Darwin":
            names.extend(["menlo", "monaco", "sf mono", "courier new"])
        elif sys_name == "Windows":
            names.extend(["consolas", "lucida console", "courier new"])
        else:
            names.extend(["dejavu sans mono", "liberation mono", "noto sans mono", "ubuntu mono", "courier new"])
        return names

    def _collect_search_dirs(self) -> list[tuple[str, bool]]:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        local_dirs = [
            os.path.join(script_dir, "fonts"),
            os.path.join(os.getcwd(), "fonts"),
        ]
        system_dirs = [
            os.path.expanduser("~/Library/Fonts"),
            "/Library/Fonts",
            "/System/Library/Fonts",
            "/System/Library/Fonts/Supplemental",
            r"C:\Windows\Fonts",
            "/usr/share/fonts",
            "/usr/local/share/fonts",
            os.path.expanduser("~/.local/share/fonts"),
            os.path.expanduser("~/.fonts"),
        ]
        windir = os.environ.get("WINDIR", "")
        if windir:
            system_dirs.append(os.path.join(windir, "Fonts"))
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            system_dirs.append(os.path.join(local_app, "Microsoft", "Windows", "Fonts"))

        seen: set[str] = set()
        result: list[tuple[str, bool]] = []
        for is_local, dirs in ((True, local_dirs), (False, system_dirs)):
            for d in dirs:
                if not d:
                    continue
                try:
                    norm = os.path.normcase(os.path.abspath(d))
                except OSError:
                    continue
                if norm in seen:
                    continue
                seen.add(norm)
                if os.path.isdir(d):
                    result.append((d, is_local))
        return result

    def _scan_font_buckets(self) -> dict[str, list[tuple[int, int, str, str]]]:
        buckets: dict[str, list[tuple[int, int, str, str]]] = {}
        seen_paths: set[str] = set()
        valid_exts = (".ttf", ".ttc", ".otf")

        for base_dir, is_local in self._collect_search_dirs():
            try:
                for root, _, files in os.walk(base_dir, onerror=lambda _e: None):
                    for fname in files:
                        low = fname.lower()
                        if not low.endswith(valid_exts):
                            continue
                        fam = _match_font_family(fname)
                        if fam is None:
                            continue
                        full = os.path.join(root, fname)
                        try:
                            norm_f = os.path.normcase(os.path.abspath(full))
                        except OSError:
                            continue
                        if norm_f in seen_paths or not os.path.isfile(full):
                            continue
                        seen_paths.add(norm_f)
                        # Priority inside a family: Bold -> Regular, local ./fonts -> system
                        entry = (_font_weight_score(fname), 0 if is_local else 1, low, full)
                        buckets.setdefault(fam, []).append(entry)
            except OSError:
                continue

        for fam_list in buckets.values():
            fam_list.sort()
        return buckets

    def _select_primary_font(self) -> None:
        buckets = self._scan_font_buckets()
        ordered_candidates: list[str] = []
        seen_norm: set[str] = set()

        def _add_candidate(path: str | None) -> None:
            if not path:
                return
            try:
                if not os.path.isfile(path):
                    return
                norm = os.path.normcase(os.path.abspath(path))
            except OSError:
                return
            if norm not in seen_norm:
                seen_norm.add(norm)
                ordered_candidates.append(path)

        for fam in self._ordered_families():
            for _, _, _, path in buckets.get(fam, ()):
                _add_candidate(path)

        for name in self._match_font_names():
            try:
                _add_candidate(pygame.font.match_font(name, bold=True))
                _add_candidate(pygame.font.match_font(name, bold=False))
            except Exception:
                continue

        for path in ordered_candidates:
            try:
                font = pygame.font.Font(path, MICRO_FONT_SIZE)
                if _is_font_renderable(font):
                    self._resolved_path = path
                    self._selected_label = path
                    self._cache[MICRO_FONT_SIZE] = font
                    return
            except Exception:
                continue

        sys_name = platform.system()
        if sys_name == "Darwin":
            sysfont_names = (
                "d2coding,cascadia mono,cascadia code,jetbrains mono,fira code,"
                "hack,source code pro,ibm plex mono,roboto mono,noto sans mono,"
                "menlo,monaco,sf mono,courier new"
            )
        elif sys_name == "Windows":
            sysfont_names = (
                "d2coding,cascadia mono,cascadia code,jetbrains mono,fira code,"
                "hack,source code pro,ibm plex mono,roboto mono,noto sans mono,"
                "consolas,lucida console,courier new"
            )
        else:
            sysfont_names = (
                "d2coding,cascadia mono,cascadia code,jetbrains mono,fira code,"
                "hack,source code pro,ibm plex mono,roboto mono,noto sans mono,"
                "ubuntu mono,dejavu sans mono,liberation mono,courier new"
            )

        for bold in (True, False):
            try:
                font = pygame.font.SysFont(sysfont_names, MICRO_FONT_SIZE, bold=bold)
                if _is_font_renderable(font):
                    self._sysfont_spec = (sysfont_names, bold)
                    self._selected_label = f"SysFont({sysfont_names}; bold={bold})"
                    self._cache[MICRO_FONT_SIZE] = font
                    return
            except Exception:
                continue

        self._use_default_font = True
        self._selected_label = "pygame.font.Font(None) [WARNING: variable-width fallback]"
        print("[Font] WARNING: No monospace font found; falling back to variable-width pygame default font.", flush=True)
        self._cache[MICRO_FONT_SIZE] = pygame.font.Font(None, MICRO_FONT_SIZE)

    def get(self, size: int) -> pygame.font.Font:
        if size in self._cache:
            return self._cache[size]
        font: pygame.font.Font | None = None
        if self._resolved_path is not None:
            try:
                cand = pygame.font.Font(self._resolved_path, size)
                if _is_font_renderable(cand):
                    font = cand
            except Exception:
                font = None
        if font is None and self._sysfont_spec is not None:
            spec_names, bold = self._sysfont_spec
            try:
                cand = pygame.font.SysFont(spec_names, size, bold=bold)
                if _is_font_renderable(cand):
                    font = cand
            except Exception:
                font = None
        if font is None:
            font = pygame.font.Font(None, size)
        self._cache[size] = font
        return font


def render_outlined_text(
    font: pygame.font.Font, text: str,
    fg_color: tuple[int, int, int], outline_color: tuple[int, int, int] = (5, 9, 16),
) -> pygame.Surface:
    fg = ensure_srcalpha(font.render(text, True, fg_color))
    out = ensure_srcalpha(font.render(text, True, outline_color))
    w, h = fg.get_size()
    surf = pygame.Surface((w + 4, h + 4), _SRCALPHA)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
        surf.blit(out, (2 + dx, 2 + dy))
    surf.blit(fg, (2, 2))
    return to_alpha_surf(surf)


def render_thick_callout_text(
    font: pygame.font.Font, text: str,
    fg_color: tuple[int, int, int],
    outline_color: tuple[int, int, int] = (7, 13, 28),
    halo_color: tuple[int, int, int] | None = None,
) -> pygame.Surface:
    fg = ensure_srcalpha(font.render(text, True, fg_color))
    out = ensure_srcalpha(font.render(text, True, outline_color))
    w, h = fg.get_size()
    pad_x, pad_y = 20, 13
    sw, sh = w + pad_x * 2, h + pad_y * 2
    surf = pygame.Surface((sw, sh), _SRCALPHA)

    pygame.draw.rect(surf, (5, 9, 20, 74), (1, 2, sw - 2, sh - 4), border_radius=sh // 2)
    pygame.draw.rect(surf, (6, 11, 24, 126), (6, 5, sw - 12, sh - 10), border_radius=(sh - 10) // 2)
    rim_col = halo_color if halo_color is not None else fg_color
    pygame.draw.rect(surf, (*rim_col, 78), (6, 5, sw - 12, sh - 10), 1, border_radius=(sh - 10) // 2)

    shadow = ensure_srcalpha(font.render(text, True, (4, 7, 16)))
    for dx in (-4, -3, -2, -1, 0, 1, 2, 3, 4):
        for dy in (-4, -3, -2, -1, 0, 1, 2, 3, 4):
            d2 = dx * dx + dy * dy
            if 9 <= d2 <= 18:
                surf.blit(shadow, (pad_x + dx, pad_y + dy + 1))

    for dx in (-3, -2, -1, 0, 1, 2, 3):
        for dy in (-3, -2, -1, 0, 1, 2, 3):
            if dx * dx + dy * dy <= 11 and (dx != 0 or dy != 0):
                surf.blit(out, (pad_x + dx, pad_y + dy))

    if halo_color is not None:
        inner = ensure_srcalpha(font.render(text, True, halo_color))
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1)):
            surf.blit(inner, (pad_x + dx, pad_y + dy))

    surf.blit(fg, (pad_x, pad_y))
    return to_alpha_surf(surf)


def render_grade_token_sprite(
    font: pygame.font.Font, text: str,
    fg_color: tuple[int, int, int],
    core_color: tuple[int, int, int] | None = None,
    is_front: bool = True,
) -> pygame.Surface:
    fg = ensure_srcalpha(font.render(text, True, fg_color))
    out = ensure_srcalpha(font.render(text, True, (6, 10, 20)))
    w, h = fg.get_size()
    pad_x = 9 if is_front else 6
    pad_y = 5 if is_front else 3
    surf = pygame.Surface((w + pad_x * 2, h + pad_y * 2), _SRCALPHA)

    plate_a = 148 if is_front else 108
    rim_a = 128 if is_front else 72
    plate_rect = pygame.Rect(1, 1, surf.get_width() - 2, surf.get_height() - 2)
    pygame.draw.rect(surf, (7, 12, 24, plate_a), plate_rect, border_radius=max(5, surf.get_height() // 3))
    pygame.draw.rect(surf, (*fg_color, rim_a), plate_rect, 1, border_radius=max(5, surf.get_height() // 3))

    r_out = 3 if is_front else 2
    r2_lim = 9 if is_front else 5
    for dx in range(-r_out, r_out + 1):
        for dy in range(-r_out, r_out + 1):
            if dx * dx + dy * dy <= r2_lim and (dx != 0 or dy != 0):
                surf.blit(out, (pad_x + dx, pad_y + dy))

    surf.blit(fg, (pad_x, pad_y))
    if core_color is not None and is_front:
        core = ensure_srcalpha(font.render(text, True, core_color))
        surf.blit(apply_rgba_alpha(core, 150), (pad_x, pad_y))
    return to_alpha_surf(surf)


def build_soft_feather_vignette(w: int, h: int, rgb: tuple[int, int, int], max_alpha: int) -> pygame.Surface:
    gw, gh = min(w, 64), min(h, 64)
    small = pygame.Surface((gw, gh), _SRCALPHA)
    cx, cy = (gw - 1) * 0.5, (gh - 1) * 0.5
    rx, ry = max(1.0, gw * 0.49), max(1.0, gh * 0.49)
    norm_e = math.exp(-3.0)
    inv_span = 1.0 / (1.0 - norm_e)
    small.lock()
    try:
        for y in range(gh):
            dy = (y - cy) / ry
            dy2 = dy * dy
            for x in range(gw):
                dx = (x - cx) / rx
                d2 = dx * dx + dy2
                if d2 < 1.0:
                    a = int(max_alpha * (math.exp(-3.0 * d2) - norm_e) * inv_span)
                    if a > 0:
                        small.set_at((x, y), (*rgb, a))
    finally:
        small.unlock()
    out = small if (gw == w and gh == h) else pygame.transform.smoothscale(small, (w, h))
    return to_alpha_surf(out)


# ==============================================================================
# Half-Resolution Emissive Buffer (Film-Style Warm Tungsten Halation Pyramid)
# ==============================================================================
class EmissiveBuffer:
    def __init__(self, logical_w: int, logical_h: int, scale: float = EMISSIVE_SCALE) -> None:
        self.logical_w = logical_w
        self.logical_h = logical_h
        self.scale = scale
        self.w = max(16, int(logical_w * scale))
        self.h = max(16, int(logical_h * scale))
        self.surf = safe_convert(pygame.Surface((self.w, self.h)))
        self.w4, self.h4 = max(8, logical_w // 4), max(8, logical_h // 4)
        self.w8, self.h8 = max(4, logical_w // 8), max(4, logical_h // 8)
        self.w16, self.h16 = max(2, logical_w // 16), max(2, logical_h // 16)

    def clear(self) -> None:
        self.surf.fill((0, 0, 0))

    def circle(self, col: tuple[int, int, int], pos: tuple[float, float], r: float) -> None:
        s = self.scale
        pygame.draw.circle(self.surf, col, (int(pos[0] * s), int(pos[1] * s)), max(1, int(round(r * s))))

    def line(self, col: tuple[int, int, int], p1: tuple[float, float], p2: tuple[float, float], w: float = 1.5) -> None:
        s = self.scale
        pygame.draw.line(
            self.surf, col,
            (int(p1[0] * s), int(p1[1] * s)),
            (int(p2[0] * s), int(p2[1] * s)),
            max(1, int(round(w * s))),
        )

    def polygon(self, col: tuple[int, int, int], pts: list[tuple[float, float]]) -> None:
        s = self.scale
        pygame.draw.polygon(self.surf, col, [(int(px * s), int(py * s)) for px, py in pts])

    def blit_centered(self, src: pygame.Surface, center: tuple[float, float], add: bool = True) -> None:
        s = self.scale
        rect = src.get_rect(center=(int(center[0] * s), int(center[1] * s)))
        if add:
            self.surf.blit(src, rect, special_flags=pygame.BLEND_RGB_ADD)
        else:
            self.surf.blit(src, rect)

    def apply_bloom_to(self, canvas: pygame.Surface, warmth: float = 1.0) -> None:
        w_t = clamp(warmth, 0.0, 1.0)
        b4 = pygame.transform.smoothscale(self.surf, (self.w4, self.h4))
        b8 = pygame.transform.smoothscale(b4, (self.w8, self.h8))
        b16 = pygame.transform.smoothscale(b8, (self.w16, self.h16))

        hal_tint = lerp_color((215, 225, 255), (255, 208, 148), w_t)
        b16.fill(hal_tint, special_flags=pygame.BLEND_RGB_MULT)

        up8 = pygame.transform.smoothscale(b16, (self.w8, self.h8))
        w_up8 = int(round(lerp(56.0, 108.0, w_t)))
        up8.fill((w_up8, w_up8, w_up8), special_flags=pygame.BLEND_RGB_MULT)
        b8.blit(up8, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

        up4 = pygame.transform.smoothscale(b8, (self.w4, self.h4))
        up4.fill((162, 162, 162), special_flags=pygame.BLEND_RGB_MULT)
        b4.blit(up4, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

        b4.fill((200, 200, 200), special_flags=pygame.BLEND_RGB_MULT)
        bloom_full = pygame.transform.smoothscale(b4, (self.logical_w, self.logical_h))
        canvas.blit(bloom_full, (0, 0), special_flags=pygame.BLEND_RGB_ADD)


# ==============================================================================
# Micro-ASCII Sparse Grid Buffer (O(active) Clear, Step-8 Quant, True LRU)
# ==============================================================================
class MicroGrid:
    def __init__(self, font: pygame.font.Font) -> None:
        self.font = font
        self.cw = max(4, font.size("M")[0])
        self.ch = max(6, int(font.get_linesize() * 0.96))
        self.inv_cw = 1.0 / self.cw
        self.inv_ch = 1.0 / self.ch
        self.cols = LOGICAL_W // self.cw
        self.rows = LOGICAL_H // self.ch
        self.ox = (LOGICAL_W - self.cols * self.cw) // 2
        self.oy = (LOGICAL_H - self.rows * self.ch) // 2

        self.total = self.cols * self.rows
        self.zbuf: list[float] = [-999.0] * self.total
        self.chars: list[str | None] = [None] * self.total
        self.colors: list[tuple[int, int, int]] = [SKY_MID] * self.total
        self.active: list[int] = []

        self._max_cache = 12000
        self._glyph_cache: OrderedDict[tuple[str, tuple[int, int, int]], pygame.Surface] = OrderedDict()
        self._prewarm_cache()
        print(f"[Grid] MicroGrid cell size: {self.cw}x{self.ch}px ({self.cols}x{self.rows} cells)", flush=True)

    def _prewarm_cache(self) -> None:
        for ch in ("#", "%", "&", "*", "+", "^", "=", ";", ":", ".", "-", "~"):
            for col in (PINE_SHADOW, PINE_DARK, PINE_MID, PINE_HIGH, SNOW_CAP_DIM, SNOW_CAP_BRIGHT, CHAMPAGNE_GOLD):
                qc = quantize_color(col)
                self._glyph_cache[(ch, qc)] = to_alpha_surf(self.font.render(ch, True, qc))

    def clear(self) -> None:
        zbuf = self.zbuf
        chars = self.chars
        for idx in self.active:
            zbuf[idx] = -999.0
            chars[idx] = None
        self.active.clear()

    def set_cell(self, row: int, col: int, ch: str | None, color: tuple[int, int, int], z: float) -> None:
        if row < 0 or row >= self.rows or col < 0 or col >= self.cols:
            return
        idx = row * self.cols + col
        if z <= self.zbuf[idx]:
            return
        if self.zbuf[idx] == -999.0:
            self.active.append(idx)
        self.zbuf[idx] = z
        self.chars[idx] = ch
        self.colors[idx] = color

    def _evict_if_needed(self) -> None:
        cache = self._glyph_cache
        if len(cache) > self._max_cache:
            for _ in range(self._max_cache // 10):
                cache.popitem(last=False)

    def get_glyph_surface(self, ch: str, col: tuple[int, int, int]) -> pygame.Surface:
        qc = (
            0 if col[0] <= 0 else min(255, ((col[0] + 4) // 8) * 8),
            0 if col[1] <= 0 else min(255, ((col[1] + 4) // 8) * 8),
            0 if col[2] <= 0 else min(255, ((col[2] + 4) // 8) * 8),
        )
        key = (ch, qc)
        surf = self._glyph_cache.get(key)
        if surf is None:
            self._evict_if_needed()
            surf = to_alpha_surf(self.font.render(ch, True, qc))
            self._glyph_cache[key] = surf
        else:
            self._glyph_cache.move_to_end(key)
        return surf

    def flush_to_canvas(self, canvas: pygame.Surface, min_row: int, max_row: int) -> None:
        cols, cw, ch_h, ox, oy = self.cols, self.cw, self.ch, self.ox, self.oy
        chars, colors, cache = self.chars, self.colors, self._glyph_cache
        font_render, evict, conv = self.font.render, self._evict_if_needed, to_alpha_surf
        blit_list: list[tuple[pygame.Surface, tuple[int, int]]] = []
        append_blit = blit_list.append

        for idx in self.active:
            ch = chars[idx]
            if ch is None or ch == " ":
                continue
            r = idx // cols
            if r < min_row or r > max_row:
                continue
            c = idx % cols
            col = colors[idx]
            qc = (
                0 if col[0] <= 0 else min(255, ((col[0] + 4) // 8) * 8),
                0 if col[1] <= 0 else min(255, ((col[1] + 4) // 8) * 8),
                0 if col[2] <= 0 else min(255, ((col[2] + 4) // 8) * 8),
            )
            key = (ch, qc)
            surf = cache.get(key)
            if surf is None:
                evict()
                surf = conv(font_render(ch, True, qc))
                cache[key] = surf
            else:
                cache.move_to_end(key)
            append_blit((surf, (ox + c * cw, oy + r * ch_h)))
        if blit_list:
            canvas.blits(blit_list, doreturn=False)

    def blit_occluding_circle(
        self, canvas: pygame.Surface, cx: float, cy: float, radius: float,
        z_ref: float, edge_bias: float = 14.0, center_bias: float = 42.0, max_z: float = 360.0,
    ) -> None:
        cols, rows, cw, ch_h, ox, oy = self.cols, self.rows, self.cw, self.ch, self.ox, self.oy
        zbuf, chars, colors = self.zbuf, self.chars, self.colors
        r0 = max(0, int((cy - radius - oy) * self.inv_ch))
        r1 = min(rows - 1, int((cy + radius - oy) * self.inv_ch))
        c0 = max(0, int((cx - radius - ox) * self.inv_cw))
        c1 = min(cols - 1, int((cx + radius - ox) * self.inv_cw))
        rad2 = radius * radius
        core_rad2 = (radius * 0.48) ** 2
        blits: list[tuple[pygame.Surface, tuple[int, int]]] = []
        get_glyph = self.get_glyph_surface
        for r in range(r0, r1 + 1):
            py = oy + r * ch_h
            dy = (py + ch_h * 0.5) - cy
            dy2 = dy * dy
            row_off = r * cols
            for c in range(c0, c1 + 1):
                px = ox + c * cw
                dx = (px + cw * 0.5) - cx
                d2 = dx * dx + dy2
                if d2 > rad2:
                    continue
                idx = row_off + c
                cz = zbuf[idx]
                if cz <= -900.0 or cz >= max_z:
                    continue
                if cz > z_ref + (center_bias if d2 < core_rad2 else edge_bias):
                    ch = chars[idx]
                    if ch is not None and ch != " ":
                        blits.append((get_glyph(ch, colors[idx]), (px, py)))
        if blits:
            canvas.blits(blits, doreturn=False)

    def blit_cells_list(self, canvas: pygame.Surface, cells: list[tuple[int, int]]) -> None:
        cols, cw, ch_h, ox, oy = self.cols, self.cw, self.ch, self.ox, self.oy
        chars, colors, zbuf, get_glyph = self.chars, self.colors, self.zbuf, self.get_glyph_surface
        blits: list[tuple[pygame.Surface, tuple[int, int]]] = []
        for r, c in cells:
            idx = r * cols + c
            if zbuf[idx] <= -900.0:
                continue
            ch = chars[idx]
            if ch is not None and ch != " ":
                blits.append((get_glyph(ch, colors[idx]), (ox + c * cw, oy + r * ch_h)))
        if blits:
            canvas.blits(blits, doreturn=False)


# ==============================================================================
# 2D Bayer-Dithered Deep Midnight Blue Sky & Warm Hearth Atmosphere Layers
# ==============================================================================
def _build_bayer_dither_tiles(tile_size: int = 256) -> tuple[pygame.Surface, pygame.Surface]:
    """Zero-mean 2D ordered dither tiles (+1 / -1 at 25% each) to eliminate 1D sky striping."""
    bayer4 = (
        (0, 8, 2, 10),
        (12, 4, 14, 6),
        (3, 11, 1, 9),
        (15, 7, 13, 5),
    )
    add_4 = safe_convert(pygame.Surface((4, 4)))
    sub_4 = safe_convert(pygame.Surface((4, 4)))
    for y in range(4):
        for x in range(4):
            v = bayer4[y][x]
            add_4.set_at((x, y), (1, 1, 1) if v < 4 else (0, 0, 0))
            sub_4.set_at((x, y), (1, 1, 1) if v >= 12 else (0, 0, 0))

    def _tile(src: pygame.Surface, target: int) -> pygame.Surface:
        cur = src
        while cur.get_width() < target:
            nxt_sz = min(target, cur.get_width() * 4)
            nxt = safe_convert(pygame.Surface((nxt_sz, nxt_sz)))
            step = cur.get_width()
            for ty in range(0, nxt_sz, step):
                for tx in range(0, nxt_sz, step):
                    nxt.blit(cur, (tx, ty))
            cur = nxt
        return cur

    return _tile(add_4, tile_size), _tile(sub_4, tile_size)


def build_background_surface() -> pygame.Surface:
    """Full-bleed 1080x1920 gradient: deep midnight blue -> horizon plum -> bottom deep blue."""
    surf = pygame.Surface((LOGICAL_W, LOGICAL_H))
    horizon_mix = lerp_color(SKY_MID, HORIZON_PLUM_1, 0.46)
    for y in range(LOGICAL_H):
        if y < 520:
            col_f = lerp_color(SKY_TOP_BLUE, SKY_MID, smoothstep(y / 520.0))
        elif y < 1385:
            col_f = SKY_MID
        elif y < 1595:
            col_f = lerp_color(SKY_MID, horizon_mix, smoothstep((y - 1385) / 210.0))
        else:
            col_f = lerp_color(horizon_mix, SKY_LOW_BLUE, smoothstep((y - 1595) / float(LOGICAL_H - 1595)) ** 1.15)
        surf.fill(col_f, (0, y, LOGICAL_W, 1))

    plum_glow = build_soft_feather_vignette(1240, 380, HORIZON_PLUM_2, 86)
    surf.blit(plum_glow, plum_glow.get_rect(center=(LOGICAL_W // 2, 1592)))
    cool_aura = build_soft_feather_vignette(1200, 1280, (24, 54, 96), 24)
    surf.blit(cool_aura, cool_aura.get_rect(center=(LOGICAL_W // 2, 965)))

    surf = safe_convert(surf)
    add_tile, sub_tile = _build_bayer_dither_tiles(256)
    surf.set_clip(pygame.Rect(0, 0, LOGICAL_W, LOGICAL_H))
    for ty in range(0, LOGICAL_H, 256):
        for tx in range(0, LOGICAL_W, 256):
            surf.blit(add_tile, (tx, ty), special_flags=pygame.BLEND_RGB_ADD)
            surf.blit(sub_tile, (tx, ty), special_flags=pygame.BLEND_RGB_SUB)
    surf.set_clip(None)
    return surf


def build_warm_cool_atmosphere_layers():
    hearth_surf = build_soft_feather_vignette(960, 500, (242, 166, 76), 46)
    rng = random.Random(8844)
    bokeh_list = []
    for i in range(16):
        bx = rng.randint(28, 236) if i % 2 == 0 else rng.randint(844, 1052)
        by = rng.randint(1452, 1622)
        rad = rng.randint(12, 34)
        max_a = rng.randint(38, 60)
        col = (238, 168, 84) if (i % 3 != 0) else (246, 190, 128)
        bokeh_list.append((build_soft_feather_vignette(rad * 2, rad * 2, col, max_a), bx, by, rng.uniform(0.0, math.tau), rng.choice((2, 3))))

    cool_overlay = pygame.Surface((LOGICAL_W, LOGICAL_H), _SRCALPHA)
    cool_overlay.fill((6, 12, 26, 44))
    return hearth_surf, bokeh_list, to_alpha_surf(cool_overlay)


class SceneMetrics:
    def __init__(self, grid: MicroGrid) -> None:
        self.cx_px = LOGICAL_W * 0.5
        self.min_row = 0
        self.max_row = grid.rows - 1
        self.star_x = self.cx_px
        self.star_y = 295.0
        self.tree_top_y = self.star_y + 35.0  # 330.0
        self.tree_bot_y = 1595.0
        self.tree_height = self.tree_bot_y - self.tree_top_y  # 1265.0
        self.max_r_px = 368.0
        self.floor_y = 1655.0

        self.card_w = 192
        self.card_h = 256
        self.land_x = 668.0
        self.land_y = 1495.0
        self.land_angle = 10.5
        rad = math.radians(self.land_angle)
        cos_a, sin_a = math.cos(rad), math.sin(rad)
        self.card_rot_hw = 0.5 * (self.card_w * cos_a + self.card_h * sin_a)
        self.card_rot_hh = 0.5 * (self.card_w * sin_a + self.card_h * cos_a)

        # Linked foreground prop coordinates relative to floor_y
        self.books_x = 228.0
        self.books_y = self.floor_y - 26.0   # 1629.0
        self.gift_l_x = 374.0
        self.gift_l_y = self.floor_y - 15.0  # 1640.0
        self.lantern_x = 468.0
        self.lantern_y = self.floor_y - 12.0  # 1643.0
        self.gift_r_x = 838.0
        self.gift_r_y = self.floor_y - 13.0  # 1642.0
        self.cup_x = 928.0
        self.cup_y = self.floor_y - 22.0     # 1633.0

    def envelope(self, h: float) -> float:
        return self.max_r_px * (0.025 + 0.975 * (h ** 0.88))


# ==============================================================================
# Unified Seamless 30.0s Timeline
# ==============================================================================
def get_tree_timeline(p: float) -> dict:
    if p < 0.140:
        warmth = lerp(0.30, 1.00, smoothstep(p / 0.140))
    elif p < 0.695:
        warmth = 1.00
    elif p < 0.745:
        warmth = lerp(1.00, 0.36, smoothstep((p - 0.695) / 0.050))
    elif p < 0.790:
        warmth = 0.36
    elif p < 0.835:
        warmth = lerp(0.36, 0.56, smoothstep((p - 0.790) / 0.045))
    elif p < 0.865:
        warmth = 0.56
    else:
        warmth = lerp(0.56, 0.30, smoothstep((p - 0.865) / 0.135))

    if p < 0.805:
        pre_dissolve = 0.0
    elif p < 0.865:
        pre_dissolve = smoothstep((p - 0.805) / 0.060)
    elif p < 0.935:
        pre_dissolve = 1.0 - smoothstep((p - 0.865) / 0.070)
    else:
        pre_dissolve = 0.0

    if p < 0.140:
        t_b = p / 0.140
        ease_b = math.sin(t_b * math.pi * 0.5) ** 1.15
        ease_dim = smoothstep(t_b)
        pre_star = smoothstep(clamp((p - 0.082) / 0.058, 0.0, 1.0)) * 0.72
        return {
            "mode": "BUILD", "front_h": 1.06 - ease_b * 1.30, "star_vis": pre_star,
            "dim_other": lerp(0.34, 1.0, ease_dim),
            "dim_dp": lerp(0.36, 1.0, ease_dim),
            "dim_d0": lerp(0.40, 1.0, ease_dim),
            "snow_dim": lerp(0.58, 1.0, ease_b), "formula_dim": 1.0,
            "warmth": warmth, "f_breath": -1.0, "f_wave_u": -1.0,
            "pre_dissolve": 0.0, "card_dissolve": 0.0,
        }
    if p < 0.175:
        st = (p - 0.140) / 0.035
        return {
            "mode": "IGNITE", "front_h": -1.0,
            "star_vis": lerp(0.72, 1.0, smoothstep(clamp(st * 1.6, 0.0, 1.0))) + 0.24 * math.sin(math.pi * st),
            "dim_other": 1.0, "dim_dp": 1.0, "dim_d0": 1.0, "snow_dim": 1.0,
            "formula_dim": 1.0, "warmth": warmth, "f_breath": -1.0, "f_wave_u": -1.0,
            "pre_dissolve": 0.0, "card_dissolve": 0.0,
        }
    if p < 0.715:
        return {
            "mode": "ACTIVE", "front_h": -1.0, "star_vis": 1.0,
            "dim_other": 1.0, "dim_dp": 1.0, "dim_d0": 1.0, "snow_dim": 1.0,
            "formula_dim": 1.0, "warmth": warmth, "f_breath": -1.0, "f_wave_u": -1.0,
            "pre_dissolve": 0.0, "card_dissolve": 0.0,
        }
    if p < 0.865:
        dt1 = smoothstep(clamp((p - 0.715) / 0.030, 0.0, 1.0))
        dt2 = smoothstep(clamp((p - 0.775) / 0.055, 0.0, 1.0))
        u = (p - 0.715) / 0.150
        f_breath = 0.5 - 0.5 * math.cos(math.tau * 3.0 * u)
        return {
            "mode": "HOLD", "front_h": -1.0,
            "star_vis": lerp(lerp(1.0, 0.88, dt1), 1.00, dt2),
            "dim_other": lerp(lerp(1.0, 0.24, dt1), 0.34, dt2),
            "dim_dp": lerp(lerp(1.0, 0.28, dt1), 0.36, dt2),
            "dim_d0": lerp(lerp(1.0, 0.32, dt1), 0.40, dt2),
            "snow_dim": lerp(lerp(1.0, 0.62, dt1), 0.74, dt2),
            "formula_dim": lerp(lerp(1.0, 0.78, dt1), 0.96, dt2),
            "warmth": warmth, "f_breath": f_breath, "f_wave_u": u,
            "pre_dissolve": pre_dissolve, "card_dissolve": 0.0,
        }

    t_d = (p - 0.865) / 0.135
    ease_d = 1.0 - math.cos(t_d * math.pi * 0.5)
    return {
        "mode": "DISSOLVE", "front_h": -0.24 + ease_d * 1.30,
        "star_vis": 1.00 * (1.0 - smoothstep(clamp((p - 0.865) / 0.048, 0.0, 1.0))),
        "dim_other": 0.34, "dim_dp": 0.36, "dim_d0": 0.40,
        "snow_dim": lerp(0.74, 0.58, smoothstep(t_d)),
        "formula_dim": lerp(0.96, 1.0, smoothstep(t_d)),
        "warmth": warmth, "f_breath": 0.0, "f_wave_u": -1.0,
        "pre_dissolve": pre_dissolve,
        "card_dissolve": clamp((p - 0.865) / 0.095, 0.0, 1.0),
    }


def h_visibility(h_norm: float, tl: dict) -> float:
    if tl["mode"] in ("BUILD", "DISSOLVE"):
        return smoothstep(clamp((h_norm - tl["front_h"]) / 0.14, 0.0, 1.0))
    return 1.0


# ==============================================================================
# Micro-ASCII / Dot-Dithered Glowing Medallion Ornaments
# ==============================================================================
def build_medallion_ornament_cache(fonts: FontManager, grade: str) -> dict:
    base_col = GRADE_COLORS[grade]
    txt_col = GRADE_TEXT_COLORS[grade]
    f_dot = fonts.get(MEDALLION_DOT_SIZE)
    if grade == "F":
        r_log, cord_len, cap_w, cap_h, f_txt = 23, 15, 10, 5, fonts.get(25)
    elif grade in ("D+", "D0"):
        r_log, cord_len, cap_w, cap_h, f_txt = 19, 13, 8, 5, fonts.get(17)
    else:
        r_log, cord_len, cap_w, cap_h, f_txt = 18, 12, 8, 5, fonts.get(16)

    half = cord_len + r_log + 8
    sz = half * 2
    px_anc, py_anc, cx, cy = half, half, half, half + cord_len
    dot_cw = max(3, f_dot.size("M")[0])
    dot_ch = max(4, int(f_dot.get_linesize() * 0.90))
    ramp = (".", ":", "+", "*", "#")

    def _draw_medallion_base(variant: str) -> pygame.Surface:
        s = pygame.Surface((sz, sz), _SRCALPHA)
        is_dim = (variant == "dim")
        if variant == "core":
            rim_a = 215 if grade == "F" else 155
            rim_c = lerp_color(base_col, txt_col, 0.30 if grade == "F" else 0.18)
            pygame.draw.circle(s, (*rim_c, rim_a), (cx, cy), r_log, 1)
            t_surf = render_outlined_text(f_txt, grade, txt_col, (20, 6, 12) if grade == "F" else (8, 12, 22))
            s.blit(t_surf, t_surf.get_rect(center=(cx, cy + 1)))
            return s

        cap_top = cy - r_log - cap_h + 1
        loop_cy = cap_top - 2
        cord_col = (145, 138, 122) if is_dim else (206, 188, 142)
        cap_col = scale_color(CHAMPAGNE_GOLD, 0.45 if is_dim else 0.96)
        cord_a = 88 if is_dim else 175
        for y_c in range(py_anc, loop_cy):
            s.set_at((px_anc, y_c), (*cord_col, int(cord_a * smoothstep((y_c - py_anc) / max(1, loop_cy - py_anc)))))
        pygame.draw.circle(s, (*cap_col, 105 if is_dim else 220), (px_anc, loop_cy), 2, 1)
        pygame.draw.rect(s, (*cap_col, 95 if is_dim else 230), (cx - cap_w // 2, cap_top, cap_w, cap_h))

        if is_dim:
            bg_col = lerp_color(scale_color(base_col, 0.34), (14, 20, 34), 0.62)
            bg_a, rim_a = 52, 120
            rim_c = lerp_color(scale_color(base_col, 0.65), (92, 110, 142), 0.30)
            t_col = lerp_color(scale_color(txt_col, 0.65), (118, 136, 166), 0.40)
            t_alpha, dot_a_scale = 136, 0.42
        else:
            bg_col = lerp_color(scale_color(base_col, 0.24), (10, 14, 24), 0.64)
            bg_a = 216 if grade == "F" else 204
            rim_a = 248 if grade == "F" else 234
            rim_c = lerp_color(base_col, FAIRY_IVORY, 0.28 if grade == "F" else 0.18)
            t_col, t_alpha, dot_a_scale = txt_col, 255, 1.0

        pygame.draw.circle(s, (*bg_col, bg_a), (cx, cy), r_log)
        for gy in range(cy - r_log + 1, cy + r_log, dot_ch):
            ny = (gy + dot_ch * 0.5 - cy) / r_log
            for gx in range(cx - r_log + 1, cx + r_log, dot_cw):
                nx = (gx + dot_cw * 0.5 - cx) / r_log
                d2 = nx * nx + ny * ny
                if d2 > 0.90:
                    continue
                nz = math.sqrt(max(0.0, 1.0 - d2))
                ndotl = clamp(nx * -0.36 + ny * -0.38 + nz * 0.85, 0.0, 1.0)
                bayer = 0.10 if (((gx // dot_cw) + (gy // dot_ch)) & 1) == 0 else -0.06
                dens = clamp(ndotl * 0.92 + bayer, 0.0, 1.0)
                g_ch = ramp[min(len(ramp) - 1, int(dens * len(ramp)))]
                g_col = lerp_color(scale_color(base_col, 0.42), lerp_color(base_col, FAIRY_IVORY, 0.25), dens)
                gs = apply_rgba_alpha(f_dot.render(g_ch, True, g_col), int((76 + 132 * dens) * dot_a_scale))
                s.blit(gs, (gx, gy))

        pygame.draw.circle(s, (*bg_col, int(bg_a * 0.82)), (cx, cy), max(5, r_log - 4))
        pygame.draw.circle(s, (*rim_c, rim_a), (cx, cy), r_log, 1)
        if grade == "F" and not is_dim:
            pygame.draw.circle(s, (*lerp_color(base_col, (255, 180, 195), 0.35), 128), (cx, cy), r_log - 2, 1)
        if is_dim:
            ts = ensure_srcalpha(f_txt.render(grade, True, t_col))
            s.blit(apply_rgba_alpha(ts, t_alpha), ts.get_rect(center=(cx, cy + 1)))
        else:
            t_surf = render_outlined_text(f_txt, grade, t_col, (14, 8, 16))
            s.blit(t_surf, t_surf.get_rect(center=(cx, cy + 1)))
        return s

    bases = {v: _draw_medallion_base(v) for v in ("bright", "dim", "core")}
    cache: dict[str, list[list[pygame.Surface]]] = {}
    for var_name, base_surf in bases.items():
        cache[var_name] = [
            [
                to_alpha_surf(
                    base_surf.copy()
                    if (ang == 0 and abs(sc - 1.0) < 1e-4)
                    else pygame.transform.rotozoom(base_surf, float(ang), sc)
                )
                for ang in ORN_CACHE_ANGLES
            ]
            for sc in ORN_CACHE_SCALES
        ]
    return {"cache": cache, "r_log": r_log, "cord_len": cord_len}


# ==============================================================================
# 3D Pine Tree (Organic Whorls, Practical Scatter, Sequential F Wave, Vortex)
# ==============================================================================
class PineTree3D:
    def __init__(self, metrics: SceneMetrics, grid: MicroGrid, fonts: FontManager) -> None:
        self.m = metrics
        self.grid = grid
        rng = random.Random(20251225)
        ox, oy = grid.ox, grid.oy
        inv_cw, inv_ch = grid.inv_cw, grid.inv_ch

        self.underpaint = to_alpha_surf(pygame.Surface((LOGICAL_W // 2, LOGICAL_H // 2), _SRCALPHA))
        self.under_blobs: list[tuple[float, float, float, float, float, float, float]] = []
        raw_foliage: list[tuple[float, float, float, float, float, bool, float]] = []

        def _sweep_offset(ang: float, h_val: float, jitter: float) -> float:
            tip_taper = smoothstep(clamp(h_val / 0.16, 0.0, 1.0))
            spiral_off = 0.115 * math.sin(ang * 1.5 + h_val * 5.0)
            cluster_n = 0.048 * math.sin(ang * 3.0 + h_val * 9.0) + 0.030 * math.cos(ang * 5.0 - h_val * 6.0)
            return (spiral_off + cluster_n + jitter) * tip_taper

        core_layers = 108
        for l_i in range(core_layers):
            h_c = 0.04 + 0.95 * (l_i / (core_layers - 1))
            y_c = metrics.tree_top_y + h_c * metrics.tree_height
            r_core = metrics.envelope(h_c) * 0.70
            if l_i % 2 == 0:
                hn = _sweep_offset(l_i * 0.7, h_c, rng.uniform(-0.015, 0.015))
                self.under_blobs.append((0.0, y_c, 0.0, h_c, hn, max(12.0, r_core * 0.72), 13.0))
            n_ring = max(6, int(r_core * 0.22))
            for k in range(n_ring):
                phi = (math.tau * k) / n_ring + l_i * 0.43 + rng.uniform(-0.1, 0.1)
                r_c = r_core * rng.uniform(0.32, 1.0)
                h_eff = clamp(h_c + _sweep_offset(phi, h_c, rng.uniform(-0.02, 0.02)), -0.10, 1.06)
                raw_foliage.append((r_c * math.cos(phi), y_c + rng.uniform(-4.5, 5.5), r_c * math.sin(phi), h_eff, rng.uniform(0.06, 0.28), False, 0.0))

        golden = 2.39996323
        n_whorls = 42
        for w in range(n_whorls):
            h_w = 0.02 + 0.96 * (w / (n_whorls - 1))
            y_whorl = metrics.tree_top_y + h_w * metrics.tree_height
            r_env = metrics.envelope(h_w)
            n_branches = max(5, int(4 + 11.4 * h_w))
            for b in range(n_branches):
                phi = w * golden + (math.tau * b) / n_branches + rng.uniform(-0.14, 0.14)
                cos_p, sin_p = math.cos(phi), math.sin(phi)
                perp_x, perp_z = -sin_p, cos_p
                branch_len = r_env * rng.uniform(0.84, 1.07)
                droop_scale = 32.0 * (0.28 + 0.72 * h_w)
                y_branch = y_whorl + rng.uniform(-10.0, 10.0) * (0.35 + 0.65 * h_w)
                b_hn = _sweep_offset(phi, h_w, rng.uniform(-0.015, 0.015))
                b_mid_r = branch_len * 0.50
                self.under_blobs.append((b_mid_r * cos_p, y_branch + droop_scale * (0.50 ** 1.65), b_mid_r * sin_p, h_w, b_hn, max(9.0, branch_len * 0.18), 8.0 + 6.5 * h_w))

                n_samples = max(4, int(branch_len * 0.175))
                for s_i in range(n_samples):
                    s = 0.10 + 0.90 * (s_i / max(1, n_samples - 1))
                    r_dist = branch_len * s
                    droop = droop_scale * (s ** 1.65) - 5.0 * (s ** 4.0)
                    for _ in range(3):
                        lat = rng.gauss(0.0, 4.4 + 11.0 * s * (0.4 + 0.6 * h_w))
                        vert = rng.gauss(0.0, 3.8 + 7.5 * s)
                        px = r_dist * cos_p + lat * perp_x
                        pz = r_dist * sin_p + lat * perp_z
                        py = y_branch + droop + vert
                        h_pt = clamp((py - metrics.tree_top_y) / metrics.tree_height, 0.0, 1.0)
                        h_eff = clamp(
                            h_pt + b_hn
                            + (s - 0.5) * 0.04 * smoothstep(clamp(h_pt / 0.16, 0.0, 1.0))
                            + rng.uniform(-0.02, 0.02) * smoothstep(clamp(h_pt / 0.16, 0.0, 1.0)),
                            -0.10, 1.06,
                        )
                        snow_cap = (vert < -0.6 and s > 0.38 and rng.random() < (0.28 if s > 0.60 else 0.17))
                        light_up = clamp(0.26 * clamp(0.5 - vert / 15.0, 0.0, 1.0) + 0.56 * clamp((s - 0.30) / 0.70, 0.0, 1.0) + rng.uniform(0.0, 0.18), 0.0, 1.0)
                        raw_foliage.append((px, py, pz, h_eff, light_up, snow_cap, 0.0))

        self.trunk: list[tuple[float, int, float, float, str]] = []
        y_t = metrics.tree_bot_y - 34.0
        trunk_r = 22.5
        while y_t <= metrics.floor_y:
            h_tr = clamp((y_t - metrics.tree_top_y) / metrics.tree_height, 0.0, 1.0)
            ty_row = int((y_t - oy) * inv_ch)
            if metrics.min_row <= ty_row <= metrics.max_row:
                for k in range(16):
                    ang = (math.tau * k) / 16.0
                    h_eff = clamp(h_tr + _sweep_offset(ang, h_tr, rng.uniform(-0.02, 0.02)), -0.10, 1.06)
                    self.trunk.append((trunk_r * math.cos(ang), ty_row, trunk_r * math.sin(ang), h_eff, "|" if k % 3 else "H"))
            y_t += 6.0

        self.garland: list[tuple[float, float, float, float, float, str, bool, bool, int, tuple[int, int, int]]] = []
        g_steps = 760
        for i in range(g_steps):
            h_g = lerp(0.96, 0.06, i / (g_steps - 1))
            r_g = metrics.envelope(h_g) * 1.03
            ang = 5.5 * math.tau * h_g
            y_g = metrics.tree_top_y + h_g * metrics.tree_height + 7.5 * math.sin(ang * 2.0)
            h_eff = clamp(h_g + _sweep_offset(ang, h_g, rng.uniform(-0.015, 0.015)), -0.10, 1.06)
            bead_kind = 0
            if i % 16 == 0:
                bead_kind = 1 if ((i // 16) % 2 == 0) else 2
            is_bright = (i % 5 == 0)
            emit_node = (i % 2 == 0)
            gch_eff = "o" if bead_kind == 1 else ("*" if is_bright else ("~" if emit_node else "-"))
            g_rgb = FAIRY_RUBY if bead_kind == 1 else (FAIRY_IVORY if is_bright else CHAMPAGNE_GOLD)
            self.garland.append((
                r_g * math.cos(ang), y_g, (y_g - oy) * inv_ch, r_g * math.sin(ang),
                h_eff, gch_eff, is_bright, emit_node, bead_kind, g_rgb,
            ))

        self.fairy_lights: list[tuple[float, float, float, float, float, tuple[int, int, int], float, float, int, bool, bool, bool]] = []
        warm_buckets: dict[int, list[tuple[float, float, float]]] = {}
        bucket_h = 74.0
        n_fairy = 468
        raw_fairy = []
        for i in range(n_fairy):
            h_f = lerp(0.08, 0.96, math.sqrt((i + 0.5) / float(n_fairy)))
            r_f = metrics.envelope(h_f) * rng.uniform(0.78, 1.04)
            ang = (i * golden * 1.7) % math.tau
            y_f = metrics.tree_top_y + h_f * metrics.tree_height + rng.uniform(-6.0, 10.0)
            fx, fz = r_f * math.cos(ang), r_f * math.sin(ang)
            roll = rng.random()
            if roll < 0.38:
                col, is_warm = FAIRY_GOLD, True
                warm_buckets.setdefault(int(y_f // bucket_h), []).append((fx, y_f, fz))
            elif roll < 0.64:
                col, is_warm = FAIRY_AMBER, True
                warm_buckets.setdefault(int(y_f // bucket_h), []).append((fx, y_f, fz))
            elif roll < 0.82:
                col, is_warm = FAIRY_IVORY, True
                warm_buckets.setdefault(int(y_f // bucket_h), []).append((fx, y_f, fz))
            elif roll < 0.94:
                col, is_warm = FAIRY_RUBY, False
            else:
                col, is_warm = FAIRY_ICE, False
            h_eff = clamp(h_f + _sweep_offset(ang, h_f, rng.uniform(-0.02, 0.02)), -0.10, 1.06)
            raw_fairy.append((fx, y_f, fz, h_eff, col, rng.uniform(0.0, math.tau), rng.choice((2, 3)), is_warm))

        hero_buckets: dict[int, tuple[float, int]] = {}
        for idx_f, (fx, fy, fz, h_eff, fcol, fph, ffreq, is_warm) in enumerate(raw_fairy):
            if is_warm and 0.14 <= h_eff <= 0.90:
                ang_b = int(((math.atan2(fz, fx) + math.pi) / math.tau) * 16.0) % 16
                r_sq = fx * fx + fz * fz
                if ang_b not in hero_buckets or r_sq > hero_buckets[ang_b][0]:
                    hero_buckets[ang_b] = (r_sq, idx_f)
        hero_indices = {v[1] for v in hero_buckets.values()}
        self.fairy_lights = [
            (
                fx, fy, (fy - oy) * inv_ch, fz, h_eff, fcol,
                math.sin(fph), math.cos(fph), ffreq, is_warm,
                (fcol == FAIRY_RUBY), (idx_f in hero_indices),
            )
            for idx_f, (fx, fy, fz, h_eff, fcol, fph, ffreq, is_warm) in enumerate(raw_fairy)
        ]

        r_hi = ("+", "*", "&", "%", "#")
        r_snow = ("-", "~", "*", "^")
        self.foliage: list[tuple[float, float, float, float, float, int, float, str, float, float, float]] = []
        r2_lim = 76.0 * 76.0
        for px, py, pz, h_eff, light_up, snow_cap, _ in raw_foliage:
            warm = 0.0
            if not snow_cap and light_up > 0.16:
                bk_p = int(py // bucket_h)
                for bk in (bk_p - 1, bk_p, bk_p + 1):
                    for lx, ly, lz in warm_buckets.get(bk, ()):
                        dy = py - ly
                        if dy * dy > r2_lim:
                            continue
                        d2 = (px - lx) ** 2 + dy * dy + (pz - lz) ** 2
                        if d2 < r2_lim:
                            w_val = (1.0 - d2 / r2_lim) * 0.74
                            if w_val > warm:
                                warm = w_val
            if snow_cap:
                dens_s = int(light_up * 3.99)
                pre_ch = r_snow[3 if dens_s > 3 else dens_s]
                t_c = 1.0 if light_up * 1.12 > 1.0 else light_up * 1.12
                pre_r = SNOW_CAP_DIM[0] + (SNOW_CAP_BRIGHT[0] - SNOW_CAP_DIM[0]) * t_c
                pre_g = SNOW_CAP_DIM[1] + (SNOW_CAP_BRIGHT[1] - SNOW_CAP_DIM[1]) * t_c
                pre_b = SNOW_CAP_DIM[2] + (SNOW_CAP_BRIGHT[2] - SNOW_CAP_DIM[2]) * t_c
                kind = 2
            elif light_up > 0.56:
                dens_h = int(((light_up - 0.56) * 2.27) * 4.99)
                pre_ch = r_hi[4 if dens_h > 4 else (0 if dens_h < 0 else dens_h)]
                t_c = min(1.0, (light_up - 0.34) * 1.50)
                pre_r = PINE_MID[0] + (PINE_HIGH[0] - PINE_MID[0]) * t_c
                pre_g = PINE_MID[1] + (PINE_HIGH[1] - PINE_MID[1]) * t_c
                pre_b = PINE_MID[2] + (PINE_HIGH[2] - PINE_MID[2]) * t_c
                kind = 1
            else:
                pre_ch = ""
                pre_r = pre_g = pre_b = 0.0
                kind = 0
            self.foliage.append((px, (py - oy) * inv_ch, pz, h_eff, light_up, kind, warm, pre_ch, pre_r, pre_g, pre_b))

        self.ornament_caches = {g: build_medallion_ornament_cache(fonts, g) for g in GRADES_NON_F + ["F"]}
        self._orn_alpha_cache = AlphaSurfaceCache(max_entries=1792, quant_step=8)

        self.grade_bulbs: list[tuple[float, float, float, float, str, tuple[int, int, int], float, int, int]] = []
        placed_cyl: list[tuple[float, float, float]] = []
        for k, h_b in enumerate((0.30, 0.72, 0.46, 0.84, 0.38, 0.62)):
            r_b = metrics.envelope(h_b) * rng.uniform(0.83, 0.90)
            ang = (math.tau * k / 6.0) + 0.21 + rng.uniform(-0.08, 0.08)
            y_b = metrics.tree_top_y + h_b * metrics.tree_height
            placed_cyl.append((ang, y_b, r_b))
            h_eff = clamp(h_b + _sweep_offset(ang, h_b, 0.0), -0.10, 1.06)
            self.grade_bulbs.append((r_b * math.cos(ang), y_b, r_b * math.sin(ang), h_eff, "F", F_EMISSIVE, rng.uniform(0.0, math.tau), rng.choice((2, 3)), k))

        for i in range(22):
            h_b = lerp(0.22, 0.90, math.sqrt((i + 0.5) / 22.0))
            r_b = metrics.envelope(h_b) * rng.uniform(0.82, 0.89)
            y_b = metrics.tree_top_y + h_b * metrics.tree_height
            ang = (i * golden + 0.55) % math.tau
            for _ in range(18):
                ok = True
                for p_ang, p_y, p_r in placed_cyl:
                    dy = y_b - p_y
                    if abs(dy) <= 72.0:
                        d_ang = abs((ang - p_ang + math.pi) % math.tau - math.pi)
                        if (d_ang * (r_b + p_r) * 0.5) ** 2 + dy * dy < 68.0 * 68.0:
                            ok = False
                            break
                if ok:
                    break
                ang = (ang + 0.34) % math.tau
            grade = GRADES_NON_F[i % len(GRADES_NON_F)]
            placed_cyl.append((ang, y_b, r_b))
            h_eff = clamp(h_b + _sweep_offset(ang, h_b, 0.0), -0.10, 1.06)
            self.grade_bulbs.append((r_b * math.cos(ang), y_b, r_b * math.sin(ang), h_eff, grade, GRADE_COLORS[grade], rng.uniform(0.0, math.tau), rng.choice((2, 3)), -1))

        self.tree_glints: list[tuple[float, float, float, float, float, float, float, int, tuple[int, int, int], str]] = []
        n_tree_glints = 62
        for i in range(n_tree_glints):
            h_gl = lerp(0.08, 0.96, math.sqrt((i + 0.5) / float(n_tree_glints)))
            r_gl = metrics.envelope(h_gl) * rng.uniform(0.86, 1.09)
            ang = (i * golden * 2.1 + 0.37) % math.tau
            yg = metrics.tree_top_y + h_gl * metrics.tree_height + rng.uniform(-7.0, 7.0)
            h_eff = clamp(h_gl + _sweep_offset(ang, h_gl, rng.uniform(-0.015, 0.015)), -0.10, 1.06)
            col_gl = rng.choice((FAIRY_IVORY, FAIRY_GOLD, FAIRY_AMBER, FAIRY_ICE, CHAMPAGNE_GOLD))
            ph_gl = rng.uniform(0.0, math.tau)
            self.tree_glints.append((
                r_gl * math.cos(ang), yg, (yg - oy) * inv_ch, r_gl * math.sin(ang),
                h_eff, math.sin(ph_gl), math.cos(ph_gl), rng.choice((3, 4, 5)),
                col_gl, "+" if (i % 2 == 0) else "*",
            ))

        self.snow_glints: list[tuple[float, float, int, int, float, float, int, tuple[int, int, int], str]] = []
        fy, cx_m = metrics.floor_y, metrics.cx_px
        for i in range(36):
            sx = rng.uniform(56.0, LOGICAL_W - 56.0)
            if abs(sx - cx_m) < 70.0:
                sx += 78.0 if sx >= cx_m else -78.0
            if i < 22:
                y_l = (fy - 26.0) - 32.0 * math.exp(-((sx - (cx_m - 245.0)) / 185.0) ** 2) + 5.0 * math.sin(sx * 0.020)
                y_r = (fy - 24.0) - 30.0 * math.exp(-((sx - (cx_m + 235.0)) / 195.0) ** 2) + 5.0 * math.cos(sx * 0.018)
                y_c = (fy - 8.0) - 24.0 * math.exp(-((sx - cx_m) / 270.0) ** 2) + 4.0 * math.sin(sx * 0.024)
                sy = min(y_l, y_r, y_c) + rng.uniform(2.0, 22.0)
            else:
                sy = rng.uniform(fy + 24.0, LOGICAL_H - 42.0)
            col_gl = rng.choice((FAIRY_IVORY, FAIRY_GOLD, FAIRY_ICE))
            ph_sg = rng.uniform(0.0, math.tau)
            self.snow_glints.append((
                sx, sy, int((sy - oy) * inv_ch), int((sx - ox) * inv_cw),
                math.sin(ph_sg), math.cos(ph_sg), rng.choice((2, 3, 4)),
                col_gl, "+" if (i % 3 != 0) else "*",
            ))

        self.pre_dissolve_sparks = [
            (
                metrics.envelope(h_pd) * rng.uniform(0.55, 1.12),
                metrics.tree_top_y + h_pd * metrics.tree_height,
                rng.uniform(0.0, math.tau), rng.uniform(0.0, 0.55),
                rng.uniform(75.0, 210.0), rng.uniform(26.0, 62.0),
                rng.choice(("*", "+", ".", ":")),
                rng.choice((FAIRY_GOLD, FAIRY_IVORY, F_EMISSIVE, FAIRY_ICE)),
            )
            for _ in range(92)
            for h_pd in (rng.uniform(0.18, 0.96),)
        ]

        self.dissolve_sparks: list[tuple[float, float, float, float, float, float, float, float, str, tuple[int, int, int]]] = []
        for _ in range(300):
            h_d = rng.uniform(0.04, 0.96)
            r_d = metrics.envelope(h_d) * rng.uniform(0.45, 1.08)
            ang = rng.uniform(0.0, math.tau)
            dy = metrics.tree_top_y + h_d * metrics.tree_height
            h_eff = clamp(h_d + _sweep_offset(ang, h_d, rng.uniform(-0.02, 0.02)), -0.10, 1.06)
            t_d = (2.0 / math.pi) * math.acos(clamp(1.0 - (h_eff + 0.24) / 1.30, 0.0, 1.0))
            p_emit = 0.865 + 0.135 * t_d
            self.dissolve_sparks.append((
                r_d * math.cos(ang), dy, r_d * math.sin(ang), p_emit, ang,
                rng.uniform(72.0, 224.0), rng.uniform(96.0, 250.0), rng.uniform(24.0, 42.0),
                rng.choice(("*", "+", ".", ":")), rng.choice((FAIRY_GOLD, FAIRY_IVORY, FAIRY_ICE, PINE_HIGH)),
            ))

        self.seed_sparks = [
            (
                metrics.envelope(h_s) * rng.uniform(0.22, 1.14), h_s, rng.uniform(0.0, math.tau),
                rng.uniform(0.0, math.tau), rng.uniform(42.0, 148.0), rng.uniform(24.0, 40.0),
                rng.choice(("*", ".", "+")), rng.choice((FAIRY_GOLD, FAIRY_ICE, FAIRY_IVORY)),
            )
            for _ in range(136)
            for h_s in (rng.uniform(0.06, 0.98),)
        ]

        self.base_bridge_sparks = [
            (
                (math.tau * i) / 56.0 + rng.uniform(-0.07, 0.07), rng.uniform(54.0, 290.0),
                rng.uniform(28.0, 70.0), rng.uniform(0.0, math.tau),
                "*" if (i % 3 == 0) else ("+" if (i % 2 == 0) else "."),
                FAIRY_GOLD if (i % 3 != 0) else FAIRY_IVORY,
            )
            for i in range(56)
        ]

    def draw_underpaint(self, canvas: pygame.Surface, p: float, tl: dict, show_underpaint: bool = True) -> None:
        if not show_underpaint:
            return
        rot = math.tau * p
        cos_r, sin_r = math.cos(rot), math.sin(rot)
        dim, cx_px = tl["dim_other"], self.m.cx_px
        z_span = self.m.max_r_px * 0.82
        inv_2z = 1.0 / (2.0 * z_span)
        up = self.underpaint
        up.fill((0, 0, 0, 0))
        projected = []
        for x, y_base, z, h_norm, hn, rx, ry in self.under_blobs:
            vis = h_visibility(clamp(h_norm + hn, -0.10, 1.06), tl)
            if vis <= 0.02:
                continue
            xr = x * cos_r - z * sin_r
            zr = x * sin_r + z * cos_r
            projected.append((zr, cx_px + xr, y_base + zr * 0.055, rx, ry, vis))
        if not projected:
            return
        projected.sort(key=lambda item: item[0])
        for zr, sx, sy, rx, ry, vis in projected:
            t_z = clamp((zr + z_span) * inv_2z, 0.0, 1.0)
            col_rgb = scale_color(lerp_color((6, 26, 18), (14, 54, 34), t_z), 0.56 + 0.44 * dim)
            alpha = int(lerp(38, 68, t_z) * vis * (0.72 + 0.28 * dim))
            if alpha <= 1:
                continue
            pygame.draw.ellipse(up, (*col_rgb, alpha), (int((sx - rx) * 0.5), int((sy - ry) * 0.5), max(2, int(rx)), max(2, int(ry))))
        canvas.blit(pygame.transform.smoothscale(up, (LOGICAL_W, LOGICAL_H)), (0, 0))

    def draw_micro_layer(self, emissive: EmissiveBuffer, p: float, tl: dict) -> None:
        tau = math.tau
        rot = tau * p
        cos_r, sin_r = math.cos(rot), math.sin(rot)
        dim_mult = tl["dim_other"]
        fol_dim = 0.56 if dim_mult < 0.56 else dim_mult
        warmth = tl["warmth"]
        wk_t = 0.48 + 0.52 * warmth
        warm_keep = fol_dim if fol_dim > wk_t else wk_t
        rk_t = 0.44 + 0.40 * warmth
        ruby_keep = fol_dim if fol_dim > rk_t else rk_t
        mode = tl["mode"]
        is_sweep = (mode == "BUILD" or mode == "DISSOLVE")
        is_build = (mode == "BUILD")
        is_dissolve = (mode == "DISSOLVE")
        front_h = tl["front_h"]
        pre_dis = tl["pre_dissolve"]

        grid = self.grid
        cols, zbuf, chars, colors = grid.cols, grid.zbuf, grid.chars, grid.colors
        active_append = grid.active.append
        min_r, max_r, cx_px = self.m.min_row, self.m.max_row, self.m.cx_px
        ox, oy, inv_cw, inv_ch = grid.ox, grid.oy, grid.inv_cw, grid.inv_ch
        base_c = (cx_px - ox) * inv_cw
        cos_c = cos_r * inv_cw
        sin_c = sin_r * inv_cw
        zr_r = 0.055 * inv_ch

        z_front_max = self.m.max_r_px * 0.885
        z_back_max = self.m.max_r_px * 0.920
        inv_z_front = 1.0 / z_front_max
        inv_z_back = 1.0 / z_back_max

        c_snow_dim = SNOW_CAP_DIM
        c_pine_sh, c_pine_dk, c_pine_md = PINE_SHADOW, PINE_DARK, PINE_MID
        c_honey, c_fgold, c_fivory, c_champ, c_fruby = WARM_HONEY_TINT, FAIRY_GOLD, FAIRY_IVORY, CHAMPAGNE_GOLD, FAIRY_RUBY
        em_circle, em_line, math_sin, math_cos = emissive.circle, emissive.line, math.sin, math.cos
        inv_014 = 1.0 / 0.14

        r_back = (" ", ".", ":", ";")
        r_mid = (":", ";", "=", "+", "^")

        # Per-frame harmonic basis (eliminates hundreds of per-particle sin/cos calls)
        wt2 = tau * 2.0 * p
        wt3 = tau * 3.0 * p
        wt4 = tau * 4.0 * p
        wt5 = tau * 5.0 * p
        s2, c2 = math_sin(wt2), math_cos(wt2)
        s3, c3 = math_sin(wt3), math_cos(wt3)
        s4, c4 = math_sin(wt4), math_cos(wt4)
        s5, c5 = math_sin(wt5), math_cos(wt5)

        # ---- TRUNK ----
        if not is_sweep:
            tr_front = (int(98 * fol_dim), int(66 * fol_dim), int(44 * fol_dim))
            tr_back = (int(48 * fol_dim), int(32 * fol_dim), int(22 * fol_dim))
            for tx, ty_row, tz, _h_tr, tch in self.trunk:
                c = int(base_c + tx * cos_c - tz * sin_c)
                if 0 <= c < cols:
                    zr = tx * sin_r + tz * cos_r
                    idx = ty_row * cols + c
                    if zr > zbuf[idx]:
                        if zbuf[idx] == -999.0:
                            active_append(idx)
                        zbuf[idx] = zr
                        chars[idx] = tch
                        colors[idx] = tr_front if zr > 0.0 else tr_back
        else:
            for tx, ty_row, tz, h_tr, tch in self.trunk:
                dh = (h_tr - front_h) * inv_014
                if dh <= 0.0:
                    continue
                c = int(base_c + tx * cos_c - tz * sin_c)
                if 0 <= c < cols:
                    zr = tx * sin_r + tz * cos_r
                    idx = ty_row * cols + c
                    if zr > zbuf[idx]:
                        if zbuf[idx] == -999.0:
                            active_append(idx)
                        zbuf[idx] = zr
                        chars[idx] = tch
                        vis = 1.0 if dh >= 1.0 else dh * dh * (3.0 - 2.0 * dh)
                        f_t = fol_dim * vis
                        base_tr = (98, 66, 44) if zr > 0.0 else (48, 32, 22)
                        colors[idx] = (int(base_tr[0] * f_t), int(base_tr[1] * f_t), int(base_tr[2] * f_t))

        # ---- FOLIAGE ----
        if not is_sweep:
            dk_r, dk_g, dk_b = c_pine_dk[0] * fol_dim, c_pine_dk[1] * fol_dim, c_pine_dk[2] * fol_dim
            dmd_r = c_pine_md[0] * fol_dim - dk_r
            dmd_g = c_pine_md[1] * fol_dim - dk_g
            dmd_b = c_pine_md[2] * fol_dim - dk_b
            sh_r, sh_g, sh_b = c_pine_sh[0] * fol_dim, c_pine_sh[1] * fol_dim, c_pine_sh[2] * fol_dim
            dsk_r, dsk_g, dsk_b = dk_r - sh_r, dk_g - sh_g, dk_b - sh_b
            hn_r, hn_g, hn_b = c_honey[0] * fol_dim, c_honey[1] * fol_dim, c_honey[2] * fol_dim
            sd_r, sd_g, sd_b = c_snow_dim[0] * fol_dim, c_snow_dim[1] * fol_dim, c_snow_dim[2] * fol_dim

            for px, py_r, pz, _h_eff, light_up, kind, warm, pre_ch, pre_r, pre_g, pre_b in self.foliage:
                c = int(base_c + px * cos_c - pz * sin_c)
                if c < 0 or c >= cols:
                    continue
                zr = px * sin_r + pz * cos_r
                r = int(py_r + zr * zr_r)
                if r < min_r or r > max_r:
                    continue
                idx = r * cols + c
                if zr <= zbuf[idx]:
                    continue
                if zbuf[idx] == -999.0:
                    active_append(idx)
                zbuf[idx] = zr

                if zr > 0.0:
                    z_norm = 1.0 if zr >= z_front_max else zr * inv_z_front
                    if kind == 2 and z_norm > 0.14:
                        chars[idx] = pre_ch
                        colors[idx] = (int(pre_r * fol_dim), int(pre_g * fol_dim), int(pre_b * fol_dim))
                    elif kind == 1 and z_norm > 0.22:
                        chars[idx] = pre_ch
                        colors[idx] = (int(pre_r * fol_dim), int(pre_g * fol_dim), int(pre_b * fol_dim))
                    else:
                        zl = z_norm * light_up
                        mi = int((0.16 + 0.84 * zl) * 4.99)
                        chars[idx] = r_mid[4 if mi > 4 else (0 if mi < 0 else mi)]
                        t_c = 0.22 + 0.78 * zl
                        if t_c > 1.0:
                            t_c = 1.0
                        cr = dk_r + dmd_r * t_c
                        cg = dk_g + dmd_g * t_c
                        cb = dk_b + dmd_b * t_c
                        if warm > 0.01:
                            wt = warm * warmth
                            cr += (hn_r - cr) * wt
                            cg += (hn_g - cg) * wt
                            cb += (hn_b - cb) * wt
                        colors[idx] = (int(cr), int(cg), int(cb))
                else:
                    back_depth = 1.0 + zr * inv_z_back
                    if back_depth < 0.0:
                        back_depth = 0.0
                    elif back_depth > 1.0:
                        back_depth = 1.0
                    b_score = back_depth * (0.35 + 0.65 * light_up)
                    bi = int(b_score * 3.99)
                    chars[idx] = r_back[3 if bi > 3 else bi]
                    if kind == 2 and back_depth > 0.68:
                        f_b = 0.44 * back_depth
                        colors[idx] = (int(sd_r * f_b), int(sd_g * f_b), int(sd_b * f_b))
                    else:
                        colors[idx] = (int(sh_r + dsk_r * b_score), int(sh_g + dsk_g * b_score), int(sh_b + dsk_b * b_score))
        else:
            if is_dissolve:
                dis_gold_t = smoothstep(clamp((p - 0.875) / 0.115, 0.0, 1.0))
                dis_tip_col = lerp_color(c_snow_dim, lerp_color(c_fivory, c_fgold, 0.5), dis_gold_t)
            else:
                dis_tip_col = c_snow_dim

            dk0, dk1, dk2 = c_pine_dk
            dmd0, dmd1, dmd2 = c_pine_md[0] - dk0, c_pine_md[1] - dk1, c_pine_md[2] - dk2
            sh0, sh1, sh2 = c_pine_sh
            dsk0, dsk1, dsk2 = dk0 - sh0, dk1 - sh1, dk2 - sh2
            hn0, hn1, hn2 = c_honey
            fg0, fg1, fg2 = c_fgold
            dt0, dt1, dt2 = dis_tip_col
            sd0, sd1, sd2 = c_snow_dim

            for px, py_r, pz, h_eff, light_up, kind, warm, pre_ch, pre_r, pre_g, pre_b in self.foliage:
                dh = (h_eff - front_h) * inv_014
                if dh <= 0.0:
                    continue
                c = int(base_c + px * cos_c - pz * sin_c)
                if c < 0 or c >= cols:
                    continue
                zr = px * sin_r + pz * cos_r
                r = int(py_r + zr * zr_r)
                if r < min_r or r > max_r:
                    continue
                idx = r * cols + c
                if zr <= zbuf[idx]:
                    continue
                if zbuf[idx] == -999.0:
                    active_append(idx)
                zbuf[idx] = zr
                vis = 1.0 if dh >= 1.0 else dh * dh * (3.0 - 2.0 * dh)

                if zr > 0.0:
                    z_norm = 1.0 if zr >= z_front_max else zr * inv_z_front
                    if (kind == 2 and z_norm > 0.14) or (kind == 1 and z_norm > 0.22):
                        chars[idx] = pre_ch
                        cr, cg, cb = pre_r, pre_g, pre_b
                    else:
                        zl = z_norm * light_up
                        mi = int((0.16 + 0.84 * zl) * 4.99)
                        chars[idx] = r_mid[4 if mi > 4 else (0 if mi < 0 else mi)]
                        t_c = 0.22 + 0.78 * zl
                        if t_c > 1.0:
                            t_c = 1.0
                        cr = dk0 + dmd0 * t_c
                        cg = dk1 + dmd1 * t_c
                        cb = dk2 + dmd2 * t_c
                        if warm > 0.01:
                            wt = warm * warmth
                            cr += (hn0 - cr) * wt
                            cg += (hn1 - cg) * wt
                            cb += (hn2 - cb) * wt
                else:
                    back_depth = 1.0 + zr * inv_z_back
                    if back_depth < 0.0:
                        back_depth = 0.0
                    elif back_depth > 1.0:
                        back_depth = 1.0
                    b_score = back_depth * (0.35 + 0.65 * light_up)
                    bi = int(b_score * 3.99)
                    chars[idx] = r_back[3 if bi > 3 else bi]
                    if kind == 2 and back_depth > 0.68:
                        f_b = 0.44 * back_depth
                        cr, cg, cb = sd0 * f_b, sd1 * f_b, sd2 * f_b
                    else:
                        cr = sh0 + dsk0 * b_score
                        cg = sh1 + dsk1 * b_score
                        cb = sh2 + dsk2 * b_score

                if is_build and vis < 0.72:
                    tb = vis / 0.72
                    fi_n = 0.0 if vis <= 0.0 else (1.0 if vis >= 0.42 else vis / 0.42)
                    fade_in = fi_n * fi_n * (3.0 - 2.0 * fi_n)
                    cr = (fg0 + (cr - fg0) * tb) * fade_in
                    cg = (fg1 + (cg - fg1) * tb) * fade_in
                    cb = (fg2 + (cb - fg2) * tb) * fade_in
                    if vis < 0.16:
                        chars[idx] = "."
                    elif vis < 0.36:
                        chars[idx] = "*"
                    colors[idx] = (int(cr), int(cg), int(cb))
                elif is_dissolve and vis < 0.60:
                    td = vis / 0.60
                    f_d = vis * 1.24
                    cr = (dt0 + (cr - dt0) * td) * f_d
                    cg = (dt1 + (cg - dt1) * td) * f_d
                    cb = (dt2 + (cb - dt2) * td) * f_d
                    chars[idx] = "." if vis < 0.34 else ":"
                    colors[idx] = (255 if cr > 255.0 else int(cr), 255 if cg > 255.0 else int(cg), 255 if cb > 255.0 else int(cb))
                else:
                    fm = fol_dim * vis
                    colors[idx] = (int(cr * fm), int(cg * fm), int(cb * fm))

        # ---- GARLAND (zr-first early reject + precomputed glyph/rgb) ----
        garland_warm_em = warm_keep * 0.70 * (0.48 + 0.52 * warmth)
        for gx, gy, gy_r, gz, h_eff, gch_eff, is_bright, emit_node, bead_kind, g_rgb in self.garland:
            if is_sweep:
                dh = (h_eff - front_h) * inv_014
                if dh <= 0.22:
                    continue
                vis = 1.0 if dh >= 1.0 else dh * dh * (3.0 - 2.0 * dh)
            else:
                vis = 1.0
            zr = gx * sin_r + gz * cos_r
            if zr < -25.0:
                continue
            c = int(base_c + gx * cos_c - gz * sin_c)
            if c < 0 or c >= cols:
                continue
            r = int(gy_r + zr * zr_r)
            if r < min_r or r > max_r:
                continue
            idx = r * cols + c
            if zr + 8.0 > zbuf[idx]:
                zt = (zr + 25.0) * (1.0 / 75.0)
                if zt > 1.0:
                    zt = 1.0
                z_fade = zt * zt * (3.0 - 2.0 * zt)
                if zbuf[idx] == -999.0:
                    active_append(idx)
                zbuf[idx] = zr + 8.0
                chars[idx] = gch_eff
                sf = (0.52 + 0.48 * z_fade) * warm_keep * vis
                if sf > 1.5:
                    sf = 1.5
                colors[idx] = (min(255, int(g_rgb[0] * sf)), min(255, int(g_rgb[1] * sf)), min(255, int(g_rgb[2] * sf)))
            if bead_kind > 0 and zr > 8.0 and vis > 0.35:
                xr = gx * cos_r - gz * sin_r
                bead_rgb = c_fruby if bead_kind == 1 else c_champ
                sf = (ruby_keep if bead_kind == 1 else warm_keep) * vis * 0.90
                if sf > 1.5:
                    sf = 1.5
                em_circle((min(255, int(bead_rgb[0] * sf)), min(255, int(bead_rgb[1] * sf)), min(255, int(bead_rgb[2] * sf))), (cx_px + xr, gy + zr * 0.055), 6.2 if bead_kind == 1 else 5.4)
            elif emit_node and zr > 10.0 and vis > 0.35:
                xr = gx * cos_r - gz * sin_r
                em_rgb = c_fivory if is_bright else c_fgold
                sf = vis * garland_warm_em
                if sf > 1.5:
                    sf = 1.5
                em_circle((min(255, int(em_rgb[0] * sf)), min(255, int(em_rgb[1] * sf)), min(255, int(em_rgb[2] * sf))), (cx_px + xr, gy + zr * 0.055), 4.9 if is_bright else 3.6)

        # ---- FAIRY LIGHTS (zr-first reject + trig addition theorem) ----
        hero_candidates: list[tuple[float, float, float, float]] = []
        inv_60 = 1.0 / 60.0
        for fx, fy, fy_r, fz, h_eff, fcol, sin_ph, cos_ph, ffreq, is_warm, is_ruby, is_hero in self.fairy_lights:
            if is_sweep:
                dh = (h_eff - front_h) * inv_014
                if dh <= 0.06:
                    continue
                vis = 1.0 if dh >= 1.0 else dh * dh * (3.0 - 2.0 * dh)
            else:
                vis = 1.0
            zr = fx * sin_r + fz * cos_r
            if zr < -15.0:
                continue
            c = int(base_c + fx * cos_c - fz * sin_c)
            if c < 0 or c >= cols:
                continue
            r = int(fy_r + zr * zr_r)
            if r < min_r or r > max_r:
                continue
            sin_val = (s2 * cos_ph + c2 * sin_ph) if ffreq == 2 else (s3 * cos_ph + c3 * sin_ph)
            breath = 0.79 + 0.21 * sin_val
            keep = warm_keep if is_warm else (ruby_keep if is_ruby else fol_dim)
            zt = (zr + 15.0) * inv_60
            if zt > 1.0:
                zt = 1.0
            b = breath * (zt * zt * (3.0 - 2.0 * zt)) * keep * vis
            idx = r * cols + c
            if zr + 12.0 > zbuf[idx]:
                if zbuf[idx] == -999.0:
                    active_append(idx)
                zbuf[idx] = zr + 12.0
                chars[idx] = "*" if breath > 0.72 else "."
                bf = 1.5 if b > 1.5 else b
                colors[idx] = (min(255, int(fcol[0] * bf)), min(255, int(fcol[1] * bf)), min(255, int(fcol[2] * bf)))
            if zr > 5.0 and b > 0.20:
                xr = fx * cos_r - fz * sin_r
                sx, sy = cx_px + xr, fy + zr * 0.055
                bf = b * (0.90 if is_warm else 0.78)
                if bf > 1.5:
                    bf = 1.5
                em_circle((min(255, int(fcol[0] * bf)), min(255, int(fcol[1] * bf)), min(255, int(fcol[2] * bf))), (sx, sy), 5.2 if breath > 0.78 else 3.8)
                if is_hero and zr > 28.0 and warmth > 0.20:
                    hero_candidates.append((zr, sx, sy, b))
            elif is_hero and zr > 28.0 and warmth > 0.20:
                xr = fx * cos_r - fz * sin_r
                hero_candidates.append((zr, cx_px + xr, fy + zr * 0.055, b))

        if hero_candidates:
            hero_candidates.sort(key=lambda item: item[0], reverse=True)
            z_fade_span = max(36.0, self.m.max_r_px * 0.16)
            flare_base = lerp_color(c_champ, c_fivory, 0.45)
            flare_warm = 0.55 + 0.45 * warmth
            flare_k = (0.45 + 0.55 * warmth) * 0.72
            for zr_h, sx_h, sy_h, b_h in hero_candidates[:8]:
                z_soft = smoothstep(clamp((zr_h - 28.0) / z_fade_span, 0.0, 1.0))
                flen = lerp(14.0, 24.0, clamp(b_h, 0.0, 1.0)) * flare_warm * lerp(0.55, 1.0, z_soft)
                f_rgb = scale_color(flare_base, clamp(b_h * z_soft * flare_k, 0.0, 1.0))
                em_line(f_rgb, (sx_h - flen, sy_h), (sx_h + flen, sy_h), 1.0)

        # ---- TREE & SNOW GLINTS (reusing harmonic basis) ----
        hold_glint = lerp(0.32, 1.0, clamp((dim_mult - 0.24) / 0.76, 0.0, 1.0))
        glint_boost = 1.0 + 0.55 * pre_dis
        inv_55 = 1.0 / 55.0
        for gx, gy, gy_r, gz, h_eff, sin_ph, cos_ph, freq, col_gl, ch_gl in self.tree_glints:
            if is_sweep:
                dh = (h_eff - front_h) * inv_014
                if dh <= 0.14:
                    continue
                vis = 1.0 if dh >= 1.0 else dh * dh * (3.0 - 2.0 * dh)
            else:
                vis = 1.0
            zr = gx * sin_r + gz * cos_r
            if zr < -8.0:
                continue
            if freq == 3:
                sv = s3 * cos_ph + c3 * sin_ph
            elif freq == 4:
                sv = s4 * cos_ph + c4 * sin_ph
            else:
                sv = s5 * cos_ph + c5 * sin_ph
            tw = (0.5 + 0.5 * sv) ** 4
            zt = (zr + 8.0) * inv_55
            if zt > 1.0:
                zt = 1.0
            b = tw * vis * (zt * zt * (3.0 - 2.0 * zt)) * hold_glint * glint_boost
            if b <= 0.10:
                continue
            xr = gx * cos_r - gz * sin_r
            sx, sy = cx_px + xr, gy + zr * 0.055
            r, c = int(gy_r + zr * zr_r), int((sx - ox) * inv_cw)
            if min_r <= r <= max_r and 0 <= c < cols:
                grid.set_cell(r, c, "*" if tw > 0.74 else ch_gl, scale_color(col_gl, min(1.22, 0.45 + 0.72 * b)), 420.0)
            arm = lerp(3.2, 8.8, clamp(b, 0.0, 1.25))
            gl_col = scale_color(col_gl, min(1.0, b * 0.78))
            em_line(gl_col, (sx - arm, sy), (sx + arm, sy), 1.1)
            em_line(gl_col, (sx, sy - arm * 0.9), (sx, sy + arm * 0.9), 1.1)
            em_circle(scale_color(c_fivory, min(1.0, b * 0.82)), (sx, sy), lerp(1.6, 2.6, clamp(b, 0.0, 1.0)))

        snow_glint_gain = (0.30 + 0.70 * warmth) * lerp(0.58, 1.0, hold_glint) * glint_boost
        for sx, sy, r_sg, c_sg, sin_ph, cos_ph, freq, col_gl, ch_gl in self.snow_glints:
            if freq == 2:
                sv = s2 * cos_ph + c2 * sin_ph
            elif freq == 3:
                sv = s3 * cos_ph + c3 * sin_ph
            else:
                sv = s4 * cos_ph + c4 * sin_ph
            tw = (0.5 + 0.5 * sv) ** 4
            b = tw * snow_glint_gain
            if b <= 0.10:
                continue
            if min_r <= r_sg <= max_r and 0 <= c_sg < cols:
                grid.set_cell(r_sg, c_sg, "*" if tw > 0.76 else ch_gl, scale_color(col_gl, min(1.18, 0.42 + 0.72 * b)), 8.0)
            arm = lerp(2.8, 7.2, clamp(b, 0.0, 1.2))
            gl_col = scale_color(col_gl, min(1.0, b * 0.70))
            em_line(gl_col, (sx - arm, sy), (sx + arm, sy), 1.0)
            em_line(gl_col, (sx, sy - arm * 0.85), (sx, sy + arm * 0.85), 1.0)
            em_circle(scale_color(c_fivory, min(1.0, b * 0.72)), (sx, sy), lerp(1.4, 2.3, clamp(b, 0.0, 1.0)))

        # ---- PRE-DISSOLVE SPARKS ----
        if pre_dis > 0.02:
            u_pre = clamp((p - 0.805) / 0.130, 0.0, 1.0)
            accel = u_pre * u_pre * (1.25 + 0.65 * u_pre)
            rot_06 = rot * 0.6
            rise_k = 0.7 + 0.5 * accel
            for r_pd, y_pd, ang_pd, delay_pd, rise_pd, out_pd, ch_pd, col_pd in self.pre_dissolve_sparks:
                local_t = clamp((u_pre - delay_pd * 0.55) / 0.55, 0.0, 1.0)
                if local_t <= 0.02:
                    continue
                env_pd = math_sin(math.pi * local_t) * pre_dis
                if env_pd <= 0.04:
                    continue
                ang = ang_pd + rot_06 + local_t * 2.1
                r_cur = r_pd + out_pd * (local_t ** 1.3)
                sx = cx_px + r_cur * math_cos(ang)
                sy = y_pd - rise_pd * (local_t ** 1.45) * rise_k
                if sy < 0.0 or sy > float(LOGICAL_H - 12):
                    continue
                fade_pd = env_pd * smoothstep(clamp(sy / 48.0, 0.0, 1.0))
                r, c = int((sy - oy) * inv_ch), int((sx - ox) * inv_cw)
                if min_r <= r <= max_r and 0 <= c < cols:
                    grid.set_cell(r, c, ch_pd, scale_color(col_pd, min(1.20, fade_pd * 1.15)), 450.0)
                if fade_pd > 0.25:
                    em_circle(scale_color(col_pd, fade_pd * 0.62), (sx, sy), 2.8)

        # ---- VORTEX (combined ang_s + rot cuts trig calls in half) ----
        if p >= 0.910 or p < 0.140:
            u_vtx = (p - 0.910) / 0.230 if p >= 0.910 else (p + 0.090) / 0.230
            s_in = smoothstep(clamp(u_vtx / 0.16, 0.0, 1.0))
            s_out = 1.0 - smoothstep(clamp((u_vtx - 0.84) / 0.16, 0.0, 1.0))
            vortex_env = s_in * s_out
            if vortex_env > 0.01:
                if p >= 0.910:
                    t_cond = smoothstep(clamp(u_vtx / 0.3913, 0.0, 1.0))
                    gather = lerp(1.24, 1.00, t_cond)
                    h_cur = lerp(0.92, 0.98, t_cond)
                else:
                    gather = 1.00
                    ease_b = math_sin((p / 0.140) * math.pi * 0.5) ** 1.15
                    h_cur = clamp(0.98 - ease_b * 1.02, -0.04, 0.98)

                sat_t = smoothstep(clamp(u_vtx / 0.45, 0.0, 1.0))
                sat_mix = 0.35 + 0.65 * sat_t
                u_vtx_32 = tau * u_vtx * 3.2
                u_vtx_20 = u_vtx * 20.0
                u_vtx_28 = u_vtx * 28.0
                m_env = self.m.envelope
                t_top, t_h = self.m.tree_top_y, self.m.tree_height
                strands = ((FAIRY_GOLD, 0.0, 1.12), (FAIRY_ICE, tau / 3.0, 1.24), (FAIRY_IVORY, 2.0 * tau / 3.0, 1.02))
                for s_idx, (s_col, phase_off, r_mult) in enumerate(strands):
                    s_col_cur = lerp_color(FAIRY_ICE if s_idx == 1 else FAIRY_IVORY, s_col, sat_mix)
                    s_off_17 = s_idx * 1.7
                    s_off_21 = s_idx * 2.1
                    prev_pt = None
                    for k in range(64):
                        t_s = k / 63.0
                        k_eq = t_s * 43.0
                        ang_wave = 5.2 * tau * (1.0 - t_s) + u_vtx_32 + phase_off
                        h_turbulence = 0.082 * math_sin(ang_wave * 0.8 + s_off_17) + 0.048 * math_cos(k_eq * 0.85 - u_vtx_20)
                        hs = h_cur + (t_s - 0.5) * 0.44 + h_turbulence
                        if hs < 0.0 or hs > 1.02:
                            prev_pt = None
                            continue
                        radial_burst = 18.0 * math_sin(k_eq * 1.45 + u_vtx_28 + s_off_21)
                        rs = (m_env(1.0 if hs > 1.0 else hs) * r_mult + radial_burst) * gather
                        ang_total = 4.4 * tau * (1.0 - hs) + u_vtx_32 + phase_off + rot
                        cos_t, sin_t = math_cos(ang_total), math_sin(ang_total)
                        xs = cx_px + rs * cos_t
                        zs = rs * sin_t
                        ys = t_top + hs * t_h + zs * 0.055

                        sp_fade = 1.0 - abs(t_s - 0.5) * 1.90
                        if sp_fade <= 0.04:
                            prev_pt = None
                            continue
                        sp_fade = smoothstep(sp_fade) * vortex_env
                        if prev_pt is not None and zs > -45.0:
                            em_line(scale_color(s_col_cur, sp_fade * 0.48), prev_pt, (xs, ys), lerp(1.6, 2.8, sp_fade))
                        prev_pt = (xs, ys)

                        c, r = int((xs - ox) * inv_cw), int((ys - oy) * inv_ch)
                        if min_r <= r <= max_r and 0 <= c < cols:
                            ch_sp = "*" if (k + s_idx) % 2 == 0 else ("+" if k % 3 else ".")
                            grid.set_cell(r, c, ch_sp, scale_color(c_fivory if (k % 5 == 0 and s_idx == 2) else s_col_cur, min(1.18, sp_fade * 1.08)), 480.0)
                        if k % 2 == 0:
                            em_circle(scale_color(s_col_cur, sp_fade * 0.72), (xs, ys), 3.2 if k % 4 == 0 else 2.4)

        # ---- DISSOLVE SPARKS ----
        if is_dissolve or p < 0.078:
            inv_078 = 1.0 / 0.078
            for dx, dy, dz, p_emit, ang0, out_sp, up_sp, wind_d, ch_s, col_s in self.dissolve_sparks:
                age = (p - p_emit) % 1.0
                if age <= 0.0 or age > 0.078:
                    continue
                age_n = age * inv_078
                fade = 1.0 - smoothstep(age_n)
                ease_out = 1.0 - (1.0 - age_n) ** 1.8
                xr = dx * cos_r - dz * sin_r
                zr = dx * sin_r + dz * cos_r
                swirl_ang = ang0 + age_n * 1.7 + rot
                sx = cx_px + xr + math_cos(swirl_ang) * out_sp * ease_out + wind_d * age_n
                sy = dy + zr * 0.055 - up_sp * ease_out
                if sy < 0.0 or sy > float(LOGICAL_H - 12):
                    continue
                fade *= smoothstep(clamp(sy / 48.0, 0.0, 1.0))
                if fade <= 0.04:
                    continue
                c_spark = lerp_color(col_s, c_fivory if (int(ang0 * 10.0) & 1) else c_fgold, smoothstep((age_n - 0.35) / 0.65) * 0.72) if age_n > 0.35 else col_s
                r, c = int((sy - oy) * inv_ch), int((sx - ox) * inv_cw)
                if min_r <= r <= max_r and 0 <= c < cols:
                    grid.set_cell(r, c, ch_s, scale_color(c_spark, fade), 460.0)
                if fade > 0.28:
                    em_circle(scale_color(c_spark, fade * 0.52), (sx, sy), 2.8)

        # ---- SEED SPARKS ----
        if p >= 0.925 or p <= 0.075:
            u_seed = (p - 0.925) / 0.15 if p >= 0.925 else (p + 0.075) / 0.15
            env = (math_sin(math.pi * clamp(u_seed, 0.0, 1.0))) ** 1.35
            if env > 0.03:
                u_ang_off = u_seed * 1.45 + rot * 0.4
                u_sway = u_seed * tau
                u_sway2 = u_seed * tau * 2.0
                floor_lim = self.m.floor_y - 18.0
                t_top, t_h = self.m.tree_top_y, self.m.tree_height
                for r_s, h_s, ang_s, sway_p, rise_h, wind_d, ch_s, col_s in self.seed_sparks:
                    ang = ang_s + u_ang_off
                    sx = cx_px + r_s * math_cos(ang) + 12.0 * math_sin(u_sway + sway_p) + wind_d * u_seed
                    sy = t_top + h_s * t_h - rise_h * u_seed
                    if sy < 0.0 or sy > floor_lim:
                        continue
                    b = env * (0.45 + 0.55 * (0.5 + 0.5 * math_sin(u_sway2 + sway_p))) * 0.96
                    b *= smoothstep(clamp(sy / 48.0, 0.0, 1.0))
                    r, c = int((sy - oy) * inv_ch), int((sx - ox) * inv_cw)
                    if min_r <= r <= max_r and 0 <= c < cols:
                        grid.set_cell(r, c, ch_s, scale_color(col_s, b), 440.0)
                    if b > 0.28:
                        em_circle(scale_color(col_s, b * 0.46), (sx, sy), 2.4)

        # ---- BASE BRIDGE SPARKS ----
        if p >= 0.950 or p <= 0.050:
            u_br = (p - 0.950) / 0.10 if p >= 0.950 else (p + 0.050) / 0.10
            br_env = (math_sin(math.pi * clamp(u_br, 0.0, 1.0))) ** 1.3
            if br_env > 0.03:
                by_center = self.m.tree_bot_y + 4.0 - 68.0 * (u_br ** 1.35)
                gather_b = 1.08 - 0.36 * smoothstep(u_br)
                u_br_ang = u_br * 1.85
                u_br_sway = u_br * tau * 2.0
                for ang_b, rx_b, ry_b, phase_b, ch_b, col_b in self.base_bridge_sparks:
                    ang = ang_b + u_br_ang
                    sx = cx_px + rx_b * gather_b * math_cos(ang)
                    sy = by_center + ry_b * math_sin(ang)
                    b = br_env * (0.52 + 0.48 * (0.5 + 0.5 * math_sin(u_br_sway + phase_b))) * 0.98
                    r, c = int((sy - oy) * inv_ch), int((sx - ox) * inv_cw)
                    if min_r <= r <= max_r and 0 <= c < cols:
                        grid.set_cell(r, c, ch_b, scale_color(col_b, b), 445.0)
                    if b > 0.30:
                        em_circle(scale_color(col_b, clamp(b * 0.38, 0.0, 0.38)), (sx, sy), 2.4)

    def draw_ornaments_and_collect_cores(
        self, canvas: pygame.Surface, emissive: EmissiveBuffer, p: float, tl: dict,
    ) -> list[tuple[pygame.Surface, pygame.Rect, int, tuple[object, ...]]]:
        rot = math.tau * p
        cos_r, sin_r, cx_px = math.cos(rot), math.sin(rot), self.m.cx_px
        grid, alpha_cache, f_breath, f_wave_u = self.grid, self._orn_alpha_cache, tl["f_breath"], tl["f_wave_u"]
        core_overlays: list[tuple[pygame.Surface, pygame.Rect, int, tuple[object, ...]]] = []

        visible = []
        for bx, by, bz, h_eff, grade, col, phase, freq_int, f_seq in self.grade_bulbs:
            vis = h_visibility(h_eff, tl)
            if vis <= 0.04:
                continue
            xr, zr = bx * cos_r - bz * sin_r, bx * sin_r + bz * cos_r
            if zr <= 15.0:
                continue
            sx, sy = cx_px + xr, by + zr * 0.055
            if 28.0 <= sy <= LOGICAL_H - 28.0:
                visible.append((zr, sx, sy, grade, col, phase, freq_int, f_seq, vis))
        visible.sort(key=lambda item: item[0])

        n_scales, n_angles = len(ORN_CACHE_SCALES), len(ORN_CACHE_ANGLES)
        z_scale_span = self.m.max_r_px * 0.78
        for zr, sx, sy, grade, col, phase, freq_int, f_seq, vis in visible:
            alpha_factor = clamp(smoothstep(clamp((zr - 15.0) / 55.0, 0.0, 1.0)) * vis, 0.0, 1.0)
            if alpha_factor <= 0.02:
                continue
            breath = 0.85 + 0.15 * (0.5 + 0.5 * math.sin(math.tau * freq_int * p + phase))
            meta = self.ornament_caches[grade]
            cache, r_log, cord_len = meta["cache"], meta["r_log"], meta["cord_len"]
            sc_idx = min(n_scales - 1, int(clamp((zr - 15.0) / z_scale_span, 0.0, 1.0) * n_scales))
            orn_scale = ORN_CACHE_SCALES[sc_idx]
            sway_deg = (3.5 if grade == "F" else 4.0) * math.sin(math.tau * freq_int * p + phase)
            ang_idx = int(clamp(round((sway_deg + 4.0) * 0.5), 0, n_angles - 1))
            ang_val = ORN_CACHE_ANGLES[ang_idx]

            anc_x, anc_y = int(sx), int(sy - cord_len * orn_scale)
            sway_rad = math.radians(ang_val)
            med_cx = anc_x + math.sin(sway_rad) * cord_len * orn_scale
            med_cy = anc_y + math.cos(sway_rad) * cord_len * orn_scale

            if grade == "F":
                base_pulse = 0.88 + 0.12 * breath
                base_em_mult = 0.68
                base_em_rad = 10.6 * orn_scale
                if f_wave_u >= 0.0 and f_seq >= 0:
                    wave_blend = smoothstep(clamp(f_wave_u / 0.12, 0.0, 1.0)) * (1.0 - smoothstep(clamp((f_wave_u - 0.88) / 0.12, 0.0, 1.0)))
                    raw_seq = 0.5 - 0.5 * math.cos(math.tau * 3.0 * f_wave_u - f_seq * (math.tau / 6.0))
                    seq_wave = raw_seq * wave_blend
                    pulse_f = lerp(base_pulse, 0.62 + 0.38 * raw_seq, wave_blend)
                    em_mult = lerp(base_em_mult, 0.85 + 0.55 * raw_seq, wave_blend)
                    em_rad_f = lerp(base_em_rad, (11.5 + 5.2 * raw_seq) * orn_scale, wave_blend)
                    flare_arm = lerp(0.0, lerp(0.0, 18.0, smoothstep(clamp((raw_seq - 0.52) / 0.48, 0.0, 1.0))) * orn_scale, wave_blend)
                else:
                    seq_wave = 0.0
                    pulse_f = base_pulse
                    em_mult = base_em_mult
                    em_rad_f = base_em_rad
                    flare_arm = 0.0

                eff = clamp(pulse_f * alpha_factor, 0.0, 1.0)
                if eff > 0.04:
                    sp = cache["bright"][sc_idx][ang_idx]
                    alpha_cache.blit_rgba(canvas, sp, sp.get_rect(center=(anc_x, anc_y)), int(255 * eff), ("orn", grade, "b", sc_idx, ang_idx))
                grid.blit_occluding_circle(canvas, med_cx, med_cy, r_log * orn_scale + 2.5, zr, edge_bias=16.0, center_bias=50.0)
                core_a_255 = int(255 * clamp(eff * clamp((zr - 10.0) / 45.0, 0.0, 1.0), 0.0, 1.0))
                if core_a_255 > 12:
                    sp_c = cache["core"][sc_idx][ang_idx]
                    rect_c = sp_c.get_rect(center=(anc_x, anc_y))
                    core_overlays.append((sp_c, rect_c, core_a_255, ("orn", grade, "c", sc_idx, ang_idx, rect_c.size)))
                if eff > 0.15:
                    emissive.circle(scale_color(col, min(1.25, eff * em_mult)), (med_cx, med_cy), em_rad_f)
                    emissive.circle(scale_color((255, 162, 178), min(1.0, eff * (0.30 + 0.34 * seq_wave))), (med_cx, med_cy), (4.2 + 1.8 * seq_wave) * orn_scale)
                    if flare_arm > 2.0:
                        emissive.line(scale_color((255, 206, 214), min(0.85, seq_wave * 0.72)), (med_cx - flare_arm, med_cy), (med_cx + flare_arm, med_cy), 1.2)
            else:
                if grade == "D0":
                    d_mult, min_d, em_rad, em_str, hold_a = tl["dim_d0"], 0.32, 10.2, 0.64, 0.24
                elif grade == "D+":
                    d_mult, min_d, em_rad, em_str, hold_a = tl["dim_dp"], 0.28, 9.7, 0.60, 0.20
                else:
                    d_mult, min_d, em_rad, em_str, hold_a = tl["dim_other"], 0.24, 9.2, 0.56, 0.15
                mix = clamp((d_mult - min_d) / max(0.01, 1.0 - min_d), 0.0, 1.0)
                if mix < 0.99:
                    sp_d = cache["dim"][sc_idx][ang_idx]
                    a_d = int(clamp(alpha_factor * lerp(hold_a / 0.55, 0.22, mix) * (1.0 - mix), 0.0, 1.0) * 255)
                    if a_d > 4:
                        alpha_cache.blit_rgba(canvas, sp_d, sp_d.get_rect(center=(anc_x, anc_y)), a_d, ("orn", grade, "d", sc_idx, ang_idx))
                if mix > 0.02:
                    sp_b = cache["bright"][sc_idx][ang_idx]
                    a_b = int(clamp(breath * alpha_factor * mix, 0.0, 1.0) * 255)
                    if a_b > 4:
                        alpha_cache.blit_rgba(canvas, sp_b, sp_b.get_rect(center=(anc_x, anc_y)), a_b, ("orn", grade, "b", sc_idx, ang_idx))
                if mix > 0.18:
                    grid.blit_occluding_circle(canvas, med_cx, med_cy, r_log * orn_scale + 2.0, zr, edge_bias=14.0, center_bias=42.0)
                core_a_255 = int(255 * clamp(alpha_factor * ((0.03 if grade in ("D0", "D+") else 0.0) + 0.88 * mix) * clamp((zr - 10.0) / 45.0, 0.0, 1.0), 0.0, 1.0))
                if core_a_255 >= 18:
                    sp_c = cache["core"][sc_idx][ang_idx]
                    rect_c = sp_c.get_rect(center=(anc_x, anc_y))
                    core_overlays.append((sp_c, rect_c, core_a_255, ("orn", grade, "c", sc_idx, ang_idx, rect_c.size)))
                em_scale = breath * alpha_factor * mix * em_str
                if em_scale > 0.07:
                    emissive.circle(scale_color(col, em_scale), (med_cx, med_cy), em_rad * orn_scale)
                elif f_breath >= 0.0:
                    emissive.circle(scale_color(col, alpha_factor * 0.06), (med_cx, med_cy), 4.4)
        return core_overlays


# ==============================================================================
# Top Sharp Golden 5-Pointed Micro-ASCII Star + Anamorphic Starburst Flare
# ==============================================================================
def build_star_micro_cells(metrics: SceneMetrics, grid: MicroGrid) -> list[tuple[int, int, str, tuple[int, int, int]]]:
    sw, sh = 88, 88
    s_surf = pygame.Surface((sw, sh), _SRCALPHA)
    pts = [
        (
            sw * 0.5 + (40.0 if i % 2 == 0 else 13.5) * math.cos(-math.pi * 0.5 + i * math.pi / 5.0),
            sh * 0.5 + (40.0 if i % 2 == 0 else 13.5) * math.sin(-math.pi * 0.5 + i * math.pi / 5.0),
        )
        for i in range(10)
    ]
    pygame.draw.polygon(s_surf, FAIRY_IVORY, pts)
    gw, gh = max(7, int(round(sw / grid.cw))), max(5, int(round(sh / grid.ch)))
    top_r = int(round((metrics.star_y - sh * 0.5 - grid.oy) / grid.ch))
    left_c = int(round((metrics.star_x - sw * 0.5 - grid.ox) / grid.cw))
    px_c, px_r = sw / gw, sh / gh
    cells = []
    for gr in range(gh):
        for gc in range(gw):
            y0, y1 = int(gr * px_r), min(sh, int((gr + 1) * px_r) + 1)
            x0, x1 = int(gc * px_c), min(sw, int((gc + 1) * px_c) + 1)
            hit = sum(1 for py in range(y0, y1) for px in range(x0, x1) if s_surf.get_at((px, py))[3] > 60)
            cov = hit / max(1, (y1 - y0) * (x1 - x0))
            if cov >= 0.34:
                dist_c = math.hypot((gc + 0.5) - gw * 0.5, ((gr + 0.5) - gh * 0.5) * 1.6)
                cells.append((top_r + gr, left_c + gc, "*" if cov > 0.68 else ("+" if cov > 0.42 else "."), FAIRY_IVORY if dist_c < 2.5 else CHAMPAGNE_GOLD))
    return cells


def _draw_tapered_diamond(
    emissive: EmissiveBuffer, col: tuple[int, int, int],
    cx: float, cy: float, rx_p: float, rx_n: float, ry_p: float, ry_n: float, hw: float,
) -> None:
    if rx_p > 1.0 or rx_n > 1.0:
        emissive.polygon(col, [(cx - rx_n, cy), (cx, cy - hw), (cx + rx_p, cy), (cx, cy + hw)])
    if ry_p > 1.0 or ry_n > 1.0:
        emissive.polygon(col, [(cx, cy - ry_n), (cx + hw, cy), (cx, cy + ry_p), (cx - hw, cy)])


def draw_star_and_flare(
    grid: MicroGrid, emissive: EmissiveBuffer, star_cells: list,
    metrics: SceneMetrics, p: float, star_vis: float, warmth: float,
) -> None:
    if star_vis <= 0.02:
        return
    shimmer = (0.86 + 0.14 * math.sin(math.tau * 4.0 * p)) * star_vis
    for r, c, ch, col in star_cells:
        grid.set_cell(r, c, ch, scale_color(col, clamp(shimmer, 0.0, 1.0)), z=200.0)
    sx, sy = metrics.star_x, metrics.star_y
    emissive.circle(scale_color(CHAMPAGNE_GOLD, clamp(shimmer * 0.38, 0.0, 1.0)), (sx, sy), 21.0)
    emissive.circle(scale_color(FAIRY_IVORY, clamp(shimmer * 0.88, 0.0, 1.0)), (sx, sy), 7.0)
    top_avail = max(12.0, sy - 12.0)
    rs = clamp(shimmer, 0.0, 1.15)
    _draw_tapered_diamond(emissive, scale_color(CHAMPAGNE_GOLD, clamp(shimmer * 0.56, 0.0, 1.0)), sx, sy, 98.0 * rs, 98.0 * rs, 56.0 * rs, min(top_avail, 56.0 * rs), 2.8)
    _draw_tapered_diamond(emissive, scale_color(FAIRY_IVORY, clamp(shimmer * 0.88, 0.0, 1.0)), sx, sy, 58.0 * rs, 58.0 * rs, 32.0 * rs, min(top_avail, 32.0 * rs), 1.6)
    long_rx = 108.0 * clamp(star_vis, 0.65, 1.10)
    anam_col = scale_color(lerp_color(CHAMPAGNE_GOLD, FAIRY_IVORY, 0.40), clamp(shimmer * (0.62 + 0.38 * warmth), 0.0, 1.0))
    emissive.line(anam_col, (sx - long_rx, sy), (sx + long_rx, sy), 1.0)
    diag = 30.0 * rs
    d_top = min(top_avail, diag)
    dc = scale_color(CHAMPAGNE_GOLD, clamp(shimmer * 0.44, 0.0, 1.0))
    emissive.polygon(dc, [(sx - d_top, sy - d_top), (sx + 1.5, sy - 1.5), (sx + diag, sy + diag), (sx - 1.5, sy + 1.5)])
    emissive.polygon(dc, [(sx + d_top, sy - d_top), (sx + 1.5, sy + 1.5), (sx - diag, sy + diag), (sx - 1.5, sy - 1.5)])


# ==============================================================================
# Helper: Rasterize Shaded Surface into Crisp ASCII / Dot-Dithered Prop Sprite
# ==============================================================================
def _rasterize_prop_to_ascii(src_surf: pygame.Surface, font: pygame.font.Font, out_w: int, out_h: int, bright_mult: float = 1.0) -> pygame.Surface:
    cw, ch = max(3, font.size("M")[0]), max(5, int(font.get_linesize() * 0.94))
    gw, gh = max(6, out_w // cw), max(6, out_h // ch)
    safe_src = ensure_srcalpha(src_surf)
    raw = pygame.image.tobytes(pygame.transform.smoothscale(safe_src, (gw, gh)), "RGBA")
    cov = [[0.0] * gw for _ in range(gh)]
    col = [[(0, 0, 0)] * gw for _ in range(gh)]
    ptr = 0
    for r in range(gh):
        for c in range(gw):
            rb, gb, bb, ab = raw[ptr], raw[ptr + 1], raw[ptr + 2], raw[ptr + 3]
            ptr += 4
            cv = ab / 255.0
            cov[r][c] = cv
            if cv > 0.14:
                inv = 1.0 / max(0.35, cv)
                col[r][c] = (min(255, int(rb * inv * bright_mult)), min(255, int(gb * inv * bright_mult)), min(255, int(bb * inv * bright_mult)))
    out = pygame.Surface((gw * cw, gh * ch), _SRCALPHA)
    ramp = (".", ":", "-", "=", "+", "*", "#")
    gcache: dict[tuple[str, tuple[int, int, int]], pygame.Surface] = {}
    for r in range(gh):
        for c in range(gw):
            cv = cov[r][c]
            if cv < 0.16:
                continue
            cc = col[r][c]
            gx = (cov[r][c + 1] if c + 1 < gw else 0.0) - (cov[r][c - 1] if c > 0 else 0.0)
            gy = (cov[r + 1][c] if r + 1 < gh else 0.0) - (cov[r - 1][c] if r > 0 else 0.0)
            if math.hypot(gx, gy) > 0.34 and cv < 0.72:
                ch_g = "-" if abs(gy) > 1.7 * abs(gx) else ("|" if abs(gx) > 1.7 * abs(gy) else ("/" if gx * gy < 0.0 else "\\"))
            else:
                dens = clamp(cv * 0.65 + ((0.299 * cc[0] + 0.587 * cc[1] + 0.114 * cc[2]) / 255.0) * 0.35, 0.0, 1.0)
                ch_g = ramp[min(len(ramp) - 1, int(dens * len(ramp)))]
            qc = (min(255, ((cc[0] + 4) // 8) * 8), min(255, ((cc[1] + 4) // 8) * 8), min(255, ((cc[2] + 4) // 8) * 8))
            gs = gcache.get((ch_g, qc))
            if gs is None:
                gs = ensure_srcalpha(font.render(ch_g, True, qc))
                gcache[(ch_g, qc)] = gs
            out.blit(gs, (c * cw, r * ch))
    return to_alpha_surf(out)


# ==============================================================================
# Full-Bleed Snowfields, Wind-Driven Mist, ASCII Props, Brass Lantern & Steam
# ==============================================================================
class SnowDriftsMistAndProps:
    def __init__(self, metrics: SceneMetrics, grid: MicroGrid, fonts: FontManager) -> None:
        self.m, self.grid = metrics, grid
        self.land_x, self.land_y = metrics.land_x, metrics.land_y
        self.lantern_x, self.lantern_y = metrics.lantern_x, metrics.lantern_y
        self.gift_r_x, self.gift_r_y = metrics.gift_r_x, metrics.gift_r_y
        rng = random.Random(3344)

        cos_ca = math.cos(math.radians(metrics.land_angle))
        sin_ca = math.sin(math.radians(metrics.land_angle))

        self.drift_cells: list[tuple[int, int, str, tuple[int, int, int], float, bool, float, float, float, float]] = []
        self.burial_books: list[tuple[int, int]] = []
        self.burial_cup: list[tuple[int, int]] = []
        self.burial_gift_l: list[tuple[int, int]] = []
        self.burial_gift_r: list[tuple[int, int]] = []
        self.burial_lantern: list[tuple[int, int]] = []
        self.burial_card: list[tuple[int, int]] = []

        fy, cx_m = metrics.floor_y, metrics.cx_px
        r_start = max(0, int((fy - 68.0 - grid.oy) * grid.inv_ch))
        r_end = min(metrics.max_row, grid.rows - 1)
        c_start = 0
        c_end = grid.cols - 1

        card_glow_rx = metrics.card_rot_hw * 1.65
        card_glow_ry = metrics.card_h * 0.26
        card_glow_y = metrics.land_y + metrics.card_rot_hh * 0.85

        burial_y_lo = fy + 4.0
        burial_y_hi = fy + 16.0
        deep_span = max(60.0, float(LOGICAL_H) - (fy + 80.0))

        for r in range(r_start, r_end + 1):
            y_px = grid.oy + r * grid.ch
            for c in range(c_start, c_end + 1):
                x_px = grid.ox + c * grid.cw
                y_l = (fy - 26.0) - 32.0 * math.exp(-((x_px - (cx_m - 245.0)) / 185.0) ** 2) + 5.0 * math.sin(x_px * 0.020)
                y_r = (fy - 24.0) - 30.0 * math.exp(-((x_px - (cx_m + 235.0)) / 195.0) ** 2) + 5.0 * math.cos(x_px * 0.018)
                y_c = (fy - 8.0) - 24.0 * math.exp(-((x_px - cx_m) / 270.0) ** 2) + 4.0 * math.sin(x_px * 0.024)
                y_fg1 = (fy + 78.0) - 18.0 * math.sin(x_px * 0.0085 + 0.6) - 12.0 * math.cos(x_px * 0.015)
                y_fg2 = (fy + 168.0) - 15.0 * math.cos(x_px * 0.0072 - 0.5) + 8.0 * math.sin(x_px * 0.019)

                if y_px >= y_c:
                    chosen_dy, chosen_z = y_px - y_c, 2.0
                elif y_l <= y_px < y_c + 6.0:
                    chosen_dy, chosen_z = y_px - y_l, 0.0
                elif y_r <= y_px < y_c + 6.0:
                    chosen_dy, chosen_z = y_px - y_r, 0.0
                else:
                    continue

                t_x = (x_px - cx_m) / (LOGICAL_W * 0.5)
                edge_vign = 0.72 + 0.28 * clamp(1.0 - t_x * t_x, 0.0, 1.0)
                t_deep = clamp((y_px - (fy + 80.0)) / deep_span, 0.0, 1.0)
                if rng.random() > (0.86 - 0.16 * t_deep) * (0.82 + 0.18 * edge_vign):
                    continue

                dy_fg1 = y_px - y_fg1
                dy_fg2 = y_px - y_fg2
                if chosen_dy < 9.0:
                    col = lerp_color(DRIFT_CREST_LO, DRIFT_CREST_HI, clamp(1.0 - chosen_dy / 9.0, 0.0, 1.0))
                    ch = rng.choice(("*", "~", "-", "."))
                elif chosen_dy < 28.0:
                    col = lerp_color(DRIFT_SLOPE_HI, DRIFT_SLOPE_LO, (chosen_dy - 9.0) / 19.0)
                    ch = rng.choice((":", "-", ".", ","))
                elif 0.0 <= dy_fg1 < 10.0:
                    crest_fg = 1.0 - dy_fg1 / 10.0
                    col = lerp_color(DRIFT_SLOPE_LO, DRIFT_CREST_LO, 0.58 * crest_fg)
                    ch = rng.choice(("~", "-", "."))
                elif 0.0 <= dy_fg2 < 10.0:
                    crest_fg = 1.0 - dy_fg2 / 10.0
                    col = lerp_color(lerp_color(DRIFT_SLOPE_LO, DRIFT_BASE, 0.45), DRIFT_SLOPE_HI, 0.52 * crest_fg)
                    ch = rng.choice(("~", "-", ":"))
                else:
                    t_b = clamp((chosen_dy - 28.0) / 48.0, 0.0, 1.0)
                    base_deep = lerp_color(DRIFT_BASE, (11, 19, 34), t_deep)
                    col = lerp_color(DRIFT_SLOPE_LO, base_deep, t_b)
                    ch = "." if (t_b > 0.42 or t_deep > 0.25) else rng.choice((".", ",", ":"))

                col = lerp_color(SKY_LOW_BLUE, col, edge_vign)
                sd_trunk = ((x_px - cx_m) / 108.0) ** 2 + ((y_px - fy) / 18.0) ** 2
                if sd_trunk < 1.0:
                    col = scale_color(col, 0.30 + 0.70 * (sd_trunk ** 0.7))

                d_warm = ((x_px - cx_m) / 430.0) ** 2 + ((y_px - (fy - 6.0)) / 62.0) ** 2
                warm_fade = smoothstep(clamp(1.0 - t_deep * 0.75, 0.0, 1.0))
                warm_bounce = clamp(1.0 - d_warm, 0.0, 1.0) * (0.74 if chosen_dy < 24.0 else 0.42) * clamp(sd_trunk, 0.25, 1.0) * warm_fade

                d_lant = ((x_px - self.lantern_x) / 160.0) ** 2 + ((y_px - self.lantern_y) / 54.0) ** 2
                lantern_warm = (math.exp(-2.2 * d_lant) * warm_fade) if d_lant < 2.2 else 0.0

                is_sparkle = False
                if sd_trunk > 0.55:
                    if chosen_dy < 22.0 and rng.random() < 0.088:
                        is_sparkle, ch, col = True, "*" if rng.random() < 0.38 else ".", FAIRY_GOLD
                    elif y_px > fy + 22.0 and rng.random() < (0.022 if y_px < fy + 160.0 else 0.014):
                        is_sparkle = True
                        ch = "*" if rng.random() < 0.25 else "."
                        col = FAIRY_GOLD if rng.random() < 0.55 else FAIRY_ICE

                d_card = ((x_px - self.land_x) / card_glow_rx) ** 2 + ((y_px - card_glow_y) / card_glow_ry) ** 2
                ruby_reflect = (math.exp(-2.0 * d_card) * warm_fade) if d_card < 2.2 else 0.0
                self.drift_cells.append((r, c, ch, col, chosen_z, is_sparkle, rng.uniform(0.0, math.tau), warm_bounce, ruby_reflect, lantern_warm))

                if chosen_z >= 0.0:
                    if burial_y_lo <= y_px <= burial_y_hi:
                        if abs(x_px - metrics.books_x) <= 74.0:
                            self.burial_books.append((r, c))
                        elif abs(x_px - metrics.cup_x) <= 48.0:
                            self.burial_cup.append((r, c))
                        elif abs(x_px - metrics.gift_l_x) <= 34.0:
                            self.burial_gift_l.append((r, c))
                        elif abs(x_px - metrics.gift_r_x) <= 34.0:
                            self.burial_gift_r.append((r, c))
                        elif abs(x_px - metrics.lantern_x) <= 20.0:
                            self.burial_lantern.append((r, c))
                    else:
                        dx_c = x_px - self.land_x
                        dy_c = y_px - self.land_y
                        lx_c = dx_c * cos_ca - dy_c * sin_ca
                        ly_c = dx_c * sin_ca + dy_c * cos_ca
                        if (
                            abs(lx_c) <= metrics.card_w * 0.5 + 4.0
                            and (metrics.card_h * 0.5 - 10.0) <= ly_c <= (metrics.card_h * 0.5 + 14.0)
                            and y_px >= (min(y_r, y_c) - 2.0)
                        ):
                            self.burial_card.append((r, c))

        mist_r0 = max(0, int((fy - 72.0 - grid.oy) * grid.inv_ch))
        mist_r1 = min(metrics.max_row, int((fy - 16.0 - grid.oy) * grid.inv_ch))
        self.mist_r0, self.mist_r1 = mist_r0, max(mist_r0, mist_r1)
        self.mist_wisps = [
            (rng.uniform(0.0, float(LOGICAL_W)), rng.randint(self.mist_r0, self.mist_r1), rng.choice(("~", "-", ".", "~")), 1, rng.uniform(0.24, 0.40), rng.uniform(0.0, math.tau))
            for _ in range(64)
        ]

        self.books_bright, self.books_dim = self._build_ascii_books_prop(fonts)
        self.cup_bright, self.cup_dim = self._build_ascii_cup_prop(fonts)
        self.gift_l_bright, self.gift_l_dim = self._build_ascii_gift_prop(fonts, ow=66, oh=58, box_col=(216, 48, 76), ribbon_col=(252, 222, 134))
        self.gift_r_bright, self.gift_r_dim = self._build_ascii_gift_prop(fonts, ow=62, oh=54, box_col=(52, 138, 178), ribbon_col=(248, 228, 168))
        self.lantern_bright, self.lantern_dim = self._build_ascii_lantern_prop(fonts)
        self.lantern_edge_glow = build_soft_feather_vignette(128, 76, (255, 178, 82), 40)

        f_steam = fonts.get(12)
        self.steam_glyphs_bri = {ch: to_alpha_surf(f_steam.render(ch, True, (242, 249, 255))) for ch in ("~", "(", ")", ".")}
        self.steam_glyphs_dim = {ch: to_alpha_surf(f_steam.render(ch, True, (182, 200, 226))) for ch in ("~", "(", ")", ".")}
        self._prop_alpha_cache = AlphaSurfaceCache(max_entries=512, quant_step=8)

    def _build_ascii_books_prop(self, fonts: FontManager) -> tuple[pygame.Surface, pygame.Surface]:
        ss, ow, oh = 2, 144, 86
        f_prop, f_lbl = fonts.get(PROP_FONT_SIZE), fonts.get(12)

        def make(is_dim: bool) -> pygame.Surface:
            vec = pygame.Surface((ow * ss, oh * ss), _SRCALPHA)

            def draw_book(bx: int, by: int, bw: int, bh: int, cover: tuple[int, int, int], side_right: bool) -> None:
                c_col = lerp_color(scale_color(cover, 0.58), (54, 66, 86), 0.30) if is_dim else cover
                page_col = (118, 128, 148) if is_dim else (238, 230, 212)
                rect = pygame.Rect(bx * ss, by * ss, bw * ss, bh * ss)
                pygame.draw.rect(vec, c_col, rect, border_radius=2 * ss)
                pygame.draw.rect(vec, scale_color(c_col, 1.40), (rect.x + 2, rect.y + 1, rect.w - 4, 6), border_radius=1)
                pygame.draw.rect(vec, page_col, ((rect.right - 17 * ss) if side_right else (rect.x + 2 * ss), rect.y + 3 * ss, 15 * ss, rect.h - 6 * ss))
                pygame.draw.rect(vec, scale_color(c_col, 0.50), rect, 2, border_radius=2 * ss)

            draw_book(16, 52, 106, 21, (96, 142, 204), True)
            draw_book(12, 32, 102, 20, (182, 98, 116), False)
            draw_book(22, 12, 96, 19, (86, 164, 152), True)
            snow_c = (138, 158, 186, 218) if is_dim else (236, 246, 255, 244)
            pygame.draw.ellipse(vec, snow_c, (26 * ss, 6 * ss, 58 * ss, 11 * ss))
            pygame.draw.ellipse(vec, snow_c, (72 * ss, 9 * ss, 32 * ss, 8 * ss))
            ascii_surf = _rasterize_prop_to_ascii(vec, f_prop, ow, oh, bright_mult=1.00 if is_dim else 1.18)
            aw, ah = ascii_surf.get_size()
            txt_col = (188, 204, 228) if is_dim else (255, 250, 238)
            for lbl, lx, ly in (("CALC", 60, 62), ("CIRC", 70, 42), ("PHYS", 61, 21)):
                t = render_outlined_text(f_lbl, lbl, txt_col, (8, 12, 22))
                ascii_surf.blit(apply_rgba_alpha(t, 222) if is_dim else t, t.get_rect(center=(int(lx * aw / ow), int(ly * ah / oh))))
            final = pygame.Surface((aw, ah + 5), _SRCALPHA)
            pygame.draw.ellipse(final, (5, 9, 18, 72 if is_dim else 104), (int(aw * 0.08), ah - 7, int(aw * 0.84), 10))
            final.blit(ascii_surf, (0, 0))
            return to_alpha_surf(final)

        return make(False), make(True)

    def _build_ascii_cup_prop(self, fonts: FontManager) -> tuple[pygame.Surface, pygame.Surface]:
        ss, ow, oh = 2, 96, 78
        f_prop = fonts.get(PROP_FONT_SIZE)

        def make(is_dim: bool) -> pygame.Surface:
            vec = pygame.Surface((ow * ss, oh * ss), _SRCALPHA)
            cup_base = (122, 134, 158) if is_dim else (214, 224, 240)
            cup_shadow = (72, 82, 102) if is_dim else (142, 156, 178)
            pygame.draw.arc(vec, cup_base, pygame.Rect(56 * ss, 27 * ss, 26 * ss, 30 * ss), -math.pi * 0.55, math.pi * 0.55, 6 * ss)
            body = pygame.Rect(18 * ss, 20 * ss, 48 * ss, 47 * ss)
            pygame.draw.rect(vec, cup_base, body, border_bottom_left_radius=14 * ss, border_bottom_right_radius=14 * ss)
            pygame.draw.rect(vec, cup_shadow, (body.x + 32 * ss, body.y + 5 * ss, 16 * ss, body.h - 10 * ss), border_bottom_right_radius=12 * ss)
            pygame.draw.ellipse(vec, scale_color(cup_base, 1.18), (18 * ss, 14 * ss, 48 * ss, 13 * ss))
            pygame.draw.ellipse(vec, (40, 28, 24) if is_dim else (88, 54, 36), (23* ss, 17 * ss, 38 * ss, 8 * ss))
            ascii_surf = _rasterize_prop_to_ascii(vec, f_prop, ow, oh, bright_mult=1.00 if is_dim else 1.15)
            aw, ah = ascii_surf.get_size()
            final = pygame.Surface((aw, ah + 5), _SRCALPHA)
            pygame.draw.ellipse(final, (5, 9, 18, 72 if is_dim else 104), (int(aw * 0.14), ah - 7, int(aw * 0.64), 10))
            final.blit(ascii_surf, (0, 0))
            return to_alpha_surf(final)

        return make(False), make(True)

    def _build_ascii_gift_prop(
        self, fonts: FontManager, ow: int, oh: int,
        box_col: tuple[int, int, int], ribbon_col: tuple[int, int, int],
    ) -> tuple[pygame.Surface, pygame.Surface]:
        ss = 2
        f_gift = fonts.get(GIFT_FONT_SIZE)

        def make(is_dim: bool) -> pygame.Surface:
            vec = pygame.Surface((ow * ss, oh * ss), _SRCALPHA)
            b_col = lerp_color(scale_color(box_col, 0.60), (42, 52, 72), 0.28) if is_dim else box_col
            b_hi = scale_color(b_col, 1.28)
            b_sh = scale_color(b_col, 0.62)
            r_col = lerp_color(scale_color(ribbon_col, 0.56), (124, 136, 158), 0.30) if is_dim else ribbon_col

            bw, bh = int(ow * 0.76), int(oh * 0.56)
            bx, by = (ow - bw) // 2, oh - bh - 3
            lid_h = max(9, int(oh * 0.18))
            lid_y = by - lid_h + 3
            lid_x, lid_w = bx - 3, bw + 6

            body_rect = pygame.Rect(bx * ss, by * ss, bw * ss, bh * ss)
            pygame.draw.rect(vec, b_col, body_rect, border_radius=2 * ss)
            pygame.draw.rect(vec, b_sh, (body_rect.right - int(bw * 0.28) * ss, body_rect.y, int(bw * 0.28) * ss, body_rect.h))
            lid_rect = pygame.Rect(lid_x * ss, lid_y * ss, lid_w * ss, lid_h * ss)
            pygame.draw.rect(vec, b_hi, lid_rect, border_radius=2 * ss)
            pygame.draw.line(vec, b_sh, (body_rect.left, body_rect.top + 1), (body_rect.right, body_rect.top + 1), 2 * ss)

            rib_w = max(6, int(bw * 0.19))
            rx = (ow - rib_w) // 2
            pygame.draw.rect(vec, r_col, (rx * ss, lid_y * ss, rib_w * ss, (bh + lid_h - 3) * ss))
            pygame.draw.rect(vec, r_col, (bx * ss, (by + int(bh * 0.38)) * ss, bw * ss, max(4, int(bh * 0.19)) * ss))

            cx_b = (ow * ss) // 2
            top_b = lid_y * ss
            pygame.draw.ellipse(vec, r_col, (cx_b - 15 * ss, top_b - 9 * ss, 15 * ss, 10 * ss), 3 * ss)
            pygame.draw.ellipse(vec, r_col, (cx_b, top_b - 9 * ss, 15 * ss, 10 * ss), 3 * ss)
            pygame.draw.circle(vec, scale_color(r_col, 1.15), (cx_b, top_b - 2 * ss), 3 * ss)

            ascii_surf = _rasterize_prop_to_ascii(vec, f_gift, ow, oh, bright_mult=1.08 if is_dim else 1.24)
            aw, ah = ascii_surf.get_size()
            final = pygame.Surface((aw, ah + 5), _SRCALPHA)
            pygame.draw.ellipse(final, (5, 9, 18, 72 if is_dim else 110), (int(aw * 0.08), ah - 7, int(aw * 0.84), 10))
            final.blit(ascii_surf, (0, 0))
            return to_alpha_surf(final)

        return make(False), make(True)

    def _build_ascii_lantern_prop(self, fonts: FontManager) -> tuple[pygame.Surface, pygame.Surface]:
        ss, ow, oh = 2, 40, 58
        f_prop = fonts.get(PROP_FONT_SIZE)

        def make(is_dim: bool) -> pygame.Surface:
            vec = pygame.Surface((ow * ss, oh * ss), _SRCALPHA)
            brass = (176, 134, 72) if is_dim else (228, 182, 102)
            brass_dk = (118, 86, 46) if is_dim else (152, 114, 60)
            glass_bg = (248, 184, 88, 225) if is_dim else (255, 208, 112, 245)
            pygame.draw.arc(vec, brass, pygame.Rect(13 * ss, 3 * ss, 14 * ss, 14 * ss), 0.0, math.pi, 3 * ss)
            pygame.draw.polygon(vec, brass, [(10 * ss, 19 * ss), (20 * ss, 10 * ss), (30 * ss, 19 * ss)])
            pygame.draw.rect(vec, brass_dk, (8 * ss, 19 * ss, 24 * ss, 4 * ss), border_radius=2)
            pygame.draw.rect(vec, glass_bg, (11 * ss, 23 * ss, 18 * ss, 24 * ss), border_radius=3)
            pygame.draw.rect(vec, brass, (9 * ss, 23 * ss, 3 * ss, 24 * ss))
            pygame.draw.rect(vec, brass, (28 * ss, 23 * ss, 3 * ss, 24 * ss))
            pygame.draw.rect(vec, brass, (7 * ss, 47 * ss, 26 * ss, 6 * ss), border_radius=2)
            pygame.draw.rect(vec, brass_dk, (9 * ss, 51 * ss, 22 * ss, 4 * ss))
            ascii_surf = _rasterize_prop_to_ascii(vec, f_prop, ow, oh, bright_mult=1.18 if is_dim else 1.26)
            aw, ah = ascii_surf.get_size()
            final = pygame.Surface((aw, ah + 5), _SRCALPHA)
            pygame.draw.ellipse(final, (5, 9, 18, 92), (int(aw * 0.08), ah - 6, int(aw * 0.84), 9))
            final.blit(ascii_surf, (0, 0))
            return to_alpha_surf(final)

        return make(False), make(True)

    @staticmethod
    def _lantern_flicker(p: float) -> float:
        return 0.78 + 0.14 * math.sin(math.tau * 7.0 * p + 0.7) + 0.08 * math.sin(math.tau * 12.0 * p + 2.1)

    def draw_micro_snow_and_mist(self, emissive: EmissiveBuffer, p: float, tl: dict) -> None:
        grid, snow_dim, warmth, f_breath, mode = self.grid, tl["snow_dim"], tl["warmth"], tl["f_breath"], tl["mode"]
        if mode == "BUILD":
            warm_vis = max(0.30 * warmth, smoothstep(clamp(p / 0.120, 0.0, 1.0)) * warmth)
        elif mode == "DISSOLVE":
            t_fade = 1.0 - smoothstep(clamp((p - 0.875) / 0.115, 0.0, 1.0))
            warm_vis = max(0.30 * warmth, t_fade * warmth * max(0.42, tl["dim_other"]))
        else:
            warm_vis = warmth * max(0.42, tl["dim_other"])
        flick = self._lantern_flicker(p)
        lant_pow = (0.72 + 0.28 * warmth) * flick

        if p < 0.680:
            card_glow_active = 0.0
        elif p < 0.715:
            card_glow_active = smoothstep((p - 0.680) / 0.035) * 0.22
        elif p < 0.865:
            card_glow_active = 0.22 + 0.12 * max(0.0, f_breath)
        elif p < 0.945:
            card_glow_active = (1.0 - smoothstep((p - 0.865) / 0.080)) * 0.22
        else:
            card_glow_active = 0.0

        set_cell = grid.set_cell
        for r, c, ch, col, z, is_sparkle, phase, warm_bounce, ruby_reflect, lantern_warm in self.drift_cells:
            if is_sparkle:
                out_col = scale_color(col, (0.45 + 0.55 * (0.5 + 0.5 * math.sin(math.tau * 4.0 * p + phase))) * warm_vis)
            else:
                out_col = scale_color(col, snow_dim)
            if warm_bounce > 0.02 and warm_vis > 0.02:
                out_col = lerp_color(out_col, SNOW_WARM_GOLD, clamp(warm_bounce * warm_vis * 0.85, 0.0, 0.92))
            if lantern_warm > 0.02:
                out_col = lerp_color(out_col, SNOW_LANTERN_AMBER, clamp(lantern_warm * lant_pow * 0.82, 0.0, 0.84))
            if ruby_reflect > 0.03 and card_glow_active > 0.02:
                out_col = lerp_color(out_col, (224, 54, 82), clamp(ruby_reflect * card_glow_active * 0.68, 0.0, 0.30))
            set_cell(r, c, ch, out_col, z)

        if card_glow_active > 0.05:
            emissive.circle(
                scale_color(F_EMISSIVE, min(0.28, card_glow_active * 0.25)),
                (self.land_x, self.land_y + self.m.card_rot_hh * 0.86),
                self.m.card_w * 0.075 + 4.0 * max(0.0, f_breath),
            )

        gust_dx, vx_norm = eval_periodic_wind_gust(p, 0.82)
        gust_boost = 0.85 + 0.15 * clamp(abs(vx_norm), 0.0, 1.0)
        cx_m = self.m.cx_px
        w_span = float(LOGICAL_W)
        for x0, mr, ch, cycles, shade, ph_m in self.mist_wisps:
            x = (x0 + cycles * w_span * p + gust_dx * 0.45) % w_span
            mr_cur = int(clamp(mr + round(0.8 * math.sin(math.tau * p + ph_m)), self.mist_r0, self.mist_r1))
            edge_fade = clamp(1.0 - abs(x - cx_m) / (w_span * 0.5), 0.0, 1.0)
            if edge_fade > 0.05:
                set_cell(mr_cur, int((x - grid.ox) * grid.inv_cw), ch, scale_color((84, 114, 152), shade * edge_fade * snow_dim * gust_boost), -3.0)

    def draw_foreground_props(
        self, canvas: pygame.Surface, emissive: EmissiveBuffer, p: float, tl: dict,
        show_base_props: bool = True,
    ) -> None:
        if not show_base_props:
            return
        mode = tl["mode"]
        if mode == "BUILD":
            t_vis = smoothstep(clamp(p / 0.130, 0.0, 1.0))
            vis = lerp(0.32, 1.0, t_vis)
        elif mode == "DISSOLVE":
            vis = lerp(1.0, 0.32, smoothstep(clamp((p - 0.875) / 0.115, 0.0, 1.0)))
        else:
            vis = 1.0
        mix = clamp((max(0.24, tl["dim_other"]) - 0.24) / 0.76, 0.0, 1.0)
        ac = self._prop_alpha_cache

        books_pt = (int(self.m.books_x), int(self.m.books_y))
        gift_l_pt = (int(self.m.gift_l_x), int(self.m.gift_l_y))
        gift_r_pt = (int(self.m.gift_r_x), int(self.m.gift_r_y))
        cup_pt = (int(self.m.cup_x), int(self.m.cup_y))

        a_dim = int(255 * vis * (1.0 - mix * 0.70))
        if a_dim > 2:
            ac.blit_rgba(canvas, self.books_dim, self.books_dim.get_rect(center=books_pt), a_dim, ("prop", "books_d"))
            ac.blit_rgba(canvas, self.gift_l_dim, self.gift_l_dim.get_rect(center=gift_l_pt), a_dim, ("prop", "gift_l_d"))
            ac.blit_rgba(canvas, self.gift_r_dim, self.gift_r_dim.get_rect(center=gift_r_pt), a_dim, ("prop", "gift_r_d"))
            ac.blit_rgba(canvas, self.cup_dim, self.cup_dim.get_rect(center=cup_pt), a_dim, ("prop", "cup_d"))
        if mix > 0.02:
            a_bri = int(255 * vis * mix)
            ac.blit_rgba(canvas, self.books_bright, self.books_bright.get_rect(center=books_pt), a_bri, ("prop", "books_b"))
            ac.blit_rgba(canvas, self.gift_l_bright, self.gift_l_bright.get_rect(center=gift_l_pt), a_bri, ("prop", "gift_l_b"))
            ac.blit_rgba(canvas, self.gift_r_bright, self.gift_r_bright.get_rect(center=gift_r_pt), a_bri, ("prop", "gift_r_b"))
            ac.blit_rgba(canvas, self.cup_bright, self.cup_bright.get_rect(center=cup_pt), a_bri, ("prop", "cup_b"))

        flick = self._lantern_flicker(p)
        lx, ly = int(self.lantern_x), int(self.lantern_y)
        lant_alpha = int(clamp(255 * vis * (0.64 + 0.36 * flick), 0, 255))
        if lant_alpha > 4:
            ac.blit_rgba(canvas, self.lantern_edge_glow, self.lantern_edge_glow.get_rect(center=(lx - 6, ly - 2)), int(lant_alpha * 0.58), ("lant_wash",))

        l_vis = max(0.68, vis)
        a_ld = int(255 * l_vis * (1.0 - mix))
        a_lb = int(255 * l_vis * mix)
        if a_ld > 2:
            ac.blit_rgba(canvas, self.lantern_dim, self.lantern_dim.get_rect(center=(lx, ly)), a_ld, ("prop", "lantern_d"))
        if a_lb > 2:
            ac.blit_rgba(canvas, self.lantern_bright, self.lantern_bright.get_rect(center=(lx, ly)), a_lb, ("prop", "lantern_b"))
        flame_y = ly + 4
        flame_col = lerp_color((255, 168, 56), (255, 240, 184), clamp(flick, 0.0, 1.0))
        pygame.draw.circle(canvas, flame_col, (lx, flame_y), 4)
        pygame.draw.circle(canvas, (255, 250, 224), (lx, flame_y - 1), 2)
        em_s = clamp(flick * max(0.76, vis) * (0.76 + 0.24 * tl["warmth"]), 0.0, 1.15)
        emissive.circle(scale_color((255, 152, 54), clamp(em_s * 0.40, 0.0, 1.0)), (lx, flame_y), 19.0)
        emissive.circle(scale_color((255, 206, 108), clamp(em_s * 0.78, 0.0, 1.0)), (lx, flame_y), 9.0)
        emissive.circle(scale_color(FAIRY_IVORY, clamp(em_s * 0.90, 0.0, 1.0)), (lx, flame_y), 3.6)
        flare_rx = lerp(14.0, 20.0, clamp(flick - 0.56, 0.0, 0.44) / 0.44)
        emissive.line(scale_color(lerp_color(FAIRY_AMBER, FAIRY_IVORY, 0.35), clamp(em_s * 0.56, 0.0, 1.0)), (lx - flare_rx, flame_y), (lx + flare_rx, flame_y), 1.0)

        self.grid.blit_cells_list(canvas, self.burial_books)
        self.grid.blit_cells_list(canvas, self.burial_gift_l)
        self.grid.blit_cells_list(canvas, self.burial_lantern)
        self.grid.blit_cells_list(canvas, self.burial_gift_r)
        self.grid.blit_cells_list(canvas, self.burial_cup)

        is_bri_steam = (mix > 0.45)
        glyphs = self.steam_glyphs_bri if is_bri_steam else self.steam_glyphs_dim
        steam_vis = max(0.58, vis * (0.64 + 0.36 * mix))
        for plume_i in range(2):
            base_x = (self.m.cup_x - 14.0) + plume_i * 15.0
            for k in range(6):
                ph = (p * 5.0 + plume_i * 0.32 + k / 6.0) % 1.0
                env = math.sin(math.pi * ph)
                if env <= 0.04:
                    continue
                sx = base_x + (ph ** 1.35) * 26.0 + math.sin(ph * math.tau * 1.6 + plume_i * 2.0 + k * 0.55) * (4.5 + ph * 9.5)
                sy = (self.m.cup_y - 28.0) - ph * (86.0 + plume_i * 10.0)
                ch_st = ("~", "(", ")", ".")[(k + plume_i) % 4]
                ac.blit_rgba(canvas, glyphs[ch_st], glyphs[ch_st].get_rect(center=(int(sx), int(sy))), int(246 * env * steam_vis), ("sglyph", is_bri_steam, ch_st))


# ==============================================================================
# High-Density 9px Sleigh with Santa, Gift Sack, Bow Lantern & Enlarged 'F' Card
# ==============================================================================
def _draw_dynamic_sleigh_vector(stride_phase: float) -> tuple[pygame.Surface, tuple[float, float], tuple[float, float]]:
    bw, bh = 256, 188
    yo = 14.0
    surf = pygame.Surface((bw, bh), _SRCALPHA)
    col_gold, col_ivory, col_bronze, col_dark_gold = CHAMPAGNE_GOLD, FAIRY_IVORY, (192, 154, 102), (138, 108, 72)
    col_santa_red, col_santa_dk = (232, 52, 72), (176, 32, 52)
    col_fur, col_skin, col_belt, col_buckle = (252, 248, 244), (248, 206, 174), (46, 32, 26), (255, 224, 130)

    sleigh_bob, sleigh_rock = -4.2 * math.sin(stride_phase - 0.25), 2.0 * math.cos(stride_phase - 0.25)

    def s_pt(x: float, y: float) -> tuple[int, int]:
        dx, dy, ang = x - 76.0, y - 122.0, math.radians(sleigh_rock)
        return (int(76.0 + dx * math.cos(ang) - dy * math.sin(ang)), int(122.0 + yo + dx * math.sin(ang) + dy * math.cos(ang) + sleigh_bob))

    sack_pts = [s_pt(24, 98), s_pt(22, 74), s_pt(32, 58), s_pt(52, 56), s_pt(62, 70), s_pt(60, 104), s_pt(28, 106)]
    pygame.draw.polygon(surf, (138, 66, 52), sack_pts)
    pygame.draw.polygon(surf, (96, 44, 36), [s_pt(48, 60), s_pt(62, 70), s_pt(60, 104), s_pt(44, 104)])
    pygame.draw.polygon(surf, (228, 56, 78), [s_pt(26, 62), s_pt(34, 48), s_pt(45, 54), s_pt(37, 66)])
    pygame.draw.line(surf, col_buckle, s_pt(30, 55), s_pt(41, 60), 2)
    pygame.draw.polygon(surf, (74, 202, 168), [s_pt(38, 60), s_pt(44, 45), s_pt(55, 49), s_pt(49, 63)])
    pygame.draw.line(surf, col_fur, s_pt(41, 52), s_pt(52, 56), 2)
    pygame.draw.polygon(surf, (250, 212, 98), [s_pt(48, 66), s_pt(56, 52), s_pt(65, 58), s_pt(57, 70)])
    pygame.draw.line(surf, col_santa_red, s_pt(52, 59), s_pt(61, 64), 2)

    pygame.draw.lines(surf, col_ivory, False, [s_pt(16, 144), s_pt(30, 148), s_pt(108, 148), s_pt(124, 142), s_pt(134, 130), s_pt(132, 118), s_pt(122, 114), s_pt(116, 120)], 6)
    pygame.draw.line(surf, col_gold, s_pt(44, 126), s_pt(40, 148), 4)
    pygame.draw.line(surf, col_gold, s_pt(98, 126), s_pt(102, 148), 4)

    wave_ang = math.sin(stride_phase - 0.5) * 6.0
    pygame.draw.lines(surf, col_santa_dk, False, [s_pt(74, 72), s_pt(64, 56 + wave_ang * 0.4), s_pt(60, 42 + wave_ang)], 9)
    pygame.draw.circle(surf, col_fur, s_pt(60, 42 + wave_ang), 4)
    pygame.draw.circle(surf, col_belt, s_pt(59, 36 + wave_ang), 4)

    coat_pts = [s_pt(64, 102), s_pt(62, 76), s_pt(70, 62), s_pt(94, 64), s_pt(100, 82), s_pt(96, 104)]
    pygame.draw.polygon(surf, col_santa_red, coat_pts)
    pygame.draw.polygon(surf, col_santa_dk, [s_pt(64, 102), s_pt(62, 76), s_pt(74, 68), s_pt(76, 102)])
    pygame.draw.lines(surf, col_fur, False, [s_pt(68, 63), s_pt(82, 67), s_pt(95, 64)], 6)
    pygame.draw.line(surf, col_fur, s_pt(64, 100), s_pt(96, 100), 6)
    pygame.draw.line(surf, col_belt, s_pt(63, 86), s_pt(99, 86), 5)
    bx_s, by_s = s_pt(88, 86)
    pygame.draw.rect(surf, col_buckle, (bx_s - 4, by_s - 4, 8, 8))

    hcx, hcy = s_pt(83, 50)
    pygame.draw.circle(surf, col_skin, (hcx, hcy), 10)
    beard_sway = 4.5 * math.sin(stride_phase - 0.35)
    beard_pts = [s_pt(76, 50), s_pt(60, 56 + beard_sway * 0.4), s_pt(54, 64 + beard_sway), s_pt(68, 68 + beard_sway * 0.6), s_pt(84, 66), s_pt(94, 58), s_pt(93, 52)]
    pygame.draw.polygon(surf, col_fur, beard_pts)
    pom_dy, pom_dx = 5.5 * math.sin(stride_phase - 0.6), 3.0 * math.cos(stride_phase - 0.6)
    hat_pts = [s_pt(72, 44), s_pt(76, 26), s_pt(62, 18), s_pt(48 + pom_dx, 26 + pom_dy), s_pt(68, 34), s_pt(93, 44)]
    pygame.draw.polygon(surf, col_santa_red, hat_pts)
    pygame.draw.line(surf, col_fur, s_pt(72, 44), s_pt(93, 44), 6)
    pygame.draw.circle(surf, col_fur, s_pt(48 + pom_dx, 26 + pom_dy), 6)

    pygame.draw.polygon(surf, col_bronze, [
        s_pt(18, 74), s_pt(28, 68), s_pt(38, 84), s_pt(56, 102), s_pt(98, 102),
        s_pt(116, 88), s_pt(128, 78), s_pt(132, 86), s_pt(120, 120), s_pt(104, 130),
        s_pt(34, 130), s_pt(22, 112), s_pt(14, 86),
    ])
    pygame.draw.lines(surf, col_ivory, False, [s_pt(18, 74), s_pt(28, 68), s_pt(38, 84), s_pt(56, 102), s_pt(98, 102), s_pt(116, 88), s_pt(128, 78)], 5)
    px_c, py_c = s_pt(74, 112)
    pygame.draw.ellipse(surf, col_gold, (px_c - 18, py_c - 7, 36, 14))

    rein_hand = s_pt(112, 82)
    pygame.draw.lines(surf, col_santa_red, False, [s_pt(90, 72), s_pt(102, 80), rein_hand], 9)
    pygame.draw.circle(surf, col_fur, s_pt(108, 80), 4)
    pygame.draw.circle(surf, col_belt, rein_hand, 4)

    lan_hanger = s_pt(128, 78)
    lantern_pos = s_pt(136, 88)
    pygame.draw.line(surf, col_gold, lan_hanger, (lantern_pos[0], lantern_pos[1] - 6), 3)
    pygame.draw.rect(surf, (192, 152, 82), (lantern_pos[0] - 5, lantern_pos[1] - 7, 10, 14), border_radius=2)
    pygame.draw.rect(surf, (255, 224, 136), (lantern_pos[0] - 3, lantern_pos[1] - 4, 6, 8))

    leap_bob, body_lift = -5.5 * math.sin(stride_phase), -3.0 * math.cos(stride_phase)
    neck_nod, tail_wave = 3.2 * math.sin(stride_phase - 0.4), 5.0 * math.sin(stride_phase + 0.8)
    hip_x, hip_y = 160.0, 108.0 + yo + leap_bob - body_lift * 0.4
    sh_x, sh_y = 198.0, 104.0 + yo + leap_bob + body_lift

    ctrl_x = (rein_hand[0] + sh_x) * 0.5
    ctrl_y = max(rein_hand[1], sh_y) + 8.0 + 2.0 * math.sin(stride_phase - 0.15)
    pygame.draw.lines(surf, col_ivory, False, [
        (int((1 - t) ** 2 * rein_hand[0] + 2 * (1 - t) * t * ctrl_x + t * t * (sh_x - 6)),
         int((1 - t) ** 2 * rein_hand[1] + 2 * (1 - t) * t * ctrl_y + t * t * (sh_y - 2)))
        for t in [k / 6.0 for k in range(7)]
    ], 3)

    def draw_2joint_leg(ox: float, oy: float, a_hip: float, bend: float, col: tuple[int, int, int]) -> None:
        kx, ky = ox + math.sin(a_hip) * 20.0, oy + math.cos(a_hip) * 19.0
        hx, hy = kx + math.sin(a_hip + bend) * 19.0, ky + math.cos(a_hip + bend) * 18.0
        pygame.draw.line(surf, col, (int(ox), int(oy)), (int(kx), int(ky)), 7)
        pygame.draw.line(surf, col, (int(kx), int(ky)), (int(hx), int(hy)), 5)
        pygame.draw.circle(surf, col, (int(hx), int(hy)), 3)

    draw_2joint_leg(hip_x + 3, hip_y, -0.68 + 0.62 * math.sin(stride_phase + 0.55), -0.58 - 0.35 * math.cos(stride_phase + 0.55), col_dark_gold)
    draw_2joint_leg(sh_x + 3, sh_y, 0.72 + 0.62 * math.sin(stride_phase + math.pi + 0.55), -0.65 - 0.38 * math.cos(stride_phase + math.pi + 0.55), col_dark_gold)
    pygame.draw.polygon(surf, col_gold, [(int(hip_x - 10), int(hip_y - 14)), (int(hip_x + 16), int(hip_y - 18)), (int(sh_x + 10), int(sh_y - 16)), (int(sh_x + 14), int(sh_y + 4)), (int(hip_x + 12), int(hip_y + 8)), (int(hip_x - 10), int(hip_y + 4))])
    pygame.draw.polygon(surf, col_ivory, [(int(hip_x - 10), int(hip_y - 8)), (int(hip_x - 22), int(hip_y - 14 + tail_wave)), (int(hip_x - 11), int(hip_y))])
    hx_c, hy_c = sh_x + 20.0, sh_y - 42.0 + neck_nod
    pygame.draw.polygon(surf, col_gold, [(int(sh_x - 4), int(sh_y - 10)), (int(hx_c - 6), int(hy_c)), (int(hx_c + 10), int(hy_c + 6)), (int(sh_x + 12), int(sh_y + 2))])
    pygame.draw.ellipse(surf, col_ivory, (int(hx_c - 6), int(hy_c - 8), 24, 18))
    nose_x, nose_y = hx_c + 34.0, hy_c + 1.0
    pygame.draw.polygon(surf, col_ivory, [(int(hx_c + 10), int(hy_c - 6)), (int(nose_x), int(nose_y - 2)), (int(nose_x - 2), int(nose_y + 5)), (int(hx_c + 10), int(hy_c + 8))])
    pygame.draw.polygon(surf, col_bronze, [(int(hx_c - 4), int(hy_c - 4)), (int(hx_c - 15), int(hy_c - 14)), (int(hx_c + 2), int(hy_c - 8))])
    draw_2joint_leg(hip_x, hip_y, -0.68 + 0.62 * math.sin(stride_phase), -0.58 - 0.35 * math.cos(stride_phase), col_ivory)
    draw_2joint_leg(sh_x, sh_y, 0.72 + 0.62 * math.sin(stride_phase + math.pi), -0.65 - 0.38 * math.cos(stride_phase + math.pi), col_ivory)
    ax, ay = hx_c + 2.0, hy_c - 6.0
    pygame.draw.lines(surf, col_ivory, False, [(int(ax), int(ay)), (int(ax - 8), int(ay - 22)), (int(ax - 20), int(ay - 34))], 4)
    pygame.draw.line(surf, col_ivory, (int(ax - 6), int(ay - 18)), (int(ax + 4), int(ay - 30)), 3)
    pygame.draw.line(surf, col_ivory, (int(ax - 12), int(ay - 26)), (int(ax - 24), int(ay - 26)), 3)
    pygame.draw.lines(surf, col_ivory, False, [(int(ax + 6), int(ay)), (int(ax + 8), int(ay - 24)), (int(ax), int(ay - 38))], 3)
    pygame.draw.line(surf, col_ivory, (int(ax + 8), int(ay - 18)), (int(ax + 18), int(ay - 28)), 3)
    return to_alpha_surf(surf), (nose_x, nose_y), (float(lantern_pos[0]), float(lantern_pos[1]))


def _build_diagonal_eroded_stages(src: pygame.Surface, land_angle_deg: float, n_stages: int = 10) -> list[pygame.Surface]:
    safe_src = ensure_srcalpha(src)
    w, h = safe_src.get_size()
    rad = math.radians(land_angle_deg)
    sin_a, cos_a = math.sin(rad), math.cos(rad)
    cx, cy = w * 0.5, h * 0.5
    field = [[0.0] * w for _ in range(h)]
    lo_v, hi_v = 1e9, -1e9
    for py in range(h):
        dy = py - cy
        for px in range(w):
            dx = px - cx
            v = (dx * sin_a + dy * cos_a) + 14.0 * math.sin(px * 0.23 + py * 0.17) + 9.0 * math.cos(px * 0.51 - py * 0.37)
            field[py][px] = v
            if v < lo_v:
                lo_v = v
            if v > hi_v:
                hi_v = v
    inv_span = 1.0 / max(1.0, hi_v - lo_v)
    stages: list[pygame.Surface] = []
    for s_idx in range(n_stages):
        thresh = (s_idx + 1) / float(n_stages) * 1.04
        out = safe_src.copy()
        out.lock()
        try:
            for py in range(h):
                row_f = field[py]
                for px in range(w):
                    u = (row_f[px] - lo_v) * inv_span
                    if u < thresh - 0.06:
                        out.set_at((px, py), (0, 0, 0, 0))
                    elif u < thresh:
                        r, g, b, a = out.get_at((px, py))
                        if a > 0:
                            k = (u - (thresh - 0.06)) / 0.06
                            out.set_at((px, py), (r, g, b, int(a * k)))
        finally:
            out.unlock()
        stages.append(to_alpha_surf(out))
    return stages


class HighDensitySleighSystem:
    def __init__(self, metrics: SceneMetrics, grid: MicroGrid, fonts: FontManager) -> None:
        self.m, self.grid = metrics, grid
        self.n_frames = 24
        self.stride_frames = [_draw_dynamic_sleigh_vector((math.tau * k) / self.n_frames) for k in range(self.n_frames)]
        self.s_font = fonts.get(SLEIGH_FONT_SIZE)
        self.s_cw = max(3, self.s_font.size("M")[0])
        self.s_ch = max(5, int(self.s_font.get_linesize() * 0.86))
        self.s_inv_cw, self.s_inv_ch = 1.0 / self.s_cw, 1.0 / self.s_ch

        self._max_glyph_cache = 6000
        self._sleigh_glyph_cache: OrderedDict[tuple[str, tuple[int, int, int]], pygame.Surface] = OrderedDict()
        self._max_frame_cache = 1800
        self._sleigh_frame_cache: OrderedDict[tuple, tuple] = OrderedDict()
        self._token_alpha_cache = AlphaSurfaceCache(max_entries=512, quant_step=8)
        self._max_token_scale_cache = 240
        self._token_scale_cache: OrderedDict[tuple[str, float], pygame.Surface] = OrderedDict()
        self._card_alpha_cache = AlphaSurfaceCache(max_entries=320, quant_step=8)
        self._callout_alpha_cache = AlphaSurfaceCache(max_entries=160, quant_step=8)
        self._max_callout_rot_cache = 240
        self._callout_rot_cache: OrderedDict[tuple[int, float, float], pygame.Surface] = OrderedDict()
        self._max_card_fall_cache = 180
        self._card_em_fall_cache: OrderedDict[tuple[float, float, int], pygame.Surface] = OrderedDict()
        self._card_em_dim_fall_cache: OrderedDict[tuple[float, float, float, int], pygame.Surface] = OrderedDict()
        self._card_sheet_fall_cache: OrderedDict[tuple[str, int, int, float], pygame.Surface] = OrderedDict()
        self._last_em_seated_q = -1
        self._last_em_seated_surf: pygame.Surface | None = None
        self._last_em_dim_seated_q = -1
        self._last_em_dim_seated_surf: pygame.Surface | None = None

        self.p_enter, self.p_orb0, self.p_orb1, self.p_exit = 0.160, 0.210, 0.650, 0.710

        tok_list = ["F", "0/100", "D+", "F", "C0", "D0", "0/100", "C+", "F", "D+"]
        tok_font = fonts.get(TOKEN_FONT_SIZE)
        self.token_surfs: dict[str, pygame.Surface] = {}
        for tok in list(dict.fromkeys(tok_list)):
            col_fg = TRAIL_GRADE_COLORS.get(tok, CHAMPAGNE_GOLD)
            core_col = (255, 240, 244) if tok in ("F", "0/100") else None
            self.token_surfs[tok] = render_grade_token_sprite(tok_font, tok, col_fg, core_color=core_col, is_front=True)
        self._token_back_scale = TOKEN_BACK_FONT_SIZE / float(TOKEN_FONT_SIZE)

        self.trail_life = 0.175
        self.trail_spawns: list[tuple[float, float, float, str, bool, int]] = []
        rng = random.Random(7744)
        p_cur, step_i = 0.165, 0
        while p_cur <= 0.706:
            if step_i % 8 == 0:
                self.trail_spawns.append((p_cur, rng.uniform(-28.0, 28.0), rng.uniform(-16.0, 16.0), tok_list[(step_i // 8) % len(tok_list)], True, 0))
            else:
                self.trail_spawns.append((p_cur, rng.uniform(-24.0, 24.0), rng.uniform(-24.0, 24.0), "*" if (step_i % 3 == 0) else ("+" if (step_i % 2 == 0) else "."), False, step_i % 3))
            p_cur += 0.0018
            step_i += 1

        f_call = fonts.get(CALLOUT_FONT_SIZE)
        self.santa_callouts = [
            {"p0": 0.213, "p1": 0.289, "base_tilt": 6.5, "glow_col": FAIRY_GOLD, "surf": render_thick_callout_text(f_call, "Ho Ho Ho!", FAIRY_IVORY, (6, 11, 24), (218, 168, 72))},
            {"p0": 0.388, "p1": 0.470, "base_tilt": -4.5, "glow_col": FAIRY_GOLD, "surf": render_thick_callout_text(f_call, "No partial credit!", CHAMPAGNE_GOLD, (6, 11, 24), (206, 146, 54))},
            {"p0": 0.570, "p1": 0.648, "base_tilt": 4.5, "glow_col": F_EMISSIVE, "surf": render_thick_callout_text(f_call, 'Here\'s your "F" Grade!', FAIRY_IVORY, (12, 6, 20), (242, 54, 86))},
        ]

        self.land_x, self.land_y, self.land_angle = metrics.land_x, metrics.land_y, metrics.land_angle
        self.card_rot_hw, self.card_rot_hh = metrics.card_rot_hw, metrics.card_rot_hh
        (
            self.card_active, self.card_hold, self.card_core,
            self.card_seated_active, self.card_seated_hold, self.card_seated_core,
            self.card_hold_eroded, self.card_core_eroded,
            self.card_emissive_seated, self.card_emissive_flat,
            self.card_em_dim_seated, self.card_em_dim_flat,
            self.card_w, self.card_h, self.card_shadow_surf,
        ) = self._build_midterm_sheet(fonts)

        rng_cd = random.Random(6262)
        self.card_dissolve_half_w = self.card_w * 0.42
        self.card_dissolve_half_h = self.card_h * 0.44
        self.card_dissolve_dots: list[tuple[float, float, float, float, tuple[int, int, int], str]] = []
        for _ in range(120):
            lx = rng_cd.uniform(-self.card_dissolve_half_w, self.card_dissolve_half_w)
            ly = rng_cd.uniform(-self.card_dissolve_half_h, self.card_dissolve_half_h)
            is_red = (ly > self.card_h * 0.01 and abs(lx) < self.card_w * 0.30 and rng_cd.random() < 0.65)
            col_d = F_EMISSIVE if is_red else rng_cd.choice(((148, 166, 196), (214, 226, 246)))
            ch_d = rng_cd.choice(("F", "0")) if (is_red and rng_cd.random() < 0.30) else rng_cd.choice(("*", ".", ":"))
            self.card_dissolve_dots.append((lx, ly, rng_cd.uniform(-44.0, 50.0), rng_cd.uniform(-125.0, -45.0), col_d, ch_d))

    def _build_midterm_sheet(self, fonts: FontManager):
        w, h = self.m.card_w, self.m.card_h
        sc = w / 126.0

        def sx(v: float) -> int:
            return int(round(v * sc))

        f_head, f_q, f_tex = fonts.get(sx(15)), fonts.get(sx(12)), fonts.get(sx(8))
        f_stamp, f_score = fonts.get(sx(39)), fonts.get(sx(24))
        ruby = (224, 40, 70)

        m, fold, in_m, in_fold = sx(6), sx(28), sx(11), sx(30)
        scx, scy = w // 2 + sx(2), sx(104)
        rad_out, rad_in = sx(25), sx(19)
        ring_w_out, ring_w_in = max(3, sx(3)), max(1, sx(1))
        score_y, ul1_y, ul2_y = sx(140), sx(152), sx(156)
        ul1_w, ul2_w = max(2, sx(2)), max(1, sx(1))
        card_poly = [(m, m), (w - fold, m), (w - m, fold), (w - m, h - m), (m, h - m)]

        def make_sheet(paper_col, fold_col, ink_dark, rim_col, q_alpha, paper_alpha):
            s = pygame.Surface((w, h), _SRCALPHA)
            pygame.draw.polygon(s, (*paper_col, paper_alpha), card_poly)
            rng_p = random.Random(5151)
            dot_c = scale_color(paper_col, 0.78)
            for ty in range(sx(13), h - sx(13), sx(8)):
                for tx in range(sx(13), w - sx(13), sx(7)):
                    if (tx > w - sx(32) and ty < sx(32)) or (ty < sx(92) and tx < w - sx(20)):
                        continue
                    if rng_p.random() < 0.42:
                        s.blit(apply_rgba_alpha(f_tex.render(rng_p.choice((".", ":", "-")), True, dot_c), 64), (tx, ty))
            pygame.draw.polygon(s, (*fold_col, paper_alpha), card_poly, max(2, sx(2)))
            pygame.draw.polygon(s, (*ink_dark, 108), [(in_m, in_m), (w - in_fold, in_m), (w - in_m, in_fold), (w - in_m, h - in_m), (in_m, h - in_m)], 1)
            pygame.draw.polygon(s, (*fold_col, paper_alpha), [(w - fold, m), (w - fold, fold), (w - m, fold)])
            pygame.draw.line(s, (*ink_dark, 165), (w - fold, fold), (w - m, fold), 1)
            pygame.draw.line(s, (*ink_dark, 165), (w - fold, m), (w - fold, fold), 1)
            if rim_col is not None:
                pygame.draw.line(s, (*rim_col, 205), (m + 1, m + 1), (w - fold, m + 1), 2)
                pygame.draw.line(s, (*rim_col, 185), (w - fold, m + 1), (w - m - 1, fold), 2)
                pygame.draw.line(s, (*rim_col, 130), (w - fold, fold), (w - m - 1, fold), 1)
                pygame.draw.line(s, (*rim_col, 110), (m + 1, m + 1), (m + 1, h - in_fold), 1)
            s.blit(ensure_srcalpha(f_head.render("MIDTERM", True, ink_dark)), (sx(14), sx(13)))
            pygame.draw.line(s, (*ink_dark, 175), (sx(14), sx(33)), (w - sx(18), sx(33)), max(1, sx(1)))
            for qy, qtxt in ((sx(41), "1.V=IR __"), (sx(58), "2.Z=R+jX "), (sx(75), "3.KVL=0 _")):
                s.blit(apply_rgba_alpha(f_q.render(qtxt, True, ink_dark), q_alpha), (sx(15), qy))
            pygame.draw.circle(s, (*ruby, 244), (scx, scy), rad_out, ring_w_out)
            pygame.draw.circle(s, (*ruby, 198), (scx, scy), rad_in, ring_w_in)
            st_f = ensure_srcalpha(f_stamp.render("F", True, ruby))
            s.blit(st_f, st_f.get_rect(center=(scx, scy + 1)))
            sc_t = ensure_srcalpha(f_score.render("0/100", True, ruby))
            sc_rect = sc_t.get_rect(center=(w // 2, score_y))
            s.blit(sc_t, sc_rect)
            pygame.draw.line(s, ruby, (sc_rect.left, ul1_y), (sc_rect.right, ul1_y), ul1_w)
            pygame.draw.line(s, ruby, (sc_rect.left, ul2_y), (sc_rect.right, ul2_y), ul2_w)
            return to_alpha_surf(s)

        s_act = make_sheet((196, 186, 168), (162, 152, 136), (44, 48, 62), (238, 230, 210), 232, 240)
        s_hld = make_sheet((162, 174, 196), (122, 134, 158), (18, 24, 38), (234, 242, 255), 245, 242)

        core_raw = pygame.Surface((w, h), _SRCALPHA)
        pygame.draw.circle(core_raw, ruby, (scx, scy), rad_out, ring_w_out)
        st_f = render_outlined_text(f_stamp, "F", (255, 86, 112), (24, 8, 14))
        core_raw.blit(st_f, st_f.get_rect(center=(scx, scy + 1)))
        sc_t = render_outlined_text(f_score, "0/100", (255, 78, 104), (24, 8, 14))
        sc_rect = sc_t.get_rect(center=(w // 2, score_y))
        core_raw.blit(sc_t, sc_rect)
        pygame.draw.line(core_raw, (255, 78, 104), (sc_rect.left, ul1_y), (sc_rect.right, ul1_y), ul1_w)
        pygame.draw.line(core_raw, (255, 78, 104), (sc_rect.left, ul2_y), (sc_rect.right, ul2_y), ul2_w)
        core_raw = to_alpha_surf(core_raw)

        s_seated_act = to_alpha_surf(pygame.transform.rotozoom(s_act, self.land_angle, 1.0))
        s_seated_hld = to_alpha_surf(pygame.transform.rotozoom(s_hld, self.land_angle, 1.0))
        s_seated_core = to_alpha_surf(pygame.transform.rotozoom(core_raw, self.land_angle, 1.0))

        hold_eroded = _build_diagonal_eroded_stages(s_seated_hld, self.land_angle, 10)
        core_eroded = _build_diagonal_eroded_stages(s_seated_core, self.land_angle, 10)

        def _make_em_glyph(src: pygame.Surface, rot_deg: float) -> pygame.Surface:
            rot_s = pygame.transform.rotozoom(ensure_srcalpha(src), rot_deg, 1.0)
            ew, eh = max(8, int(rot_s.get_width() * EMISSIVE_SCALE)), max(8, int(rot_s.get_height() * EMISSIVE_SCALE))
            em_rgb = pygame.Surface((ew, eh))
            em_rgb.fill((0, 0, 0))
            em_rgb.blit(pygame.transform.smoothscale(ensure_srcalpha(rot_s), (ew, eh)), (0, 0))
            blur_up = pygame.transform.smoothscale(pygame.transform.smoothscale(em_rgb, (max(4, ew // 2), max(4, eh // 2))), (ew, eh))
            em_rgb.blit(blur_up, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
            em_rgb.fill((34, 34, 34), special_flags=pygame.BLEND_RGB_MULT)
            return safe_convert(em_rgb)

        dim_raw = pygame.Surface((w, h), _SRCALPHA)
        pygame.draw.polygon(dim_raw, (0, 0, 0, 232), card_poly)
        dim_flat = to_alpha_surf(pygame.transform.smoothscale(dim_raw, (max(8, int(w * EMISSIVE_SCALE)), max(8, int(h * EMISSIVE_SCALE)))))
        dim_rot_full = pygame.transform.rotozoom(dim_raw, self.land_angle, 1.0)
        dim_seated = to_alpha_surf(pygame.transform.smoothscale(
            ensure_srcalpha(dim_rot_full),
            (max(8, int(dim_rot_full.get_width() * EMISSIVE_SCALE)), max(8, int(dim_rot_full.get_height() * EMISSIVE_SCALE))),
        ))

        sh_w, sh_h = int(round(w * 1.16)), max(24, int(round(h * 0.16)))
        sh_raw = pygame.Surface((sh_w, sh_h), _SRCALPHA)
        pygame.draw.ellipse(sh_raw, (5, 9, 18, 128), (0, 0, sh_w, sh_h))
        sh_surf = to_alpha_surf(pygame.transform.rotozoom(sh_raw, self.land_angle, 1.0))
        return (
            s_act, s_hld, core_raw, s_seated_act, s_seated_hld, s_seated_core,
            hold_eroded, core_eroded, _make_em_glyph(core_raw, self.land_angle),
            _make_em_glyph(core_raw, 0.0), dim_seated, dim_flat, w, h, sh_surf,
        )

    def _get_sleigh_glyph(self, ch: str, col: tuple[int, int, int]) -> pygame.Surface:
        qc = (
            0 if col[0] <= 0 else min(255, ((col[0] + 4) // 8) * 8),
            0 if col[1] <= 0 else min(255, ((col[1] + 4) // 8) * 8),
            0 if col[2] <= 0 else min(255, ((col[2] + 4) // 8) * 8),
        )
        key = (ch, qc)
        s = self._sleigh_glyph_cache.get(key)
        if s is None:
            if len(self._sleigh_glyph_cache) > self._max_glyph_cache:
                for _ in range(self._max_glyph_cache // 10):
                    self._sleigh_glyph_cache.popitem(last=False)
            s = to_alpha_surf(self.s_font.render(ch, True, qc))
            self._sleigh_glyph_cache[key] = s
        else:
            self._sleigh_glyph_cache.move_to_end(key)
        return s

    def _get_scaled_token(self, tok: str, scale: float) -> pygame.Surface:
        sc_q = round(clamp(scale, self._token_back_scale, 1.0) / 0.04) * 0.04
        if sc_q >= 0.99:
            return self.token_surfs[tok]
        key = (tok, sc_q)
        hit = self._token_scale_cache.get(key)
        if hit is not None:
            self._token_scale_cache.move_to_end(key)
            return hit
        base = ensure_srcalpha(self.token_surfs[tok])
        bw, bh = base.get_size()
        out = to_alpha_surf(pygame.transform.smoothscale(base, (max(4, int(round(bw * sc_q))), max(4, int(round(bh * sc_q))))))
        if len(self._token_scale_cache) >= self._max_token_scale_cache:
            self._token_scale_cache.popitem(last=False)
        self._token_scale_cache[key] = out
        return out

    def _tree_em_atten(self, px: float, py: float) -> float:
        if py < self.m.tree_top_y - 12.0 or py > self.m.tree_bot_y + 12.0:
            return 1.0
        h_pt = clamp((py - self.m.tree_top_y) / self.m.tree_height, 0.0, 1.0)
        r_lim = self.m.envelope(h_pt) * 0.90
        dx = abs(px - self.m.cx_px)
        if dx >= r_lim + 28.0:
            return 1.0
        return lerp(0.06, 1.0, smoothstep(clamp((dx - (r_lim - 18.0)) / 46.0, 0.0, 1.0)))

    def _orbit_spiral_eval(self, u: float) -> tuple[float, float, float, float]:
        u = clamp(u, 0.0, 1.0)
        angle = 0.90 * math.pi - math.tau * (ORBIT_REVS + 0.41) * u
        s_up = smoothstep(clamp((u - 0.18) / 0.62, 0.0, 1.0))
        cy = lerp(1080.0, 718.0, s_up)
        rx = lerp(420.0, 355.0, s_up)
        ry = lerp(142.0, 118.0, s_up)
        return self.m.cx_px + rx * math.cos(angle), cy + ry * math.sin(angle), math.sin(angle), math.cos(angle)

    def _raw_orbit_pos(self, p: float) -> tuple[float, float, float, float]:
        p_in, p0, p1, p_out = self.p_enter, self.p_orb0, self.p_orb1, self.p_exit
        orb_span = p1 - p0
        if p < p0:
            dt_in = p0 - p_in
            ox0, oy0, sa0, ca0 = self._orbit_spiral_eval(0.0)
            ox0b, oy0b, _, _ = self._orbit_spiral_eval(0.002)
            pos, _ = hermite_eval(
                (-320.0, 980.0), (460.0, 110.0),
                (ox0, oy0), (((ox0b - ox0) / 0.002) * (dt_in / orb_span), ((oy0b - oy0) / 0.002) * (dt_in / orb_span)),
                clamp((p - p_in) / dt_in, 0.0, 1.0),
            )
            return pos[0], pos[1], sa0, ca0
        if p < p1:
            return self._orbit_spiral_eval((p - p0) / orb_span)
        dt_out = p_out - p1
        ox1, oy1, sa1, ca1 = self._orbit_spiral_eval(1.0)
        ox1a, oy1a, _, _ = self._orbit_spiral_eval(0.998)
        pos, _ = hermite_eval(
            (ox1, oy1), (((ox1 - ox1a) / 0.002) * (dt_out / orb_span), ((oy1 - oy1a) / 0.002) * (dt_out / orb_span)),
            (1440.0, 434.0), (540.0, -240.0),
            clamp((p - p1) / dt_out, 0.0, 1.0),
        )
        return pos[0], pos[1], sa1, ca1

    def get_state(self, p: float) -> dict | None:
        if p < self.p_enter or p >= self.p_exit:
            return None
        x, y, s_ang, _ = self._raw_orbit_pos(p)
        p0, p1 = max(self.p_enter, p - 0.0025), min(self.p_exit - 1e-4, p + 0.0025)
        x0, y0, _, _ = self._raw_orbit_pos(p0)
        x1, y1, _, _ = self._raw_orbit_pos(p1)
        dp = max(1e-5, p1 - p0)
        vx, vy = (x1 - x0) / dp, (y1 - y0) / dp
        speed = max(1e-4, math.hypot(vx, vy))
        tx, ty = vx / speed, vy / speed
        depth = 0.5 + 0.5 * s_ang
        behind_t = smoothstep(clamp(-s_ang / 0.24, 0.0, 1.0))
        front_t = smoothstep(clamp(s_ang / 0.24, 0.0, 1.0))

        h_s = clamp((y - self.m.tree_top_y) / self.m.tree_height, 0.0, 1.0)
        r_env_s = self.m.envelope(h_s)
        tree_occ = 1.0 - smoothstep(clamp((abs(x - self.m.cx_px) - r_env_s * 0.85) / max(32.0, r_env_s * 0.45), 0.0, 1.0))
        behind_occ = behind_t * tree_occ

        scale, bright = lerp(1.20, 1.92, depth), lerp(0.84, 1.10, depth)
        pinched_fs = max(0.68, (0.72 + 0.28 * (abs(s_ang) ** 0.65)) * lerp(0.94, 1.0, smoothstep(clamp(abs(s_ang) / 0.18, 0.0, 1.0))))
        if self.p_orb0 <= p < self.p_orb1:
            foreshorten_x = pinched_fs
        elif p < self.p_orb0:
            foreshorten_x = lerp(1.0, pinched_fs, smoothstep(clamp((p - self.p_enter) / (self.p_orb0 - self.p_enter), 0.0, 1.0)))
        else:
            foreshorten_x = lerp(pinched_fs, 1.0, smoothstep(clamp((p - self.p_orb1) / 0.030, 0.0, 1.0)))
        pitch_deg = clamp(math.degrees(math.atan2(-vy, max(1000.0, abs(vx)))) * 0.52, -17.0, 17.0)
        tail_dist = 82.0 * scale * smoothstep(clamp(abs(s_ang) / 0.24, 0.0, 1.0))
        return {
            "x": x, "y": y, "s_ang": s_ang, "vx": vx, "vy": vy, "tx": tx, "ty": ty,
            "tail_x": x - tx * tail_dist * 0.85, "tail_y": y - ty * tail_dist * 0.35 + 10.0 * scale,
            "is_behind": s_ang < 0.0, "behind_t": behind_t, "front_t": front_t,
            "tree_occ": tree_occ, "behind_occ": behind_occ,
            "scale": scale, "foreshorten_x": foreshorten_x, "bright": bright, "pitch_deg": pitch_deg,
        }

    def _get_cached_sleigh_frame(self, p: float, st: dict):
        facing_right, is_behind = (st["vx"] >= 0.0), st["is_behind"]
        behind_occ_q = round(st["behind_occ"] * 8.0) / 8.0 if is_behind else 0.0
        front_t_q = round(st["front_t"] * 4.0) / 4.0 if not is_behind else 0.0
        frame_idx = int(((p * 38.0) % 1.0) * self.n_frames) % self.n_frames
        scale_q, fs_q = round(st["scale"] / 0.08) * 0.08, round(st["foreshorten_x"] / 0.06) * 0.06
        pitch_q, bright_q = round(st["pitch_deg"] / 2.0) * 2.0, round(st["bright"] / 0.06) * 0.06
        key = (facing_right, frame_idx, is_behind, behind_occ_q, front_t_q, scale_q, fs_q, pitch_q, bright_q)
        cached = self._sleigh_frame_cache.get(key)
        if cached is not None:
            self._sleigh_frame_cache.move_to_end(key)
            return cached

        base_surf, (nx0, ny0), (lx0, ly0) = self.stride_frames[frame_idx]
        bw, bh = base_surf.get_size()
        surf = base_surf if facing_right else pygame.transform.flip(base_surf, True, False)
        if not facing_right:
            nx0, lx0 = bw - 1.0 - nx0, bw - 1.0 - lx0
        sw, sh = max(12, int(bw * scale_q * fs_q)), max(10, int(bh * scale_q))
        rot_deg = pitch_q if facing_right else -pitch_q
        tilted = ensure_srcalpha(pygame.transform.rotate(pygame.transform.smoothscale(ensure_srcalpha(surf), (sw, sh)), rot_deg))
        tw, th = tilted.get_size()
        ang_rad = math.radians(-rot_deg)
        cos_a, sin_a = math.cos(ang_rad), math.sin(ang_rad)

        dx_n, dy_n = (nx0 / bw - 0.5) * sw, (ny0 / bh - 0.5) * sh
        nose_dx, nose_dy = dx_n * cos_a - dy_n * sin_a, dx_n * sin_a + dy_n * cos_a

        dx_l, dy_l = (lx0 / bw - 0.5) * sw, (ly0 / bh - 0.5) * sh
        lant_dx, lant_dy = dx_l * cos_a - dy_l * sin_a, dx_l * sin_a + dy_l * cos_a

        gw, gh = max(6, int(round(tw * self.s_inv_cw))), max(6, int(round(th * self.s_inv_ch)))
        raw_bytes = pygame.image.tobytes(pygame.transform.smoothscale(tilted, (gw, gh)), "RGBA")
        cov_grid = [[0.0] * gw for _ in range(gh)]
        col_grid = [[(0, 0, 0)] * gw for _ in range(gh)]
        ptr = 0
        ice_mix = 0.22 * behind_occ_q
        behind_atten = lerp(1.00, 0.64, behind_occ_q) if is_behind else 1.0
        rim_target = lerp_color(FAIRY_ICE, CHAMPAGNE_GOLD, 0.30)
        for gr in range(gh):
            for gc in range(gw):
                rb, gb, bb, ab = raw_bytes[ptr], raw_bytes[ptr + 1], raw_bytes[ptr + 2], raw_bytes[ptr + 3]
                ptr += 4
                cov = ab / 255.0
                cov_grid[gr][gc] = cov
                if cov > 0.088:
                    inv_c = 1.0 / max(0.32, cov)
                    cr = min(255.0, rb * inv_c * bright_q * behind_atten)
                    cg = min(255.0, gb * inv_c * bright_q * behind_atten)
                    cb = min(255.0, bb * inv_c * bright_q * behind_atten)
                    if ice_mix > 0.005:
                        cr += (164.0 - cr) * ice_mix
                        cg += (196.0 - cg) * ice_mix
                        cb += (232.0 - cb) * ice_mix
                    col_grid[gr][gc] = (int(cr), int(cg), int(cb))

        half_w, half_h = gw * self.s_cw * 0.5, gh * self.s_ch * 0.5
        ramp = (".", ":", "=", "+", "*", "%", "#")
        rel_glyphs = []
        for gr in range(gh):
            ry = int(-half_h + gr * self.s_ch)
            for gc in range(gw):
                cov = cov_grid[gr][gc]
                if cov < 0.095:
                    continue
                col = col_grid[gr][gc]
                gx = (cov_grid[gr][gc + 1] if gc + 1 < gw else 0.0) - (cov_grid[gr][gc - 1] if gc > 0 else 0.0)
                gy = (cov_grid[gr + 1][gc] if gr + 1 < gh else 0.0) - (cov_grid[gr - 1][gc] if gr > 0 else 0.0)
                if math.hypot(gx, gy) > 0.40 and cov < 0.62:
                    ch = "-" if abs(gy) > 1.8 * abs(gx) else ("|" if abs(gx) > 1.8 * abs(gy) else ("/" if gx * gy < 0.0 else "\\"))
                    if behind_occ_q > 0.02:
                        col = lerp_color(col, rim_target, clamp(ice_mix * 2.2, 0.0, 0.52))
                else:
                    dens = clamp(cov * 0.72 + ((0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2]) / 255.0) * 0.28, 0.0, 1.0)
                    ch = ramp[min(len(ramp) - 1, int(dens * len(ramp)))]
                rel_glyphs.append((self._get_sleigh_glyph(ch, col), int(-half_w + gc * self.s_cw), ry))

        if not is_behind:
            body_backing = tilted.copy()
            body_backing.fill((0, 0, 0, 215), special_flags=pygame.BLEND_RGBA_MULT)
            body_backing.fill((6, 9, 16, 0), special_flags=pygame.BLEND_RGBA_ADD)
            body_backing = to_alpha_surf(body_backing)

            pad = 16
            pw, ph = tw + pad * 2, th + pad * 2
            sil = pygame.Surface((pw, ph), _SRCALPHA)
            sil.blit(tilted, (pad, pad))
            sil.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
            sil.fill((8, 12, 24, 0), special_flags=pygame.BLEND_RGBA_ADD)
            s_small = pygame.transform.smoothscale(sil, (max(4, pw // 5), max(4, ph // 5)))

            sh_a = int(64 * front_t_q)
            if sh_a > 2:
                shadow_feather = pygame.transform.smoothscale(s_small, (pw, ph))
                shadow_feather.fill((255, 255, 255, sh_a), special_flags=pygame.BLEND_RGBA_MULT)
                shadow_feather = to_alpha_surf(shadow_feather)
            else:
                shadow_feather = None

            em_a = int(118 * front_t_q)
            if em_a > 2:
                epw, eph = max(8, int(pw * EMISSIVE_SCALE)), max(8, int(ph * EMISSIVE_SCALE))
                sil_em = pygame.transform.smoothscale(s_small, (epw, eph))
                sil_em.fill((255, 255, 255, em_a), special_flags=pygame.BLEND_RGBA_MULT)
                em_dim_patch = pygame.Surface((epw, eph))
                em_dim_patch.fill((255, 255, 255))
                em_dim_patch.blit(sil_em, (0, 0))
                em_dim_patch = safe_convert(em_dim_patch)
            else:
                em_dim_patch = None

            cut_mask = tilted.copy()
            cut_mask.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
            cut_mask = to_alpha_surf(cut_mask)
        else:
            backing_a = int(lerp(215, 95, behind_occ_q))
            bg_rgb = lerp_color((6, 9, 16), (8, 16, 34), behind_occ_q)
            core_fill = tilted.copy()
            core_fill.fill((0, 0, 0, backing_a), special_flags=pygame.BLEND_RGBA_MULT)
            core_fill.fill((*bg_rgb, 0), special_flags=pygame.BLEND_RGBA_ADD)

            rim_a = int(lerp(0, 40, behind_occ_q))
            if rim_a > 2:
                rim_pad = 2
                rim_halo = tilted.copy()
                rim_halo.fill((0, 0, 0, rim_a), special_flags=pygame.BLEND_RGBA_MULT)
                rim_halo.fill((128, 178, 226, 0), special_flags=pygame.BLEND_RGBA_ADD)
                body_backing = pygame.Surface((tw + rim_pad * 2, th + rim_pad * 2), _SRCALPHA)
                for dx_r, dy_r in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    body_backing.blit(rim_halo, (rim_pad + dx_r, rim_pad + dy_r))
                body_backing.blit(core_fill, (rim_pad, rim_pad))
                body_backing = to_alpha_surf(body_backing)
            else:
                body_backing = to_alpha_surf(core_fill)
            shadow_feather = em_dim_patch = cut_mask = None

        entry = (rel_glyphs, nose_dx, nose_dy, lant_dx, lant_dy, cut_mask, body_backing, shadow_feather, em_dim_patch)
        if len(self._sleigh_frame_cache) >= self._max_frame_cache:
            self._sleigh_frame_cache.popitem(last=False)
        self._sleigh_frame_cache[key] = entry
        return entry

    def get_front_cut_mask(self, p: float):
        st = self.get_state(p)
        if st is None or st["is_behind"]:
            return None
        _, _, _, _, _, cut_mask, _, _, _ = self._get_cached_sleigh_frame(p, st)
        if cut_mask is None:
            return None
        return (cut_mask, cut_mask.get_rect(center=(int(st["x"]), int(st["y"]))))

    def _draw_rudolph_nose(self, canvas, emissive: EmissiveBuffer, nose_pos: tuple[float, float], p: float, bright: float) -> None:
        nx, ny = nose_pos
        if not (10 <= ny <= LOGICAL_H - 10):
            return
        if bright > 0.04:
            pulse = 0.80 + 0.20 * math.sin(math.tau * 7.0 * p)
            s = pulse * bright
            emissive.circle(scale_color((205, 32, 62), s * 0.46), (nx, ny), 28.0)
            emissive.circle(scale_color(F_EMISSIVE, s * 0.86), (nx, ny), 10.0)
            emissive.circle(scale_color((255, 214, 222), clamp(s * 1.08, 0.0, 1.15)), (nx, ny), 4.2)
            ray = 13.5 * pulse
            emissive.line(scale_color((255, 198, 208), s * 0.72), (nx - ray, ny), (nx + ray, ny), 1.5)
            emissive.line(scale_color((255, 198, 208), s * 0.72), (nx, ny - ray * 0.75), (nx, ny + ray * 0.75), 1.5)
        if canvas is not None:
            pygame.draw.circle(canvas, (255, 86, 110), (int(nx), int(ny)), 3)
            pygame.draw.circle(canvas, (255, 232, 236), (int(nx), int(ny)), 1)

    def _draw_sleigh_lantern(self, canvas, emissive: EmissiveBuffer, lant_pos: tuple[float, float], p: float, bright: float) -> None:
        lx, ly = lant_pos
        if not (10 <= ly <= LOGICAL_H - 10):
            return
        if bright > 0.04:
            flick = 0.80 + 0.12 * math.sin(math.tau * 8.0 * p + 1.4) + 0.08 * math.sin(math.tau * 15.0 * p + 0.3)
            s = clamp(flick * bright, 0.0, 1.2)
            emissive.circle(scale_color((255, 178, 72), s * 0.50), (lx, ly), 28.0)
            emissive.circle(scale_color((255, 214, 122), s * 0.88), (lx, ly), 9.0)
            emissive.circle(scale_color(FAIRY_IVORY, clamp(s * 0.96, 0.0, 1.1)), (lx, ly), 3.6)
            flen = lerp(16.0, 24.0, clamp(flick - 0.60, 0.0, 0.40) / 0.40)
            emissive.line(scale_color(lerp_color((255, 214, 122), FAIRY_IVORY, 0.38), s * 0.68), (lx - flen, ly), (lx + flen, ly), 1.0)
        if canvas is not None:
            pygame.draw.circle(canvas, (255, 214, 122), (int(lx), int(ly)), 3)
            pygame.draw.circle(canvas, (255, 248, 224), (int(lx), int(ly)), 1)

    def draw_behind_to_canvas(self, canvas: pygame.Surface, emissive: EmissiveBuffer, p: float) -> None:
        st = self.get_state(p)
        if st is None or not st["is_behind"]:
            return
        rel_glyphs, nose_dx, nose_dy, lant_dx, lant_dy, _, body_backing, _, _ = self._get_cached_sleigh_frame(p, st)
        cx, cy = int(st["x"]), int(st["y"])
        if body_backing is not None:
            canvas.blit(body_backing, body_backing.get_rect(center=(cx, cy)))
        blits = [
            (gs, (cx + rx, cy + ry))
            for gs, rx, ry in rel_glyphs
            if 0 <= cy + ry < LOGICAL_H - self.s_ch and -self.s_cw <= cx + rx < LOGICAL_W
        ]
        if blits:
            canvas.blits(blits, doreturn=False)
        lant_pt = (st["x"] + lant_dx, st["y"] + lant_dy)
        nose_pt = (st["x"] + nose_dx, st["y"] + nose_dy)
        self._draw_sleigh_lantern(canvas, emissive, lant_pt, p, st["bright"] * self._tree_em_atten(lant_pt[0], lant_pt[1]))
        self._draw_rudolph_nose(canvas, emissive, nose_pt, p, st["bright"] * self._tree_em_atten(nose_pt[0], nose_pt[1]))

    def draw_front_to_canvas(self, canvas: pygame.Surface, emissive: EmissiveBuffer, p: float):
        st = self.get_state(p)
        if st is None or st["is_behind"]:
            return None
        rel_glyphs, nose_dx, nose_dy, lant_dx, lant_dy, cut_mask, body_backing, shadow_feather, em_dim_patch = self._get_cached_sleigh_frame(p, st)
        cx, cy = int(st["x"]), int(st["y"])
        if shadow_feather is not None:
            canvas.blit(shadow_feather, shadow_feather.get_rect(center=(cx, cy)))
        if body_backing is not None:
            canvas.blit(body_backing, body_backing.get_rect(center=(cx, cy)))
        blits = [
            (gs, (cx + rx, cy + ry))
            for gs, rx, ry in rel_glyphs
            if 0 <= cy + ry < LOGICAL_H - self.s_ch and -self.s_cw <= cx + rx < LOGICAL_W
        ]
        if blits:
            canvas.blits(blits, doreturn=False)
        if em_dim_patch is not None:
            emissive.surf.blit(
                em_dim_patch,
                em_dim_patch.get_rect(center=(int(st["x"] * emissive.scale), int(st["y"] * emissive.scale))),
                special_flags=pygame.BLEND_RGB_MULT,
            )
        for dist_r, y_off in ((-38.0, 24.0), (-14.0, 18.0), (18.0, 6.0)):
            ey = st["y"] + (st["ty"] * dist_r * 0.35 + y_off) * st["scale"] * 0.65
            if 12 <= ey <= LOGICAL_H - 12:
                emissive.circle((52, 46, 30), (st["x"] + st["tx"] * dist_r * st["scale"] * 0.65, ey), 6.0)
        self._draw_sleigh_lantern(canvas, emissive, (st["x"] + lant_dx, st["y"] + lant_dy), p, st["bright"])
        self._draw_rudolph_nose(canvas, emissive, (st["x"] + nose_dx, st["y"] + nose_dy), p, st["bright"])
        return (cut_mask, cut_mask.get_rect(center=(cx, cy))) if cut_mask is not None else None

    def _eval_santa_callout(self, p: float):
        st = self.get_state(p)
        if st is None or st["is_behind"]:
            return None
        front_fade = smoothstep(clamp(st["s_ang"] / 0.14, 0.0, 1.0))
        if front_fade <= 0.04:
            return None
        for idx, spec in enumerate(self.santa_callouts):
            p0, p1 = spec["p0"], spec["p1"]
            if p0 <= p <= p1:
                u = clamp((p - p0) / max(1e-5, p1 - p0), 0.0, 1.0)
                env = smoothstep(clamp(u / 0.16, 0.0, 1.0)) * (1.0 - smoothstep(clamp((u - 0.78) / 0.22, 0.0, 1.0))) * front_fade
                if env <= 0.02:
                    return None
                bounce_y = -12.0 * abs(math.sin(u * math.pi * 2.5)) * (1.0 - 0.42 * u)
                float_y = -28.0 * smoothstep(u)
                tilt_deg = spec["base_tilt"] + 3.0 * math.sin(u * math.pi * 3.0)
                sc = clamp(lerp(0.96, 1.08, smoothstep(clamp(u / 0.22, 0.0, 1.0))) + 0.03 * math.sin(u * math.pi * 2.0) - 0.08 * clamp((u - 0.78) / 0.22, 0.0, 1.0), 0.96, 1.08)

                base_surf = spec["surf"]
                rad_t = math.radians(abs(tilt_deg))
                bw_s, bh_s = base_surf.get_width() * 0.5 * sc, base_surf.get_height() * 0.5 * sc
                hw = bw_s * math.cos(rad_t) + bh_s * math.sin(rad_t)
                hh = bw_s * math.sin(rad_t) + bh_s * math.cos(rad_t)

                out_sign = 1.0 if st["x"] >= self.m.cx_px else -1.0
                cx = clamp(st["x"] - st["tx"] * 20.0 * st["scale"] + out_sign * 42.0, hw + 48.0, LOGICAL_W - hw - 48.0)
                cy = st["y"] - 146.0 * st["scale"] + float_y + bounce_y
                min_cy = (self.m.star_y + hh + 52.0) if (abs(cx - self.m.star_x) < hw + 104.0) else (hh + 34.0)
                cy = clamp(cy, min_cy, LOGICAL_H - hh - 40.0)
                return idx, spec, cx, cy, env, tilt_deg, sc, hw, hh
        return None

    def draw_santa_callout_glow(self, emissive: EmissiveBuffer, p: float) -> None:
        info = self._eval_santa_callout(p)
        if info is None:
            return
        _, spec, cx, cy, env, _, sc, hw, _ = info
        g_col = scale_color(spec["glow_col"], env * 0.22)
        spread = max(56.0, hw * 0.55)
        for ox in (-spread, 0.0, spread):
            emissive.circle(g_col, (cx + ox, cy), 20.0 * sc)

    def draw_santa_callouts(self, canvas: pygame.Surface, p: float) -> None:
        info = self._eval_santa_callout(p)
        if info is None:
            return
        idx, spec, cx, cy, env, tilt_deg, sc, _, _ = info
        tilt_q, sc_q = round(tilt_deg * 2.0) * 0.5, round(sc / 0.02) * 0.02
        ck = (idx, tilt_q, sc_q)
        sp = self._callout_rot_cache.get(ck)
        if sp is None:
            if len(self._callout_rot_cache) >= self._max_callout_rot_cache:
                self._callout_rot_cache.popitem(last=False)
            sp = to_alpha_surf(pygame.transform.rotozoom(ensure_srcalpha(spec["surf"]), tilt_q, sc_q))
            self._callout_rot_cache[ck] = sp
        else:
            self._callout_rot_cache.move_to_end(ck)
        self._callout_alpha_cache.blit_rgba(canvas, sp, sp.get_rect(center=(int(cx), int(cy))), int(255 * env), ("callout", idx, tilt_q, sc_q))

    def draw_stardust_micro(self, emissive: EmissiveBuffer, p: float, behind_layer: bool) -> None:
        if p < self.p_enter or p > self.p_exit + self.trail_life:
            return
        life, layer_gain = self.trail_life, (0.56 if behind_layer else 1.0)
        p_start, p_end = max(self.p_enter, p - life), min(self.p_exit - 0.001, p - 0.004)
        if p_end > p_start + 0.003:
            samples, ps = [], p_start
            while ps <= p_end:
                st = self.get_state(ps)
                if st is not None:
                    taper = (1.0 - smoothstep(clamp((p - ps) / life, 0.0, 1.0))) ** 1.55
                    cross_fade = smoothstep(clamp(abs(st["s_ang"]) / 0.10, 0.0, 1.0))
                    samples.append((st["x"], st["y"] + 8.0 * st["scale"], -st["ty"], st["tx"], taper * cross_fade * st["bright"], taper, st["is_behind"]))
                ps += 0.0034
            for i in range(len(samples) - 1):
                x0, y0, nx0, ny0, f0, tp0, b0 = samples[i]
                x1, y1, nx1, ny1, f1, tp1, b1 = samples[i + 1]
                if b0 != behind_layer or b1 != behind_layer or y0 < 0.0 or y1 < 0.0:
                    continue
                f_seg, tp = (f0 + f1) * 0.5 * layer_gain, (tp0 + tp1) * 0.5
                if f_seg <= 0.025:
                    continue
                w_i0, w_i1 = -9.5 * math.cos(i * 0.45) * (0.4 + 0.6 * tp0), -9.5 * math.cos((i + 1) * 0.45) * (0.4 + 0.6 * tp1)
                w_g0, w_g1 = 8.0 * math.sin(i * 0.52) * (0.4 + 0.6 * tp0), 8.0 * math.sin((i + 1) * 0.52) * (0.4 + 0.6 * tp1)
                emissive.line(scale_color(FAIRY_ICE, f_seg * 0.34), (x0 + nx0 * w_i0, y0 + ny0 * w_i0 + 6.0 * (1.0 - tp0)), (x1 + nx1 * w_i1, y1 + ny1 * w_i1 + 6.0 * (1.0 - tp1)), lerp(1.0, 4.4, tp))
                emissive.line(scale_color(FAIRY_GOLD, f_seg * 0.44), (x0 + nx0 * w_g0, y0 + ny0 * w_g0), (x1 + nx1 * w_g1, y1 + ny1 * w_g1), lerp(0.9, 3.5, tp))
                if tp > 0.16:
                    emissive.line(scale_color(FAIRY_IVORY, f_seg * 0.46), (x0, y0), (x1, y1), lerp(0.7, 2.0, tp))

        grid, z_val = self.grid, (-340.0 if behind_layer else 460.0)
        for p_spawn, off_n, off_y, ch, is_tok, kind in self.trail_spawns:
            if is_tok:
                continue
            age = p - p_spawn
            if age < 0.0 or age > life:
                continue
            st = self.get_state(p_spawn)
            if st is None or st["is_behind"] != behind_layer:
                continue
            age_n = age / life
            sx = st["x"] + (-st["ty"]) * off_n * (0.8 + age_n * 1.35) - st["tx"] * 12.0 * age_n + 14.0 * age_n
            sy = st["y"] + 8.0 * st["scale"] + st["tx"] * off_n * 0.5 + off_y * age_n * 0.55 + 34.0 * age_n
            if not (12.0 <= sy <= self.m.floor_y - 16.0):
                continue
            fade = ((1.0 - smoothstep(age_n)) ** 1.15) * layer_gain * st["bright"]
            if fade <= 0.05:
                continue
            col_d = FAIRY_ICE if kind == 1 else (FAIRY_IVORY if kind == 2 else FAIRY_GOLD)
            grid.set_cell(int((sy - grid.oy) * grid.inv_ch), int((sx - grid.ox) * grid.inv_cw), ch, scale_color(col_d, min(1.12, fade * 1.04)), z_val)
            if ch == "*" or fade > 0.34:
                emissive.circle(scale_color(col_d, fade * (0.50 if ch == "*" else 0.28)), (sx, sy), lerp(1.4, 3.0 if ch == "*" else 2.0, fade))

    def draw_stardust_tokens(
        self, canvas: pygame.Surface, emissive: EmissiveBuffer, p: float,
        behind_layer: bool = False, draw_glow: bool = True, glow_only: bool = False,
    ) -> None:
        life = self.trail_life * 0.88
        tc = self._token_alpha_cache
        card_active_t = smoothstep(clamp((p - 0.625) / 0.045, 0.0, 1.0))
        avoid_rx, avoid_ry = self.card_rot_hw + 32.0, self.card_rot_hh + 36.0
        callout_info = None if behind_layer else self._eval_santa_callout(p)
        for p_spawn, off_n, off_y, tok, is_tok, _ in self.trail_spawns:
            if not is_tok:
                continue
            age = p - p_spawn
            if age < 0.0 or age > life:
                continue
            st = self.get_state(p_spawn)
            if st is None or st["is_behind"] != behind_layer:
                continue
            age_n = age / life
            sx = st["x"] - st["tx"] * (16.0 + 48.0 * age_n) + (-st["ty"]) * off_n * (0.85 + age_n * 0.55) + 18.0 * age_n
            sy = st["y"] + 8.0 * st["scale"] - st["ty"] * (8.0 + 18.0 * age_n) + off_y * 0.45 + 36.0 * age_n
            if not (16.0 <= sy <= self.m.floor_y - 24.0):
                continue

            b_occ = st["behind_occ"] if behind_layer else 0.0
            tok_scale = lerp(1.0, self._token_back_scale, b_occ)
            alpha_max = lerp(224.0, 156.0, b_occ)
            fade = smoothstep(clamp(age_n / 0.08, 0.0, 1.0)) * (1.0 - smoothstep(clamp((age_n - 0.12) / 0.88, 0.0, 1.0))) * st["bright"] * lerp(1.0, 0.76, b_occ)
            if not behind_layer:
                fade *= lerp(0.68 if tok == "0/100" else 0.82, 1.0, smoothstep(clamp(abs(sx - self.m.cx_px) / 145.0, 0.0, 1.0)))
            if card_active_t > 0.01:
                d_card = math.hypot((sx - self.land_x) / avoid_rx, (sy - self.land_y) / avoid_ry)
                if d_card < 1.24:
                    fade *= lerp(1.0, smoothstep(clamp((d_card - 0.80) / 0.44, 0.0, 1.0)), card_active_t)
            if callout_info is not None:
                _, _, ccx, ccy, cenv, _, _, chw, chh = callout_info
                d_call = max(abs(sx - ccx) / max(1.0, chw + 34.0), abs(sy - ccy) / max(1.0, chh + 26.0))
                if d_call < 1.15:
                    fade *= lerp(1.0, smoothstep(clamp((d_call - 0.68) / 0.47, 0.0, 1.0)), cenv)
            if fade <= 0.04:
                continue
            if draw_glow and fade > 0.22:
                g_col = TRAIL_GRADE_COLORS.get(tok, CHAMPAGNE_GOLD)
                g_str = (0.24 if tok in ("F", "0/100") else 0.16) * lerp(1.0, 0.64, b_occ)
                g_atten = self._tree_em_atten(sx, sy) if behind_layer else 1.0
                if g_atten > 0.05:
                    emissive.circle(scale_color(g_col, min(1.0, fade * g_str * g_atten)), (sx, sy), lerp(7.5, 5.0, b_occ))
            if not glow_only:
                sc_q = round(clamp(tok_scale, self._token_back_scale, 1.0) / 0.04) * 0.04
                sp = self._get_scaled_token(tok, sc_q)
                tc.blit_rgba(canvas, sp, sp.get_rect(center=(int(sx), int(sy))), int(min(255, alpha_max * fade)), ("tok", tok, sc_q))

    def _get_cached_falling_sheet(self, kind: str, src: pygame.Surface, tw: int, th: int, rot_deg: float) -> pygame.Surface:
        tw_q, th_q, rot_q = max(10, (tw // 2) * 2), max(12, (th // 2) * 2), round(rot_deg * 0.5) * 2.0
        key = (kind, tw_q, th_q, rot_q)
        hit = self._card_sheet_fall_cache.get(key)
        if hit is not None:
            self._card_sheet_fall_cache.move_to_end(key)
            return hit
        safe_src = ensure_srcalpha(src)
        out = to_alpha_surf(pygame.transform.rotozoom(pygame.transform.smoothscale(safe_src, (tw_q, th_q)), rot_q, 1.0))
        if len(self._card_sheet_fall_cache) >= self._max_card_fall_cache:
            self._card_sheet_fall_cache.popitem(last=False)
        self._card_sheet_fall_cache[key] = out
        return out

    def _get_cached_falling_emissive(self, rot_deg: float, unfold_scale: float, em_val: int) -> pygame.Surface:
        rot_q, sc_q, em_q = round(rot_deg * 0.5) * 2.0, round(unfold_scale / 0.04) * 0.04, min(255, ((em_val + 4) // 8) * 8)
        key = (rot_q, sc_q, em_q)
        hit = self._card_em_fall_cache.get(key)
        if hit is not None:
            self._card_em_fall_cache.move_to_end(key)
            return hit
        out = scale_rgb_brightness(pygame.transform.rotozoom(self.card_emissive_flat, rot_q, sc_q), em_q)
        if len(self._card_em_fall_cache) >= self._max_card_fall_cache:
            self._card_em_fall_cache.popitem(last=False)
        self._card_em_fall_cache[key] = out
        return out

    def _get_cached_falling_em_dim(self, rot_deg: float, flutter_x: float, unfold_scale: float, dim_a: int) -> pygame.Surface:
        rot_q, fx_q, sc_q, aq = round(rot_deg * 0.5) * 2.0, round(flutter_x / 0.08) * 0.08, round(unfold_scale / 0.04) * 0.04, min(255, ((dim_a + 8) // 16) * 16)
        key = (rot_q, fx_q, sc_q, aq)
        hit = self._card_em_dim_fall_cache.get(key)
        if hit is not None:
            self._card_em_dim_fall_cache.move_to_end(key)
            return hit
        base = ensure_srcalpha(self.card_em_dim_flat)
        bw, bh = base.get_size()
        sw, sh = max(4, int(round(bw * fx_q * sc_q))), max(4, int(round(bh * sc_q)))
        out = to_alpha_surf(apply_rgba_alpha(pygame.transform.rotozoom(pygame.transform.smoothscale(base, (sw, sh)), rot_q, 1.0), aq))
        if len(self._card_em_dim_fall_cache) >= self._max_card_fall_cache:
            self._card_em_dim_fall_cache.popitem(last=False)
        self._card_em_dim_fall_cache[key] = out
        return out

    def draw_falling_exam_card(self, canvas: pygame.Surface, emissive: EmissiveBuffer, snow_mist: SnowDriftsMistAndProps, p: float, tl: dict):
        p_drop, p_land = 0.619, 0.680
        if p < p_drop:
            return None
        drop_st = self.get_state(p_drop)
        if drop_st is None:
            return None
        land_x, land_y = self.land_x, self.land_y
        if p <= p_land:
            dt_drop = p_land - p_drop
            t = (p - p_drop) / dt_drop
            pos_h, _ = hermite_eval(
                (drop_st["x"] - drop_st["tx"] * 12.0, drop_st["y"] + 16.0),
                (clamp(drop_st["vx"] * dt_drop * 0.28, -110.0, 145.0), clamp(drop_st["vy"] * dt_drop * 0.22 + 48.0, -25.0, 125.0)),
                (land_x, land_y), (18.0, 142.0), t,
            )
            sway_env = 1.0 - t
            cx, cy = pos_h[0] + 24.0 * math.sin(t * 3.0 * math.pi) * sway_env, pos_h[1]
            unfold_scale = lerp(0.46, 1.0, smoothstep(clamp(t / 0.48, 0.0, 1.0)))
            flutter_x = 0.72 + 0.28 * abs(math.cos(t * 3.0 * math.pi))
            rot_deg = lerp(-26.0, self.land_angle, smoothstep(t)) + 14.0 * math.sin(t * 3.0 * math.pi) * sway_env
            contact_alpha, is_seated = int(124 * clamp((t - 0.55) / 0.45, 0.0, 1.0)), False
        else:
            cx, cy, unfold_scale, flutter_x, rot_deg, contact_alpha, is_seated = land_x, land_y, 1.0, 1.0, self.land_angle, 124, True

        card_dis = tl["card_dissolve"]
        if card_dis >= 0.99:
            return None
        alpha_vis, f_breath, cc = 1.0 - smoothstep(card_dis), tl["f_breath"], self._card_alpha_cache

        rad_la = math.radians(self.land_angle)
        cos_la, sin_la = math.cos(rad_la), math.sin(rad_la)
        sh_cx, sh_cy = int(cx + sin_la * (self.card_h * 0.49)), int(cy + cos_la * (self.card_h * 0.49))
        if contact_alpha > 4 and alpha_vis > 0.04:
            cc.blit_rgba(canvas, self.card_shadow_surf, self.card_shadow_surf.get_rect(center=(sh_cx, sh_cy)), int(contact_alpha * alpha_vis), ("card_shadow",))

        cool_t = 1.0 if p >= 0.865 else (smoothstep(clamp((p - 0.695) / 0.050, 0.0, 1.0)) if p >= 0.695 else 0.0)
        n_erode = len(self.card_hold_eroded)
        if card_dis > 0.02:
            stage_pos = clamp(card_dis * (n_erode - 1), 0.0, float(n_erode - 1))
            erode_s0 = int(stage_pos)
            erode_s1 = min(n_erode - 1, erode_s0 + 1)
            erode_frac = stage_pos - erode_s0
        else:
            erode_s0 = erode_s1 = -1
            erode_frac = 0.0

        if is_seated:
            if cool_t < 0.99 and erode_s0 < 0:
                cc.blit_rgba(canvas, self.card_seated_active, self.card_seated_active.get_rect(center=(int(cx), int(cy))), int(255 * alpha_vis * (1.0 - cool_t)), ("card_seated", "act"))
            if cool_t > 0.01:
                if erode_s0 >= 0:
                    base_a = 255.0 * (1.0 - 0.45 * card_dis)
                    rect_e = self.card_hold_eroded[erode_s1].get_rect(center=(int(cx), int(cy)))
                    cc.blit_rgba(canvas, self.card_hold_eroded[erode_s1], rect_e, int(base_a), ("card_seated_eroded", erode_s1))
                    if erode_s1 > erode_s0 and erode_frac < 0.98:
                        cc.blit_rgba(canvas, self.card_hold_eroded[erode_s0], rect_e, int(base_a * (1.0 - erode_frac)), ("card_seated_eroded", erode_s0))
                else:
                    cc.blit_rgba(canvas, self.card_seated_hold, self.card_seated_hold.get_rect(center=(int(cx), int(cy))), int(255 * alpha_vis * cool_t), ("card_seated", "hld"))
        else:
            tw, th = max(10, int(self.card_w * flutter_x * unfold_scale)), max(12, int(self.card_h * unfold_scale))
            if cool_t < 0.99:
                s_draw = self._get_cached_falling_sheet("act", self.card_active, tw, th, rot_deg)
                blit_rgba_alpha(canvas, s_draw, s_draw.get_rect(center=(int(cx), int(cy))), int(255 * alpha_vis * (1.0 - cool_t)))
            if cool_t > 0.01:
                s_draw = self._get_cached_falling_sheet("hld", self.card_hold, tw, th, rot_deg)
                blit_rgba_alpha(canvas, s_draw, s_draw.get_rect(center=(int(cx), int(cy))), int(255 * alpha_vis * cool_t))

        if is_seated or cy > land_y - self.card_h * 0.25:
            self.grid.blit_cells_list(canvas, snow_mist.burial_card)

        if card_dis > 0.02:
            grid = self.grid
            half_ch = self.card_dissolve_half_h
            inv_span_h = 1.0 / max(1.0, 2.0 * half_ch)
            for lx, ly, vx_d, vy_d, col_d, ch_d in self.card_dissolve_dots:
                emit_t = clamp((ly + half_ch) * inv_span_h * 0.65, 0.0, 0.65)
                age_d = (card_dis - emit_t) / max(0.05, 1.0 - emit_t)
                if 0.0 < age_d < 1.0:
                    fade_d = 1.0 - smoothstep(age_d)
                    px_d = cx + lx * cos_la + ly * sin_la + (vx_d + 30.0) * age_d
                    py_d = cy - lx * sin_la + ly * cos_la + vy_d * age_d
                    r, c = int((py_d - grid.oy) * grid.inv_ch), int((px_d - grid.ox) * grid.inv_cw)
                    if self.m.min_row <= r <= self.m.max_row and 0 <= c < grid.cols:
                        grid.set_cell(r, c, ch_d, scale_color(col_d, fade_d), 420.0)
                    if fade_d > 0.35:
                        emissive.circle(scale_color(col_d, fade_d * 0.42), (px_d, py_d), 2.6)

        dim_a = int(255 * clamp(alpha_vis * (1.0 - smoothstep(clamp(card_dis / 0.72, 0.0, 1.0))), 0.0, 1.0))
        if dim_a > 12:
            em_pos = (int(cx * emissive.scale), int(cy * emissive.scale))
            if is_seated:
                dim_q = min(255, ((dim_a + 8) // 16) * 16)
                if dim_q != self._last_em_dim_seated_q or self._last_em_dim_seated_surf is None:
                    self._last_em_dim_seated_q = dim_q
                    self._last_em_dim_seated_surf = to_alpha_surf(apply_rgba_alpha(self.card_em_dim_seated, dim_q))
                emissive.surf.blit(self._last_em_dim_seated_surf, self._last_em_dim_seated_surf.get_rect(center=em_pos))
            else:
                dim_surf = self._get_cached_falling_em_dim(rot_deg, flutter_x, unfold_scale, dim_a)
                emissive.surf.blit(dim_surf, dim_surf.get_rect(center=em_pos))

        if is_seated and tl["mode"] == "HOLD" and alpha_vis > 0.05:
            u_h, hb = max(0.0, tl["f_wave_u"]), max(0.0, f_breath)
            emissive.circle(scale_color((224, 38, 68), (0.05 + 0.05 * hb) * alpha_vis), (cx, cy + self.card_h * 0.14), self.card_w * 0.18 + 8.0 * hb)
            emissive.circle(scale_color((245, 96, 120), (0.04 + 0.04 * hb) * alpha_vis), (cx, cy + self.card_h * 0.14), self.card_w * 0.08 + 4.0 * hb)
            ring_ph = (u_h * 3.0) % 1.0
            ring_a = (1.0 - smoothstep(ring_ph)) * 0.14 * alpha_vis
            if ring_a > 0.02:
                rw, rh = int(lerp(self.card_w * 0.48, self.card_w * 1.15, ring_ph)), int(lerp(self.card_h * 0.14, self.card_h * 0.30, ring_ph))
                s_em = emissive.scale
                ring_rect = pygame.Rect(int((cx - rw) * s_em), int((cy + self.card_rot_hh * 0.88 - rh * 0.5) * s_em), max(4, int(rw * 2.0 * s_em)), max(4, int(rh * s_em)))
                pygame.draw.ellipse(emissive.surf, scale_color((235, 54, 84), ring_a), ring_rect, max(1, int(round(1.6 * s_em))))

        em_val = int(255 * clamp((0.24 + 0.08 * max(0.0, f_breath)) * alpha_vis, 0.0, 1.0))
        if em_val > 14:
            if is_seated:
                em_q = min(255, ((em_val + 2) // 4) * 4)
                if em_q != self._last_em_seated_q or self._last_em_seated_surf is None:
                    self._last_em_seated_q = em_q
                    self._last_em_seated_surf = scale_rgb_brightness(self.card_emissive_seated, em_q)
                emissive.blit_centered(self._last_em_seated_surf, (cx, cy), add=True)
            else:
                emissive.blit_centered(self._get_cached_falling_emissive(rot_deg, unfold_scale, em_val), (cx, cy), add=True)

        core_dis_fade = 1.0 - smoothstep(clamp((card_dis - 0.12) / 0.60, 0.0, 1.0))
        if flutter_x > 0.85 and core_dis_fade > 0.02:
            a_core = int(255 * smoothstep((flutter_x - 0.85) / 0.15) * ((0.84 + 0.16 * f_breath) if f_breath >= 0.0 else 1.0) * core_dis_fade)
            if a_core > 5:
                if is_seated:
                    if erode_s0 >= 0:
                        core1 = self.card_core_eroded[erode_s1]
                        return (erode_s0, erode_s1, erode_frac), core1.get_rect(center=(int(cx), int(cy))).topleft, a_core, True
                    core = self.card_seated_core
                    return core, core.get_rect(center=(int(cx), int(cy))).topleft, a_core, True
                tw, th = max(10, int(self.card_w * flutter_x * unfold_scale)), max(12, int(self.card_h * unfold_scale))
                core = self._get_cached_falling_sheet("core", self.card_core, tw, th, rot_deg)
                return core, core.get_rect(center=(int(cx), int(cy))).topleft, a_core, False
        return None

    def blit_card_core(self, canvas: pygame.Surface, card_core) -> None:
        core_data, topleft, alpha_255, is_seated = card_core
        if is_seated and isinstance(core_data, tuple):
            s0, s1, frac = core_data
            self._card_alpha_cache.blit_rgba(canvas, self.card_core_eroded[s1], topleft, alpha_255, ("card_seated_core", s1))
            if s1 > s0 and frac < 0.98:
                self._card_alpha_cache.blit_rgba(canvas, self.card_core_eroded[s0], topleft, int(alpha_255 * (1.0 - frac)), ("card_seated_core", s0))
        elif is_seated:
            self._card_alpha_cache.blit_rgba(canvas, core_data, topleft, alpha_255, ("card_seated_core", -1))
        else:
            blit_rgba_alpha(canvas, core_data, topleft, alpha_255)


# ==============================================================================
# Full-Height Night Sky Stars, 3-Layer Calm Snow, Spindrift, Bokeh & Formulas
# ==============================================================================
class SkyAtmosphereSystem:
    def __init__(self, metrics: SceneMetrics, grid: MicroGrid, fonts: FontManager) -> None:
        self.m, self.grid = metrics, grid
        rng = random.Random(9012)
        self.y_min, self.y_max = -20.0, float(LOGICAL_H + 20)
        self.y_span = self.y_max - self.y_min
        self.x_min, self.x_span = -80.0, float(LOGICAL_W + 160)
        self._sky_alpha_cache = AlphaSurfaceCache(max_entries=1024, quant_step=8)
        self._max_formula_rot_cache = 360
        self._formula_rot_cache: OrderedDict[tuple[int, int], pygame.Surface] = OrderedDict()
        self._last_cool_aq, self._last_cool_surf = -1, None
        self._last_hearth_aq, self._last_hearth_surf = -1, None

        n_lut = 512
        weights = [1.0 + 0.95 * math.exp(-(((((i / float(n_lut)) - 0.845 + 0.5) % 1.0) - 0.5) / 0.085) ** 2) for i in range(n_lut)]
        total_w = sum(weights)
        self._formula_cdf, acc = [0.0], 0.0
        for w in weights:
            acc += w / total_w
            self._formula_cdf.append(acc)
        self._formula_cdf[-1] = 1.0

        f_star_sm, f_star_md = fonts.get(9), fonts.get(12)
        self._star_glyph_surfs: dict[tuple[str, tuple[int, int, int]], pygame.Surface] = {}
        star_palette = ((255, 224, 130), (246, 206, 118), (255, 238, 185), (250, 198, 102))
        self._star_halo_lg = {col: build_soft_feather_vignette(18, 18, col, 64) for col in star_palette}
        self._star_halo_sm = {col: build_soft_feather_vignette(10, 10, col, 44) for col in star_palette}
        self.stars = []
        for i in range(176):
            sx = rng.randint(18, LOGICAL_W - 18)
            sy = rng.randint(24, 960) if (i < 110) else rng.randint(960, 1760)
            if abs(sx - self.m.star_x) < 115 and (self.m.star_y - 55.0) < sy < (self.m.star_y + 480.0):
                sx = rng.choice((rng.randint(24, 400), rng.randint(680, LOGICAL_W - 24)))
            col = rng.choice(star_palette)
            ch_st = ("+" if (i % 4 == 0) else ".") if i < 58 else None
            if ch_st is not None and (ch_st, col) not in self._star_glyph_surfs:
                self._star_glyph_surfs[(ch_st, col)] = to_alpha_surf((f_star_md if ch_st == "+" else f_star_sm).render(ch_st, True, col))
            self.stars.append((sx, sy, 1 if rng.random() < 0.82 else 2, rng.uniform(0.0, math.tau), rng.choice((1, 2)), col, ch_st))

        f_flake_hi, f_flake_md, f_flake_sm = fonts.get(11), fonts.get(9), fonts.get(8)
        self._flake_surfs, self._flake_warm_surfs, self.flakes = {}, {}, []
        for idx in range(260):
            layer = idx % 3
            if layer == 0:
                radius, cycles, wind_gain, sway_amp, shade = 1, 1, 0.45, rng.uniform(8.0, 11.0), rng.choice((96, 116, 134))
            elif layer == 1:
                radius, cycles, wind_gain, sway_amp, shade = 2, 2, 0.65, rng.uniform(10.0, 13.0), rng.choice((138, 158, 178))
            else:
                radius, cycles, wind_gain, sway_amp, shade = rng.choice((2, 2, 3)), 3, 0.85, rng.uniform(12.0, 16.0), rng.choice((172, 192, 212))
            col = (shade, min(255, shade + 14), min(255, shade + 30))
            ch_fl, warm_key = None, None
            if radius >= 2 and (idx % 2 == 0):
                ch_fl = "*" if radius == 3 else rng.choice(("+", ".", "*"))
                f_obj = f_flake_hi if radius == 3 else f_flake_md
                if (ch_fl, radius, col) not in self._flake_surfs:
                    self._flake_surfs[(ch_fl, radius, col)] = to_alpha_surf(f_obj.render(ch_fl, True, col))
                warm_key = (ch_fl, radius, scale_color((226, 238, 252), clamp(shade / 192.0, 0.78, 1.08)))
                if warm_key not in self._flake_warm_surfs:
                    self._flake_warm_surfs[warm_key] = to_alpha_surf(f_obj.render(ch_fl, True, warm_key[2]))
            elif radius == 1 and (idx % 2 == 0):
                ch_fl = "."
                if (ch_fl, radius, col) not in self._flake_surfs:
                    self._flake_surfs[(ch_fl, radius, col)] = to_alpha_surf(f_flake_sm.render(ch_fl, True, col))
            self.flakes.append((rng.uniform(0.0, self.x_span), rng.uniform(0.0, self.y_span), cycles, 1, wind_gain, radius, sway_amp, rng.uniform(0.0, math.tau), 1, col, ch_fl, warm_key))

        f_wind = fonts.get(10)
        patterns = ("~-~", "- -.", "~~", "-~", ".-~", "- -")
        self._spindrift_surfs = [to_alpha_surf(f_wind.render(pat, True, (168, 198, 232))) for pat in patterns]
        self.spindrift = [(i % len(patterns), rng.uniform(0.0, self.x_span), rng.uniform(1180.0, 1890.0), 1, rng.uniform(0.0, math.tau), rng.randint(40, 82)) for i in range(28)]

        self.dust_bokeh = [
            (build_soft_feather_vignette(rad * 2, rad * 2, (250, 212, 132) if (i % 2 == 0) else (244, 196, 118), rng.randint(16, 28)), rng.uniform(0.0, self.x_span), rng.uniform(1180.0, 1880.0), rng.uniform(8.0, 16.0), rng.uniform(0.0, math.tau), 1)
            for i in range(16) for rad in (rng.randint(8, 18),)
        ]

        self.formula_y_min = self.m.star_y + 50.0
        self.formula_y_max = self.m.floor_y - 165.0
        self.formula_y_span = self.formula_y_max - self.formula_y_min
        self.formulas = []
        f_form = fonts.get(21)
        n_per_side = (len(BG_FORMULAS) + 1) // 2
        for i, txt in enumerate(BG_FORMULAS):
            side_idx, slot_idx, c_idx = i % 2, i // 2, i % 3
            s_col = (242, 214, 148) if c_idx == 0 else ((168, 212, 250) if c_idx == 1 else (212, 206, 240))
            x0_f = rng.uniform(76.0, 126.0) if side_idx == 0 else rng.uniform(954.0, 1004.0)
            y_off = (((slot_idx + (0.5 if side_idx == 1 else 0.0)) / float(n_per_side)) * self.formula_y_span + rng.uniform(-10.0, 10.0)) % self.formula_y_span
            self.formulas.append((to_alpha_surf(f_form.render(txt, True, s_col)), x0_f, y_off, 1, 0, rng.uniform(0.20, 0.30), rng.uniform(6.0, 12.0), 1, rng.uniform(-3.0, 3.0), rng.uniform(0.0, math.tau), rng.randint(128, 182), rng.choice((1, 2))))

    def _eval_formula_time(self, p: float) -> float:
        pos = (p % 1.0) * (len(self._formula_cdf) - 1)
        idx = int(pos)
        return 1.0 if idx >= len(self._formula_cdf) - 1 else lerp(self._formula_cdf[idx], self._formula_cdf[idx + 1], pos - idx)

    def _get_rotated_formula(self, fi: int, raw_s: pygame.Surface, ang_q: int) -> pygame.Surface:
        ck = (fi, ang_q)
        hit = self._formula_rot_cache.get(ck)
        if hit is not None:
            self._formula_rot_cache.move_to_end(ck)
            return hit
        if len(self._formula_rot_cache) >= self._max_formula_rot_cache:
            self._formula_rot_cache.popitem(last=False)
        out = raw_s if ang_q == 0 else to_alpha_surf(pygame.transform.rotozoom(ensure_srcalpha(raw_s), float(ang_q), 1.0))
        self._formula_rot_cache[ck] = out
        return out

    def draw_star_glow(self, emissive: EmissiveBuffer, p: float) -> None:
        for sx, sy, _, phase, freq, col, ch_st in self.stars:
            if ch_st != "+":
                continue
            emissive.circle(scale_color(col, (0.58 + 0.42 * (0.5 + 0.5 * math.sin(math.tau * freq * p + phase))) * 0.34), (sx, sy), 3.6)

    def draw_canvas_sky(self, canvas: pygame.Surface, hearth_surf, bokeh_list, cool_overlay, p: float, tl: dict, sleigh=None) -> None:
        warmth, f_dim, pre_dis, ac = tl["warmth"], tl["formula_dim"], tl["pre_dissolve"], self._sky_alpha_cache

        if warmth > 0.02:
            hq = ac.quantize(int(255 * warmth))
            if hq > 2:
                if hq >= 253:
                    canvas.blit(hearth_surf, hearth_surf.get_rect(center=(LOGICAL_W // 2, 1547)))
                else:
                    if hq != self._last_hearth_aq or self._last_hearth_surf is None:
                        self._last_hearth_aq, self._last_hearth_surf = hq, apply_rgba_alpha(hearth_surf, hq)
                    canvas.blit(self._last_hearth_surf, self._last_hearth_surf.get_rect(center=(LOGICAL_W // 2, 1547)))
            for bi, (bsurf, bx, by, bph, bfreq) in enumerate(bokeh_list):
                ac.blit_rgba(canvas, bsurf, bsurf.get_rect(center=(bx, by)), int(255 * warmth * (0.55 + 0.45 * (0.5 + 0.5 * math.sin(math.tau * bfreq * p + bph)))), ("bokeh", bi))
        if warmth < 0.99:
            cool_aq = ac.quantize(int(255 * (1.0 - warmth) * 0.85))
            if cool_aq > 2:
                if cool_aq >= 253:
                    canvas.blit(cool_overlay, (0, 0))
                else:
                    if cool_aq != self._last_cool_aq or self._last_cool_surf is None:
                        self._last_cool_aq, self._last_cool_surf = cool_aq, apply_rgba_alpha(cool_overlay, cool_aq)
                    canvas.blit(self._last_cool_surf, (0, 0))

        if warmth > 0.08:
            for di, (dsurf, x_d0, y_d0, amp_y, dph, dfreq) in enumerate(self.dust_bokeh):
                gdx_d, _ = eval_periodic_wind_gust(p, clamp((y_d0 - self.y_min) / self.y_span, 0.0, 1.0))
                dx = self.x_min + ((x_d0 + dfreq * self.x_span * p + gdx_d * 0.45) % self.x_span)
                dy = y_d0 + amp_y * math.sin(math.tau * dfreq * p + dph)
                if self.y_min <= dy <= self.y_max and -20 <= dx <= LOGICAL_W + 20:
                    ac.blit_rgba(canvas, dsurf, dsurf.get_rect(center=(int(dx), int(dy))), int(255 * warmth * (0.45 + 0.55 * (0.5 + 0.5 * math.sin(math.tau * (dfreq + 1) * p + dph)))), ("dust_b", di))

        for i, (sx, sy, sr, phase, freq, col, ch_st) in enumerate(self.stars):
            tw = 0.58 + 0.42 * (0.5 + 0.5 * math.sin(math.tau * freq * p + phase))
            if ch_st == "+":
                halo, gs = self._star_halo_lg[col], self._star_glyph_surfs[(ch_st, col)]
                ac.blit_rgba(canvas, halo, halo.get_rect(center=(sx, sy)), int(225 * tw), ("star_h_lg", col))
                ac.blit_rgba(canvas, gs, gs.get_rect(center=(sx, sy)), int(242 * tw), ("star", i))
                if tw > 0.74:
                    pygame.draw.circle(canvas, (255, 248, 218), (sx, sy), 1)
            elif ch_st == ".":
                halo, gs = self._star_halo_sm[col], self._star_glyph_surfs[(ch_st, col)]
                ac.blit_rgba(canvas, halo, halo.get_rect(center=(sx, sy)), int(190 * tw), ("star_h_sm", col))
                ac.blit_rgba(canvas, gs, gs.get_rect(center=(sx, sy)), int(230 * tw), ("star", i))
            else:
                pygame.draw.circle(canvas, scale_color(col, tw), (sx, sy), sr)

        sleigh_st = sleigh.get_state(p) if sleigh is not None else None
        callout_info = sleigh._eval_santa_callout(p) if sleigh is not None else None
        f_time = self._eval_formula_time(p)
        y_f_min, y_f_max, y_f_span = self.formula_y_min, self.formula_y_max, self.formula_y_span
        pre_shimmer = 1.0 + 0.22 * pre_dis
        horiz_clear = self.m.max_r_px * 0.83
        if p < 0.650:
            card_occ = 0.0
        elif p < 0.865:
            card_occ = smoothstep((p - 0.650) / 0.030)
        else:
            card_occ = 1.0 - smoothstep(clamp((p - 0.865) / 0.095, 0.0, 1.0))

        for fi, (raw_s, x0_f, y_off, fall_cycles, wx_cycles, wind_gain, sway_amp, sway_freq, base_ang, phase, base_a, freq) in enumerate(self.formulas):
            y_cur = y_f_min + ((y_off + fall_cycles * y_f_span * f_time + 8.0 * math.sin(math.tau * p + phase)) % y_f_span)
            gust_dx, vx_norm = eval_periodic_wind_gust(p, (y_cur - y_f_min) / y_f_span)
            x_cur = (x0_f + gust_dx * wind_gain + sway_amp * math.sin(math.tau * sway_freq * p + phase)) if wx_cycles == 0 else (self.x_min + ((x0_f + wx_cycles * self.x_span * p + gust_dx * wind_gain + sway_amp * math.sin(math.tau * sway_freq * p + phase)) % self.x_span))
            if not (-20.0 <= x_cur <= LOGICAL_W + 20.0):
                continue
            ang_q = int(round(clamp(base_ang - vx_norm * 4.2 + 1.5 * math.sin(math.tau * sway_freq * p + phase), -6.5, 6.5)))
            rot_s = self._get_rotated_formula(fi, raw_s, ang_q)
            half_h = rot_s.get_height() * 0.5
            if y_cur - half_h <= y_f_min - 8.0:
                continue

            edge_f = (
                smoothstep(clamp((y_cur - half_h - y_f_min) / 84.0, 0.0, 1.0))
                * smoothstep(clamp((y_f_max - y_cur) / 100.0, 0.0, 1.0))
                * smoothstep(clamp((x_cur + 12.0) / 84.0, 0.0, 1.0))
                * smoothstep(clamp((LOGICAL_W + 12.0 - x_cur) / 84.0, 0.0, 1.0))
                * lerp(0.16, 1.0, smoothstep(clamp((abs(x_cur - self.m.cx_px) - horiz_clear) / 135.0, 0.0, 1.0)))
                * smoothstep(clamp((math.hypot((x_cur - self.m.star_x) / 195.0, (y_cur - self.m.star_y) / 120.0) - 0.65) / 0.65, 0.0, 1.0))
            )
            # Proximity fade around foreground props (books, cup+steam) and landed exam card
            d_books = math.hypot((x_cur - self.m.books_x) / 125.0, (y_cur - (self.m.books_y - 20.0)) / 95.0)
            if d_books < 1.35:
                edge_f *= smoothstep(clamp((d_books - 0.72) / 0.63, 0.0, 1.0))
            d_cup = math.hypot((x_cur - self.m.cup_x) / 115.0, (y_cur - (self.m.cup_y - 80.0)) / 145.0)
            if d_cup < 1.35:
                edge_f *= smoothstep(clamp((d_cup - 0.72) / 0.63, 0.0, 1.0))
            if card_occ > 0.01:
                d_card_f = math.hypot((x_cur - self.m.land_x) / (self.m.card_rot_hw + 85.0), (y_cur - self.m.land_y) / (self.m.card_rot_hh + 55.0))
                if d_card_f < 1.30:
                    edge_f *= lerp(1.0, smoothstep(clamp((d_card_f - 0.70) / 0.60, 0.0, 1.0)), card_occ)

            if sleigh_st is not None and not sleigh_st["is_behind"]:
                d_sl = math.hypot((x_cur - sleigh_st["x"]) / (220.0 * sleigh_st["scale"] * 0.72), (y_cur - sleigh_st["y"]) / 130.0)
                if d_sl < 1.35:
                    edge_f *= lerp(0.28, 1.0, smoothstep(clamp((d_sl - 0.65) / 0.70, 0.0, 1.0)))
            if callout_info is not None:
                _, _, ccx, ccy, cenv, _, _, chw, chh = callout_info
                d_cl = max(abs(x_cur - ccx) / max(1.0, chw + 72.0), abs(y_cur - ccy) / max(1.0, chh + 44.0))
                if d_cl < 1.25:
                    edge_f *= lerp(1.0, lerp(0.22, 1.0, smoothstep(clamp((d_cl - 0.70) / 0.55, 0.0, 1.0))), cenv)

            a = int(min(235.0, base_a * (0.78 + 0.22 * (0.5 + 0.5 * math.sin(math.tau * freq * p + phase))) * edge_f * f_dim * pre_shimmer))
            if a > 3:
                ac.blit_rgba(canvas, rot_s, rot_s.get_rect(center=(int(x_cur), int(y_cur))), a, ("form", fi, ang_q))

        flake_warm_gain = warmth * clamp((tl["dim_other"] - 0.24) / 0.76, 0.0, 1.0) * 0.34
        x_warm_lo = self.m.cx_px - (self.m.max_r_px + 46.0)
        x_warm_hi = self.m.cx_px + (self.m.max_r_px + 46.0)
        for x0, y0, cycles, wx_cycles, wind_gain, rad, sway_amp, phase, sway_f, col, ch_fl, warm_key in self.flakes:
            y = self.y_min + ((y0 + cycles * self.y_span * p + 10.0 * math.sin(math.tau * p + phase)) % self.y_span)
            gust_dx, _ = eval_periodic_wind_gust(p, (y - self.y_min) / self.y_span)
            x = self.x_min + ((x0 + wx_cycles * self.x_span * p + gust_dx * wind_gain + sway_amp * math.sin(math.tau * sway_f * p + phase)) % self.x_span)
            if not (-12.0 <= x < LOGICAL_W + 12.0 and -12.0 <= y < LOGICAL_H + 12.0):
                continue
            if ch_fl is not None:
                canvas.blit(self._flake_surfs[(ch_fl, rad, col)], self._flake_surfs[(ch_fl, rad, col)].get_rect(center=(int(x), int(y))))
                if warm_key is not None and x_warm_lo < x < x_warm_hi and y > self.m.star_y:
                    w_alpha = int(255 * smoothstep(clamp((x - x_warm_lo) / 80.0, 0.0, 1.0)) * smoothstep(clamp((x_warm_hi - x) / 80.0, 0.0, 1.0)) * flake_warm_gain)
                    if w_alpha > 12:
                        ac.blit_rgba(canvas, self._flake_warm_surfs[warm_key], self._flake_warm_surfs[warm_key].get_rect(center=(int(x), int(y))), w_alpha, ("flake_w", warm_key))
            else:
                pygame.draw.circle(canvas, col, (int(x), int(y)), rad)

        for pi, x0, y0, wx_cycles, ph, max_a in self.spindrift:
            gust_dx, vx_norm = eval_periodic_wind_gust(p, clamp((y0 - self.y_min) / self.y_span, 0.0, 1.0))
            x = self.x_min + ((x0 + wx_cycles * self.x_span * p + gust_dx * 0.55) % self.x_span)
            y = y0 + 6.0 * math.sin(math.tau * wx_cycles * p + ph) + 3.0 * vx_norm
            if -30 <= x <= LOGICAL_W + 30 and self.y_min <= y <= self.y_max:
                sa = int(max_a * (0.56 + 0.44 * (0.5 + 0.5 * math.sin(math.tau * wx_cycles * p + ph))) * (0.78 + 0.22 * clamp(abs(vx_norm), 0.0, 1.0)))
                if sa > 6:
                    ac.blit_rgba(canvas, self._spindrift_surfs[pi], self._spindrift_surfs[pi].get_rect(center=(int(x), int(y))), sa, ("spindrift", pi))


# ==============================================================================
# Optional Center Crosshair & 48px Outer Aesthetic Margin Guide
# ==============================================================================
def draw_safe_zone_guide(canvas: pygame.Surface, fonts: FontManager) -> None:
    ov = to_alpha_surf(pygame.Surface((LOGICAL_W, LOGICAL_H), _SRCALPHA))
    margin = 48
    cx, cy = LOGICAL_W // 2, LOGICAL_H // 2
    pygame.draw.rect(ov, (96, 220, 255, 118), pygame.Rect(margin, margin, LOGICAL_W - margin * 2, LOGICAL_H - margin * 2), 1)
    pygame.draw.line(ov, (96, 220, 255, 72), (cx, margin), (cx, LOGICAL_H - margin), 1)
    pygame.draw.line(ov, (96, 220, 255, 72), (margin, cy), (LOGICAL_W - margin, cy), 1)
    pygame.draw.line(ov, (255, 224, 130, 196), (cx - 24, cy), (cx + 24, cy), 2)
    pygame.draw.line(ov, (255, 224, 130, 196), (cx, cy - 24), (cx, cy + 24), 2)
    canvas.blit(ov, (0, 0))
    f_g = fonts.get(14)
    canvas.blit(render_outlined_text(f_g, f"FULL-BLEED {LOGICAL_W}x{LOGICAL_H} | MARGIN {margin}px", (96, 220, 255)), (margin + 8, margin + 6))


# ==============================================================================
# Unified Deterministic Scene Renderer
# ==============================================================================
class SceneRenderer:
    def __init__(self, options: RenderOptions | None = None, fonts: FontManager | None = None) -> None:
        self.options = options if options is not None else RenderOptions()
        self.fonts = fonts if fonts is not None else FontManager()
        self.bg_surf = build_background_surface()
        self.hearth_surf, self.bokeh_list, self.cool_overlay = build_warm_cool_atmosphere_layers()
        self.emissive = EmissiveBuffer(LOGICAL_W, LOGICAL_H, EMISSIVE_SCALE)
        self.grid = MicroGrid(self.fonts.get(MICRO_FONT_SIZE))
        self.metrics = SceneMetrics(self.grid)
        self.sky = SkyAtmosphereSystem(self.metrics, self.grid, self.fonts)
        self.snow_mist = SnowDriftsMistAndProps(self.metrics, self.grid, self.fonts)
        self.tree = PineTree3D(self.metrics, self.grid, self.fonts)
        self.star_cells = build_star_micro_cells(self.metrics, self.grid)
        self.sleigh = HighDensitySleighSystem(self.metrics, self.grid, self.fonts)
        self.core_layer = to_alpha_surf(pygame.Surface((LOGICAL_W, LOGICAL_H), _SRCALPHA))
        self._core_alpha_cache = AlphaSurfaceCache(max_entries=1024, quant_step=8)
        self.canvas = safe_convert(pygame.Surface((LOGICAL_W, LOGICAL_H)))

    def render_frame(self, p: float) -> pygame.Surface:
        p = p % 1.0
        opts, canvas, emissive, grid, metrics = self.options, self.canvas, self.emissive, self.grid, self.metrics
        sky, snow_mist, tree, sleigh, core_layer = self.sky, self.snow_mist, self.tree, self.sleigh, self.core_layer

        tl = get_tree_timeline(p)
        canvas.blit(self.bg_surf, (0, 0))
        sky.draw_canvas_sky(canvas, self.hearth_surf, self.bokeh_list, self.cool_overlay, p, tl, sleigh=sleigh)

        emissive.clear()
        grid.clear()

        sleigh.draw_behind_to_canvas(canvas, emissive, p)
        sleigh.draw_stardust_tokens(canvas, emissive, p, behind_layer=True, draw_glow=True, glow_only=False)
        tree.draw_underpaint(canvas, p, tl, show_underpaint=opts.show_underpaint)

        sky.draw_star_glow(emissive, p)
        snow_mist.draw_micro_snow_and_mist(emissive, p, tl)
        sleigh.draw_stardust_micro(emissive, p, behind_layer=True)
        tree.draw_micro_layer(emissive, p, tl)
        draw_star_and_flare(grid, emissive, self.star_cells, metrics, p, tl["star_vis"], tl["warmth"])
        sleigh.draw_stardust_micro(emissive, p, behind_layer=False)

        grid.flush_to_canvas(canvas, metrics.min_row, metrics.max_row)
        orn_cores = tree.draw_ornaments_and_collect_cores(canvas, emissive, p, tl)

        core_cache = self._core_alpha_cache
        front_cut_mask = sleigh.get_front_cut_mask(p)
        if front_cut_mask is None:
            for sp_c, rect_c, alpha_255, core_key in orn_cores:
                core_cache.blit_rgba(canvas, sp_c, rect_c, alpha_255, core_key)
        else:
            cut_mask, sil_rect = front_cut_mask
            core_layer.fill((0, 0, 0, 0))
            for sp_c, rect_c, alpha_255, core_key in orn_cores:
                core_cache.blit_rgba(core_layer, sp_c, rect_c, alpha_255, core_key)
            core_layer.blit(ensure_srcalpha(cut_mask), sil_rect, special_flags=pygame.BLEND_RGBA_SUB)
            canvas.blit(core_layer, (0, 0))

        snow_mist.draw_foreground_props(canvas, emissive, p, tl, show_base_props=opts.show_base_props)
        card_core = sleigh.draw_falling_exam_card(canvas, emissive, snow_mist, p, tl)

        front_sleigh_mask = sleigh.draw_front_to_canvas(canvas, emissive, p)
        if card_core is not None:
            if front_sleigh_mask is None:
                sleigh.blit_card_core(canvas, card_core)
            else:
                cut_mask, sil_rect = front_sleigh_mask
                core_layer.fill((0, 0, 0, 0))
                sleigh.blit_card_core(core_layer, card_core)
                core_layer.blit(ensure_srcalpha(cut_mask), sil_rect, special_flags=pygame.BLEND_RGBA_SUB)
                canvas.blit(core_layer, (0, 0))

        sleigh.draw_stardust_tokens(canvas, emissive, p, behind_layer=False, draw_glow=True, glow_only=True)
        sleigh.draw_santa_callout_glow(emissive, p)

        emissive.apply_bloom_to(canvas, tl["warmth"])
        sleigh.draw_stardust_tokens(canvas, emissive, p, behind_layer=False, draw_glow=False, glow_only=False)
        sleigh.draw_santa_callouts(canvas, p)
        if opts.show_safe_zone_guide:
            draw_safe_zone_guide(canvas, self.fonts)
        return canvas


# ==============================================================================
# SDL Environment Guard, Optional Video Export (FFmpeg), Snapshot QA & Preview
# ==============================================================================
def _configure_sdl_env(headless: bool) -> bool:
    """Configure SDL env vars safely. Returns True if SDL_RENDER_DRIVER='metal' was auto-set."""
    if headless:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        return False
    video_drv = os.environ.get("SDL_VIDEODRIVER", "").strip().lower()
    if video_drv == "dummy" or video_drv in ("offscreen", "x11"):
        return False
    if platform.system() != "Darwin":
        return False
    if "SDL_RENDER_DRIVER" in os.environ:
        return False
    # Skip forcing Metal in remote/non-GUI SSH sessions where Metal devices may be unavailable.
    if os.environ.get("SSH_TTY") or os.environ.get("SSH_CONNECTION"):
        return False
    mac_ver = platform.mac_ver()[0]
    if mac_ver:
        parts = mac_ver.split(".")
        try:
            major = int(parts[0])
            minor = int(parts[1]) if len(parts) > 1 else 0
            if (major, minor) < (10, 15):
                return False
        except ValueError:
            pass
    os.environ["SDL_RENDER_DRIVER"] = "metal"
    return True


def _init_display_surface(headless: bool, requested_scale: float, auto_metal_set: bool) -> tuple[int, int]:
    """Initialize SDL display surface with safe fallback on vsync/DOUBLEBUF/Metal conflicts."""
    if headless:
        try:
            pygame.display.set_mode((16, 16))
        except pygame.error as exc:
            raise RuntimeError(f"Failed to initialize headless display surface: {exc}") from exc
        return LOGICAL_W, LOGICAL_H

    win_w, win_h = compute_preview_size(requested_scale)
    flags = (pygame.NOFRAME if USE_BORDERLESS else 0) | pygame.DOUBLEBUF
    basic_flags = pygame.NOFRAME if USE_BORDERLESS else 0

    def _try_set_mode() -> None:
        try:
            pygame.display.set_mode((win_w, win_h), flags, vsync=1 if USE_VSYNC else 0)
            return
        except pygame.error:
            pass
        try:
            pygame.display.set_mode((win_w, win_h), flags)
            return
        except pygame.error:
            pass
        pygame.display.set_mode((win_w, win_h), basic_flags)

    try:
        _try_set_mode()
    except pygame.error:
        if auto_metal_set:
            print("[SDL] WARN: Metal driver conflict detected; retrying with default SDL render driver.", file=sys.stderr, flush=True)
            os.environ.pop("SDL_RENDER_DRIVER", None)
            try:
                pygame.display.quit()
                pygame.display.init()
            except pygame.error:
                pass
            _try_set_mode()
        else:
            raise

    pygame.display.set_caption("EE Christmas Tree v7.3 (Space/R/G/U/Esc)")
    return win_w, win_h


def _find_ffmpeg() -> str | None:
    """Lazy cross-platform ffmpeg lookup; returns None cleanly if not installed."""
    found = shutil.which("ffmpeg")
    if found:
        return found

    candidates: list[str] = []
    sys_name = platform.system()
    if sys_name == "Darwin":
        candidates.extend(["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"])
    elif sys_name == "Windows":
        local_app = os.environ.get("LOCALAPPDATA", "")
        prog_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        prog_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        user_prof = os.environ.get("USERPROFILE", "")
        candidates.extend([
            r"C:\ffmpeg\bin\ffmpeg.exe",
            os.path.join(prog_files, "ffmpeg", "bin", "ffmpeg.exe"),
            os.path.join(prog_files_x86, "ffmpeg", "bin", "ffmpeg.exe"),
            r"C:\ProgramData\chocolatey\bin\ffmpeg.exe",
        ])
        if local_app:
            candidates.append(os.path.join(local_app, "Microsoft", "WinGet", "Links", "ffmpeg.exe"))
        if user_prof:
            candidates.append(os.path.join(user_prof, "scoop", "shims", "ffmpeg.exe"))
        if local_app:
            winget_pkgs = os.path.join(local_app, "Microsoft", "WinGet", "Packages")
            if os.path.isdir(winget_pkgs):
                try:
                    for entry in os.listdir(winget_pkgs):
                        if "ffmpeg" in entry.lower():
                            pkg_dir = os.path.join(winget_pkgs, entry)
                            for root, _, files in os.walk(pkg_dir, onerror=lambda _e: None):
                                for fname in files:
                                    if fname.lower() == "ffmpeg.exe":
                                        candidates.append(os.path.join(root, fname))
                except OSError:
                    pass
    else:
        candidates.extend(["/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/snap/bin/ffmpeg"])

    for candidate in candidates:
        try:
            if candidate and os.path.isfile(candidate):
                if sys_name == "Windows" or os.access(candidate, os.X_OK):
                    return candidate
        except OSError:
            continue
    return None


def _ffmpeg_install_hint() -> str:
    sys_name = platform.system()
    if sys_name == "Darwin":
        return "macOS: brew install ffmpeg"
    if sys_name == "Windows":
        return "Windows: winget install Gyan.FFmpeg (or add ffmpeg bin/ directory to PATH)"
    return "Linux: sudo apt install ffmpeg (or install via your distro package manager)"


def _close_stream_safe(stream) -> None:
    if stream is not None and not stream.closed:
        try:
            stream.close()
        except OSError:
            pass


def _terminate_proc(proc: subprocess.Popen, timeout: float = 5.0) -> None:
    _close_stream_safe(proc.stdin)
    _close_stream_safe(proc.stderr)
    if proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
                proc.wait(timeout=timeout)
            except (OSError, subprocess.TimeoutExpired):
                pass
        except OSError:
            pass


def export_mp4(renderer: SceneRenderer, out_path: str, fps: int, loops: int = 1) -> int:
    if not out_path or not out_path.strip():
        print("[Export] ERROR: output path is empty.", file=sys.stderr, flush=True)
        return 1
    if os.path.isdir(out_path):
        print(f"[Export] ERROR: output path '{out_path}' is a directory.", file=sys.stderr, flush=True)
        return 1

    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        print("[Export] ERROR: ffmpeg is not installed or could not be found.", file=sys.stderr, flush=True)
        print(f"[Export] Install hint -> {_ffmpeg_install_hint()}", file=sys.stderr, flush=True)
        print("[Export] Note: live preview and --snapshot work normally without ffmpeg.", file=sys.stderr, flush=True)
        return 1

    out_dir = os.path.dirname(os.path.abspath(out_path))
    if out_dir:
        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError as exc:
            print(f"[Export] ERROR: failed to create output directory '{out_dir}': {exc}", file=sys.stderr, flush=True)
            return 1

    fps, loops = max(1, int(fps)), max(1, int(loops))
    frames_per_loop = max(1, int(round(CYCLE_DURATION * fps)))
    total_frames = frames_per_loop * loops
    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{LOGICAL_W}x{LOGICAL_H}", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16",
        "-preset", "medium", "-movflags", "+faststart", out_path,
    ]
    print(f"[Export] Using ffmpeg: {ffmpeg}", flush=True)
    print(f"[Export] Rendering {total_frames} frames ({loops}x {CYCLE_DURATION:.1f}s @ {fps}fps) -> {out_path}", flush=True)

    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    except (OSError, FileNotFoundError) as exc:
        print(f"[Export] ERROR: failed to launch ffmpeg ('{ffmpeg}'): {exc}", file=sys.stderr, flush=True)
        print(f"[Export] Install hint -> {_ffmpeg_install_hint()}", file=sys.stderr, flush=True)
        print("[Export] Note: live preview and --snapshot work normally without ffmpeg.", file=sys.stderr, flush=True)
        return 1

    if proc.stdin is None:
        _terminate_proc(proc)
        print("[Export] ERROR: failed to open ffmpeg stdin pipe.", file=sys.stderr, flush=True)
        return 1

    t0 = last_log = time.perf_counter()
    broken_pipe = False
    interrupted = False
    write_err: str | None = None
    err = ""
    rc = 1

    try:
        for i in range(total_frames):
            surf = renderer.render_frame((i % frames_per_loop) / float(frames_per_loop))
            proc.stdin.write(pygame.image.tobytes(surf, "RGB"))
            now = time.perf_counter()
            if now - last_log >= 1.5 or i == total_frames - 1:
                rate = (i + 1) / max(1e-4, now - t0)
                print(f"[Export] {i + 1}/{total_frames} ({(i + 1) * 100.0 / total_frames:.1f}%) | {rate:.1f} fps | ETA {(total_frames - i - 1) / max(1e-4, rate):.1f}s", flush=True)
                last_log = now
    except KeyboardInterrupt:
        interrupted = True
        print("\n[Export] Interrupted by user; terminating ffmpeg cleanly.", file=sys.stderr, flush=True)
    except BrokenPipeError:
        broken_pipe = True
    except (OSError, pygame.error) as exc:
        broken_pipe = True
        write_err = str(exc)
    finally:
        _close_stream_safe(proc.stdin)
        if interrupted:
            _terminate_proc(proc)
            rc = 130
        else:
            if proc.stderr is not None and not proc.stderr.closed:
                try:
                    err = proc.stderr.read().decode("utf-8", errors="replace")
                except OSError:
                    err = ""
                finally:
                    _close_stream_safe(proc.stderr)
            try:
                rc = proc.wait(timeout=120.0)
            except subprocess.TimeoutExpired:
                print("[Export] ERROR: ffmpeg wait timed out; terminating process.", file=sys.stderr, flush=True)
                _terminate_proc(proc)
                rc = 1
            except OSError as exc:
                print(f"[Export] ERROR: failed waiting for ffmpeg: {exc}", file=sys.stderr, flush=True)
                _terminate_proc(proc)
                rc = 1

    if interrupted:
        print(f"[Export] Note: output file '{out_path}' may be incomplete.", file=sys.stderr, flush=True)
        return rc
    if broken_pipe:
        extra = f" ({write_err})" if write_err else ""
        print(f"[Export] FFmpeg pipe broken (rc={rc}){extra}:\n{err}", file=sys.stderr, flush=True)
        return 1
    if rc != 0:
        print(f"[Export] FFmpeg exited with code {rc}:\n{err}", file=sys.stderr, flush=True)
        return rc
    print(f"[Export] Done in {time.perf_counter() - t0:.2f}s -> {out_path}", flush=True)
    return 0


def save_snapshots(renderer: SceneRenderer, p_spec: str, out_dir: str) -> int:
    raw_vals = [v.strip() for v in p_spec.split(",") if v.strip()]
    if not raw_vals:
        print("[Snapshot] ERROR: no valid p values provided.", file=sys.stderr, flush=True)
        return 1
    p_values: list[float] = []
    for v in raw_vals:
        try:
            fv = float(v)
            if not math.isfinite(fv):
                raise ValueError("non-finite")
            p_values.append(clamp(fv, 0.0, 0.9999))
        except ValueError:
            print(f"[Snapshot] ERROR: invalid float value '{v}'.", file=sys.stderr, flush=True)
            return 1
    target_dir = out_dir.strip() if (out_dir and out_dir.strip()) else "."
    try:
        os.makedirs(target_dir, exist_ok=True)
        for p in p_values:
            fname = os.path.join(target_dir, snapshot_filename(p))
            pygame.image.save(renderer.render_frame(p), fname)
            print(f"[Snapshot] Saved {fname} (mode={get_tree_timeline(p)['mode']}, p={p:.3f})", flush=True)
    except (OSError, pygame.error) as exc:
        print(f"[Snapshot] ERROR: failed to save snapshot: {exc}", file=sys.stderr, flush=True)
        return 1
    return 0


def compute_preview_size(requested_scale: float) -> tuple[int, int]:
    scale = clamp(requested_scale, 0.25, 1.5)
    if AUTO_FIT_WINDOW:
        try:
            sizes = pygame.display.get_desktop_sizes()
            desk_w, desk_h = sizes[0] if sizes else (1440, 900)
        except Exception:
            info = pygame.display.Info()
            desk_w, desk_h = info.current_w or 1440, info.current_h or 900
        scale = min(scale, max(320, int(desk_h * 0.88)) / float(LOGICAL_H), max(180, int(desk_w * 0.88)) / float(LOGICAL_W))
    return max(180, int(round(LOGICAL_W * scale))), max(320, int(round(LOGICAL_H * scale)))


def run_interactive(renderer: SceneRenderer, win_w: int, win_h: int, target_fps: int) -> None:
    opts = renderer.options
    clock = pygame.time.Clock()
    display = pygame.display.get_surface()
    if display is None:
        raise RuntimeError("Display surface is not initialized.")
    f_hud = renderer.fonts.get(16)
    elapsed_p, paused, last_t, running = 0.0, False, time.perf_counter(), True
    print("[Controls] SPACE: pause | LEFT/RIGHT: scrub | G: guide | P: props | U: underpaint | H: HUD | S: png | R: reset | Q/ESC: quit", flush=True)
    while running:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_ESCAPE, pygame.K_q):
                    running = False
                elif ev.key == pygame.K_SPACE:
                    paused = not paused
                    last_t = time.perf_counter()
                elif ev.key == pygame.K_r:
                    elapsed_p = 0.0
                    last_t = time.perf_counter()
                elif ev.key == pygame.K_LEFT:
                    elapsed_p = (elapsed_p - 0.5 / CYCLE_DURATION) % 1.0
                elif ev.key == pygame.K_RIGHT:
                    elapsed_p = (elapsed_p + 0.5 / CYCLE_DURATION) % 1.0
                elif ev.key == pygame.K_g:
                    opts.show_safe_zone_guide = not opts.show_safe_zone_guide
                elif ev.key == pygame.K_p:
                    opts.show_base_props = not opts.show_base_props
                elif ev.key == pygame.K_u:
                    opts.show_underpaint = not opts.show_underpaint
                elif ev.key == pygame.K_h:
                    opts.show_fps_hud = not opts.show_fps_hud
                elif ev.key == pygame.K_s:
                    try:
                        target_dir = opts.out_dir.strip() if (opts.out_dir and opts.out_dir.strip()) else "."
                        os.makedirs(target_dir, exist_ok=True)
                        fname = os.path.join(target_dir, snapshot_filename(elapsed_p))
                        pygame.image.save(renderer.render_frame(elapsed_p), fname)
                        print(f"[Snapshot] Saved {fname}", flush=True)
                    except (OSError, pygame.error) as exc:
                        print(f"[Snapshot] ERROR: {exc}", file=sys.stderr, flush=True)

        now = time.perf_counter()
        dt = min(0.1, now - last_t) if USE_REALTIME_CLOCK else (1.0 / max(1, target_fps))
        last_t = now
        if not paused:
            elapsed_p = (elapsed_p + dt / CYCLE_DURATION) % 1.0

        frame = renderer.render_frame(elapsed_p)
        if win_w == LOGICAL_W and win_h == LOGICAL_H:
            display.blit(frame, (0, 0))
        else:
            pygame.transform.smoothscale(frame, (win_w, win_h), display)

        if opts.show_fps_hud:
            hud_txt = f"FPS {clock.get_fps():4.1f} | p={elapsed_p:.3f} ({elapsed_p * CYCLE_DURATION:4.1f}s) | {get_tree_timeline(elapsed_p)['mode']}" + (" [PAUSED]" if paused else "")
            display.blit(render_outlined_text(f_hud, hud_txt, FAIRY_IVORY), (12, 10))
        pygame.display.flip()
        clock.tick(target_fps)


def main() -> None:
    _configure_stdio_safe()
    parser = argparse.ArgumentParser(description="ASCII Christmas Tree 2026 -- Full-Bleed v7.3 (1080x1920 60fps Seamless Loop)")
    parser.add_argument("--export", type=str, default="", help="Export seamless MP4 video via FFmpeg (optional)")
    parser.add_argument("--fps", type=int, default=FPS, help=f"Target FPS (default: {FPS})")
    parser.add_argument("--loops", type=int, default=1, help="Number of seamless loops to export")
    parser.add_argument("--snapshot", type=str, default="", help="Comma-separated p values to save PNGs")
    parser.add_argument("--out-dir", type=str, default=".", help="Directory for snapshot PNGs")
    parser.add_argument("--scale", type=float, default=PREVIEW_SCALE, help=f"Preview window scale (default: {PREVIEW_SCALE})")
    parser.add_argument("--guide", action="store_true", help="Show center crosshair & 48px outer margin guide")
    parser.add_argument("--hud", action="store_true", help="Show FPS / timeline HUD in interactive preview")
    parser.add_argument("--self-test", action="store_true", help="Run font & alpha self-tests and exit")
    args = parser.parse_args()

    if args.self_test:
        _configure_sdl_env(headless=True)
        pygame.init()
        try:
            print(f"[Env] {platform.system()} {platform.machine()} | Python {platform.python_version()} | pygame {pygame.version.ver}", flush=True)
            _init_display_surface(headless=True, requested_scale=args.scale, auto_metal_set=False)
            fonts = FontManager()
            grid_probe = fonts.get(MICRO_FONT_SIZE)
            cw = max(4, grid_probe.size("M")[0])
            ch = max(6, int(grid_probe.get_linesize() * 0.96))
            print(f"[Grid] Reference cell size: {cw}x{ch}px ({LOGICAL_W // cw}x{LOGICAL_H // ch} cells)", flush=True)
            ok = run_alpha_self_test(fonts.get(20))
            sys.exit(0 if ok else 1)
        except Exception as exc:
            print(f"[Self-Test] ERROR: {exc}", file=sys.stderr, flush=True)
            sys.exit(1)
        finally:
            pygame.quit()

    target_fps, loops = max(1, int(args.fps)), max(1, int(args.loops))
    headless = bool(args.export or args.snapshot)
    options = RenderOptions(
        show_safe_zone_guide=bool(SHOW_SAFE_ZONE_GUIDE or args.guide),
        show_base_props=SHOW_BASE_PROPS,
        show_underpaint=SHOW_UNDERPAINT,
        show_fps_hud=bool((SHOW_FPS_HUD or args.hud) and not headless),
        out_dir=args.out_dir,
    )

    auto_metal_set = _configure_sdl_env(headless=headless)
    pygame.init()
    print(f"[Env] {platform.system()} {platform.machine()} | Python {platform.python_version()} | pygame {pygame.version.ver}", flush=True)

    try:
        win_w, win_h = _init_display_surface(headless=headless, requested_scale=args.scale, auto_metal_set=auto_metal_set)
        fonts = FontManager()
        run_alpha_self_test(fonts.get(20))
        renderer = SceneRenderer(options=options, fonts=fonts)

        if args.snapshot or args.export:
            rc = 0
            if args.snapshot:
                rc = save_snapshots(renderer, args.snapshot, options.out_dir)
                if rc != 0:
                    sys.exit(rc)
            if args.export:
                rc = export_mp4(renderer, args.export, target_fps, loops)
            sys.exit(rc)
        run_interactive(renderer, win_w, win_h, target_fps)
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()