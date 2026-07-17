import { z } from "zod";

export const EXHIBITION_TITLE = "Ninfas: cuerpo, paisaje y deseo";
export const EXHIBITION_THESIS =
  "La pintura del siglo XIX convirtió a la ninfa antigua —espíritu local de un árbol, un manantial o el mar— en una imagen mutable con la que representar la continuidad entre cuerpo y paisaje, pero también el deseo, el peligro y la capacidad de actuar colectivamente.";

export const ARTWORK_IDS = [
  "242071c1640a803bba34c7829e4cb2d7",
  "53be594f9baa45aeaed520524097bcd4",
  "34c071c1640a8075ae37fb25cf8e6c73",
  "24a071c1640a809cbd72ef7b265147af",
  "f6a1f95c4a144aa893febcc1f365ef4f",
  "15b071c1640a80babb88e94d9622e2fc",
  "2eb071c1640a80b1acfcca4b11bd756b",
  "314071c1640a802e8db1eea183048bdc",
] as const;

const sha256Schema = z.string().regex(/^[0-9a-f]{64}$/u);
const artworkIdSchema = z.string().regex(/^[0-9a-f]{32}$/u);
const roomIdSchema = z.enum(["bodies-of-nature", "desire-and-response"]);
const safeFilenameSchema = z
  .string()
  .min(1)
  .refine((value) => !value.includes("/") && !value.includes("\\") && value !== "..", {
    message: "asset path must be one safe relative filename",
  });
const completeArtworkIdsSchema = z
  .array(artworkIdSchema)
  .length(8)
  .refine((ids) => sameArtworkCorpus(ids), {
    message: "artwork IDs must contain the complete nymph corpus",
  });

const viewerArtifactSchema = z
  .object({
    path: safeFilenameSchema,
    size: z.number().int().positive(),
    sha256: sha256Schema,
  })
  .strict();

export const viewerAssetsSchema = z
  .object({
    schema_version: z.literal("1.0"),
    build_kind: z.literal("complete_nymph_museum"),
    scene: viewerArtifactSchema.extend({ path: z.literal("museum.glb") }).strict(),
    content: viewerArtifactSchema.extend({ path: z.literal("museum-content.json") }).strict(),
    report: viewerArtifactSchema
      .extend({ path: z.literal("complete-build-report.json") })
      .strict(),
    artwork_ids: completeArtworkIdsSchema,
    semantic_scene_sha256: sha256Schema,
  })
  .strict();

const contentRouteSchema = z
  .object({
    order: z.number().int().min(1).max(8),
    room_id: roomIdSchema,
    artwork_id: artworkIdSchema,
    object_name: z.string().regex(/^artwork_[0-9a-f]{32}$/u),
  })
  .strict();

const displayImageSchema = z
  .object({
    path: z.string().regex(/^textures\/artwork_[0-9a-f]{32}\.[a-z0-9]+$/u),
    width: z.number().int().positive(),
    height: z.number().int().positive(),
    aspect_ratio: z.number().positive(),
    mean_luminance: z.number().min(0).max(255),
  })
  .strict();

const contentArtworkSchema = z
  .object({
    id: artworkIdSchema,
    object_name: z.string().regex(/^artwork_[0-9a-f]{32}$/u),
    route_order: z.number().int().min(1).max(8),
    room_id: roomIdSchema,
    title: z.string().trim().min(1),
    author: z.string().trim().min(1),
    century: z.literal("XIX"),
    styles: z.array(z.string()),
    deities: z.array(z.string()),
    mortals: z.array(z.string()),
    museum: z.string().nullable(),
    review_markdown: z.string().trim().min(1),
    display_image: displayImageSchema,
  })
  .strict();

