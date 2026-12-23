# OpenRattle Agent: distribution playbook

**Purpose:** turn a technically unusual research prototype into something developers can understand, inspect, run, discuss, and contribute to. This is a discovery plan, not a promise of virality.

**Canonical repository:** https://github.com/Zdgsd/OpenRattle  
**Public description:** A coding agent built with Rattle.  
**Current positioning:** the model proposes tool calls; a Rattle state machine owns the deterministic control loop.

## 1. The story

The project should own one memorable sentence:

> The model is probabilistic. The tool-call control plane does not have to be.

Then explain the actual work:

OpenRattle is an independent coding-agent prototype whose tool-call control logic is written in Rattle. It tracks dispatch, call identity, pending results, and the configured tool budget. Selected properties are expressed in AnTT and checked in CI.

The interesting distinction is structural. This is not a conventional Python or TypeScript agent with a Rattle checker bolted on. Rattle is part of the agent's own control path.

Keep the claim narrow. The provider, session, and process boundary remain unproved; the package and REPL are configured unproved; the shell runner is not sandboxed. Do not market the project as a fully verified or secure coding agent.

## 2. The three strongest content angles

### A. The unusual architecture

**Question:** what changes when the tool-call state machine is written in Rattle?

Show the relevant source, the call lifecycle, and the transition table. Explain why the model's output is treated as input to a deterministic program rather than as trusted control flow.

### B. Proof boundaries, not proof theatre

**Question:** what does the current proof pass establish, and what does it leave outside the boundary?

Show the exact CI run, the checked AnTT declarations, the negative control, and the modules excluded from the proof-enabled target. A technically honest limitation is stronger than a broad claim that a careful reader can disprove.

### C. Reproducible agent evaluation

**Question:** does the additional control logic measurably improve task outcomes, and what does it cost?

Only publish benchmark results after the task set, harness, model identifier, prompts, raw records, run order, and reproduction instructions are checked in. Report per-task and per-family outcomes, not only one headline percentage. Separate deterministic state-machine tests from model-dependent tasks.

Do not publish local benchmark figures as if they were independently reproducible repository results. Do not combine separate experiments or different benchmark suites into one number.

## 3. Make the repository convert

The README is the landing page. Keep the path from first glance to first useful result short:

1. Understand the idea in five seconds.
2. See a small architecture diagram.
3. Understand what is implemented and what remains unproved.
4. Reach a working clean-checkout command.
5. Inspect the AnTT gate and negative controls.
6. Find a concrete issue or test to contribute to.

### Suggested GitHub description

> A coding agent built with Rattle, exploring machine-checkable control of AI tool execution.

### Suggested repository topics

Use only topics that match the code:

- rattle
- coding-agent
- ai-agents
- formal-methods
- tool-calling
- agent-runtime
- program-verification
- llm-tools
- open-source

Do not use opencode as a topic. Mention the project's inspiration in prose, but avoid metadata that suggests an official port or affiliation.

### Evidence that belongs near the top

- The [AnTT specs workflow](https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml).
- A short terminal recording showing a clean setup, one normal tool call, and a negative control being rejected.
- The [tool-loop transition table](TOOL-LOOP-TRANSITIONS.md).
- A compact explanation of what is proved, what is checker-admitted, and what remains unproved.

The SVG social card in assets/branding/social-card.svg is the source for link previews and post graphics. Export a PNG only when a platform requires raster media.

## 4. The proof-led demo

The most shareable unit should be a concrete demonstration, not a slogan.

Make a 30–60 second screen recording:

1. Show the repository and the exact commit.
2. Run the clean-checkout setup and the AnTT gate.
3. Show the successful check.
4. Show the intentionally invalid specification being rejected by the negative control.
5. Briefly show the Rattle tool-loop source and the matching transition-table row.
6. End on the explicit boundary: the control modules have a defined proof scope; the whole agent is not proved and the shell runner is not sandboxed.

Keep the terminal readable. Do not show API keys, local file paths containing personal information, or private environment variables. Do not edit out a failed run if it materially changes the result; explain it.

A second short demo can show the actual REPL receiving a model tool request, executing the registered tool, and returning its result. Use a disposable repository and a local test endpoint.

## 5. Channel strategy

### GitHub

GitHub is the canonical home. Every external post should link directly to the relevant file, commit, workflow, or issue—not only to the repository root.

Maintain a small number of useful issues. Good community tasks include:
- add a deterministic test for a specific transition;
- reproduce a proof gate from a clean environment;
- review one AnTT obligation against its Rattle contract;
- identify a provider-boundary failure with a minimal test case;
- improve the first-run experience without weakening the trust boundary.

A useful issue asks for a concrete result. Do not label deep proof or security work as a beginner task.

### Rattle and formal-methods communities

This is the most qualified first audience. Lead with source code, the transition table, a checker result, or a precise question about a Rattle contract. Ask for technical criticism, not endorsements. Give upstream maintainers enough context to distinguish this agent from the separate Open Rattle language fork.

### Dev.to and technical blogs

Write an engineering note around one real change. Good titles:

