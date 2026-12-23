# OpenRattle distribution and developer marketing plan

**Purpose:** make the project discoverable, understandable, runnable, citable, and worth contributing to. Stars are an outcome of useful distribution, not the operating objective.

**Primary repository:** https://github.com/Zdgsd/OpenRattle  
**Positioning:** an independent coding-agent experiment built with Rattle.  
**As of:** 2026-12-23.

## 1. The audience

Prioritize developers who already understand one of these problems:

1. **Rattle and formal-methods developers** — interested in contracts, proof obligations, compiler behavior, and proof boundaries.
2. **Coding-agent and harness builders** — interested in tool-call lifecycle, budgets, authorization, deterministic state, and reproducibility.
3. **Systems and security engineers** — interested in the boundary between model output and process execution.
4. **Local-inference developers** — interested in the effect of tool orchestration and context size on agent cost and behavior.

Do not target a generic "AI audience." The project is too early for broad consumer messaging.

## 2. One story, three layers

### One-sentence description

OpenRattle is an independent coding-agent experiment built with Rattle, exploring whether the control logic between a model and its tools can be made explicit and machine-checkable.

### The hook

Models are probabilistic. The state machine that accepts or rejects their tool calls does not need to be.

### The proof

Show the Rattle source, the AnTT declarations, the negative controls, the exact CI run, the benchmark method, and the raw outcomes. Distinguish a specification check from an implementation-level proof and both from end-to-end agent performance.

Do not use the user's earlier 154-run benchmark numbers as public results until the benchmark design, raw traces, task definitions, model identity, baseline, and reproduction instructions are checked into the repository and independently rerunnable. Do not combine those figures with the separate 30-task benchmark harness in PR #7.

## 3. Conversion path

A visitor should move through this sequence:

1. **Recognize:** understand what OpenRattle is in five seconds from the name, tagline, and README.
2. **Trust:** see what is implemented, what is checked, and what is unproved without hunting through the repository.
3. **Try:** clone from a clean machine and run the documented check or prototype without sibling-directory guesses.
4. **Inspect:** open a short architecture diagram, one trace, and the raw evidence.
5. **Participate:** find one small open issue, a good-first contribution, or a concrete review question.
6. **Return:** see meaningful release notes and a changelog rather than repeated promotional posts.

The README is the front door. Every launch channel must link to the same canonical README and evidence.

## 4. Distribution channels

### GitHub — primary channel

- Keep the README's first screen focused on the use case, architecture, current status, and quick start.
- Maintain a successful AnTT workflow badge and Apache-2.0 license badge.
- Add repository topics only when they match the code: `coding-agent`, `rattle`, `ai-agents`, `formal-methods`, `tool-calling`, `agent-runtime`, `proof-engineering`, `open-source`, `terminal`, `llm-tools`, `machine-checkable`.
- Remove misleading topics such as `opencode` if they imply an official port or affiliation. Mention inspiration in prose, not metadata.
- Use a release only when a clean clone, reproducible checks, and a documented smoke test all pass.
- Keep issues narrow and actionable. Label a small number of genuinely independent starter tasks; do not label complex proof work "good first issue."
- Publish raw benchmark files and a versioned manifest, not only screenshots or a headline number.
- Keep the made-with-Rattle directory listing accurate when implementation status changes.

### Hacker News

Use **Show HN** only once a developer can try a real build or demo immediately. A research note by itself is a regular technical submission, not a Show HN product launch.

A worthwhile submission should contain:
- a working clean-checkout path;
- a direct link to the repository or an interactive demo;
- a short, original explanation of the problem and what is new;
- reproducible evidence and known limitations;
- a maintainer present to answer technical questions.

The current Hacker News guidelines say not to use the site primarily for promotion, not to automate posting, and not to submit generated text. The author must write the final HN submission personally. Do not ask for votes or coordinate voting.

Reference: https://news.ycombinator.com/newsguidelines.html

### Reddit

Treat each subreddit as a separate community with separate rules. Read its promotion, link, title, and account-history rules before posting.

Use Reddit to answer existing technical questions first. A post should teach a useful idea even if the reader never opens OpenRattle. A good topic is a concrete experiment: what happens when the dispatcher rejects duplicate IDs, or how the negative control catches a weakened contract.

Reddit's official guidance says promotional content is not inherently spam, but subreddit rules differ; some communities use a 10% self-promotion guideline. Repeated unsolicited or mass-posted content can be treated as spam. Never cross-post identical promotional copy across many subreddits.

References:
- https://support.reddithelp.com/hc/en-us/articles/28012014962580-How-do-I-keep-spam-out-of-my-community
- https://support.reddithelp.com/hc/en-us/articles/205926439-Reddiquette

### Dev.to / technical blogs

Publish substantive engineering notes, not a generic launch article. Strong article candidates:

