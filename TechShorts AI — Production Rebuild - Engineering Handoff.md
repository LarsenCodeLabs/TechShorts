# TechShorts AI — Production Rebuild / Engineering Handoff

You are taking ownership of an existing project called **TechShorts AI**.

Do not stop at planning or describing what you intend to build. Inspect the repository and implement the application.

---

# 1. PRODUCT GOAL

Build an end-to-end automated short-form technology content production system.

The application creates approximately **12-second vertical videos** covering:

- Technology history
- Programming
- Artificial intelligence
- Web development
- Web design
- Interesting technology facts

The system should handle:

Topic selection
→ Hook generation
→ Script creation
→ Fact/quality review
→ Visual prompt generation
→ Video generation
→ Narration
→ Captions
→ Final video composition
→ Platform-specific SEO
→ Scheduling/export
→ YouTube Shorts publishing
→ TikTok publishing

The system must support both fully automated publishing and a completely safe offline/export workflow.

The goal is NOT to build a demo.

Design this as the foundation of a reliable autonomous short-form content operation.

---

# 2. FIRST: AUDIT THE EXISTING CODEBASE

Before changing architecture:

1. Inspect every relevant source/configuration file.
2. Understand the current database schema.
3. Understand the generation pipeline.
4. Understand the publishing implementations.
5. Understand the current dashboard.
6. Understand the existing offline/export implementation.
7. Read the existing README.
8. Identify bugs, security problems, race conditions, architectural weaknesses, API misuse, dead code, duplicated logic, and poor error handling.

Then improve the implementation.

Do not assume existing code is correct merely because it exists.

Preserve useful behavior while replacing weak implementations.

---

# 3. OPENAI MODEL ROUTING

Implement centralized, configurable model routing.

Do NOT scatter model names throughout the application.

Create one authoritative model configuration/routing layer.

Different workloads should use appropriately capable/cost-effective models.

At minimum distinguish:

## Lightweight utility tasks

Examples:

- Topic normalization
- Simple classifications
- Metadata formatting
- Basic SEO transformations
- Duplicate-topic assistance

Use an inexpensive/current OpenAI model appropriate for high-volume simple tasks.

## Creative/reasoning tasks

Examples:

- Hook generation
- Hook ranking
- Script generation
- SEO strategy
- Topic ideation
- Visual prompt construction

Use a stronger model appropriate for these tasks.

## High-confidence review

Examples:

- Final content quality gate
- Fact-risk evaluation
- Contradiction detection
- Publication readiness

Use a stronger reasoning model where justified.

## Video

Use the appropriate current OpenAI video-generation model/API.

Before implementing model-specific calls, verify the CURRENT OpenAI API documentation rather than assuming the prototype's model names or request formats are still correct.

Model selection must be configurable through environment/configuration without editing business logic.

---

# 4. 12-SECOND VIDEO FORMAT

Target approximately **12 seconds**.

Do not generate 12 seconds and then arbitrarily trim to 10 seconds.

The entire storytelling system should understand the 12-second budget.

A useful narrative structure is roughly:

0–2 sec:
HOOK

2–5 sec:
CONTEXT

5–9 sec:
CORE FACT / EXPLANATION

9–12 sec:
PAYOFF / CONCLUSION

Do not rigidly force these boundaries if a better pacing strategy works.

Videos should be vertical short-form format suitable for TikTok and YouTube Shorts.

---

# 5. HOOK ENGINE

Every video should go through a dedicated hook-generation process.

Do not simply generate one script and call the first sentence a hook.

Pipeline:

Topic
→ Generate multiple hook candidates
→ Evaluate/rank hooks
→ Select winner
→ Build script around winner

Generate approximately 6–10 candidates.

Evaluate hooks based on factors such as:

- Immediate clarity
- Curiosity
- Novelty
- Accuracy
- Information density
- Short-form suitability
- Ability to earn attention in the first 1–2 seconds
- Avoidance of misleading clickbait

Store:

- Candidate hooks
- Evaluation/scoring
- Selected hook
- Reason for selection where useful

