# OpenRattle Agent brand

## Identity

**Product name:** OpenRattle Agent  
**Repository:** `Zdgsd/OpenRattle`  
**Descriptor:** An independent coding-agent research prototype built with Rattle.  
**Primary line:** **A coding agent built with Rattle.**

The word Agent is used in public-facing graphics and copy to distinguish this repository from the separate Open Rattle language fork. Keep the GitHub repository URL unchanged.

## Position

OpenRattle is a Rattle-based coding-agent experiment. The model proposes tool calls; the program's deterministic control layer validates and tracks them before external execution.

The brand should communicate:
- systems engineering rather than consumer AI;
- open research rather than finished-product claims;
- visible constraints and evidence rather than vague trust language;
- independence from Anthropic and the Open Rattle community fork.

Never describe the full agent as formally verified or production-safe. Use specific evidence labels: checker-admitted, tested, compiler-proved, excluded, or unproved.

## Logo concept: the execution R

The mark is a geometric capital R. Its vertical stem and bowl represent the agent identity; its orange diagonal is the execution path; the three short signal bars reference the project's name without using a generic shield, lock, or checkmark.

The symbol must remain recognizable at 16–24 px. Use the SVG source directly; do not rasterize it for README or app icons unless a platform requires raster artwork.

### Color palette

| Token | Hex | Use |
|---|---|---|
| Ink | `#111318` | Main dark background |
| Bone | `#F2EEE6` | Primary light mark and text |
| Signal orange | `#FF6B35` | Execution path and emphasis |
| Slate | `#858995` | Secondary text |
| Paper | `#F7F5F0` | Light backgrounds |

Use ink and bone as the structural colors. Orange is an accent, not a page-wide fill. Do not reintroduce purple/orange gradients; they weaken the technical identity and disappear at small sizes.

### Typography

- Headings: a neutral modern sans-serif, preferably Inter or a system sans-serif fallback.
- Body: readable system sans-serif.
- Code, labels, and evidence metadata: a monospace face such as IBM Plex Mono or the platform monospace fallback.
- Do not embed font files in the repository just for the logo.

## Voice

Write as an engineer documenting a working experiment.

Prefer:
- exact descriptions of what currently runs;
- command output, traces, source links, and reproducible measurements;
- direct statements of limitations;
- one technical point per post.

Avoid:
- "revolutionary", "game-changing", "unbreakable", "hallucination-proof";
- calling the whole agent verified;
- implying Rattle proves model intent or OS behavior;
- "Plan. Code. Verify." as a product promise;
- claims that are not backed by a checked-in experiment.

## Usage rules

- Keep clear space around the mark equal to the width of the R stem.
- Use the full wordmark "OpenRattle Agent" on launch graphics and profile banners.
- Use the icon alone for repository artwork and compact avatars.
- On dark backgrounds use the default SVG. On light backgrounds put the SVG on a solid ink tile; do not recolor the bone stroke to a low-contrast gray.
- Do not place the logo beside Anthropic, OpenCode, or Open Rattle marks in a way that implies endorsement or shared ownership.

## Files

- `assets/branding/openrattle-icon.svg`: primary square mark.
- `assets/branding/social-card.svg`: editable 1200 × 630 social preview source.
- `docs/BRAND.md`: this guide.
