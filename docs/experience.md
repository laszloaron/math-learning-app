# My experience

## Tools used
Claude Code (VS Code extension) for planning, implementation and testing; a Manim CE skill (security-reviewed before use), small `AGENTS.md` files per folder, Claude Code permission settings that limit the agent to the plan, and the `llm-shim`, which lets the Claude Code CLI stand in for OpenAI during development.

## The Idea
I wrote down the idea first in great detail. Every idea that came to my mind: the functionalities, the UI look, and the architectures or algorithms / LLM pipeline.

## Plan from Idea
The next step was to make my idea an executable plan. I decided to write user stories with Claude. On my first attempt I only asked him to generate user stories from the description, but it turned out that it was not enough, and the result was not in the user story format. So I opened a new session and first asked him to explain the purpose and structure of user stories. With this information loaded in the context, I asked him to grill me and ask questions about what is unclear. Claude asked a lot of questions. After I answered them, the precise user stories were created. The motivation behind this process is that the model gets a very good picture of what exactly I need.

## Creating plans
The first documentation was the user stories, but then I created some others, like the architecture, the UI look and the working of the algorithms and pipelines.

### Video generation algorithm
First I searched for already existing Manim CE skills and MCP servers. Then I designed an algorithm on my own, without Claude, to collect my ideas without being influenced by AI. Then I had a discussion with Claude Code about the algorithm. After he also had a plan, I gave him my own plan and asked him to combine the ideas of the two, if needed. It turned out that I had some ideas which Claude did not include.

## Plan the other pipelines
I followed a similar method here, but in a different order: Claude generated the ideas first, and I added mine afterwards.
1. Generate the ideas with Claude
2. Add my ideas and combine them.
3. Save them in a separate file.
4. Plan the prompt for each LLM step or node and add it to the pipeline files.

## Planning the project architecture
This was also saved in a separate file. My first idea was that the model runs locally for the web app, through a locally running LLM gateway in a Docker container with the needed REST API endpoints (this changed later, see *Planning the backend*). This concept was hard to explain, because Claude gave back a slightly different plan every time from what I wanted. Through the planning I asked Claude to ask me questions if something was unclear.


## Planning the backend
I asked Claude for a detailed backend plan: database tables, views, classes and how they connect. It was saved in `docs/backend.md`. While reviewing it, I found that it did not fit what I really wanted, so the architecture changed several times:
1. **Self-hosted, one user per installation** (the first plan): every learner runs everything locally with their own Claude subscription. I wanted several users with login, so Claude added accounts. But then all accounts would share one Claude subscription, which is against the terms.
2. **Hosted website + a local LLM server for each user:** I wanted the backend to call `localhost`. Claude explained that a hosted backend's `localhost` is the server, not the user's computer. My idea of a router in the browser would work, but it would be fragile: it only works while the tab is open, and answer keys would be visible in the browser.
3. **Final: a hosted app on my Hostinger VPS with bring-your-own API key (OpenAI).** OpenAI has much cheaper models (e.g. gpt-5-nano). Registration is invite-only. The Claude Code CLI is used only in development, wrapped as an OpenAI-compatible server, so dev and production run the same code. The learner chooses the model for the steps with a major impact on the result (explanation, video planning and code, test generation, Q&A answers); helper steps use cheap default models.
---
*What worked well*: I said "do not rewrite anything yet, first clear up what will change". Claude listed all the changes doc by doc, I made the decisions, and only then were all the docs rewritten in one pass. This kept the docs consistent.

*What I learned*: I should check early where each component runs and who pays for what. My misunderstanding about `localhost` cost several planning rounds. When Claude points to a technical limit (like `localhost` or the subscription terms), I should check it first instead of arguing: it usually turns out that what I want is not possible, or there is a much simpler solution. On design ideas it is different: my own video algorithm had ideas that Claude missed.

## Planning the other parts
The next step was to make the plans more precise before the implementation: backend, frontend, llm-shim, sandbox.

## Review the plans
There are a lot of plans now, so I could start the implementation, but before I start I want to avoid any misunderstanding, contradiction and scope drift. Claude found some contradictions between the docs; I decided each one, and the docs were updated before any code was written.

## Implementation plan
With all the plans reviewed, I asked Claude for an implementation plan, not for the implementation itself. My prompt set these requirements:
- Five big steps, each one checked on its own. Every step has a clear goal and is reviewed when it is finished. Each step is split into substeps, and each substep has its own goal and tasks.
- Step 1 is the chassis of the project. The four main folders (`backend`, `frontend`, `sandbox` and `llm-shim`). Each folder gets an `AGENTS.md` file based on the docs. I asked to keep these files small, because a big `AGENTS.md` can easily fill the agent's context. The Docker and config files are also created in this step, based on `architecture.md`.
- Steps 2–5 implement the four parts. I didn't give the order or the substeps. I asked Claude to work them out.

I also set up the permissions in the Claude Code settings, so that Claude can't do anything the plan doesn't allow.

I asked the agent to implement only one step at once.

## Implementation and testing
Claude implemented the plan step by step, and after each step we tested it together before I signed it off. No code had to be fixed by hand, because the specification was detailed enough; the issues found in testing (e.g. the storyboard pace window, the lower word target of the *from the beginning* explanations) were decided by me and fixed by Claude.
