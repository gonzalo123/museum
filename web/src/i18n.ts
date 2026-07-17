import type { MuseumContent } from "./contracts";

export type Language = "es" | "en";

export type UiCopy = {
  locale: string;
  languageLabel: string;
  pageDescription: string;
  canvasLabel: string;
  museumEyebrow: string;
  fallbackTitle: string;
  loadingThesis: string;
  preparing: string;
  enter: string;
  routeAndWorks: string;
  howToVisit: string;
  pauseEyebrow: string;
  pauseTitle: string;
  pauseMessage: string;
  continueVisit: string;
  fatalEyebrow: string;
  fatalTitle: string;
  retry: string;
  consultRoute: string;
  previousArtwork: string;
  nextArtwork: string;
  works: string;
  home: string;
  help: string;
  visitControls: string;
  joystickLabel: string;
  viewArtwork: string;
  mapTitle: string;
  mapLabel: string;
  presetLabel: string;
  presetPlaceholder: string;
  presetHint: string;
  closeArtwork: string;
  routeEyebrow: string;
  routeTitle: string;
  closeRoute: string;
  routeIntro: string;
  helpTitle: string;
  closeHelp: string;
  desktopTitle: string;
  desktopHelp: string;
  touchTitle: string;
  touchHelp: string;
  tourTitle: string;
  tourHelp: string;
  author: string;
  century: string;
  styles: string;
  deities: string;
  mortals: string;
  museum: string;
  ready: string;
  corridor: string;
  routeCompleted: string;
  loadPhases: Record<"manifest" | "report" | "content" | "scene" | "validated", string>;
  artworkKicker: (order: number, total: number, room: string) => string;
  artworkImageLabel: (title: string, author: string) => string;
  viewFullscreen: (title: string, author: string) => string;
  exitFullscreen: (title: string) => string;
  towards: (title: string) => string;
  towardsPassage: string;
  selection: (title: string) => string;
  visitStarted: (title: string) => string;
  roomChanged: (room: string) => string;
  activeArtwork: (order: number, total: number, title: string) => string;
  completedWith: (title: string) => string;
  navigationPosition: (title: string) => string;
  resetAnnouncement: string;
  pointerLockFailure: string;
  invalidLink: string;
  unknownArtwork: string;
  defaultPause: string;
  webglFailure: string;
  contextLoss: string;
  identityFailure: string;
  missingAsset: string;
  genericFailure: string;
};

const STORAGE_KEY = "virtual-museum-language";

export function readLanguage(storage: Storage = window.localStorage): Language {
  try {
    return storage.getItem(STORAGE_KEY) === "en" ? "en" : "es";
  } catch {
    return "es";
  }
}

export function storeLanguage(language: Language, storage: Storage = window.localStorage): void {
  try {
    storage.setItem(STORAGE_KEY, language);
  } catch {
    // A private or restricted browser may reject storage; the current reload
    // still uses Spanish rather than preventing access to the museum.
  }
}

export function copyFor(language: Language): UiCopy {
  return COPY[language];
}

export function localizeContent(content: MuseumContent, language: Language): MuseumContent {
  if (language === "es") return content;
  return {
    ...content,
    title: "Nymphs: From the Observed Body to Collective Agency",
    thesis:
      "The exhibition traces a journey from the nymph as an isolated body—surprised and contemplated by an external gaze—to the nymph as a subject who acts collectively, seduces, protects, surrounds, or consoles. The conclusion, with Doré's Oceanids accompanying Prometheus, closes the narrative in a deliberate ambiguity between desire, danger, and shared resistance.",
    rooms: [
      { ...content.rooms[0], title: "Observed bodies: the nymph as nature" },
      {
        ...content.rooms[1],
        title: "Nymphs in action: encirclement, desire, and collective resistance",
      },
    ],
    artworks: content.artworks.map((artwork) => {
      const translation = EN_ARTWORKS[artwork.id];
      if (translation === undefined) return artwork;
      return {
        ...artwork,
        ...translation,
        styles: artwork.styles.map((value) => EN_TERMS[value] ?? value),
        deities: artwork.deities.map((value) => EN_TERMS[value] ?? value),
        mortals: artwork.mortals.map((value) => EN_TERMS[value] ?? value),
        museum: artwork.museum === null ? null : (EN_MUSEUMS[artwork.museum] ?? artwork.museum),
      };
    }),
  };
}

