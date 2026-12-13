"""Procedural textures (wood, plaster, fabric) made with numpy, so no image files are needed.
They are light, almost grey patterns: OpenGL multiplies them with the colour of each surface."""
import numpy as np
from OpenGL.GL import *          # noqa: F401,F403

SIZE = 256


def _noise(rng, cells):
    """Smooth, tileable value noise in 0..1 (cells = how many blobs across the image)."""
    grid = rng.random((cells, cells))
    t = np.arange(SIZE) * cells / SIZE
    i = t.astype(int)
    f = t - i
    f = f * f * (3 - 2 * f)
    j = (i + 1) % cells
    top = grid[i][:, i] * (1 - f) + grid[i][:, j] * f
    bottom = grid[j][:, i] * (1 - f) + grid[j][:, j] * f
    return top * (1 - f[:, None]) + bottom * f[:, None]


def _wood(rng):
    y, x = np.mgrid[0:SIZE, 0:SIZE] / SIZE
    grain = np.sin(2 * np.pi * (x * 40 + _noise(rng, 6) * 4))          # lines run along the plank
    img = 0.90 + 0.06 * grain + 0.08 * (_noise(rng, 64) - 0.5)
    planks = 8
    plank = (x * planks).astype(int)
    img *= (0.88 + 0.12 * rng.random(planks))[plank]                   # each plank a little different
    img[(x * planks) % 1 < 0.035] *= 0.55                              # gaps between planks
    ends = (y + rng.random(planks)[plank]) % 1
    img[ends < 0.008] *= 0.6                                           # plank ends
    return img


def _plaster(rng):
    return 0.95 + 0.10 * (_noise(rng, 16) - 0.5) + 0.10 * (_noise(rng, 96) - 0.5)


def _fabric(rng):
    y, x = np.mgrid[0:SIZE, 0:SIZE]
    weave = np.where((x // 16 + y // 16) % 2 == 0, 1.0, 0.74)
    return weave * (0.88 + 0.24 * _noise(rng, 64))


def make_image(name):
    rng = np.random.default_rng(7)                                     # same picture every run
    img = {"wood": _wood, "plaster": _plaster, "fabric": _fabric}[name](rng)
    return (np.clip(img, 0, 1) * 255).astype(np.uint8)


def load_textures():
    """Upload the three textures. Call only from initializeGL (needs an OpenGL context)."""
    ids = {}
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
    for name in ("wood", "plaster", "fabric"):
        tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, tex)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_GENERATE_MIPMAP, GL_TRUE)    # smooth at a distance
        glTexImage2D(GL_TEXTURE_2D, 0, GL_LUMINANCE, SIZE, SIZE, 0, GL_LUMINANCE, GL_UNSIGNED_BYTE,
                     make_image(name).tobytes())
        ids[name] = tex
    glBindTexture(GL_TEXTURE_2D, 0)
    return ids