- "Why I put an AI agent's tool-call state machine in Rattle"
- "What an AnTT negative control actually tells you"
- "The difference between checker admission and proving an implementation"
- "How to benchmark agent control overhead without hiding failure categories"

Each article should include a runnable command, a real code excerpt, a diagram, a result, and limitations. Keep the repository as the canonical source; link back to exact commits and files.

### X / Bluesky / LinkedIn

Use the founder's personal account, not a faceless project persona. Post a single concrete development result at a time:

- a new proof obligation and its negative control;
- a clean-checkout reproduction;
- a benchmark method and raw trace;
- a bug found by the baseline;
- a technical correction after community review.

A good post gives the reader a finding before asking them to visit the repository. Avoid daily "building in public" filler and repeated link-only posts.

### Product Hunt

Do not launch yet. Product Hunt is appropriate after the project has a dependable first-run experience and an obvious demo. The current product is a research prototype with an unconfined shell boundary. Launching too early creates attention that the product cannot convert into successful use.

Product Hunt's current guidance emphasizes real engagement and disallows paid or inauthentic upvotes. Build relationships by participating before a launch; do not buy votes or use vote groups.

Reference: https://help.producthunt.com/en/articles/17734306-1-how-product-hunt-works

### Ecosystem directories and lists

The repository is already listed at https://madewithrattle.com/p/zdgsd-openrattle. Keep this listing current.

Submit to an "awesome" list or developer directory only when the project satisfies that list's scope and the entry adds useful information. A relevant inclusion with a one-line description and evidence link is more useful than dozens of low-quality submissions.

## 5. Content operating system

Use a weekly research-to-content loop:

1. Pick one real repository change or experiment.
2. Write down the question, baseline, method, exact result, and limitation.
3. Attach the evidence: commit, checker output, trace, issue, or benchmark artifact.
4. Publish one substantial technical note.
5. Derive one or two shorter, platform-specific posts from that note. Do not copy-paste the same text everywhere.
6. Reply to technical questions and criticism with evidence or a correction.
7. Update the README or docs when the answer changes the project.

A sustainable cadence is one substantial technical update and one concise progress note per week. More volume is not the objective.

## 6. First 30 days

### Stage A — make the repository convert

- Merge the branding and README work only after the PR checks pass.
- Merge the clean-checkout AnTT workflow and keep the evidence artifact available.
- Review PR #10's proof claims and make the accepted scope precise.
- Finish and publish the benchmark harness with raw output; keep the original experiment and this harness distinct.
- Add one short terminal recording showing a successful check and a rejected negative control.
- Add a contribution issue that can be completed without deep Rattle proof expertise.

### Stage B — earn technical references

- Publish one deep technical article with commands and source links.
- Write one Rattle community update focused on a useful result, not a star request.
- Answer relevant GitHub issues in adjacent agent, type-safety, formal-methods, and systems projects.
- Ask one or two technically relevant developers to independently reproduce a specific claim. Ask for review, not endorsements.
- Update the ecosystem listing with the strongest current evidence and exact trust boundaries.

### Stage C — make one public launch

When the clean clone, demo, and evidence pass:
- submit a personal, original Show HN post;
- publish a technical Reddit post only where rules allow it;
- publish the same underlying finding in a longer Dev.to or blog article, written for that audience;
- share the demo and evidence through the founder's social accounts;
- respond to every substantive comment.

Do not schedule all channels for the same minute. Each community gets a tailored post and real-time replies.

## 7. Measurement

Track these weekly:

| Metric | What it tells us |
|---|---|
| GitHub unique visitors | Reach |
| Star conversion per unique visitor | Whether the repository presentation earns a bookmark |
| Clones and repeat traffic | Intent to try |
| Forks | Intent to experiment or extend |
| Outside contributors and merged PRs | Community formation |
| Independent reproductions | Technical credibility |
| External links and citations | Reputation beyond your own accounts |
| Issues with reproducible reports | Product engagement quality |
| Social link clicks and qualified replies | Channel effectiveness |

Stars alone are a poor operating metric. A viral post that produces stars but no clones, forks, questions, or independent reproduction has not built a project community.

Use GitHub's traffic and referral data for repository behavior. Use connected social analytics for post-level reach and click data where platform permissions expose them. Compare like-for-like time windows; never add impressions from different platforms into one audience number.

## 8. Rules that protect reputation

Never:
- buy stars, upvotes, followers, or comments;
- join star-for-star or vote-exchange schemes;
- use bots, fake accounts, engagement pods, or mass DMs;
- mass-post identical copy or hijack unrelated issues;
- ask maintainers to merge work as a favor;
- hide failures, exclusions, or unverified boundaries;
- use "verified" as a general marketing adjective.

Do:
- show the actual commit, command, and output;
- correct claims publicly when new evidence changes them;
- contribute upstream when the work helps another project;
- ask precise technical questions;
- make each promotion independently useful to the community.

The growth target is a reputation for useful, reproducible Rattle and agent-systems work. Stars should follow that reputation.