Model-generated scores must be clearly treated as model judgments, NOT fake empirical performance data.

---

# 6. PERSISTENT VISUAL IDENTITY

The channel must have a recognizable visual identity across videos.


It should be editable without modifying Python application logic.

---

# 7. VIDEO PRODUCTION PIPELINE

Design a robust state-driven pipeline.

Suggested states include:

IDEA
RESEARCH
HOOK
SCRIPT
REVIEW
READY_TO_RENDER
RENDERING
COMPOSITING
SEO
READY
SCHEDULED
PUBLISHING
PUBLISHED
EXPORTED
FAILED
PAUSED

You may improve these states.

Every job should have observable progress.

Failures should preserve enough information for debugging and retry.

Avoid duplicate execution if multiple workers encounter the same job.

Design job claiming/idempotency carefully.

---

# 8. FACT / QUALITY GATE

Tech-history content must not blindly publish hallucinations.

Before expensive video generation, evaluate:

- Factual plausibility
- Unsupported claims
- Contradictions
- Misleading framing
- Script clarity
- Hook quality
- Whether the concept works in ~12 seconds
- Whether the visual concept is feasible

Where research/sources actually exist, retain them with the content record.

Never invent citations.

Distinguish between:

- Verified evidence
- Model inference
- Model confidence/judgment

A failed quality gate should prevent expensive rendering until corrected.

---

# 9. PLATFORM-SPECIFIC SEO

SEO must be generated separately for each platform.

Do NOT generate generic metadata and reuse it everywhere.

## TikTok

Generate:

- Search-friendly caption/title
- Relevant hashtags
- Topic/entity terminology

Avoid automatic spam such as meaningless #fyp stuffing.

## YouTube Shorts

Generate:

- Optimized title
- Description
- Hashtags
- YouTube tags / keyword tags
- Relevant topic entities/phrases

Respect CURRENT YouTube API field limits and requirements.

Store YouTube tags separately from hashtags.

Metadata generation should use the actual:

- Topic
- Selected hook
- Script
- Category
- Verified factual context

Do not pretend model-generated keywords have measured search volume unless real search-volume data exists.

---

# 10. PUBLISHING MODES

The application needs three first-class operating modes.

## OFFLINE / EXPORT

Absolutely NO automatic publishing.

Generate the complete finished video and package everything for manual upload.

When offline mode is enabled, publishing workers must be technically prevented from publishing.

Do not merely hide publishing buttons.

The dashboard should prominently indicate:

OFFLINE — NO AUTOMATIC PUBLISHING

## APPROVAL REQUIRED

Generate the content and final assets but hold publication until explicitly approved.

## AUTOMATIC

Generate and publish according to schedule.

The current mode should persist across restarts.

Support configuration through both application settings and deployment/environment configuration where appropriate.

---

# 11. OFFLINE EXPORT SYSTEM

Offline mode should create organized export packages.

Example:

exports/
  2026-08-11/
    0001_topic_slug/
      video.mp4
      metadata.json
      youtube.txt
      tiktok.txt
      sources.json

Also provide convenient ZIP packaging.

## video.mp4

Finished 12-second vertical video.

Embed useful standard MP4 metadata where technically appropriate, such as:

- Title
- Description/comment
- Keywords
- Creation timestamp
- Generator identifier

Use FFmpeg/FFprobe correctly.

Do not assume platform-specific upload fields embedded in MP4 metadata will automatically populate YouTube/TikTok.

## youtube.txt

Human-friendly manual-upload package containing:

TITLE

DESCRIPTION

HASHTAGS

TAGS

## tiktok.txt

Human-friendly package containing:

CAPTION

HASHTAGS

## metadata.json

Structured canonical metadata for programmatic reuse.

## sources.json

Any genuine research/source records associated with the content.

Never fabricate sources merely to populate this file.

---

# 12. YOUTUBE PUBLISHING

Implement proper OAuth/token handling and YouTube upload functionality.

Use current official YouTube APIs.

Correctly map:

- Title
- Description
- Tags
- Privacy/status
- Scheduling where supported

