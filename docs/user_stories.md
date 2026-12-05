# User Stories – Math Micro-Lessons App

**Source:** `microlessons_agent.txt` (section "Customer wants this") + clarification Q&A (2026-12-04).
**Scope:** user-facing behaviour only — no algorithms or technology choices.
**Role:** there is a single role, the **learner**. The app is a hosted website; learners join with an invite from the owner (US-40), and each learner uses their own LLM API key (US-43). The owner manages invites with server commands, not in the app.
**Priority (MoSCoW):** **Must** = required for the first release, **Should** = important, **Could** = nice to have.

---

## Glossary

| Term | Meaning |
|---|---|
| **Topic** | One math concept the learner asked for. It owns its explanation, videos, tests and one Q&A session. |
| **Prerequisite** | A topic the chosen topic directly builds on (e.g. *Eigenvectors* is a prerequisite of *SVD*). |
| **New topic config** | The panel where a topic is set up before generation. Nothing is saved until generation starts. |
| **Detail level** | *Refresh* (short recap for someone who learned it before) or *From the beginning* (full explanation). |
| **Q&A panel** | The side chat on the right where the learner asks questions about the open topic. |
| **Practice mode / Exam mode** | The two ways to take a test (see Epic 6). |
| **API key** | The learner's own key for an LLM provider (OpenAI in v1). Every generation is paid with it. |
| **Model** | The LLM that does a generation. The learner chooses it in each config panel (US-10, US-19, US-26, US-32); helper steps use the defaults from the settings (US-46). |

## Layout

- **Left:** topic history sidebar + "New topic" button.
- **Middle:** the open topic (title, prerequisites, explanation, Video / Test / Ask buttons). Exam-mode tests also open here.
- The **Video, Test and Ask buttons work only once the explanation is shown** (US-16). Before that they are disabled, with the tooltip *"Read the explanation first."* Videos, tests and answers all build on the explanation.
- **Right:** Q&A panel and practice-mode tests (both may be open at the same time).

---

## Epic 1 – Account & topic history

