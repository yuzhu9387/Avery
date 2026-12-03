<p align="center">
  <img src="frontend/public/avery-logo.png" width="110" alt="Avery logo" />
</p>

<h1 align="center">Avery</h1>

<p align="center">
  <em>A personal schedule agent — routine, reality, and the ratio between them.</em>
</p>

<p align="center">
  <a href="https://avery.dodofamily.com"><strong>🌐 Live app</strong></a> ·
  <a href="#connect-an-ai-agent-mcp">🤖 AI agents (MCP)</a> ·
  <a href="#the-lark-bot">💬 Lark bot</a> ·
  <a href="#connecting-google--lark-calendars">📅 Calendar sync</a>
</p>

---

Avery holds the three things you can't hold in your head at once:

- **what a normal week looks like** — a *routine*, your recurring blocks
- **what actually happened** — real calendar events, which always drift from the routine
- **what should be true over a month** — a *rule*, a ratio you commit to in advance

Avery is not a calendar. It's a feedback loop: the routine stamps out a week, the week records
reality, and the ratio tells you whether reality matched what you said mattered. Then you adjust
either your behaviour or the rule.

<p align="center">
  <img src="docs/images/week-view.png" alt="Avery week view — routine bands, events, live ratio progress" />
</p>

It's a FastAPI backend, a React calendar, and an MCP server so an assistant like Claude can read
and change your schedule in conversation. Run it locally on SQLite, or deploy it — the hosted
instance runs on Cloud Run + Cloud SQL (see [`DEPLOY.md`](DEPLOY.md)).

---

## Contents