- I put a coding agent's tool-call state machine in Rattle
- What a negative control tells you about an agent's control plane
- The difference between checking a specification and proving an implementation
- How to report an agent benchmark without hiding the failure categories

A useful article includes a code excerpt, a diagram, a command, the result, the limitations, and links to the exact source revision. Avoid a generic launch article.

### Reddit

Post only where the topic and subreddit rules fit. Read each community's self-promotion and link rules immediately before posting. Disclose that you are the author.

Do not copy the same launch post into several subreddits. A post should make sense as a technical discussion even if nobody clicks the link. Some communities use a 10% self-promotion guideline; the rule is not universal. Reddit defines spam to include repetitive unwanted posting, including manual repetition across communities.

Official references:
- https://support.reddithelp.com/hc/en-us/articles/28012014962580-How-do-I-keep-spam-out-of-my-community
- https://support.reddithelp.com/hc/en-us/articles/360043504051-Spam

### Hacker News

Use a regular technical submission or Show HN only when the project is ready for the chosen format.

Show HN is for something people can try. Before using it, verify the clean-checkout path, make the first run understandable, provide a short demo for the CLI, and be present to answer detailed questions. A local model endpoint is a real prerequisite; state it plainly.

**Important:** Hacker News explicitly says not to use generated text or AI-edited text in submissions or comments, and not to automate posting. Write every HN title, submission, and comment yourself. Do not paste a generated draft into HN. Do not solicit votes, comments, or coordinated engagement.

Official references:
- https://news.ycombinator.com/showhn.html
- https://news.ycombinator.com/newsguidelines.html

### X, Bluesky, and LinkedIn

Use the founder's own account. Post a short screen recording or a single technical finding, not a generic announcement. The best sequence is:

1. The problem: model output is not trustworthy control flow.
2. The implementation: the tool-call loop is written in Rattle.
3. The evidence: a specific contract and negative control.
4. The boundary: what the current proof does not establish.
5. The invitation: one precise engineering question.

A short-form copy seed for these platforms (rewrite it in your own voice):

> Most coding-agent demos focus on what the model can do. I got interested in the part after the model answers: who checks the tool call, keeps its ID straight, and stops the loop when its budget is gone? OpenRattle is my attempt to put that control loop in Rattle and give selected invariants explicit contracts. The prototype is early; the whole agent is not proved and the shell runner is not sandboxed. I'm trying to make that boundary inspectable rather than pretending the model is safe.

Do not post the same copy everywhere. Change the angle to fit the platform and the discussion.

### Product Hunt and broad launch directories

Wait until there is a low-friction install, a clear demo, and a safer execution boundary. A research REPL can earn attention from technical communities before it is ready for a broad product launch. Directory submissions should be relevant and accurate; do not submit it to every available list.

## 6. A launch sequence that earns attention

### Before posting

- Confirm the current main branch passes the AnTT workflow.
- Confirm the documented clean-checkout steps on a separate machine or clean environment.
- Record the terminal demo.
- Check that the README matches the current code and proof status.
- Publish the social card and a short technical article.
- Prepare two or three concrete issues that welcome outside review.
- Remove any unsupported performance or security claim from titles, graphics, and copy.

### First wave

1. Publish the technical note on the Rattle-native control-loop design.
2. Share the note in a relevant Rattle/formal-methods venue, with a specific question.
3. Publish one platform-tailored post with the demo clip.
4. Add a Reddit discussion only where rules permit and the author can participate.
5. Consider Hacker News once the run path and demo are clear; write its text personally.

### After the first wave

- Stay in the discussions and answer technical questions.
- Turn valid criticism into issues or tests.
- Publish corrections when the code changes.
- Ask one or two technically relevant developers to reproduce one precise check.
- Follow up only when there is a new result, not just because the previous post is old.

A substantive technical update once a week is enough. A useful project should not need daily filler.

## 7. Measure whether reach becomes participation

Track the same time window before and after each substantial post.

| Metric | Why it matters |
|---|---|
| Unique repository visitors | Reach |
| Stars per unique visitor | README and positioning conversion |
| Clones and repeat visits | Intent to try |
| Forks | Intent to experiment |
| Outside issues and pull requests | Community participation |
| Independent clean-checkout reproductions | Technical credibility |
| External links and citations | Reputation beyond the author's accounts |
| Useful technical replies | Whether the topic reached the right people |

Stars are a signal, not the objective. A post that generates stars but no clones, questions, outside reproductions, or contributions has not created a working community.

## 8. Reputation rules

Never:
- buy stars, followers, votes, or comments;
- use vote rings, engagement pods, fake accounts, bots, or mass DMs;
- mass-post identical copy;
- hijack unrelated issues or discussions;
- hide failures, exclusions, or unproved boundaries;
- claim the whole agent is verified or safe;
- publish benchmark numbers without the underlying method and records.

Always:
- show the exact source revision and command;
- link to evidence instead of asking people to trust a graphic;
- disclose authorship;
- tailor each post to the community;
- answer criticism with tests or corrections;
- contribute upstream when a fix benefits another project.

The goal is to become the repository people cite when discussing formal methods at the agent/tool boundary. Stars should follow useful work and reproducible evidence.