Handle:

- Token expiration
- Refresh
- API failures
- Retryable vs permanent failures
- Missing credentials
- Quota errors

Never commit credentials.

---

# 13. TIKTOK PUBLISHING

Implement TikTok publishing using the CURRENT official Content Posting API behavior.

Verify current TikTok requirements instead of trusting old prototype assumptions.

Handle:

- OAuth
- Access/refresh tokens
- Publishing state
- API errors
- Processing state where applicable
- Audit/private-content limitations

Scheduling may be controlled by our own worker if TikTok does not provide the scheduling semantics we need.

---

# 14. IMPROVED COMMAND CENTER

Build a genuinely useful operator dashboard.

This is the control plane for the system.

At minimum display:

## Top-level metrics

- Jobs today
- Queued
- Running
- Awaiting approval
- Ready
- Scheduled
- Published
- Exported
- Failed
- Paused

## System status

- Current publishing mode
- OpenAI configuration status
- YouTube connection state
- TikTok connection state
- Worker state
- Next scheduled publication

## Pipeline

Visually show counts through stages such as:

Ideas
→ Hooks
→ Scripts
→ Review
→ Rendering
→ Ready
→ Scheduled
→ Published

## Job management

Allow:

- Inspect
- Approve
- Pause
- Resume
- Retry
- Export
- Cancel where safe

## Content inspection

For each job expose:

- Topic
- Category
- Selected hook
- Hook candidates
- Script
- SEO metadata
- Visual prompt
- Status
- Errors
- Output video
- Export location
- Publishing results

## Model routing

Show which configured models handle which responsibilities.

## Visual identity

Provide visibility into the active Style Bible.

The interface should feel like a small content-production command center, not an admin-table demo.

Make it responsive and usable.

---

# 15. CONTENT CALENDAR / SCHEDULER

Support generating scheduled content across multiple days.

Capabilities should include:

- Posts per day
- Start date
- Posting windows
- Category rotation
- Duplicate-topic avoidance
- Pause/resume
- Offline generation

Do not allow scheduler races to dispatch the same job twice.

Store timestamps consistently.

Be deliberate about UTC vs local timezone handling.

---

# 16. DUPLICATE-TOPIC PROTECTION

Persist topic history.

Before creating new content, compare against previously generated/published topics.

Avoid exact duplicates and obvious semantic duplicates.

Do not make the system so strict that useful follow-up videos become impossible.

A future series such as:

"History of JavaScript Part 2"

should be possible.

---

# 17. DATABASE / PERSISTENCE

The prototype may currently use SQLite.

You may retain SQLite for simple local deployment if appropriate, but structure persistence so migration to PostgreSQL is straightforward.

Use migrations rather than brittle runtime schema hacks.

Store important structured objects appropriately.

Think carefully about:

- Jobs
- Content
- Hooks
- SEO
- Sources
- Publishing attempts
- Exports
- Settings
- OAuth state/tokens
- Errors
- Retry counts
- Timestamps

Never store plaintext secrets unnecessarily.

---

# 18. ERROR HANDLING / RETRIES

Implement deliberate retry behavior.

Distinguish between:

- Temporary OpenAI failure
- Video-generation failure
- FFmpeg failure
- OAuth expiration
- Platform rate limit
- Invalid platform metadata
- Permanent API rejection
- Internal programming error

Use bounded retries with backoff where appropriate.

Do not create infinite retry loops.

Preserve actionable errors in the command center.

---

# 19. SECURITY

Do a real security pass.

At minimum:

- Secrets only through environment/secret storage
- Never commit `.env`
- Safe OAuth state handling
- Avoid logging tokens
- Validate filesystem paths
- Prevent path traversal in export names
- Sanitize user-controlled filenames
- Avoid unsafe subprocess construction
- Use argument arrays rather than shell concatenation
- Validate uploaded/generated file locations
- Appropriate HTTP timeouts
- Restrict sensitive dashboard actions appropriately for deployment

If the existing code violates these rules, fix it.

---