const COPY: Record<Language, UiCopy> = {
  es: {
    locale: "es",
    languageLabel: "Idioma",
    pageDescription: "Visita virtual a una exposición de pintura mitológica del siglo XIX dedicada a las ninfas.",
    canvasLabel: "Vista tridimensional del museo. El recorrido y las obras están disponibles en el botón Recorrido y obras.",
    museumEyebrow: "Museo virtual · Pintura mitológica del siglo XIX",
    fallbackTitle: "Museo virtual de Ninfas",
    loadingThesis: "Cargando relato curatorial…",
    preparing: "Preparando los contratos del museo…",
    enter: "Entrar al museo",
    routeAndWorks: "Recorrido y obras",
    howToVisit: "Cómo visitar",
    pauseEyebrow: "Visita en pausa",
    pauseTitle: "Continúa cuando quieras",
    pauseMessage: "El movimiento está detenido. Tu posición no ha cambiado.",
    continueVisit: "Continuar visita",
    fatalEyebrow: "No se pudo abrir el museo",
    fatalTitle: "Error de carga",
    retry: "Reintentar",
    consultRoute: "Consultar recorrido",
    previousArtwork: "Obra anterior",
    nextArtwork: "Obra siguiente",
    works: "Obras",
    home: "Inicio",
    help: "Ayuda",
    visitControls: "Controles de la visita",
    joystickLabel: "Control táctil de movimiento",
    viewArtwork: "Ver obra",
    mapTitle: "Plano del museo",
    mapLabel: "Plano de las dos salas con la posición del visitante y las ocho obras",
    presetLabel: "Ir directamente a una obra",
    presetPlaceholder: "Ir a una obra…",
    presetHint: "También puedes usar las teclas 1–8",
    closeArtwork: "Cerrar información de la obra",
    routeEyebrow: "Recorrido curatorial",
    routeTitle: "Las ocho obras",
    closeRoute: "Cerrar recorrido",
    routeIntro: "Abre cualquier obra en formato accesible. Tu posición en el museo no cambiará.",
    helpTitle: "Controles",
    closeHelp: "Cerrar ayuda",
    desktopTitle: "Escritorio",
    desktopHelp: "WASD o flechas para caminar; ratón para mirar; apunta a la cartela y pulsa E o haz clic. Usa 1–8 para ir a una obra y M para plegar el mapa.",
    touchTitle: "Pantalla táctil",
    touchHelp: "Usa el control izquierdo para caminar, arrastra sobre la vista para mirar y toca la cartela de una obra.",
    tourTitle: "Recorrido",
    tourHelp: "La flecha señala la obra activa. Usa Anterior y Siguiente, abre Obras o pulsa R para volver a la entrada.",
    author: "Autoría",
    century: "Siglo",
    styles: "Estilos",
    deities: "Deidades",
    mortals: "Mortales",
    museum: "Museo",
    ready: "Museo preparado: dos salas y ocho obras.",
    corridor: "Pasaje entre salas",
    routeCompleted: "Recorrido completado",
    loadPhases: {
      manifest: "Validando el manifiesto del visor…",
      report: "Comprobando el informe de Blender…",
      content: "Cargando el recorrido y las reseñas…",
      scene: "Verificando la escena tridimensional…",
      validated: "Preparando cámara, colisiones e interacción…",
    },
    artworkKicker: (order, total, room) => `Obra ${order} de ${total} · ${room}`,
    artworkImageLabel: (title, author) => `${title}, de ${author}`,
    viewFullscreen: (title, author) => `Ver ${title}, de ${author}, a pantalla completa`,
    exitFullscreen: (title) => `Salir de la vista a pantalla completa de ${title}`,
    towards: (title) => `Hacia ${title}`,
    towardsPassage: "Hacia el pasaje",
    selection: (title) => `E · ${title}`,
    visitStarted: (title) => `Visita iniciada. Obra activa: ${title}.`,
    roomChanged: (room) => `Espacio actual: ${room}.`,
    activeArtwork: (order, total, title) => `Obra activa ${order} de ${total}: ${title}.`,
    completedWith: (title) => `Recorrido completado con ${title}.`,
    navigationPosition: (title) => `Posición de visita: ${title}. La obra está frente a ti.`,
    resetAnnouncement: "Has vuelto a la entrada del museo.",
    pointerLockFailure: "El navegador no concedió el control del ratón. Puedes intentarlo de nuevo.",
    invalidLink: "El enlace de obra no era válido y se ha descartado.",
    unknownArtwork: "La obra indicada no pertenece a esta exposición.",
    defaultPause: "El movimiento está detenido. Tu posición no ha cambiado.",
    webglFailure: "Este navegador no ofrece WebGL2. Puedes consultar el recorrido, pero la visita 3D requiere un navegador compatible.",
    contextLoss: "El navegador perdió el contexto gráfico. Recarga la página para reconstruir la visita de forma segura.",
    identityFailure: "Los archivos publicados no pertenecen a la misma construcción del museo. Sincroniza de nuevo los recursos.",
    missingAsset: "Falta uno de los archivos generados. Ejecuta la sincronización de recursos y vuelve a intentarlo.",
    genericFailure: "La escena no ha podido validarse completamente. Reintenta la carga o reconstruye los recursos del museo.",
  },
  en: {
    locale: "en",
    languageLabel: "Language",
    pageDescription: "A virtual visit to an exhibition of nineteenth-century mythological painting devoted to nymphs.",
    canvasLabel: "Three-dimensional museum view. The tour and artworks are also available from the Tour and artworks button.",
    museumEyebrow: "Virtual museum · Nineteenth-century mythological painting",
    fallbackTitle: "Virtual Museum of Nymphs",
    loadingThesis: "Loading the curatorial narrative…",
    preparing: "Preparing the museum contracts…",
    enter: "Enter the museum",
    routeAndWorks: "Tour and artworks",
    howToVisit: "How to visit",
    pauseEyebrow: "Visit paused",
    pauseTitle: "Continue whenever you are ready",
    pauseMessage: "Movement is paused. Your position has not changed.",
    continueVisit: "Continue visit",
    fatalEyebrow: "The museum could not be opened",
    fatalTitle: "Loading error",
    retry: "Try again",
    consultRoute: "View the tour",
    previousArtwork: "Previous artwork",
    nextArtwork: "Next artwork",
    works: "Artworks",
    home: "Home",
    help: "Help",
    visitControls: "Visit controls",
    joystickLabel: "Touch movement control",
    viewArtwork: "View artwork",
    mapTitle: "Museum map",
    mapLabel: "Map of the two galleries showing the visitor's position and the eight artworks",
    presetLabel: "Go directly to an artwork",
    presetPlaceholder: "Go to an artwork…",
    presetHint: "You can also use keys 1–8",
    closeArtwork: "Close artwork information",
    routeEyebrow: "Curatorial tour",
    routeTitle: "The eight artworks",
    closeRoute: "Close tour",
    routeIntro: "Open any artwork in an accessible format. Your position in the museum will not change.",
    helpTitle: "Controls",
    closeHelp: "Close help",
    desktopTitle: "Desktop",
    desktopHelp: "Use WASD or the arrow keys to walk and the mouse to look around. Point at a label and press E or click. Use 1–8 to go to an artwork and M to collapse the map.",
    touchTitle: "Touchscreen",
    touchHelp: "Use the left control to walk, drag across the view to look around, and tap an artwork label.",
    tourTitle: "Tour",
    tourHelp: "The arrow points to the active artwork. Use Previous and Next, open Artworks, or press R to return to the entrance.",
    author: "Artist",
    century: "Century",
    styles: "Styles",
    deities: "Deities",
    mortals: "Mortals",
    museum: "Museum",
    ready: "Museum ready: two galleries and eight artworks.",
    corridor: "Passage between galleries",
    routeCompleted: "Tour completed",
    loadPhases: {
      manifest: "Validating the viewer manifest…",
      report: "Checking the Blender report…",
      content: "Loading the tour and essays…",
      scene: "Verifying the three-dimensional scene…",
      validated: "Preparing camera, collisions, and interaction…",
    },
    artworkKicker: (order, total, room) => `Artwork ${order} of ${total} · ${room}`,
    artworkImageLabel: (title, author) => `${title}, by ${author}`,
    viewFullscreen: (title, author) => `View ${title}, by ${author}, full screen`,
    exitFullscreen: (title) => `Exit the full-screen view of ${title}`,
    towards: (title) => `Towards ${title}`,
    towardsPassage: "Towards the passage",
    selection: (title) => `E · ${title}`,
    visitStarted: (title) => `Visit started. Active artwork: ${title}.`,
    roomChanged: (room) => `Current space: ${room}.`,
    activeArtwork: (order, total, title) => `Active artwork ${order} of ${total}: ${title}.`,
    completedWith: (title) => `Tour completed with ${title}.`,
    navigationPosition: (title) => `Viewing position: ${title}. The artwork is in front of you.`,
    resetAnnouncement: "You have returned to the museum entrance.",
    pointerLockFailure: "The browser did not grant mouse control. You can try again.",
    invalidLink: "The artwork link was invalid and has been discarded.",
    unknownArtwork: "The requested artwork does not belong to this exhibition.",
    defaultPause: "Movement is paused. Your position has not changed.",
    webglFailure: "This browser does not support WebGL2. You can view the tour, but the 3D visit requires a compatible browser.",
    contextLoss: "The browser lost its graphics context. Reload the page to reconstruct the visit safely.",
    identityFailure: "The published files do not belong to the same museum build. Synchronize the assets again.",
    missingAsset: "One of the generated files is missing. Synchronize the assets and try again.",
    genericFailure: "The scene could not be fully validated. Retry loading or rebuild the museum assets.",
  },
};

