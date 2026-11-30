"""The name and numbers drawn over a kit for the 3D preview (fpx.kitprint)."""
from PIL import Image

from fpx import kitprint


def _arc(down):
    """A 5-letter bar bent on a circle: (row of the middle letter, row of the last letter), from the top."""
    line = Image.new('RGBA', (500, 40), (255, 255, 255, 255))
    img = Image.new('RGBA', (1000, 1000), (0, 0, 0, 0))
    kitprint._paste_arc(img, line, [(i * 100, i * 100 + 90) for i in range(5)], 300, (250, 400, 750, 440), 500, 40,
                        False, False, down=down)
    rows = lambda x: [y for y in range(1000) if img.getpixel((x, y))[3] > 128]
    return min(rows(500)), min(rows(680))


def test_an_arc_bends_its_ends_toward_the_center():
    middle, end = _arc(down=True)  # center under the name: the ends go down
    assert end > middle + 20
    middle, end = _arc(down=False)  # center above it: the ends go up
    assert end < middle - 20
