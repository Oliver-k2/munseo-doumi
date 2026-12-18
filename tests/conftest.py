import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def make_photo(path: Path, size=(1600, 1200), seed=0, **save_kwargs) -> Path:
    """압축이 잘 안 되는, 사진 같은 이미지를 만든다."""
    import random

    rnd = random.Random(seed)
    small = Image.new("RGB", (size[0] // 8, size[1] // 8))
    small.putdata([(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(small.width * small.height)])
    image = small.resize(size, Image.BICUBIC)
    image.save(path, **save_kwargs)
    return path


@pytest.fixture
def photo_factory():
    return make_photo
