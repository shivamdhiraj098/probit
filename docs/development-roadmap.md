# Development Roadmap

**Product:** Evidence-based daily learning app
**V1 path:** Marketing & Consumer Psychology
**Status:** Draft for review
**Delivery model:** Small, verified phases; zero-cost pilot architecture

## 1. Purpose

This roadmap is the bridge between approved product documentation and implementation. Each phase delivers one working, testable outcome. We do not begin the next phase while a material problem in the current phase remains unsolved or lacks a clear safe workaround.

## 2. Build principles

- Prefer the smallest readable solution that meets the requirement.
- Use built-in platform capability before adding a package or service.
- Keep one Flutter codebase for Android and iPhone.
- Do not add a custom backend server, graph database, or dashboard unless V1 proves it necessary.
- Keep AI processing separate from learner-facing app requests.
- Never expose API keys or privileged credentials in the app.
- Do not trade security, correctness, or readability merely to reduce lines of code.

## 3. Problem-solving loop

When a problem appears, we use this loop before progressing:

1. Describe the exact failure in plain English.
2. Reproduce it reliably where possible.
3. Identify the smallest root cause.
4. Try the simplest safe fix.
5. Test the affected behavior again.
6. If it still fails, try a practical alternative.
7. Record any genuine external blocker and its workaround before continuing.

This prevents temporary-looking fixes from becoming hidden product debt.

## 4. Phase plan

| Phase | Outcome | Completion check |
| --- | --- | --- |
| 0. Project setup | Flutter project, private source control, Firebase project, and required accounts configured | Empty app builds on Android and iPhone; no keys committed to source code |
| 1. Sign-in and data access | Google Sign-In and protected learner record | A learner signs in and cannot read or edit another learner's data |
| 2. Today experience | One published concept can be read end-to-end | The app opens directly to Today and evidence details expand correctly |
| 3. Completion and curriculum | Automatic completion, prerequisite ordering, and five-per-day limit | Completion is counted once and the next concept remains hidden until allowed |
| 4. You experience | Progress, history, profile, settings, and account deletion | A learner sees only their own history and can delete their account data |
| 5. Notifications | Device-local daily reminder and research-update notification handling | One daily reminder works; tapping an update opens the affected concept |
| 6. Content pipeline | AI research collection, verification, storage, and update job | A verified concept is stored with evidence and audit data; a failed check cannot publish it |
| 7. Quality and safety | Security rules, accessibility, privacy checks, error handling, and device testing | Core flows work on supported Android and iPhone devices without known high-risk defects |
| 8. Pilot readiness | Verified content library, owner safety controls, and test release package | The app can be shared with initial testers without exposing secrets or unpublished content |

## 5. Recommended implementation sequence

### Phase 0: Project setup

Set up the Flutter project and Firebase project. Configure separate development settings so testing cannot accidentally change production data. Store secrets outside the source code. Enable owner account two-factor authentication.

No learner feature is built yet. This phase is complete only when the basic app builds successfully on both platforms.

### Phase 1: Sign-in and data access

Implement Google Sign-In and create a learner record on first sign-in. Add database security rules before adding app screens that read personal data.

The first proof is simple: two test accounts must not be able to access each other's profile or progress.

### Phase 2: Today experience

Build the welcome/sign-in screen with a verified historical quote, then the Today screen and concept reader. Start with one safe, static sample concept stored in the database—not live AI research—so that interface behavior can be tested independently from the research pipeline.

Add the expandable evidence section, landmark-study links, and clear limitations display.

### Phase 3: Completion and curriculum

Add automatic end-of-concept completion, daily-progress storage, prerequisite checks, and the five-concept daily limit. The app shows only one current concept and, after completion, one Continue action. It must never show a future-topic list.

Use a small test curriculum first. This makes ordering and limit errors easy to detect before importing 115 concepts.

### Phase 4: You experience

Build the permanent **You** destination: progress, history, research updates list, profile, notification controls, sign-out, and account deletion. Keep it one destination instead of separate profile and progress tabs.

### Phase 5: Notifications

Add a device-local daily reminder. Add handling for research-update notifications; the actual sending mechanism is connected after the research pipeline can safely publish updates.

### Phase 6: Content pipeline

Implement the private scheduled job that collects research from approved sources, deduplicates it, evaluates evidence, generates concept drafts, runs verification gates, and stores verified concepts in the database.

This phase seeds the 115-concept curriculum through automated research and storage. It does not require manually writing 115 complete lessons. Concepts that fail verification remain held rather than being published to fill a number.

### Phase 7: Quality and safety

Test the complete learner experience on Android and iPhone. Test sign-in, data isolation, completion retries, daily limits, access to evidence, account deletion, notification controls, offline/weak-network behavior, and owner publication pause/retraction.

Review every data permission and ensure the mobile app cannot access privileged content-publishing controls.

### Phase 8: Pilot readiness

Build a test release only after the verified content library, privacy behavior, security rules, and emergency controls are working. Inspect anonymous failures and learner completion patterns during the pilot. Do not use engagement metrics to pressure learners into extra app use.

## 6. What we will not build during V1

- A public paper search engine
- Live AI chat
- Notes, comments, or social features
- Multiple learning paths
- A custom admin dashboard
- A separate Android and iPhone codebase
- A graph database
- Paid subscriptions or advertisements

## 7. External prerequisites

Before implementation, the owner will eventually need access to:

- A Google account for Firebase and Google Sign-In configuration
- An external AI account with free-tier access
- Android and iPhone test devices
- A private source-control repository

Public app-store distribution is not part of the zero-cost pilot requirement. It can be revisited after the pilot if the required store-account fees are acceptable.

## 8. Definition of implementation readiness

We may begin code only after this roadmap is approved. The first implementation task will be Phase 0 only; we will not attempt the full app at once.
