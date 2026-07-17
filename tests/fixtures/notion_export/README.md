# Synthetic Notion export fixture

The test suite builds this fixture in a temporary directory at runtime so it can generate tiny PNG images with Pillow and exercise different pixel modes safely. The fixture content is synthetic and contains no exported collection data.

`tests/catalog_fixture.py` owns the builder. Tests cover duplicate titles, missing metadata, multiple images, percent-encoded paths, parentheses and composed/decomposed Unicode filenames.

