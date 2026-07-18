export const TEST_ARTWORK_IDS = [
  "242071c1640a803bba34c7829e4cb2d7",
  "53be594f9baa45aeaed520524097bcd4",
  "34c071c1640a8075ae37fb25cf8e6c73",
  "24a071c1640a809cbd72ef7b265147af",
  "f6a1f95c4a144aa893febcc1f365ef4f",
  "15b071c1640a80babb88e94d9622e2fc",
  "2eb071c1640a80b1acfcca4b11bd756b",
  "314071c1640a802e8db1eea183048bdc",
] as const;

const EXHIBITION_TITLE = "Ninfas: cuerpo, paisaje y deseo";
const EXHIBITION_THESIS = "Una lectura curatorial completa y sintética.";

const TITLES = [
  "Aretusa",
  "La dríade",
  "Oceánide",
  "Las Nereidas",
  "Hylas y las ninfas",
  "Ninfas y sátiro",
  "Ninfa Abducida por un Fauno",
  "Las Oceánides",
];

export function validContent(): Record<string, unknown> {
  const route = TEST_ARTWORK_IDS.map((id, index) => ({
    order: index + 1,
    room_id: index < 4 ? "bodies-of-nature" : "desire-and-response",
    artwork_id: id,
    object_name: `artwork_${id}`,
  }));
  return {
    schema_version: "2.0",
    exhibition_slug: "ninfas",
    plan_version: 1,
    title: EXHIBITION_TITLE,
    thesis: EXHIBITION_THESIS,
    entrance_room_id: "bodies-of-nature",
    rooms: [
      { id: "bodies-of-nature", title: "El cuerpo de la naturaleza" },
      { id: "desire-and-response", title: "Deseo, captura y respuesta" },
    ],
    connection_id: "nature-to-desire",
    route,
    artworks: TEST_ARTWORK_IDS.map((id, index) => ({
      id,
      object_name: `artwork_${id}`,
      route_order: index + 1,
      room_id: index < 4 ? "bodies-of-nature" : "desire-and-response",
      title: TITLES[index],
      author: `Autor ${index + 1}`,
      century: "XIX",
      styles: ["Romanticismo"],
      deities: ["Ninfa"],
      mortals: [],
      museum: null,
      review_markdown: `Reseña completa ${index + 1}.`,
      display_image: {
        path: `textures/artwork_${id}.png`,
        width: 800,
        height: 1000,
        aspect_ratio: 0.8,
        mean_luminance: 100,
      },
    })),
  };
}

export function validReport(sceneHash = "a".repeat(64), contentHash = "b".repeat(64)) {
  const paths = [
    "museum.blend",
    "museum.glb",
    "museum-content.json",
    "museum-plan.v1.json",
    "preview.png",
    "preview-room2.png",
    "preview-final.png",
  ];
  return {
    schema_version: "2.0",
    exhibition_slug: "ninfas",
    status: "success",
    blender_version: "5.2.0",
    room_count: 2,
    connection_count: 1,
    artwork_ids: [...TEST_ARTWORK_IDS],
    object_counts: {
      room_collections: 2,
      room_floors: 2,
      wall_segments: 12,
      corridor_segments: 4,
      paintings: 8,
      frames: 8,
      label_anchors: 8,
      route_stops: 8,
      painting_lights: 8,
      room_fills: 2,
      visitor_spawns: 1,
      exported_cameras: 1,
    },
    source_hashes: {
      plan: "c".repeat(64),
      catalog: "d".repeat(64),
      build_spec: "e".repeat(64),
      content: contentHash,
      staged_plan: "c".repeat(64),
    },
    semantic_scene_sha256: sceneHash,
    artifacts: paths.map((path) => ({ path, size: 1, sha256: "0".repeat(64) })),
    warnings: [],
    errors: [],
  };
}

export function validManifest() {
  return {
    schema_version: "1.0",
    exhibition_slug: "ninfas",
    plan_version: 1,
    title: EXHIBITION_TITLE,
    thesis: EXHIBITION_THESIS,
    room_ids: ["bodies-of-nature", "desire-and-response"],
    scene: { path: "museum.glb", size: 1, sha256: "a".repeat(64) },
    content: { path: "museum-content.json", size: 1, sha256: "b".repeat(64) },
    report: { path: "complete-build-report.json", size: 1, sha256: "c".repeat(64) },
    cover: { path: "cover.png", size: 1, sha256: "d".repeat(64) },
    localizations: {},
    artwork_ids: [...TEST_ARTWORK_IDS],
    semantic_scene_sha256: "f".repeat(64),
  };
}

export function validLocalization() {
  return {
    schema_version: "1.0",
    exhibition_slug: "ninfas",
    language: "en",
    title: "Nymphs: Body, Landscape, and Desire",
    thesis: "A complete translated curatorial reading.",
    rooms: [
      { id: "bodies-of-nature", title: "Bodies of nature" },
      { id: "desire-and-response", title: "Desire and response" },
    ],
    artworks: TEST_ARTWORK_IDS.map((id, index) => ({
      id,
      title: index === 0 ? "Arethusa" : `Artwork ${index + 1}`,
      author: `Author ${index + 1}`,
      styles: ["Romanticism"],
      deities: ["Nymph"],
      mortals: [],
      museum: null,
      review_markdown: `Complete translated review ${index + 1} about a water nymph.`,
    })),
  };
}
