"""Builder for a synthetic local Notion export used by catalog tests."""

import csv
import unicodedata
from pathlib import Path

from PIL import Image

ARETUSA_ID = "a" * 32
SECOND_ARETUSA_ID = "b" * 32
GROUP_ID = "c" * 32


def build_synthetic_export(parent: Path) -> Path:
    """Create a small representative export and return its import root."""
    root = parent / "db"
    pages = root / "Cuadros"
    pages.mkdir(parents=True)

    image_directory_name = unicodedata.normalize("NFD", "Aretusa (Estudio)")
    image_directory = pages / image_directory_name
    _write_image(image_directory / "image.png", (100, 150, 200), size=(4, 2))

    (pages / f"Aretusa {ARETUSA_ID}.md").write_text(
        """# Aretusa

Autor: Benjamin West
Estilo: Neoclasicismo, romanticismo, Romanticismo
Siglo: xix
Deidad: Aretusa, Náyade, náyade
Museo: Museo sintético
Created time: January 1, 2026 1:00 PM
Clave futura: preservada

Una náyade vinculada a un manantial.

![Aretusa](Aretusa%20(Estudio)/image.png)
""",
        encoding="utf-8",
    )

    (pages / f"Aretusa {SECOND_ARETUSA_ID}.md").write_text(
        """# Aretusa

Estilo: Simbolismo

Una segunda obra con el mismo título y una identidad distinta.
""",
        encoding="utf-8",
    )

    group_directory = pages / "Grupo"
    _write_image(group_directory / "first.png", (10, 20, 30), size=(3, 2))
    _write_image(group_directory / "second.png", 128, size=(2, 3), mode="L")
    (pages / f"Grupo {GROUP_ID}.md").write_text(
        """# Grupo de ninfas

Autor: Artista sintética
Estilo: Academicismo
Siglo: XIX
Deidad: Ninfas

Una escena colectiva.

![Primera](Grupo/first.png)

![Segunda](Grupo/second.png)
""",
        encoding="utf-8",
    )

    with (root / "Cuadros export.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Título", "Autor", "Siglo"])
        writer.writerow(["Aretusa", "Benjamin West", "XIX"])
        writer.writerow(["Aretusa", "", ""])
        writer.writerow(["Grupo de ninfas", "Artista sintética", "XIX"])

    return root


def _write_image(
    path: Path,
    color: int | tuple[int, int, int],
    *,
    size: tuple[int, int],
    mode: str = "RGB",
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new(mode, size, color).save(path)
