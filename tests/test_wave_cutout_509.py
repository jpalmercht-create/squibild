"""Squibild 5.0.9: Wave is a broad, smooth, low cut-out edge, distinct from Sawtooth."""
from __future__ import annotations

import pytest

from squibild import effects
from squibild.qt import QColor, QImage


def _img(w, h, color="#28599f"):
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(color))
    return img


def _cut(length, orientation, style, gap=True, depth=400):
    w, h = (length, depth) if orientation == "horizontal" else (depth, length)
    src = _img(w, h)
    out = effects.cut_out(src, orientation, depth // 2 - 30, depth // 2 + 30,
                          style, gap=gap, gap_px=20)
    return out


def _top_edge(out, orientation, depth=400):
    """Subpixel position of the first edge along a gap cut, from alpha coverage."""
    pil = effects.qimage_to_pil(out)
    if orientation == "vertical":
        from PIL import Image
        pil = pil.transpose(Image.Transpose.TRANSPOSE)
    alpha = pil.getchannel("A")
    edge = []
    start = depth // 2 - 30
    lo = max(0, start - 100)
    for x in range(pil.width):
        position = float(lo)
        for y in range(lo, pil.height):
            value = alpha.getpixel((x, y))
            position += value / 255.0
            if value < 255:
                # Include the remainder of the antialiased first edge only.
                if y + 1 < pil.height:
                    position += alpha.getpixel((x, y + 1)) / 255.0
                break
        edge.append(position)
    return edge


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
@pytest.mark.parametrize("length", [160, 240, 800, 1600])
def test_wave_is_wide_low_and_distinct_from_sawtooth(qapp, orientation, length):
    wave = _top_edge(_cut(length, orientation, "wave"), orientation)
    saw = _top_edge(_cut(length, orientation, "sawtooth"), orientation)

    def directions(edge):
        steps = [b - a for a, b in zip(edge, edge[1:])]
        signs = [1 if s > 0.01 else -1 for s in steps if abs(s) > 0.01]
        return signs

    def reversals(edge):
        signs = directions(edge)
        return sum(1 for a, b in zip(signs, signs[1:]) if a != b)

    wave_rev, saw_rev = reversals(wave), reversals(saw)
    assert wave_rev >= 2
    assert saw_rev >= 3 * wave_rev, (wave_rev, saw_rev)

    # Rendered wavelength: two direction changes per full wave.
    wave_length = 2 * length / wave_rev
    saw_length = 2 * length / saw_rev
    assert wave_length >= 3 * saw_length, (wave_length, saw_length)

    wave_range = max(wave) - min(wave)
    assert wave_range >= 4
    assert wave_range < wave_length / 6

    wave_steps = [abs(b - a) for a, b in zip(wave, wave[1:])]
    saw_steps = [abs(b - a) for a, b in zip(saw, saw[1:])]
    assert max(wave_steps) < 0.55
    assert sum(wave_steps) / len(wave_steps) < 0.5 * sum(saw_steps) / len(saw_steps)

    # Smooth rounded crests: slope changes gradually along the wave.
    signed = [b - a for a, b in zip(wave, wave[1:])]
    assert max(abs(b - a) for a, b in zip(signed, signed[1:])) < 0.25


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
def test_wave_scales_with_image_size(qapp, orientation):
    small = _top_edge(_cut(480, orientation, "wave"), orientation)
    large = _top_edge(_cut(1440, orientation, "wave"), orientation)
    small_range = max(small) - min(small)
    large_range = max(large) - min(large)
    assert large_range > 2.5 * small_range


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
@pytest.mark.parametrize("gap", [False, True])
def test_wave_edges_are_antialiased(qapp, orientation, gap):
    out = _cut(800, orientation, "wave", gap=gap)
    pil = effects.qimage_to_pil(out)
    if gap:
        alphas = set(pil.getchannel("A").tobytes())
        partial = [a for a in alphas if 0 < a < 255]
        assert len(partial) > 10
    else:
        # Opaque images stay opaque across a no-gap seam.
        alpha = pil.getchannel("A")
        assert alpha.getextrema() == (255, 255)


def test_wave_vertical_matches_transposed_horizontal(qapp):
    from PIL import Image
    horiz = _cut(600, "horizontal", "wave")
    vert = _cut(600, "vertical", "wave")
    v = effects.qimage_to_pil(vert).transpose(Image.Transpose.TRANSPOSE)
    assert effects.qimage_to_pil(horiz).tobytes() == v.tobytes()


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
def test_wave_near_edges_keeps_dimensions(qapp, orientation):
    src = _img(300, 300)
    for c1, c2 in ((1, 2), (2, 10), (290, 298), (298, 299), (0, 10), (290, 300)):
        for gap in (False, True):
            out = effects.cut_out(src, orientation, c1, c2, "wave", gap=gap, gap_px=1)
            expected = 300 - (c2 - c1) + (1 if gap and c1 > 0 and c2 < 300 else 0)
            assert (out.height() if orientation == "horizontal" else out.width()) == expected
            other = effects.cut_out(src, orientation, c1, c2, "smooth", gap=gap, gap_px=1)
            assert out.size() == other.size()
