# OpenRattle Agent identity

## Name and description

**Public name:** OpenRattle Agent  
**Repository:** `Zdgsd/OpenRattle`  
**One-line description:** A coding agent built with Rattle.  
**Technical line:** The model proposes tool calls; a Rattle state machine owns the deterministic control loop.

Use “OpenRattle Agent” in public graphics and launch copy to distinguish this project from the separate Open Rattle community language fork. Keep the repository URL unchanged.

## Position

OpenRattle is an independent Rattle-native coding-agent research prototype. The distinctive idea is structural: the tool-call control logic is part of the agent and is written in Rattle, rather than being an external verification service attached to a conventional agent.

The brand should communicate:

- systems engineering, not generic AI;
- concrete implementation, not futuristic promises;
- machine-checkable rules, not claims that a model is trustworthy;
- open research, with proof and runtime boundaries stated clearly.

## The mark: control-flow R

The icon is a geometric R. The vertical stem and upper bowl establish the letter; the lime diagonal is the execution path; the outlined node marks the point where the path leaves the state-machine body. Three short bars reference the “rattle” signal.

The mark uses three visual parts only. It must remain legible at favicon size. Do not add a shield, lock, sparkle, brain, robot face, gradient, or generic checkmark.

## Palette

| Token | Hex | Use |
|---|---|---|
| Ink | `#0B0F12` | Primary background |
| Warm white | `#F2F0E8` | Main mark and text |
| Acid lime | `#C9F36A` | Execution path and state emphasis |
| Muted sage | `#A6B0A9` | Secondary text |
| Slate | `#394448` | Dividers and borders |
| Paper | `#F5F4EE` | Light surfaces |

Ink and warm white carry the identity. Lime is an accent; it should point to a path, state, or important technical detail rather than fill whole sections.

## Typography

- Headings: Inter or a neutral system sans-serif.
- Body copy: system sans-serif with comfortable line length.
- Code, labels, and evidence metadata: IBM Plex Mono or system monospace.
- Do not add font files just to render the logo.

## Voice

Write like an engineer explaining a real implementation.

Prefer:
- what the current branch actually runs;
- exact file paths, commands, traces, and test output;
- clear distinctions between implementation, test, proof, and unproved boundaries;
- direct acknowledgment of limitations.

Avoid:
- “revolutionary”, “game-changing”, “unbreakable”, “hallucination-proof”;
- “fully verified agent” or “formally verified coding agent”;
- “secure by design” while the process runner is unconfined;
- unsupported claims about lower error rates, speed, or model quality;
- vague lines such as “the future of coding”.

## Usage

- Use the square SVG as the avatar and repository mark.
- Use the social-card SVG as a source for link previews and launch graphics.
- On light backgrounds, place the icon on its ink tile; do not recolor the white stroke to low-contrast gray.
- Keep the full public name “OpenRattle Agent” on launch graphics.
- Do not position the mark beside Anthropic, OpenCode, or Open Rattle marks in a way that implies endorsement or shared ownership.

## Source files

- `assets/branding/openrattle-icon.svg`: square icon.
- `assets/branding/social-card.svg`: editable 1200 × 630 social card.
- `README.md`: canonical project explanation.