- [Concepts](#concepts)
- [Features](#features)
- [Integrations](#integrations)
  - [AI agents (MCP)](#connect-an-ai-agent-mcp)
  - [The Lark bot](#the-lark-bot)
  - [Google / Lark calendars](#connecting-google--lark-calendars)
- [Onboarding — as a user](#onboarding--as-a-user)
- [Onboarding — as a developer](#onboarding--as-a-developer)
- [API surface](#api-surface)
- [Known gaps](#known-gaps)

---

## Concepts

Five nouns. Getting these straight makes everything else obvious.

| | |
|---|---|
| **Routine** | A named, versioned weekly template. Contains **routine blocks** — "Work, Mon–Fri 09:30–16:30". One routine is active; materialising a week stamps its blocks out as real events. |
| **Event** | A block of time on the calendar — a meeting, a workout, a routine block, a mirrored Google / Lark event. Owns its title, category and notes, and can repeat. |
| **Task** | A to-do with a checkbox. **When** (a planned date, optionally a time) puts it on the calendar: on the grid with a time, in the day's top strip without one. **Due** is the deadline and never decides where it shows. Can repeat. Tasks and events are peers — neither owns the other. |
| **Rule** | A versioned ratio target — e.g. 6 : 3 : 1 across *Work & Study* / *Family care* / *Fitness*, with a tolerance. Editing a rule closes the old version and opens a new one, so old reports still mean what they meant. |
| **Plan** | Goals (tagged level 1–3) carried from a draft to an accomplishment: success criteria, phases (named date ranges) and tasks, each an ordinary to-do whose day is its planned date and due date, so it is on the calendar from the start. Progress is read back from the tasks; a check-in log records workouts and weekly reviews. A finished plan is an **accomplishment**, kept by year for the annual review. |

Events and tasks carry **categories** (tags) with colours, which is what the ratio maths groups on.
A timed task counts toward the ratios as time, exactly as an event does.

---

## Features

### Calendar

Three views, switched from the top right: **Week**, **Month** and **Schedule**.

- **Week view** — full 24 hours, opens scrolled to 07:00. Trackpad **pinch to zoom** (0.5×–3×),
  anchored at the pointer, with both scrollbars appearing as the grid grows.
- **Overlapping events sit side by side** rather than hiding each other. Each card expands into
  whatever columns are genuinely free at its own time, so one long background block doesn't shred
  the whole day into slivers.
- **Tasks on the calendar** — a task with a time sits on the grid with a checkbox; one with only a
  day sits in that day's strip above the grid. An overdue to-do shows on today, saying which day it
  was planned for; a repeating task that was missed collapses to one "missed N" entry on today.
- **Routine bands** render behind everything, inert to clicks — so the time they cover is still
  free for quick-create.
- **Mini month** in the sidebar for jumping weeks; it follows the grid but never fights your paging.

<p align="center">
  <img src="docs/images/month-view.png" alt="Month view: per-day cards, hours and a tag-proportion bar" width="49%" />
  <img src="docs/images/schedule-view.png" alt="Schedule view: events and tasks listed day by day" width="49%" />
</p>

- **Month view** with per-day cards, hours and a stacked tag-proportion bar; click a day for its
  schedule in a side panel.
- **Schedule view** — the calendar as a list, like Google Calendar's: from today on, day by day,
  every event and task, four weeks at a time (‹ › page by four weeks, **Show more** adds four). Click
  an event to open its page; tick a task done right in the list. Routine blocks are left out.

#### On a phone

<p align="center">
  <img src="docs/images/phone-3day.png" alt="Phone: 3-day grid with the floating + button" width="30%" />
  <img src="docs/images/phone-drawer.png" alt="Phone: the drawer with Day / 3 Days / Week / Month / Schedule" width="30%" />
</p>

One bar on top — `☰  Dec 2026 ▾  ‹ Today ›`. The ☰ drawer holds the view switch (**Day**, **3 Days**,
**Week**, **Month**, **Schedule**) and everything the desktop sidebar has; the title drops down a mini
month. The grid opens on 3 days and fills the width. Touch never creates by accident: a tap on empty
time only proposes a **+ New** slot (tap it to create), a long press creates straight away, and a
floating **+** creates at the next hour. Cards need a long press before they drag, so a swipe always
scrolls. Paging to a week that isn't loaded yet keeps the grid on screen under a slim loading bar,
and Google / Lark sync once per week reached rather than on every ‹ ›.

### Working with events and tasks

<p align="center">
  <img src="docs/images/card-popover.png" alt="A card's popover beside it on the week view" width="80%" />
</p>

- **Quick-create** — click any empty grid space (including the 12px strip beside an existing card,
  so you can book over a busy hour). Pick Event or Task, set the time, choose a category.
- **Gestures** on a card: one click opens a **popover** beside it (title, time, category, notes,
  delete, and a link to the full page); double-click marks it done with a confetti burst; drag to
  move; drag its top or bottom edge to resize. Drag and resize snap to 15 minutes.
- **Detail pages** — an event page and a task page with the same layout: title, time (to the
  *minute*), category, notes, repeat and reminders, each saving as you leave the field. Routine-born
  events are read-only, with a link through to the block that owns them. A task's page also shows
  its time spent (its own past planned slots).
- **Repeat** — daily, weekly (on chosen weekdays) or monthly, every *n*, ending never, on a date or
  after a count, for events and tasks alike. Editing or deleting one occurrence asks how far it
  reaches: **only this**, **this and following**, or **all**. A rule change applies from today on, so
  past occurrences keep what happened.

<p align="center">
  <img src="docs/images/event-detail.png" alt="Event page with repeat and reminders" width="80%" />
</p>

### Categories

<p align="center">
  <img src="docs/images/categories.png" alt="The category editor, opened from the sidebar above any page" width="60%" />
</p>

Create, edit and delete categories from the sidebar — name, colour, description. Deleting one that's
still in use is refused with a count ("12 event(s) still use this category") and archiving offered
instead, so historical hour totals are never silently rewritten. Toggle any category's visibility;
**Hide routine** strips every routine-generated block out of the view in one click. Your selection
survives a reload.

Hiding only changes what's *drawn* — ratios, month aggregates and reports always count everything.

### Routine

<p align="center">
  <img src="docs/images/routine.png" alt="Routine page: versions and weekly blocks" width="80%" />
</p>

Multiple named versions, one active. Fork the active version to start a new one, preview what a week
*would* materialise without writing anything, then activate. Materialising skips any day that already
has events, so it never stomps on work you've already done.

### Rules and analytics

<p align="center">
  <img src="docs/images/rules.png" alt="Rules page: a versioned 6:3:1 ratio with tolerance" width="80%" />
</p>

Versioned ratio targets with a tolerance band. The evaluator sums minutes per tag, drops excluded
tags, rolls them into groups, and returns a verdict per group — *on target*, *over*, *under*. It
handles cross-midnight events, zero-ratio groups, untagged time and overlapping events (reported as
warnings rather than silently deduplicated).

The week sidebar shows live progress against the active rule.

### Tasks

<p align="center">
  <img src="docs/images/tasks-list.png" alt="Task board, List view grouped by category" width="49%" />
  <img src="docs/images/tasks-gantt.png" alt="Task board, Gantt view" width="49%" />
</p>

A Lark-style task board with four views — **List**, **Kanban**, **Gantt** and **Date** — over the
same tasks. The List view groups by category by default, with a configurable grouping, and nothing
is paginated. The Date view shows tasks by date with month and week separators and a trailing Done
section. Every task has a **When** (planned date and optional time: what puts it on the calendar)
and a **Due** date (the deadline); tasks without a When are listed as *Unscheduled*.

- **Toolbar** — Status, Filter, Sort, Group and Fields, plus New Task / New Group. In Gantt it also
  carries the Timeline toggle (hides the table so the timeline fills the page) and Gantt settings.
- **Custom fields** — six types: text, number, date, single select, multi select and checkbox.
  Fields and select options are **hidden, never deleted**, so existing values keep their meaning.
- **Drag to reorder and regroup** — manual order within a group, and moving a card or row between
  groups changes the grouped value. Drag reorders only under Custom sort, date-bucket groups don't
  accept drops, and Sort and Group aren't available in the Date view.
- **View settings** — filters, sort, grouping, visible fields and Gantt options are saved per view
  and persist per account across reloads.
- **Detail page** — a Fields section edits a task's custom field values alongside its other
  properties.

### Plans

<p align="center">
  <img src="docs/images/plan-detail.png" alt="A plan: goals, progress and success criteria" width="80%" />
</p>

Make the plan, execute it, look back — all by hand in the app, or drafted by Claude over MCP.

- **Plans page** — plans in progress (with drafts) and **Accomplishments** grouped by year, on one
  page. Each plan has its own page, and everything on it is edited in place. The page reads top to
  bottom as **Goals → Progress & success criteria → Check-ins → Tasks → Results**, each under its
  own heading.
- **Goals** lead the page: one card per goal, tagged level 1, 2 or 3, dragged to reorder. Under them,
  **progress** (a done / missed bar with adherence and skips) sits next to the **success criteria**
  (sentences graded met / missed at the end).
- **Existing to-dos can join a plan.** Over MCP (`avery_plan_tasks` link) or the API, tasks you already
  have are brought in as they are — done ones keep their history — and unlink lets them go untouched.
- **Phase first, then tasks.** A plan starts with a **phase** ("Base · 11/16–12/6 · build the
  habit"); tasks are added inside a phase, on a day within it (the next free one by default). Each
  task is an ordinary to-do straight away, carrying the plan's category and a plan chip on the Tasks
  page.
- **A task's day is its When and its Due.** Setting or moving a plan task's day writes both, so it is
  on the calendar from the moment it has a day (at its time, or at the top of the day without one)
  and never reads as overdue on a day it has left; moving it on the calendar moves its due date and
  its place in the plan too. Clearing the day takes it off the calendar. **Skip** archives it, and
  archiving it on the Tasks page skips it in the plan.
- **Start plan** turns a draft into a running plan: from then on a task left undone past its day is
  **missed**. **Progress** is read from the tasks: done, missed, skipped, adherence (done of what was
  due) and a health label (on track ≥ 80%, at risk ≥ 50%, off track below).
- **Check-ins** are a log of their own, apart from the tasks, in one compact box: **Log a workout**
  records what you did on a day ("Easy run 8 km · 52:10 · avg HR 148"), and the **Weekly review** ends
  in a decision — keep going, adjust, drop — and freezes the numbers at that moment. Each saved entry
  is a one- or two-line row; click it to open it in place for editing, and adding opens the same
  form at the top of the box. The section asks for a review when a phase ends (weekly without
  phases).
- **Results** lists every finished task in day order, so a series reads as a trend, with its result:
  the workout log of that day. Writing a result there adds the log, so it is recorded once and shows
  in both places. A finished plan's look back sits here too.
- **Finish** grades each criterion, records a retrospective, freezes the numbers and releases the
  tasks that did not happen (archived, so off the to-do list and the calendar). **Reopen** brings
  them back where they were; **Log accomplishment** records something achieved without a plan in
  Avery. A finished task is never changed or removed by anything a plan does.

<p align="center">
  <img src="docs/images/plan-checkins.png" alt="Check-ins: workout logs and a weekly review in one compact box" width="49%" />
  <img src="docs/images/plan-tasks.png" alt="A plan's tasks, grouped by phase and day" width="49%" />
</p>
<p align="center">
  <img src="docs/images/plan-results.png" alt="Results: each finished task with its workout log" width="80%" />
</p>
<p align="center">
  <img src="docs/images/plans.png" alt="Plans page: in progress and accomplishments by year" width="80%" />
</p>

### Accounts

Email + password (scrypt) or Google / Lark OAuth sign-in. Sessions are opaque tokens in an httponly
cookie with a 30-day sliding window. **Every API route requires authentication.**

### Reminders

<p align="center">
  <img src="docs/images/notifications.png" alt="The notification bell's list beside the avatar" width="50%" />
</p>

Set reminders on an event or a task, either at a specific time or a number of minutes before it
starts (an offset reminder follows its target when it moves). On a repeating event or task, a
reminder covers every occurrence and follows the series when it is re-timed. A background job sweeps every minute
and marks due ones sent, which delivers them in-app: they appear in the notification bell beside
the avatar. A second job rolls next week's routine every Sunday.

---

## Integrations

Three ways in besides the web UI. All of them end at the same authenticated HTTP API — there is no
side door. The MCP server runs inside the same service at `/mcp`, and its tools call the API
in-process as the caller's own credential.

```mermaid
flowchart LR
    subgraph clients ["Clients"]
      UI["🖥 Web UI"]
      MCP["🤖 MCP clients<br/>(Claude apps, Claude Code,<br/>ChatGPT, Cursor, bots)"]
      LARK["💬 Lark chat"]
    end
    BRIDGE["lark-channel-bridge"]
    CLAUDE["Claude Code<br/>(reads the intent,<br/>picks the tool)"]
    MCPS["/mcp<br/>(OAuth or agent token)"]
    API["Avery HTTP API<br/>(session cookie / agent token)"]
    DB[("SQLite / Postgres")]
    GCAL["Google Calendar"]
    LCAL["Lark Calendar"]

    UI -->|session cookie| API
    MCP -->|Streamable HTTP| MCPS -->|in-process, as the caller| API
    LARK --> BRIDGE --> CLAUDE -->|MCP tools| MCPS
    API --> DB
    API <-->|OAuth mirror| GCAL
    API <-->|OAuth mirror| LCAL
```

### Connect an AI agent (MCP)

Avery serves its tools over MCP (Streamable HTTP) at **`https://<your Avery host>/mcp`**, for the
hosted instance `https://avery.dodofamily.com/mcp`. Two ways to sign in, both to the same URL:

- **Apps that can open a browser** use OAuth: you paste the URL, Avery's page asks you to approve,
  and the app gets its own tokens. Nothing to copy.
- **Bots without a browser** send an **agent token**: `Authorization: Bearer <token>`.

Every credential belongs to one Avery account and sees only that account's data. Tools never take
an account, email or token as an argument.

**Claude — web, desktop, iOS, Android.**

1. On [claude.ai](https://claude.ai), open the Connectors settings and choose **Add custom
   connector**.
2. Name it `Avery`, URL `https://avery.dodofamily.com/mcp`. Keep the authentication option Claude
   detects, and click **Add**.
3. Click **Connect**. Avery's consent page opens: sign in if asked, check that it names **Claude**
   and says you'll return to `claude.ai`, and click **Allow**.
4. On your phone there is nothing to add: connectors added on claude.ai come with your Claude
   account to the iOS and Android apps. In a chat, turn Avery on from the tools menu.

On the Free plan Claude allows one custom connector; on Team and Enterprise an owner adds it for
the organization. If connecting fails with "Use Claude's published identity", edit the connector
and pick **Register automatically** instead.

**Claude Code — any machine.**

```bash
claude mcp add --transport http avery https://avery.dodofamily.com/mcp
```

Then run `/mcp` inside Claude Code and pick `avery` to sign in in your browser. For a headless
machine, use a token instead:

```bash
claude mcp add --transport http avery https://avery.dodofamily.com/mcp --header "Authorization: Bearer $AVERY_TOKEN"
```

**Other MCP clients (ChatGPT, Cursor, VS Code, …).** Add a remote (HTTP) MCP server with the same
URL. They sign in through the same consent page.

**Bots and scripts.** In Avery, **Account → AI agents & apps → New token**. The token is shown once
(only its hash is stored), with a ready-to-paste client config. Send it as
`Authorization: Bearer <token>` to `/mcp`.

<p align="center">
  <img src="docs/images/agents.png" alt="Account → AI agents & apps: connected apps and tokens" width="80%" />
</p>

**Managing access.** The same Account card lists connected apps (**Disconnect**) and tokens
(**Revoke**); disconnecting from inside the app works too. An OAuth app's access token lasts an
hour and refreshes itself, so a connection lasts until you end it. Reconnecting a web app (Claude,
ChatGPT) replaces its earlier connection; apps on your devices (Claude Code, Cursor) keep one
connection per device.

**The consent page** names the app, who vouches for that name ("published by claude.ai" for apps
that publish a client metadata document, "provided by the app itself" otherwise), and where you'll
be sent after allowing. **Only allow a connection you just started yourself** — if someone sends
you an Avery approval link, cancel it.

**Tools.** Thirteen. Twelve cover one entity each and take an `action`; `avery_today` is the cross-entity
"what's my day" aggregation.

| Tool | Actions |
|---|---|
| `avery_today(date?)` | — one call for the day's schedule, open to-dos and anything overdue |
| `avery_events` | list, get, create, update, delete, move, complete, uncomplete, roll_over |
| `avery_tasks` | list, get, create, update, archive, stats, fields |
| `avery_tags` | list, get, create, update, delete, archive |
| `avery_routines` | list, get, active, create, update, delete, preview, materialize |
| `avery_routine_blocks` | create, update, delete |
| `avery_rules` | list, get, active, create, update, delete |
| `avery_reminders` | list, get, create, update, delete |
| `avery_reports` | list, run, get, delete |
| `avery_calendar` | week, month |
| `avery_analytics` | evaluate |
| `avery_plans` | list, get, create, update, delete, start, check_in (log or review), update_check_in, delete_check_in, finish, reopen |
| `avery_plan_tasks` | create, update, delete, link / unlink (bring existing to-dos into a plan as they are, or let them go) |

`avery_tasks` `fields` is read-only: it lists your non-hidden custom field definitions (id, name,
type, and for selects the non-hidden options with their ids). `create` and `update` take a
`custom_fields` object keyed by field id as a string, e.g. `{"3": "o_ab"}`; select values are
option ids, and a `null` value clears that field.

All datetimes are naive local (`2026-08-12T15:00:00`); timezone suffixes are
rejected rather than guessed at.

**Not exposed as tools, deliberately:** `auth`, `agent-tokens`, `jobs`, `seed`, and connected
apps. An agent that could reach `agent-tokens` could mint itself fresh credentials; one that could
reach `auth` could change the account password. Beyond that, changing the email or password,
managing tokens and connected apps, and calendar consents refuse bearer tokens outright, so no
credential an agent holds can reach them over plain HTTP either.

#### Local stdio (development)

The same tools also run as a local stdio process, for working on the MCP server itself or pointing
a client at a local backend. Create a token on the Account page (or, without the UI, `POST
/api/agent-tokens` from a signed-in browser), then copy `.mcp.json.example` to `.mcp.json`, fill in
the two absolute paths and paste the token:

```json
{
  "mcpServers": {
    "avery": {
      "command": "/absolute/path/to/avery/backend/.venv/bin/python",
      "args": ["-m", "mcp_server"],
      "cwd": "/absolute/path/to/avery/backend",
      "env": {
        "AVERY_BASE_URL": "http://127.0.0.1:8001",
        "AVERY_AGENT_TOKEN": "paste-the-token-here"
      }
    }
  }
}
```

`.mcp.json` is git-ignored — it holds a live credential. The stdio server fails loudly at startup
if `AVERY_AGENT_TOKEN` is missing, rather than on the first tool call. To try the remote endpoint
locally, start the backend with `PUBLIC_BASE_URL=http://localhost:8001`.

### The Lark bot

Chat with your schedule from Lark — "明天下午三点安排一小时写周报" becomes a booked event. There
is no intent router of Avery's own any more (the earlier Goose gateway is retired): your message goes
through [`lark-channel-bridge`](https://www.npmjs.com/package/lark-channel-bridge) to **Claude Code**
on your machine, and **Claude itself reads the intent and decides which Avery tool to call** —
`avery_events` to book or move something, `avery_tasks` for a to-do, `avery_today` for "what's on
today", and so on. It reaches Avery through the same MCP server as every other agent, signed in as
you.

1. **Give Claude Code the Avery tools** (once per machine):

   ```bash
   claude mcp add --transport http avery https://avery.dodofamily.com/mcp
   ```

   then run `/mcp` inside Claude Code and pick `avery` to sign in.
2. **Run the bridge** and scan the QR code it shows to bind a Lark PersonalAgent app (the wizard
   creates one if you have none), choosing Claude Code as the agent:

   ```bash
   npm i -g lark-channel-bridge
   lark-channel-bridge run
   ```
3. **Message the bot** in a DM, or `@` it in a group. Replies stream back on one card, with the tool
   calls Claude made.

The bridge runs where Claude Code runs, so the bot answers only while that machine is awake.

### Connecting Google / Lark calendars

See [`docs/OAUTH_SETUP.md`](docs/OAUTH_SETUP.md) for provider setup. Sign-in and calendar access are
**separate consents** — signing in with Google does not grant Avery your calendar.

Once connected, Avery **mirrors** provider events into its own table (`source: google` / `lark`),
which means **they count toward your ratios**. The mirror re-syncs every time you view a week, so
provider-side edits flow in on their own. Edits to a mirrored Google event push back to Google;
Lark write-back is not implemented.

> `docs/OAUTH_SETUP.md` is stale on this point — it describes an earlier design where external events
> were an overlay that never entered the database and never counted. The code mirrors and counts them.
> Trust the code.

Google apps in *Testing* mode only authorise whitelisted test users, and their refresh tokens expire
after about seven days, so the connection needs periodic reconnecting.

---

## Onboarding — as a user

You need nothing installed — a deployed instance does it all in the browser
(e.g. **[avery.dodofamily.com](https://avery.dodofamily.com)**).

1. **Create an account** — email + password, or Continue with Google / Lark. Every API route is
   authenticated, so nothing works until you do.
2. **Seed the starter data** — eight categories, a 6:3:1 rule, and a default weekly routine. From
   the browser console while signed in:

   ```js
   await fetch('/api/seed', { method: 'POST' }).then(r => r.json())
   ```

   Seeding is per-user and idempotent — running it twice creates nothing the second time.
3. **Open the week view.** It materialises the current week from your routine on first read. Click
   empty space to create, double-click a card to complete, drag to move.
4. *(Optional)* **Connect your calendars** — Account page → connect Google / Lark; provider events
   mirror in and count toward your ratios.
5. *(Optional)* **Talk to it** — hook up [an AI agent](#connect-an-ai-agent-mcp) or
   [the Lark bot](#the-lark-bot) and manage your schedule in conversation.

## Onboarding — as a developer

For running the app locally — the stack is FastAPI + async SQLAlchemy + SQLite + Alembic on the
back, React 19 + TypeScript + Vite + Tailwind 4 on the front.

```
backend/          FastAPI + async SQLAlchemy + SQLite + Alembic
  app/            models, routers, services, scheduler
  mcp_server/     the MCP tools: stdio entry point, also served at /mcp by the app
  seeds/          one-shot importer for a real routine/tags/rules snapshot
  tests/          pytest (1045 passing)
frontend/         React 19 + TypeScript + Vite + Tailwind 4
  src/            pages, components, hooks, pure-logic lib (504 vitest passing)
docs/             design specs, plans, backlog, OAuth setup
data/             your SQLite database lives here (git-ignored)
Dockerfile        single-container build: static frontend served by the backend
DEPLOY.md         Cloud Run + Cloud SQL + Cloud Scheduler walkthrough
```

### Requirements

- **Python 3.11+** (check with `python3 --version` — 3.10 will not work)
- **Node 20+**

### Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env
.venv/bin/alembic upgrade head
```

Run it — **on port 8001, not 8000**:

```bash
.venv/bin/uvicorn app.main:app --reload --port 8001
```

> **Apple Silicon:** prefix every backend command with `arch -arm64`
> (`arch -arm64 .venv/bin/uvicorn …`). The venv's Python is a universal binary that can launch as
> x86_64 while the installed wheels are arm64-only; the mismatch surfaces as a confusing
> `incompatible architecture` ImportError on `pydantic_core` that looks like a code bug.

> **Why 8001:** port 8000 is commonly occupied by a Docker container binding the IPv6 wildcard,
> which silently shadows anything you start there on both `localhost` and `127.0.0.1`. The frontend
> proxy and the MCP server both default to 8001.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. Vite proxies `/api` to `127.0.0.1:8001`. First run: create an
account and seed, same as [user onboarding](#onboarding--as-a-user).

### Environment variables

All optional unless you want OAuth. Names only — set values in `backend/.env`:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLite path; defaults to `data/avery.db` (Postgres URL in production) |
| `ENABLE_SCHEDULER` | Turn the background jobs on/off |
| `WEEK_ROLL_HOUR` | Local hour on Sunday to materialise next week |
| `JOBS_TOKEN` | Shared secret for the `/api/jobs/*` endpoints (Cloud Scheduler) |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Google sign-in + calendar |
| `LARK_APP_ID` / `LARK_APP_SECRET` | Lark sign-in + calendar |
| `OAUTH_REDIRECT_BASE` | Base URL OAuth providers redirect back to |
| `TZ` | Container timezone — calendar sync converts provider timestamps with it |

### Tests

```bash
cd backend  && arch -arm64 .venv/bin/pytest -q     # 1045 passing
cd frontend && npx vitest run                       # 504 passing
cd frontend && npx tsc -b                           # typecheck
```

The frontend suite runs in a Node environment with no DOM, so the pure logic — grid geometry, overlap
layout, tag visibility, due-date grouping, roll-over predicates — is unit-tested, while component
behaviour is verified in a browser.

### Deploying

[`DEPLOY.md`](DEPLOY.md) walks through the production setup end to end: single Cloud Run service
(static frontend served by FastAPI), Cloud SQL Postgres over the unix socket, secrets in Secret
Manager, and two Cloud Scheduler jobs hitting the token-guarded `/api/jobs/*` endpoints.

---

## API surface

Everything is under `/api` and requires authentication (session cookie **or** `Authorization: Bearer
<agent-token>`). The MCP endpoint (`/mcp`), the OAuth endpoints (`/oauth/*`) and their discovery
documents (`/.well-known/*`) sit outside `/api` and are on only when `PUBLIC_BASE_URL` is set.

| Router | Routes |
|---|---|
| `/api/auth` | signup, login, logout, me, password, OAuth start/callback/link |
| `/api/agent-tokens` | issue, list, revoke (browser session only) |
| `/api/oauth` | consent requests (approve, deny), connected apps (list, disconnect), MCP URL (browser session only) |
| `/api/tags` | CRUD + `POST /{id}/archive` (delete 409s when in use) |
| `/api/tasks` | CRUD + `GET /{id}/stats` (week/month/all-time rollups) |
| `/api/events` | CRUD + `/move`, `/complete`, `/uncomplete`, `/roll-over` |
| `/api/routines` | CRUD, `/active`, `/{ref}/preview/{day}`, blocks; `POST /api/weeks/{day}/materialize` |
| `/api/rules` | CRUD + `/active` (delete 409s if a report references it) |
| `/api/reports` | list, `POST /run`, get, delete |
| `/api/reminders` | CRUD |
| `/api/analytics/evaluate` | Metrics + verdicts for a period |
| `/api/weeks/{day}`, `/api/months/{yyyy-mm}` | Calendar payloads |
| `/api/integrations` | Provider status, calendar authorize/disconnect, sync |
| `/api/jobs` | Token-guarded roll-week / sweep-reminders for an external scheduler |
| `/api/seed` | Idempotent per-user starter data |
| `/api/plans` | CRUD + `/start`, `/finish`, `/reopen`; `POST /{id}/tasks`, `POST /{id}/tasks/link` and `/unlink` (existing to-dos, by id), `POST /{id}/checkins` (a workout log or a weekly review) |
| `/api/plan-tasks`, `/api/plan-checkins` | Update and delete one plan task (by task id) or check-in |

Interactive docs at `http://127.0.0.1:8001/docs` while signed in.

---

## Known gaps

Honest list; see [`docs/BACKLOG.md`](docs/BACKLOG.md) for detail.

- **The monthly Review page is switched off** in the router. The backend computes reports fine; the
  page is one line in `frontend/src/main.tsx` away from returning. Report narratives are a hardcoded
  placeholder — the LLM writer was never built.
- **Tasks have no hard delete** — only archive.
- **`Event.routine_block_id` is not a foreign key**, so deleting a routine block leaves dangling
  provenance on historical events.
- **No Lark notifications.** `Reminder.channel` offers `lark`/`both`, but nothing sends them; they
  behave as in-app only.
- **Day and 3-day views are phone-only.** The desktop has Week, Month and Schedule.
- **The Lark bot needs your machine.** It runs through Claude Code on your computer, so it is
  offline while that machine sleeps.
- The design specs under `docs/superpowers/specs/` predate several redesigns — notably they describe a
  single-user, no-auth system with an in-app chat agent. Accounts, OAuth and the MCP server all
  arrived later.

<!-- write-access test by Claude, 2026-12-03 -->