### US-01 Log in · Must
**As a** learner, **I want** to log in with my own account, **so that** I see only my own topics, tests and Q&A sessions, although other learners use the same website.
- **Given** I am not logged in, **then** I see only the login page; nothing else of the app is reachable.
- **When** I enter a correct username and password, **then** the app opens with my topic history.
- **When** the username or password is wrong, **then** I see one general error message (it doesn't say which of the two was wrong).
- I stay logged in on this browser until I log out or the login expires.
- I never see, open or find another learner's topics, videos, tests or Q&A sessions, also not through suggestions (US-08) or prerequisite matching (US-14).

### US-40 Create an account with an invite · Must
**As a** new learner, **I want** to create an account from the invite link I received, **so that** I can start using the app.
- There is no public sign-up: the login page has no *Sign up* button. The owner sends me a link like `https://<site>/register?invite=…`.
- **When** I open a valid link, **then** I see a registration form; the invite is already filled in.
- The username must be unique (case is ignored). The password has at least 8 characters.
- **When** I create the account, **then** I am logged in, start with an empty topic history, and am asked to add my API key (US-43).
- **Given** the link has expired, was already used or is wrong, **then** I see *"This invitation is invalid or has already been used. Ask for a new one."* and no form.
- An invite works only once.

### US-41 Log out · Must
**As a** learner, **I want** to log out, **so that** nobody else using this browser can see my topics.
- **When** I log out, **then** the login page is shown. Generations I started keep running and are there when I log in again.

### US-43 Add or replace my API key · Must
**As a** learner, **I want** to save my own API key, **so that** the app can generate content for me, paid from my own account.
- In the settings, I choose the provider (v1: OpenAI) and paste the key.
- **When** I save it, **then** the key is checked right away. A rejected key is not saved, and I see why.
- After saving, I see only the provider and the last 4 characters of the key, never the whole key.
- I can replace the key any time; new generations use the new key.
- The settings page recommends creating a separate key with a spending limit for this app.

### US-44 Remove my API key · Must
**As a** learner, **I want** to remove my saved key, **so that** the app can no longer use my account.
- **When** I remove it, **then** the key is deleted from the server, and generating is disabled until I add a new one (US-39).

### US-45 Delete my account · Must
**As a** learner, **I want** to delete my account, **so that** none of my data stays on the server.
- I must confirm with my password.
- **When** I confirm, **then** my account, my API key, all my topics, videos, tests and Q&A sessions are deleted, running generations are stopped, and I am logged out.

### US-46 Choose default models for helper tasks · Should
**As a** learner, **I want** to choose which models do the small helper tasks, **so that** I control their cost and quality.
- The settings have two choices: *Small tasks* (checking my topic, finding prerequisites, the Q&A concept check, suggestions) and *Checking and grading* (checking test questions, grading my answers; later also reviewing video frames).
- Both start with a cheap default model of my provider. The lists show only models my key can use.

### US-02 See my topic history · Must
**As a** learner, **I want** to see my previous topics in the left sidebar, **so that** I can return to them any time.
- The sidebar shows only the topic **titles**, newest first.
- **When** I click a title, **then** the topic opens in the middle.
- A topic appears in the sidebar only **after its generation has started**. A config panel that was closed before generating leaves no trace.

### US-03 See what the system is working on · Must
**As a** learner, **I want** to see a loading sign next to a topic title while something is being generated for it, **so that** I know work is in progress even when I am looking at another topic.
- **Given** an explanation, video or test is being generated for a topic, **then** a loading sign is shown next to its title in the sidebar.
- **When** the generation finishes or is cancelled, **then** the sign disappears.

### US-04 Search topics · Should
**As a** learner, **I want** to search my topic history, **so that** I can quickly find a topic when the list gets long.
- **When** I type in the search field, **then** the sidebar shows only topics whose title matches.

### US-05 Rename a topic · Should
**As a** learner, **I want** to rename a topic, **so that** the history uses names that make sense to me.

### US-06 Delete a topic · Must
**As a** learner, **I want** to delete a topic, **so that** I can remove topics I no longer need (this is also how I discard an explanation I did not like).
- **When** I choose delete, **then** I must confirm it.
- **Given** other topics link to this topic as a prerequisite (US-14), **then** the confirmation also warns me and names those topics: *"This topic is a prerequisite of: SVD, PCA. Their links to it will stop working."*
- **When** I confirm, **then** the topic and its videos, tests and Q&A session are removed.

### US-39 See whether my LLM access works · Must
**As a** learner, **I want** to always see whether the app can use my API key, **so that** I know why nothing can be generated and how to fix it.
- A status indicator is always visible (except during an exam, where nothing else of the app is shown, US-29): *connected*, *no API key*, *key rejected*, *no credit left*, *rate-limited* or *provider not reachable*.
- **When** I click it, **then** I see a short hint on how to fix the problem and a *Check again* button (e.g. after I added credit).
- **Given** the LLM is not connected, **then** the buttons that start a generation or send a question are disabled, and their tooltip shows the hint. I can still read my existing topics, videos and results.
- **When** the connection comes back, **then** the indicator and the buttons update without a page reload. *Rate-limited* and *provider not reachable* are checked again automatically.

---

## Epic 2 – Starting a new topic

### US-07 Start a new topic · Must
**As a** learner, **I want** a "New topic" button, **so that** I can start learning a new concept at any time.
- **When** I click it, **then** the middle area asks: *"What math concept would you like to learn today?"* and shows the new topic config.

### US-08 Get topic suggestions · Should
**As a** learner, **I want** topic suggestions, **so that** I get ideas for what to learn next.
- **Given** I have previous topics, **then** 3–5 suggestions are based on them.
- **Given** I am a new learner, **then** 3–5 popular starter topics are suggested.
- **When** I click a suggestion, **then** it fills the topic field.

### US-09 Clarify a vague topic · Must
**As a** learner, **I want** the system to help me when my topic is unclear, **so that** I get an explanation of the right thing.
- Any math topic is allowed.
- **Given** my topic is vague, too broad or not math, **when** I try to generate, **then** the system asks a clarifying question and suggests narrower topics instead of generating.

### US-10 Configure the explanation · Must
**As a** learner, **I want** to set up how the topic is explained, **so that** it fits my level and interests.
- **Required:** topic title, detail level (*Refresh* / *From the beginning*).
- **Optional:** a text prompt (e.g. "explain it in a funny way", "focus on the geometric meaning").
- **Model:** a dropdown with the models my API key can use, preselected with my last choice. It writes the explanation; the small helper steps use my defaults (US-46).
- The *Generate* button is disabled until all required fields are filled.
- Closing the config without generating discards everything.

### US-11 Request a video already at setup · Should
**As a** learner, **I want** to ask for a video while setting up the topic, **so that** I don't have to come back for it later.
- The config has a video button that opens the **same video config** as the topic page's Video button (US-19).
- By default no video is generated.
- A requested video **starts once the explanation is shown** (US-16), not as soon as it is generated. Until then it is listed under the Video button as waiting.
- A waiting video counts as my one video generation (US-21). So I can ask for a video at setup only if no other video of mine is running or waiting.

### US-12 See that generation started · Must
**As a** learner, **I want** clear feedback after clicking *Generate*, **so that** I know the system is working.
- **When** I click *Generate*, **then** the topic page shows the title and a loading sign, and the topic appears in the sidebar.

---

## Epic 3 – Prerequisites

### US-13 See the prerequisites of a topic · Must
**As a** learner, **I want** to see which topics I should know before reading the explanation, **so that** I don't read something I can't follow yet.
- **When** loading finishes, **then** the prerequisites appear under the title as clickable buttons. The explanation is still hidden.
- Under them is the button **"I have learnt everything to understand the current topic"**. This button exists only here.
- **Given** no prerequisites were found, **then** the message "No prerequisites found" is shown and the explanation is displayed directly.

### US-14 Learn a prerequisite as its own topic · Must
**As a** learner, **I want** to click a prerequisite to learn it first, **so that** I can fill my knowledge gaps.
- **When** I click a prerequisite, **then** the new topic config opens with the topic field already filled.
- **Given** I start the generation, **then** the prerequisite button turns into a **link** to that new topic.
- **Given** I close the config without generating, **then** the prerequisite stays unchanged.
- **Given** a topic with that name already exists in my history, **when** I click the prerequisite, **then** the existing topic opens instead of a new config, and the button links to it.

### US-15 Mark a single prerequisite as known · Should
**As a** learner, **I want** to mark an individual prerequisite as "I know this", **so that** I don't have to generate topics I already understand.
- **When** I mark it, **then** it becomes a non-clickable label.

### US-16 Unlock the explanation · Must
**As a** learner, **I want** to unlock the explanation once I'm ready, **so that** I can finally learn the topic I chose.
- The explanation is shown **when** every prerequisite is either generated as a topic or marked as known, **or when** I click "I have learnt everything…".
- After unlocking, the prerequisites **stay** between the title and the explanation:
  - prerequisites generated as topics remain **links**,
  - all others become **non-clickable** labels.
- The "I have learnt everything…" button disappears.

### US-42 See that a linked prerequisite was deleted · Must
**As a** learner, **I want** to see when the topic a prerequisite linked to has been deleted, **so that** I don't click a link that leads nowhere.
- **Given** a prerequisite was a link (US-14) and I deleted the linked topic (US-06), **then** the prerequisite is no longer a link and is not clickable. It shows the note *"The linked topic was deleted."*
- It can't be generated again or marked as known from this topic. (If I want the topic again, I start it with *New topic*.)
- It counts as handled for unlocking the explanation (US-16): I had already generated it once.

### US-17 Navigate a prerequisite chain · Should
**As a** learner, **I want** a breadcrumb when I go from a topic into its prerequisites (e.g. *SVD › Eigenvectors › Linear transformations*), **so that** I can easily get back to the topic I originally wanted.
- **When** I click an item in the breadcrumb, **then** that topic opens.

---

## Epic 4 – Topic explanation

### US-18 Read the explanation · Must
**As a** learner, **I want** an English text explanation that follows my detail level and prompt, **so that** I understand the concept the way I asked.
- The explanation is static text (questions go to the Q&A panel, Epic 7).
- There is **no regenerate**. To get a different version, I open a new topic. The old one can be deleted (US-06).

### US-38 Handle a failed explanation · Must
**As a** learner, **I want** a clear message when the explanation or its prerequisites fail to generate, **so that** I know what happened and can try again.
- **Given** generation failed, **then** the topic page shows an error message and a *Retry* button, and the loading sign next to the title in the sidebar disappears.
- The topic stays in the sidebar. **When** I click *Retry*, **then** generation continues and the loading sign is shown again.
- **Given** the check of my topic (US-09) could not run, **then** the config shows an error, keeps what I entered, and no topic is created.

---

## Epic 5 – Video

### US-19 Generate a video for a topic · Must
**As a** learner, **I want** a Video button at the top of the topic page, **so that** I can watch an animated explanation of what I read.
- The button is enabled once the explanation is shown (see Layout).
- **When** I click it, **then** a video config opens with an optional prompt (e.g. "use lots of colour", "focus on the 2D example") and a **model** dropdown (as in US-10), which plans the video and writes its code. Cheap models may fail more often on video code; the dropdown marks which models are recommended for video.
- The video is based on the topic's explanation and is about 2 minutes long (fixed length).
- The video always has **English subtitles** (cannot be turned off).

### US-20 Keep working while the video is generated · Must
**As a** learner, **I want** to keep using the app while a video is being made, **so that** I don't have to wait.
- During generation, a loading sign is shown on the Video button and next to the topic title in the sidebar (no progress bar).
- **When** the video is ready, **then** I get a notification.

### US-21 Cancel a video generation · Must
**As a** learner, **I want** to cancel a running video generation, **so that** I can stop one I started by mistake or with the wrong prompt.
- I can have only **one** video generation at a time, **across all my topics**. While one is running or waiting (US-11), I cannot start another on any topic; the tooltip names the topic whose video is in progress.
- A *Cancel generation* button stops it.

### US-22 Keep several videos per topic · Should
**As a** learner, **I want** all videos I generated for a topic listed under the Video button, **so that** I can compare versions made with different prompts.

### US-23 Download a video · Should
**As a** learner, **I want** to download a video, **so that** I can watch it offline or share it.

### US-24 Handle a failed video · Must
**As a** learner, **I want** a clear message when a video fails, **so that** I know what happened and can try again.
- **Given** generation failed, **then** an error message and a *Retry* button are shown.
- *Retry* continues where the generation failed: the parts of the video that were already finished are kept.

---

## Epic 6 – Tests

### US-25 Open my tests for a topic · Must
**As a** learner, **I want** a Test button that shows my tests for the topic, **so that** I can start, continue or review them.
- The button is enabled once the explanation is shown (see Layout).
- **When** I click it, **then** a small window lists previous tests, each with its state:
  - *Start* – not yet started,
  - *Continue* – practice test in progress,
  - *In progress* (no action) – an exam I opened; it is evaluated when I leave it (US-29),
  - *View result* – evaluated.
- The window has a *Generate new* button.

### US-26 Configure and generate a test · Must
**As a** learner, **I want** to choose what kind of test I get, **so that** I can practise the way I want.
- I select **at least one** question type: multiple choice, numerical exercise, theoretical question.
- I select the mode: *Practice* or *Exam*.
- I select the difficulty: *Easy*, *Medium* or *Hard* (default *Medium*).
- Optional: a text prompt (e.g. "focus on the geometric interpretation").
- I select the **model** that writes the questions (as in US-10). Checking and grading use my defaults (US-46).
- *Generate* is disabled until at least one type is selected.
- The test always has **5 questions**, mixing the selected types, based on the topic's explanation.
- During generation a loading sign is shown on the Test button and next to the topic title.

### US-27 Answer questions one at a time · Must
**As a** learner, **I want** to see one question at a time with *Previous* / *Next* buttons, **so that** I can focus on one question.
- No time limit.
- Multiple choice: I pick an option. Numerical: I type a plain number. Theoretical: I type free text.
- An *Evaluate* button is available at the end, and an *Exit test* button is always available.

### US-28 Take a test in practice mode · Must
**As a** learner, **I want** a relaxed practice mode, **so that** I can use the app while I solve the test.
- The test opens on the **right**. The rest of the app stays usable, and the Q&A panel can be open at the same time.
- **When** I click *Exit test*, **then** my answers are saved (not evaluated) and the test shows *Continue*.
- **Given** I close the browser, the tab or reload the page during the test, **then** it is the same as *Exit test*: my answers so far are saved, and I can continue the test later.
- **When** I click *Evaluate*, **then** the test is evaluated and shows *View result*.

### US-29 Take a test in exam mode · Must
**As a** learner, **I want** a strict exam mode, **so that** I can honestly check what I know.
- The test opens in the **middle**. The background is hidden and nothing else in the app can be used, including the Q&A panel. (This holds in the browser tab of the exam; the app can't stop me from using another tab.)
- The exam counts as started as soon as I open it: from then on, leaving it evaluates it.
- Reloading or closing the tab first shows the browser's own "Leave this page?" question, so a single accidental key press doesn't end the exam.
- I can move between questions and change answers until I finish.
- **When** I click *Exit test* or *Evaluate*, **then** a popup says: *"If you continue, the test will be evaluated and you cannot continue."*
  - Confirm: the test is evaluated. Unanswered questions count as wrong.
  - Cancel: I return to the test.
- **Given** I close the browser, the tab or reload the page during an exam, **then** it is the same as confirming *Exit test*: the test is evaluated with the answers I gave so far, and it shows *View result*. An exam can't be continued.

### US-30 See my results · Must
**As a** learner, **I want** to see my score and the correct answers, **so that** I know where I stand.
- The result shows the total score and, for each question, my answer and the correct answer.
- Theoretical answers are also evaluated by the system.
- Every question is either correct (1 point) or wrong (0 points). There is no partial credit.
- No written explanation is shown by default (see US-31).
- I can reopen results any time via *View result*.
- A test cannot be retaken. I generate a new one instead.

### US-31 Ask for an explanation of a question · Must
**As a** learner, **I want** an *Explain* button next to each evaluated question, **so that** I understand my mistake.
- **When** I click it, **then** the Q&A panel opens on the right and a prompt asking to explain that question and its correct answer is **sent automatically**. If the topic has no Q&A session yet, a new one is started; otherwise the prompt is added to the existing one.
- It is available on every evaluated question, also after an exam.
- It is disabled while my last question in the Q&A panel is still being answered or waits for *Continue* (US-35), with the tooltip *"Finish the open question in the Q&A panel first."*
- After the answer, I can continue chatting as in the normal Q&A panel.

---

## Epic 7 – Q&A panel

### US-32 Ask questions about the topic · Must
**As a** learner, **I want** an Ask button that opens a chat on the right, **so that** I can ask about anything unclear in the explanation.
- The button is enabled once the explanation is shown (see Layout).
- Answers take into account the topic's explanation and all earlier questions in this Q&A session.
- The panel has a **model** dropdown (as in US-10) for the answers; I can change it between questions.

### US-33 Use suggested prompts · Could
**As a** learner, **I want** suggested prompts (e.g. *"Summarize this topic in one page"*), **so that** I can quickly get common things like a summary.

### US-34 Keep one Q&A session per topic · Must
**As a** learner, **I want** my Q&A session to stay with its topic, **so that** I can switch topics without losing it.
- Each topic has **one** Q&A session.
- Switching to another topic does **not** delete it. When I come back, it is still there.
- **When** I close the panel, **then** a warning appears. If I confirm, the session is deleted.

### US-35 Be warned about concepts I may not know · Must
**As a** learner, **I want** the system to tell me when an answer relies on concepts I may not know, **so that** I don't get answers I can't follow.
- **Given** the answer to my question builds on topics I may not know, **then** before answering, the system lists these topics as buttons and asks whether I am familiar with them.
- A *Continue* button lets me skip this and get the answer.

### US-36 Learn an unknown concept before getting the answer · Must
**As a** learner, **I want** to open an unknown concept as a new topic, **so that** I learn it properly in a full explanation instead of in the chat.
- **When** I click one of the listed topics, **then** the new topic config opens with the topic field filled. My original question waits in the chat.
- **Given** I start the generation, **then** that button becomes non-clickable (not a link).
- **When** I come back and click *Continue*, **then** my original question is answered.
- The Q&A session stays.

### US-37 Don't be asked again about the same concept · Should
**As a** learner, **I want** the system to stop asking about a concept I already chose to continue with, **so that** the chat isn't interrupted repeatedly.
- **Given** I clicked *Continue* for some topics, **then** the system doesn't ask about the same topics again in this Q&A session.

---

## Out of scope

- Roles other than the learner (teacher, admin). The owner manages invites and passwords with server commands.
- Public sign-up (invite-only, US-40).
- Exporting my data (deleting the account is enough, US-45).
- Showing my LLM costs in the app (the data is recorded; see `backend.md` §10).
- A one-page summary sheet (replaced by the explanation + summary prompt in the Q&A panel).
- Separate "check questions" (replaced by tests).
- A subtitle on/off toggle (subtitles are always on).
- Regenerating an explanation (a new topic is opened instead).
- Learner level profile, configurable video length.
- Retaking a test, progress overview across topics.
- Languages other than English.
- Password reset by email (there is no email; the owner resets passwords with a server command).

## Decided assumptions

Confirmed by the owner on 2026-12-05.

1. "Only one video generation at a time" applies **per learner**, across all topics (US-21). A video waiting for its explanation (US-11) counts too.
2. The explanation unlocks **automatically** once every prerequisite is generated or marked known (no button click needed then).
3. Closing the Q&A panel deletes the session (after a warning). Switching topics keeps it.
4. *Explain* (US-31) is available on every evaluated question, also after an exam. If the topic already has a Q&A session, the prompt is added to it; if not, a new session is started and the prompt is sent automatically.
5. In practice mode, the test and the Q&A panel share the right side (both visible).
6. A running generation keeps using the key it started with when I replace my key (US-43); only new generations use the new key.
7. A prerequisite whose linked topic was deleted counts as handled for unlocking (US-42). Otherwise it could block the automatic unlock forever, because it is no longer clickable.
8. An exam is also evaluated when the browser crashes or the computer goes to sleep during it (US-29): the app can't tell these apart from closing the browser.
