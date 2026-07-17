# Ninfas: cuerpo, paisaje y deseo

Status: initial deterministic exhibition for the POC  
Corpus: paintings normalized as nineteenth century (`XIX`)  
Format: eight works, two rectangular rooms, one ordered route

## Curatorial thesis

La pintura del siglo XIX convirtió a la ninfa antigua —espíritu local de un árbol, un manantial o el mar— en una imagen mutable con la que representar la continuidad entre cuerpo y paisaje, pero también el deseo, el peligro y la capacidad de actuar colectivamente.

El recorrido parte de figuras que pertenecen a la naturaleza y amplía gradualmente la escala desde el manantial y el árbol hasta el océano. La segunda sala introduce la mirada, la persecución y la violencia. Termina con un grupo de oceánides que no posa para el espectador, sino que presencia y responde al sufrimiento de Prometeo.

This is a curatorial hypothesis for the first vertical slice. Stable artwork IDs define the deterministic baseline; a later LLM curator may propose a different validated selection.

## Visitor route

### Room 1 — El cuerpo de la naturaleza

Atmosphere: neutral and open, with soft daylight-like ambient illumination. The room should move from individual, vertically framed figures toward collective and increasingly expansive water imagery.

| Order | Artwork | Artist | Movement | ID | Aspect | Display width |
|---:|---|---|---|---|---:|---:|
| 1 | *Aretusa* | Benjamin West | Neoclassicism / Romanticism | `242071c1640a803bba34c7829e4cb2d7` | 0.72 | 1.35 m |
| 2 | *La dríade* | Evelyn De Morgan | Pre-Raphaelitism | `53be594f9baa45aeaed520524097bcd4` | 0.40 | 0.90 m |
| 3 | *Oceánide* | Annie Louisa Swynnerton | Symbolism | `34c071c1640a8075ae37fb25cf8e6c73` | 1.11 | 1.65 m |
| 4 | *Las Nereidas* | Joaquín Sorolla | Luminism | `24a071c1640a809cbd72ef7b265147af` | 2.06 | 2.80 m |

Spatial intent:

- Give the two narrow vertical works enough lateral negative space to read as individual presences.
- Place *Oceánide* where the route first opens toward a wider field of view.
- Use panoramic *Las Nereidas* as the room's focal work and visual transition toward the second room.
- A suitable starting room envelope is approximately 11 × 8 × 4.2 metres, subject to deterministic spacing validation.

### Room 2 — Deseo, captura y respuesta

Atmosphere: lower ambient illumination at the entrance, tighter spotlighting and a gradual return to light at the final work. The sequence must not present capture or sexual violence as a decorative equivalent of the other mythological scenes; the information panel should make the shift in agency explicit.

| Order | Artwork | Artist | Movement | ID | Aspect | Display width |
|---:|---|---|---|---|---:|---:|
| 5 | *Hylas y las ninfas* | John William Waterhouse | Neoclassicism / Pre-Raphaelitism | `f6a1f95c4a144aa893febcc1f365ef4f` | 1.66 | 2.30 m |
| 6 | *Ninfas y sátiro* | William-Adolphe Bouguereau | Academicism | `15b071c1640a80babb88e94d9622e2fc` | 0.69 | 1.30 m |
| 7 | *Ninfa Abducida por un Fauno* | Alexandre Cabanel | Academicism | `2eb071c1640a80b1acfcca4b11bd756b` | 0.59 | 1.20 m |
| 8 | *Las Oceánides* | Gustave Doré | Romanticism | `314071c1640a802e8db1eea183048bdc` | 1.47 | 2.50 m |

Spatial intent:

- Begin with the dark horizontal field of *Hylas y las ninfas*.
- Avoid placing the two scenes of pursuit and capture immediately beside the doorway or reducing them to symmetrical decoration.
- Create a pause after *Ninfa Abducida por un Fauno*, using additional wall space or a bench before the final work.
- Present *Las Oceánides* alone on the final wall with a wider pool of light. It is the mandatory endpoint of the route.
- A suitable starting room envelope is approximately 12 × 8 × 4.2 metres, subject to deterministic spacing validation.

## Source records

- [Aretusa](../../db/Cuadros/Aretusa%20242071c1640a803bba34c7829e4cb2d7.md)
- [La dríade](../../db/Cuadros/La%20dri%CC%81ade%2053be594f9baa45aeaed520524097bcd4.md)
- [Oceánide](../../db/Cuadros/Ocea%CC%81nide%2034c071c1640a8075ae37fb25cf8e6c73.md)
- [Las Nereidas](../../db/Cuadros/Las%20Nereidas%2024a071c1640a809cbd72ef7b265147af.md)
- [Hylas y las ninfas](../../db/Cuadros/Hylas%20y%20las%20ninfas%20f6a1f95c4a144aa893febcc1f365ef4f.md)
- [Ninfas y sátiro](../../db/Cuadros/Ninfas%20y%20sa%CC%81tiro%2015b071c1640a80babb88e94d9622e2fc.md)
- [Ninfa Abducida por un Fauno](../../db/Cuadros/Ninfa%20Abducida%20por%20un%20Fauno%202eb071c1640a80b1acfcca4b11bd756b.md)
- [Las Oceánides](../../db/Cuadros/Las%20Ocea%CC%81nides%20314071c1640a802e8db1eea183048bdc.md)

## Acceptance checks

- All eight IDs exist in the imported catalog and normalize to century `XIX`.
- Every selected record has a local display image and non-empty review.
- The route contains every selected artwork exactly once and preserves the documented order.
- The two rooms satisfy minimum corner, doorway and inter-artwork spacing.
- Image planes preserve measured aspect ratios.
- *Las Oceánides* is the final route item and receives a distinct final-wall treatment.
- The generated web metadata keeps the complete Spanish review in accessible HTML.