# 20. FFmpeg / MEDIA ROBUSTNESS

Audit all FFmpeg usage.

Pay particular attention to:

- Windows paths
- Unix paths
- Subtitle escaping
- Quotes
- Spaces
- Unicode
- Filter arguments
- Metadata escaping
- Codec compatibility
- Audio duration
- Video duration
- 9:16 output
- Failure detection

Use subprocess APIs safely.

Verify final files with FFprobe.

A successful subprocess exit alone should not be the entire QA process.

---

# 21. AUTOMATED QA

Before marking a video READY/PUBLISHED/EXPORTED, validate it.

Check things such as:

- File exists
- Valid MP4
- Approximately 12 seconds
- Correct vertical dimensions/aspect ratio
- Audio stream exists when expected
- Video stream exists
- Captions/rendering succeeded
- Metadata package exists
- Required SEO fields exist
- No obviously incomplete script
- No failed quality gate

Do not publish/export corrupted media.

---

# 22. TESTING

Add meaningful tests.

At minimum test:

- Model router
- Publishing-mode safety
- Offline mode cannot publish
- SEO metadata mapping
- YouTube argument mapping
- TikTok argument mapping
- Export package generation
- Filename sanitization
- Job state transitions
- Retry behavior
- Scheduler duplicate protection
- Configuration loading
- Style Bible loading
- Hook selection parsing
- Database operations

Mock external APIs where appropriate.

Do not require paid Sora generations just to run the test suite.

---

# 23. LINT / STATIC QUALITY

Perform an actual quality pass.

Use appropriate tools such as:

- Ruff
- formatting
- type checking where practical
- pytest
- Python compilation/import checks

Fix issues rather than simply listing them.

Remove:

- Dead imports
- Dead functions
- Duplicated code
- Placeholder implementations
- Obvious TODOs that affect required functionality

Do not claim checks passed unless you actually ran them.

Report commands and results at completion.

---

# 24. README

The final repository/archive MUST contain a comprehensive `README.md`.

Assume I will hand the project to another engineer who has never seen it.

Document:

## Overview

What TechShorts AI does.

## Architecture

Major components and pipeline.

## Requirements

Python/system dependencies.

## FFmpeg

Installation requirements.

## Local setup

Exact steps.

## Environment variables

Every variable, whether required/optional, defaults, and examples WITHOUT secrets.

## OpenAI

Model configuration and required API setup.

## YouTube

OAuth setup, Google project configuration, required APIs/scopes, redirect URI, token handling, verification/audit considerations.

## TikTok

Developer application configuration, scopes, redirect URI, Content Posting API setup, audit limitations.

## Publishing modes

Automatic
Approval
Offline

## Offline exports

Explain directory structure and every generated file.

## Style Bible

How to modify persistent visual identity.

## Model routing

How to change models.

## Scheduler

How scheduling works.

## Database

Storage and migrations.

## Docker

How to build/run.

## Production deployment

Reverse proxy, HTTPS, persistent volumes, workers, environment secrets, restart behavior.

## Security

Credential handling.

## Troubleshooting

Common failures.

## Testing

Exact commands.

## Linting

Exact commands.

## Project structure

Explain important files/directories.

The README must match the actual implementation.

Do not document imaginary functionality.

---

# 25. CONFIGURATION TEMPLATE

Include a safe `.env.example`.

Never include real credentials.

Include clearly documented placeholders for:

- OPENAI_API_KEY
- OpenAI model routing
- YouTube credentials
- TikTok credentials
- Database
- Application URL
- Publishing mode
- Scheduler settings
- Export paths
- Relevant media settings

---

# 26. DEPLOYMENT

Provide a sensible Docker deployment.

Include:

- Dockerfile
- Docker Compose where appropriate
- Persistent data volume
- Persistent media/export volume
- Environment configuration
- Health check if practical

The application should restart safely.

A restart must not accidentally republish completed content.

---

# 27. PRESERVE FUTURE EXTENSIBILITY

Do not implement these fully unless naturally justified, but architect the system so future versions can add:

