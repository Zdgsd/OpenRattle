# OpenRattle Agent identity

## Name and description

**Public name:** OpenRattle Agent  
**Repository:** \`Zdgsd/OpenRattle\`  
**One-line description:** A coding agent built with Rattle.  
**Plain-language message:** A coding agent with built-in checks.

Use “OpenRattle Agent” in public graphics and launch copy to distinguish this project from the separate Open Rattle community language fork. Keep the repository URL unchanged.

## Position

OpenRattle is an independent Rattle-native coding-agent research prototype. Its defining idea is practical: the agent has a rule-checking step between an AI suggestion and a tool action.

Explain this to general audiences in simple language:
- the AI suggests what to do;
- OpenRattle checks the request against explicit rules;
- an accepted request reaches the tool;
- the agent tracks the result and its action limit.

For technical audiences, explain that the tool-call control logic is written in Rattle, with selected properties expressed in AnTT.

Do not present the prototype as categorically better than every other agent. Describe the concrete design advantage: clearer rules, testable behaviour, and explicit limits built into the agent.

## The mark: mechanical R

The icon is a bold geometric R with a gear in its bowl and an orange forward path. The letter stands for the agent; the gear references the rule-checking mechanism; the orange path marks an action moving through the system.

The mark should be recognizable at favicon size. Keep the silhouette simple and high contrast. Avoid shields, locks, sparkles, brains, robot faces, gradients, and generic checkmarks.

## Palette

| Token | Hex | Use |
|---|---|---|
| Ink | \`#101112\` | Primary background |
| Warm ivory | \`#F2EEE6\` | Main mark and text |
| Signal orange | \`#FF6B1A\` | Gear hub, path, arrows, emphasis |
| Muted grey | \`#AAA39B\` | Secondary text |
| Border | \`#49433C\` | Dividers and panel outlines |
| Paper | \`#F5F2EB\` | Light surfaces |

Ink and ivory carry the identity. Orange is a focused accent for the gear, an action path, or one important word. Do not use lime or purple gradients.

## Typography

- Headings: Inter or a neutral system sans-serif.
- Body copy: readable system sans-serif.
- Code, labels, and evidence metadata: IBM Plex Mono or system monospace.
- Use short headlines, ample whitespace, and strong contrast.

## Voice

Write like an engineer explaining a real project to another person.

Prefer:
- short, concrete sentences;
- everyday analogies when explaining technical ideas;
- exact implementation status;
- clear distinctions between implemented, tested, checker-admitted, proved, and unproved;
- honest explanations of the current security boundary.

Avoid:
- “Model output is not control flow” as a public-facing slogan;
- “revolutionary”, “game-changing”, “unbreakable”, “hallucination-proof”;
- “fully verified agent” or “verified execution”;
- “secure by design” while the process runner is unconfined;
- unsupported claims about fewer coding errors, higher success rates, or speed;
- competitor attacks or claims that all other agents are unsafe.

## Usage

- Use the square SVG as the avatar and repository mark.
- Use the social-card SVG as a source for link previews and launch graphics.
- Use the mechanical R and orange checkpoint/path consistently across the README and social posts.
- On light backgrounds, place the icon on its dark tile; do not recolor the ivory stroke to low-contrast grey.
- Keep the full public name “OpenRattle Agent” on launch graphics.
- Do not position the mark beside Anthropic, OpenCode, or Open Rattle marks in a way that implies endorsement or shared ownership.

## Source files

- \`assets/branding/openrattle-icon.svg\`: square icon.
- \`assets/branding/social-card.svg\`: editable 1200 × 630 social card.
- \`assets/branding/control-path.svg\`: README architecture graphic.
- \`README.md\`: canonical project explanation.