const EN_TERMS: Record<string, string> = {
  Neoclasicismo: "Neoclassicism",
  Romanticismo: "Romanticism",
  romanticismo: "Romanticism",
  Prerrafaelismo: "Pre-Raphaelitism",
  Simbolismo: "Symbolism",
  Academicismo: "Academicism",
  Luminismo: "Luminism",
  Aretusa: "Arethusa",
  Náyade: "Naiad",
  Dríade: "Dryad",
  Oceánides: "Oceanids",
  Ninfas: "Nymphs",
  Ninfa: "Nymph",
  Nereida: "Nereid",
};

const EN_MUSEUMS: Record<string, string> = {
  "High Museum of Art de Atlanta": "High Museum of Art, Atlanta",
  "De Morgan Centre Londres": "De Morgan Centre, London",
  "Musée d'Orsay de París": "Musée d'Orsay, Paris",
  "Instituto de Arte Clark, Massachusetts": "Clark Art Institute, Massachusetts",
  "Musée d'Orsay, París": "Musée d'Orsay, Paris",
};

type ArtworkTranslation = Pick<
  MuseumContent["artworks"][number],
  "title" | "review_markdown"
>;

const EN_ARTWORKS: Record<string, ArtworkTranslation> = {
  "242071c1640a803bba34c7829e4cb2d7": {
    title: "Arethusa",
    review_markdown: `Arethusa (Benjamin West)
19th century, Neoclassicism (High Museum of Art, Atlanta)

The painting depicts Arethusa, a naiad or water nymph in Greek mythology associated with the spring named after her on the island of Ortygia, near Syracuse.

In Ovid's *Metamorphoses*, Arethusa—nymph and attendant of Artemis—is surprised by the river god Alpheus while bathing. To escape him, she is transformed into a spring. West places the viewer in Alpheus's own position: as the onlooker who has just discovered the nymph, strengthening the myth's narrative effect.

The white cloth partially covering her symbolizes purity and her vow to Artemis, while the red drapery evokes passion, danger, and violence.

The naiad's direct gaze transforms the visual experience into an intimate, provocative exchange. The observer becomes a voyeuristic accomplice intruding upon her divine privacy. This strong line of tension creates a subtle erotic charge with a Romantic undertone. Her flushed cheeks contrast with the ethereal pallor of her fully illuminated skin.

The nymph's gesture of smoothing her hair with both hands creates a second line of tension running from her raised arms down through her torso. Its upward motion counterbalances the descending S-curve of her body.

The branches entering at the upper left provide vertical elements that balance the dominant curves and contribute to the ethereal atmosphere.

The pearly luminosity of Arethusa's skin contrasts dramatically with the deep blues of the background, creating a modelling effect that gives the figure volume and physical presence.

Benjamin West (1738–1820) was born in Springfield, Pennsylvania, into a modest Quaker family. In 1760 he travelled to Italy to study Renaissance and Baroque masters. His work belongs to the British tradition of history painting, grounded in Neoclassicism—classical ideals, decorum, and clear composition—while opening towards Romanticism through its emotional and atmospheric emphasis.`,
  },
  "53be594f9baa45aeaed520524097bcd4": {
    title: "The Dryad",
    review_markdown: `The Dryad (Evelyn De Morgan)
19th century, Pre-Raphaelitism (De Morgan Centre, London)

The painting depicts a dryad, one of the tree nymphs particularly associated with oaks. Said to have emerged from the tree of wisdom in the garden of the Hesperides, dryads were not immortal, but they lived for many years.

De Morgan emphasizes the dryad's verticality, showing her covering her breast like the classical *Venus Pudica*, a characteristic Pre-Raphaelite influence. The purple flowers at her feet refer to the goddess Iris, messenger of the gods, who supplies the clouds with rain and nourishes the trees.`,
  },
  "34c071c1640a8075ae37fb25cf8e6c73": {
    title: "Oceanid",
    review_markdown: `Oceanid (Annie Louisa Swynnerton)
19th century, Symbolism (Cartwright Hall Art Gallery, Bradford)

The painting depicts an Oceanid, one of the three thousand water nymphs born to Oceanus and Tethys. Oceanids are not merely inhabitants of the sea: they are minor deities associated with primordial waters, springs, rivers, clouds, and the currents that fertilize the earth. Swynnerton does not present this Oceanid as a narrative creature tied to a specific episode, but as a symbolic embodiment of water—a female presence emerging from the sea as though she were part of it.

Unlike the Nereids, the fifty daughters of Nereus who inhabited the Mediterranean, the Oceanids' domain extended to all the waters of the earth. Some acquired stories of their own: Metis, Zeus's first wife and the personification of wisdom; Styx, the underworld river whose waters sealed the gods' oaths; and Calypso, the nymph who kept Odysseus on her island for seven years. Most of the three thousand, however, remained collectively anonymous: diffuse forces of wet nature, invisible presences within every current.

The vertical composition places the figure slightly to the right. The nymph looks left, though it is unclear whether she is watching her hand tangled in her hair or something beyond the painting. This ambiguity sends the viewer's gaze diagonally from her face to her hand, creating a strong line of tension.

The high horizon places the viewer low and very close to the nymph, as if floating beside her. Her hair falling to the right creates another descending line of tension in the opposite direction. Together they form a subtle pyramid that stabilizes the composition and evokes classical solidity. The visual weight falls clearly to the right, reinforced by the mountain mass in the background, but the nymph's gaze and the suggestion of a rock or dark shape in the upper-left third provide a counterweight.

The water around the nymph forms a circular structure that invites the eye to revolve around her body in a fluid, perpetual motion. Positive space—the figure and water—dominates, while the negative space of sky and distant mountains provides depth and breathing room.

The palette is rich in vivid blues, greens, reds, mauves, and ochres. Water is the painting's central element: it envelops the figure, reflects light, and seems almost to splash across the picture surface. Frontal light catches the moisture on her skin in small highlights. Flushed cheekbones add warmth and life, while the blues and greens maintain a sense of coolness, movement, and depth.

Annie Louisa Swynnerton (1844–1933) was a British painter trained at the Manchester School of Art and the Académie Julian in Paris. Her style combines a solidly constructed figure with loose, luminous brushwork. *Oceanid* reveals that mixture: the body has volume and presence, while the water is resolved through vibrant marks and shifting reflections.

The work belongs to the context of British Symbolism, while incorporating elements of Pre-Raphaelitism and Impressionism. From Symbolism it takes the female figure as an image bound to myth and nature; from Pre-Raphaelitism, its interest in hair, idealized beauty, and legendary subjects; and from Impressionism, its light, rapid brushwork, and sense of movement. Water and moisture therefore operate not merely as a background, but as the painting's true visual and poetic centre.`,
  },
  "2eb071c1640a80b1acfcca4b11bd756b": {
    title: "Nymph Abducted by a Faun",
    review_markdown: `Nymph Abducted by a Faun (Alexandre Cabanel)
19th century, Academicism (Musée d'Orsay, Paris)

The painting depicts a nymph being abducted by a faun, a creature from the Dionysian retinue—the *thiasos*—that embodies the fusion of human and wild, primal impulse, and unrestrained desire. It captures the enduring Greek conflict between the Apollonian and the Dionysian: order against chaos, reason against instinct, light against shadow. The nymph represents the Apollonian ideal of pure, harmonious, luminous beauty, while the faun embodies the wild and irrational force that bursts in to destroy that harmony.

An ascending diagonal runs through the nymph's arched body, creating a line of tension that suggests both resistance and inevitability. This axis contrasts with the C-curve of the faun, whose body seems literally to consume the nymph, enclosing her in a trap with no escape. Together the two figures construct a sculptural triangle.

Negative space becomes a dense mass of trees on the left, functioning as a *hortus conclusus*, an enclosed garden that isolates and intimates the scene while intensifying the sense of no escape. On the right, the foliage opens to reveal a strip of sky and a low horizon, suggesting a slightly elevated viewpoint. This clearing offers visual relief and balances the darker, more compact weight of the faun on the left.

The foreshortening of the nymph's body is especially striking. Her left arm stretches out in a gesture of despair, seeking a rescue that never arrives, while her head falls back in a mixture of surrender and resistance. The pose heightens her vulnerability, turning her into an object of desire purified by the white light of her own skin.

The palette relies on pronounced contrasts. The nymph has pearly white skin, fully illuminated through soft transitions—a device typical of Cabanel's idealization of the body and association with purity. The faun, by contrast, is built in chiaroscuro: darker and earthier, as though he belonged to a different moral and physical register. His crown of red flowers concentrates the chromatic accent and operates as a sign of passion and desire.

Further details establish the mythological setting: the wild animal skin he wears and the Pan flute refer directly to the world of fauns and satyrs, linked to music, woodland, and instinct.

Alexandre Cabanel (1823–1889) was born in Montpellier, the son of a modest carpenter. His precocious talent led him to the local school of fine arts at the age of eleven. In 1839 a municipal scholarship took him to Paris, where he entered the École des Beaux-Arts in 1840 under François-Édouard Picot, a pupil of Jacques-Louis David.

Cabanel won the Prix de Rome in 1845, allowing him to live at the Villa Medici and absorb the classical legacy directly. On his return he became a favourite painter of the French Second Empire and a professor at the École, training generations of academic artists.

Nineteenth-century Academicism defended the supremacy of drawing over colour, technical perfection over emotional expression, and classical mythology as an inexhaustible source of elevated subjects. It represented the official artistic establishment in direct opposition to the emerging Impressionist movement.`,
  },
  "15b071c1640a80babb88e94d9622e2fc": {
    title: "Nymphs and Satyr",
    review_markdown: `Nymphs and Satyr (William-Adolphe Bouguereau)
19th century, Academicism (Clark Art Institute, Massachusetts)

The painting depicts a group of nymphs—minor female divinities associated with specific natural places such as springs, rivers, mountains, and forests—surrounding a satyr from the retinue of Dionysus.

The nymphs represent grace and beauty, while the satyr represents abandon and lust. Their sensual playfulness contrasts with his comic clumsiness. The scene evokes the tension and attraction between the rational and the instinctive, the spiritual and the carnal.

The composition forms an inverted triangular pyramid, creating a downward sense of movement that emphasizes the nymphs' strength as they overpower the satyr and produce an apparent imbalance. This dynamic contrast disrupts the triangle's usual stability and gives the painting greater vitality. The triangular form is a classical device in academic painting, inherited from the Renaissance to evoke balance and monumentality.

The diagonals formed by the figures' limbs direct the viewer's gaze towards the central encounter between the nymphs and satyr. These lines generate a dynamism that contrasts with the calm landscape behind them. Moving water and the figures' taut poses reinforce the narrative of conflict.

A soft, warm palette highlights the flesh tones against the deep greens of the background. Light concentrates on the human figures, especially the nymphs, illuminating their bodies as a sign of purity and divinity. Chiaroscuro adds depth and articulates their anatomy.

Bouguereau was one of the leading exponents of Academicism, a traditionalist nineteenth-century movement promoted largely by the bourgeoisie. It sought to perpetuate classical ideals of beauty and technique in open opposition to the radically innovative proposals of movements such as Impressionism.`,
  },
  "f6a1f95c4a144aa893febcc1f365ef4f": {
    title: "Hylas and the Nymphs",
    review_markdown: `Hylas and the Nymphs (John William Waterhouse)
19th century, Neoclassicism / Pre-Raphaelitism (Manchester Art Gallery)

The painting depicts Hylas, one of the Argonauts, who was abducted by nymphs captivated by his beauty. Their arrangement and their gazes towards him create an effect of attraction and seduction.

Today I went to the cinema to see *Furiosa*, from the *Mad Max* saga, of which I am a great fan. I am not going to discuss the film, but a painting that appears briefly—this is not a spoiler.

The painting is *Hylas and the Nymphs*, a nineteenth-century work by the British artist John William Waterhouse, now at Manchester Art Gallery.

It portrays Hylas, one of the Argonauts. During the voyage in search of the Golden Fleece, Jason sent him to fetch water. He found a spring inhabited by nymphs who, attracted by his extraordinary beauty, immediately fell in love with him.

As Hylas filled his pitcher, the nymphs drew him into the water and carried him to the depths of the spring. The Argonauts searched for him but never found him; eventually they had to abandon the search and continue their expedition.

The myth of Hylas and the nymphs symbolizes irresistible seduction and sudden loss. His beauty makes him an object of desire and leads to his disappearance.

It can also be read as a reflection on youth and beauty, and on how these qualities may attract both admiration and danger.

The work has a circular composition in which every nymph looks towards Hylas. Their lines of tension converge on him, establishing the Argonaut as the focal point.

The English artist belonged to the Pre-Raphaelite school, a movement that emerged in England in the mid-nineteenth century as a rejection of the academic conventions dominant at the time.

The Pre-Raphaelites regarded the styles before the High Renaissance—before the culmination represented by Michelangelo and Raphael—as an artistic ideal.

The painting evokes an unsettling atmosphere through the nymphs' gazes towards Hylas.

It made the news in 2018, amid the MeToo movement, when it was temporarily removed from display at its museum in response to debates around neo-puritanism—a neo-puritanism that had never before shown much interest in Pre-Raphaelitism.

The idealization of classical beauty—an unreal idealization that seeks only to recall the classical world—has been framed as a problem in contemporary society, whose new language sometimes seems to require the removal of artworks from museums.

It can appear as though art is no longer allowed to provoke troubling emotions, and that we are all treated as minors who need supervision and restricted access to artworks.

That is all. I love both the painting and the Pre-Raphaelite movement. It is unsettling and beautiful at once. Seeing it in a film at the cinema moved me. I know: I am an unusual fellow.`,
  },
  "24a071c1640a809cbd72ef7b265147af": {
    title: "The Nereids",
    review_markdown: `The Nereids (Joaquín Sorolla)
19th century, Luminism (Malacañang Palace, Philippines)

The painting depicts a group of Nereids, the fifty sea nymphs born to Nereus and Doris. They are benevolent personifications of the sea, protectors of sailors, and embodiments of its different aspects—foam, beaches, currents, and more. Here the nymphs surround a vessel in a perfect conjunction of protection, seduction, and the sea's ambivalent presence as both beauty and danger.

The main lines of tension form a strong diagonal through the swimming, slightly ascending Nereids. It creates a dynamic right-to-left movement parallel to the direction of the boat, suggesting a narrative current in which the nymphs propel or follow the vessel.

The left-facing boat enters into dialogue with this diagonal, which guides the viewer first to the foreground figures, then to the foaming sea, and finally to the vessel and the men aboard.

The slightly elevated horizon positions the viewer above the scene, allowing the plane of water to dominate the view and conveying the sea's vast extent.

Positive space is occupied by the figures and boat. The negative space—the pale sky and uniform expanse of sea—acts as a neutral stage that enhances the human masses and the highlights on the waves. The empty sky balances the density of figures in the middle and lower sections.

The warm Mediterranean palette combines blue-greens and sea greens in the water, pearly whites in the Nereids' skin, warm browns and ochres in the boat, and highly diluted pale or indigo blues in the sky. This negative space works as a chromatic cushion.

Sorolla captures magical light and handles the transparency of water with great refinement. Light filters spectacularly through the sea to create transparency and brilliance, evoking volume and texture in the foaming waves.

Joaquín Sorolla y Bastida (1863–1923), trained at the San Carlos Academy in Valencia and later in Rome and Paris, developed a personal style that fused Mediterranean tradition with European innovation. His obsession with light and colour earned him international recognition.

Sorolla transcends conventional stylistic categories. Although academically trained, he incorporated elements of Impressionism—especially in his treatment of light—and Symbolism. His work constitutes a school of its own: Mediterranean Luminism, characterized by the fusion of technical realism, formal idealism, and chromatic sensuality.`,
  },
  "314071c1640a802e8db1eea183048bdc": {
    title: "The Oceanids",
    review_markdown: `The Oceanids (Gustave Doré)
19th century, Romanticism (Musée d'Orsay, Paris)

The painting depicts a group of Oceanids, sea nymphs born to Oceanus and Tethys, who come to console Prometheus chained to a rock, as told in Aeschylus's tragedy *Prometheus Bound*. These nymphs, embodiments of rivers and springs, form the tragedy's chorus and lament Zeus's punishment of the Titan for stealing fire for humanity. In the distance, Prometheus endures the daily attack of the eagle that devours his liver—an eternal torment that ends only when Heracles kills the bird.

This mythological detail emphasizes Prometheus's immortality and the liver's regeneration, an organ now known in modern biology to regenerate through the enzyme telomerase and to recover completely from as little as twenty-five percent of its original mass.

The composition has an ascending pyramidal structure, crowned by the distant silhouette of Prometheus and the eagle on the rock. Yet the focus shifts towards the Oceanids in the middle ground, who form the chorus of lamentation.

The rock is displaced to the left, loading the visual weight on that side, while a group of nymphs arriving from the horizon and diving into the sea acts as a counterweight on the right.

The foreshortened gazes of the nymphs on the rock create crossing lines of tension that generate chaos and motion, like a whirlwind around the stone, accompanied by the movement of the nymphs on the horizon. A subtle spiral guides the viewer's eye in circles, joining surf, rock, and flying figures.

The nymphs gather at the foot of the rock, occupying positive space together with the stone. The rough sea and twilight sky form the negative space, with a mid-height horizon that creates a sense of breadth.

The palette combines cold blue-greens in the sea and the nymphs' skin with earthy tones in the rock. A vivid red in the floral crown worn by a foreground nymph breaks the monotony and draws attention. Diffuse light models the bodies out of the half-shadow, creating a dramatic, melancholy mood.

Gustave Doré (1832–1883) was born in Strasbourg and became renowned for his illustrations of the Bible, Dante, and *Don Quixote*, producing thousands of engravings. Largely self-taught, he achieved enormous commercial success but continually sought recognition as an academic painter.

Doré belongs to late French Romanticism with Symbolist touches. The work fully embodies the Romantic sublime: human smallness before the immensity of sea and stormy sky intensifies the sense of tragic destiny and confronts the viewer with the terrifying grandeur of divine and natural forces.`,
  },
};