- Analytics ingestion
- Performance feedback
- Intelligent scheduling
- Competitor intelligence
- Series mode
- Comment intelligence
- A/B testing
- Automatic follow-up videos
- Multi-platform repurposing
- Cost tracking
- PostgreSQL
- Redis/task queue
- Multiple channels/accounts

Avoid premature enterprise complexity, but don't paint the architecture into a corner.

---

# 28. IMPORTANT ENGINEERING PRINCIPLES

Do not:

- Hardcode secrets
- Invent API capabilities
- Invent SEO search volume
- Invent sources
- Hide failures
- Silently swallow exceptions
- Assume generated JSON is always valid
- Trust filenames
- Trust external API responses
- Publish from offline mode
- Use one giant module for everything
- Couple the dashboard directly to OpenAI calls
- Spend Sora/video-generation resources before basic content QA
- Claim tests/linting succeeded without actually running them

Do:

- Validate structured AI output
- Prefer typed schemas
- Centralize configuration
- Centralize model routing
- Use explicit state transitions
- Make expensive operations observable
- Preserve external IDs
- Preserve error history
- Make retries idempotent
- Make offline mode genuinely safe
- Keep platform adapters separate
- Keep AI/content logic separate from publishing
- Keep media processing separate from application routing

---

# 29. USE THE EXISTING PROJECT AS INPUT, NOT A CONSTRAINT

The existing TechShorts AI v4 code represents the product decisions reached so far.

You are explicitly authorized to:

- Refactor it
- Replace modules
- Change the database schema
- Add migrations
- Replace the dashboard
- Change directory structure
- Rewrite the scheduler
- Rewrite the publisher adapters
- Improve prompts
- Improve model routing
- Improve FFmpeg handling
- Add tests
- Add dependencies
- Correct incorrect API assumptions

Preserve user-facing capabilities unless there is a strong technical reason to change them.

If you find an architectural flaw, fix it rather than preserving compatibility for its own sake.

---

# 30. DEFINITION OF DONE

Do not consider the project complete until:

1. Existing code has been audited.
2. Required features are implemented.
3. 12-second generation is implemented consistently.
4. Model routing is centralized.
5. Hook generation/ranking works.
6. Persistent visual identity works.
7. Platform-specific SEO works.
8. Offline mode technically prevents publishing.
9. Offline export packages work.
10. MP4 metadata embedding works.
11. Automatic/approval publishing modes work.
12. Command center is substantially improved.
13. YouTube/TikTok adapters are correctly structured.
14. Job retries/state handling are robust.
15. README is complete and accurate.
16. `.env.example` is complete.
17. Docker deployment is provided.
18. Tests exist and pass.
19. Lint/static checks have actually been run.
20. Python source compiles/imports successfully.
21. Generated export ZIP/files have been validated where practical.
22. Any remaining limitations are explicitly documented.

---

# 31. FINAL VERIFICATION

Before handing the project back:

Run the actual test suite.

Run the actual linter.

Run compilation/import checks.

Test offline export without calling publishing APIs.

Verify an exported MP4 with FFprobe if FFmpeg is available.

Verify generated ZIP integrity.

Review the application for accidental secrets.

Review `.gitignore`.

Review `.env.example`.

Compare README instructions against the actual code.

Inspect the final diff/codebase once more for regressions.

If an external credential or API prevents an integration test, state EXACTLY which integration could not be tested and why.

Do not represent mocked tests as successful live API tests.

---

# 32. FINAL RESPONSE

When finished, give me:

1. A concise summary of what you changed.
2. Major architectural improvements.
3. Bugs found in the previous implementation.
4. Security issues found/fixed.
5. Tests actually run and their results.
6. Lint/static-analysis results.
7. External integrations tested live vs mocked.
8. Remaining limitations.
9. Exact commands to configure and run locally.
10. Exact commands to deploy with Docker.

If working in a Git repository, leave the working tree in a clean, understandable state and summarize the changed files.

Most importantly:

**Do the implementation. Do not spend the response repeatedly telling me what you are going to implement.**