export const museumContentSchema = z
  .object({
    schema_version: z.literal("1.0"),
    plan_version: z.number().int().min(1).max(9999),
    title: z.string().trim().min(1),
    thesis: z.string().trim().min(1),
    entrance_room_id: z.literal("bodies-of-nature"),
    rooms: z.tuple([
      z
        .object({
          id: z.literal("bodies-of-nature"),
          title: z.string().trim().min(1),
        })
        .strict(),
      z
        .object({
          id: z.literal("desire-and-response"),
          title: z.string().trim().min(1),
        })
        .strict(),
    ]),
    connection_id: z.literal("nature-to-desire"),
    route: z.array(contentRouteSchema).length(8),
    artworks: z.array(contentArtworkSchema).length(8),
  })
  .strict()
  .superRefine((content, context) => {
    const routeIds = content.route.map((stop) => stop.artwork_id);
    const artworkIds = content.artworks.map((artwork) => artwork.id);
    if (!sameArtworkCorpus(routeIds)) {
      context.addIssue({ code: "custom", message: "content route corpus differs" });
    }
    if (JSON.stringify(artworkIds) !== JSON.stringify(routeIds)) {
      context.addIssue({ code: "custom", message: "content route differs from artwork order" });
    }
    content.route.forEach((stop, index) => {
      const artwork = content.artworks[index];
      if (
        artwork === undefined ||
        stop.order !== index + 1 ||
        artwork.route_order !== stop.order ||
        stop.object_name !== `artwork_${stop.artwork_id}` ||
        artwork.object_name !== stop.object_name ||
        artwork.room_id !== stop.room_id
      ) {
        context.addIssue({ code: "custom", message: `route identity differs at order ${index + 1}` });
      }
    });
  });

const artifactPathSchema = z.enum([
  "museum.blend",
  "museum.glb",
  "museum-content.json",
  "museum-plan.v1.json",
  "preview.png",
  "preview-room2.png",
  "preview-final.png",
]);

const reportArtifactSchema = z
  .object({ path: artifactPathSchema, size: z.number().int().positive(), sha256: sha256Schema })
  .strict();

export const completeBuildReportSchema = z
  .object({
    schema_version: z.literal("1.0"),
    status: z.literal("success"),
    blender_version: z.string().min(1),
    room_count: z.literal(2),
    connection_count: z.literal(1),
    artwork_ids: completeArtworkIdsSchema,
    object_counts: z
      .object({
        room_collections: z.literal(2),
        room_floors: z.literal(2),
        wall_segments: z.literal(12),
        corridor_segments: z.literal(4),
        paintings: z.literal(8),
        frames: z.literal(8),
        label_anchors: z.literal(8),
        route_stops: z.literal(8),
        painting_lights: z.literal(8),
        room_fills: z.literal(2),
        visitor_spawns: z.literal(1),
        exported_cameras: z.literal(1),
      })
      .strict(),
    source_hashes: z
      .object({
        plan: sha256Schema,
        catalog: sha256Schema,
        build_spec: sha256Schema,
        content: sha256Schema,
        staged_plan: sha256Schema,
      })
      .strict(),
    semantic_scene_sha256: sha256Schema,
    artifacts: z.array(reportArtifactSchema).length(7),
    warnings: z.array(z.string()),
    errors: z.array(z.string()).length(0),
  })
  .strict()
  .superRefine((report, context) => {
    const expected = [
      "museum.blend",
      "museum.glb",
      "museum-content.json",
      "museum-plan.v1.json",
      "preview.png",
      "preview-room2.png",
      "preview-final.png",
    ];
    if (JSON.stringify(report.artifacts.map((artifact) => artifact.path)) !== JSON.stringify(expected)) {
      context.addIssue({ code: "custom", message: "report artifact order differs" });
    }
  });

export type ViewerAssets = z.infer<typeof viewerAssetsSchema>;
export type MuseumContent = z.infer<typeof museumContentSchema>;
export type ContentArtwork = MuseumContent["artworks"][number];
export type CompleteBuildReport = z.infer<typeof completeBuildReportSchema>;

function sameArtworkCorpus(ids: readonly string[]): boolean {
  return ids.length === ARTWORK_IDS.length && new Set(ids).size === ARTWORK_IDS.length &&
    ARTWORK_IDS.every((id) => ids.includes(id));
}
