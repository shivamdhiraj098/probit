# Technical Architecture

**Product:** Evidence-based daily learning app
**V1 path:** Marketing & Consumer Psychology
**Status:** Draft for review
**Operating model:** Zero-cost pilot for up to 1,000 users

## 1. Architecture decision

V1 uses one shared Flutter mobile application for Android and iPhone, with Firebase as the managed backend. The AI research workflow runs separately as a scheduled private job. There is no custom backend server, no graph database, no custom administrative dashboard, and no AI key inside the mobile app.

This is the best tradeoff for the pilot:

- One app codebase avoids building Android and iPhone versions separately.
- Firebase provides Google Sign-In, cloud data storage, notifications, anonymous analytics, crash reports, and owner access without operating servers.
- Firestore is sufficient for 115 concepts and their prerequisite links; a specialist graph database would add cost and complexity without a V1 benefit.
- Device-local reminders do not need a server and keep daily notification cost at zero.
- The AI workflow runs outside the learner app, so users cannot access AI credentials or trigger expensive research jobs.

This is a pilot architecture. Free-tier quotas, availability, and provider terms can change, so it is not a promise of indefinitely free production operation.

## 2. System map

```mermaid
flowchart TB
  U[Learner on Android or iPhone] --> A[Flutter mobile app]
  A --> AU[Firebase Authentication: Google Sign-In]
  A --> DB[Cloud Firestore]
  A --> N[Device-local daily reminder]
  A --> AN[Firebase Analytics and Crashlytics]
  W[Private scheduled research job] --> S[Open research sources]
  W --> AI[External AI free tier]
  W --> DB
  W --> PN[Firebase Cloud Messaging]
  PN --> A
  O[Owner Google account with two-factor authentication] --> F[Firebase Console]
  F --> DB
```

## 3. Components

| Component | Job | Why it is simple |
| --- | --- | --- |
| Flutter | One mobile app for Android and iPhone | One codebase and a native mobile experience |
| Firebase Authentication | Google Sign-In | No password system to build or protect |
| Cloud Firestore | Published concepts, learner progress, updates, and source records | Managed cloud database; no server to run |
| Firebase Cloud Messaging | Meaningful research-update notifications | Cross-platform push delivery already integrated with Firebase |
| Device-local notifications | One daily reminder | Works on the learner's device without a notification server |
| Firebase Analytics and Crashlytics | Minimal anonymous usage and app-error signals | Finds broken flows without selling learner data |
| Private scheduled job | Weekly research checks and publishing work | Keeps AI keys and complex processing off the mobile app |
| Firebase Console | Owner-only emergency pause and retraction | Avoids building a custom admin dashboard for V1 |

## 4. Mobile app architecture

The app is organized into a small number of feature areas:

```text
App shell
├── Sign-in
├── Today
│   ├── Concept reader
│   ├── Evidence details
│   └── Completion state
├── You
│   ├── Progress
│   ├── History
│   ├── Research updates
│   └── Profile and notification settings
└── Shared services
    ├── Authentication
    ├── Firestore access
    ├── Local notifications
    └── Analytics and crash reporting
```

The mobile app reads only published concepts and the signed-in learner's own progress. It never calls the AI service, creates research content, or has permission to change publication state.

### Daily reminder

After the learner grants permission, the app schedules one reminder locally on that device at a chosen default time. The reminder opens the current concept. It does not require a server, does not reveal future topics, and can be disabled in settings.

### Completion

When the learner reaches the end of a concept, the app records a single completion event. The write is designed to be idempotent: if the same event is retried because of a weak connection or app restart, it remains one completion rather than two. The database enforces the five-completion daily limit.

## 5. Data design

Firestore uses collections—top-level groups of records. The names below describe the minimum V1 data, not a final programming schema.

| Collection | Stores | Learner access |
| --- | --- | --- |
| `users` | Profile, settings, notification preference, account-deletion status | Own record only |
| `concepts` | Published concept metadata, stage, prerequisites, current version | Published records read-only |
| `conceptVersions` | Full learner-facing lesson text and evidence summary | Published versions read-only |
| `evidenceSources` | Normalized research records and access links | Public subset only through a concept |
| `evidenceAssessments` | Evidence strength, limitations, and reasoning | Published subset read-only |
| `researchUpdates` | Meaningful update explanation and affected concept | Published records read-only |
| `completions` | Learner completion records | Own records only |
| `dailyProgress` | Completion count and current curriculum position | Own record only |
| `verificationAudits` | Automated publication-check results | No learner access |
| `systemControls` | Publication pause state and other owner-only controls | No learner access |

Prerequisites are stored as simple concept identifiers on each concept. At 115 concepts, this is easier to inspect and change than operating a separate graph database. The scheduled research job can still traverse the links to determine valid learning order.

## 6. Security and privacy

### Authentication and access

- Learners authenticate only through Google Sign-In.
- Firestore security rules allow a learner to read published content and only their own data.
- The mobile app cannot write concepts, evidence records, audit records, or system controls.
- The owner account is the only account allowed to use Firebase Console emergency controls. It must have two-factor authentication enabled.
- AI and database service credentials exist only in the private scheduled-job environment, never in the app or repository source code.

### Privacy

- Collect only sign-in identity, progress, notification settings, minimal anonymous product events, and crash reports.
- Do not sell learner data, use it for advertising, or send learner identity/progress to the external AI service.
- AI processing receives public research material and internal concept data only.
- Account deletion removes the learner profile, progress, completions, and device-notification registration. Aggregated anonymous analytics, if already detached from identity, may remain.

## 7. AI research job

The AI job runs weekly, not when a learner opens the app. It:

1. Retrieves research records from approved sources.
2. Normalizes and removes duplicates.
3. Reassesses affected evidence sets.
4. Creates or revises concept drafts.
5. Runs the automated verification gates defined in the research design.
6. Publishes only verified updates when publishing is not paused.
7. Writes audit records and sends a notification only for meaningful updates.

For the zero-cost pilot, this job runs through a private scheduled automation using free-tier limits. It must fail safely: when quota, source access, or AI verification fails, it holds the affected change and records the failure. It must never publish a partial or unverified result.

The system uses an external free AI tier only for public research and internal content data. Free AI access is not guaranteed and provider limits can change. If it becomes unavailable, the learner app still serves the already published, verified library; only new research processing pauses.

## 8. Owner safety controls

V1 deliberately does not build a custom administration dashboard. The Firebase Console is the owner-only control surface for:

- Pausing automated publication
- Retracting a published concept
- Inspecting audit records and publication state
- Revoking a compromised account or device session

This remains small because the product is AI-operated. A custom dashboard is deferred until there is a clear operational need.

## 9. Analytics explained

Analytics is a small set of anonymous signals that tell us whether the app works. Examples: a learner opened a concept, reached its end, completed it, or encountered an error. Crash reports show what failed technically.

We do not need to know a learner's private life, sell their data, or give their progress to advertisers. The product uses the data only to find broken flows, improve reliability, and measure learning completion.

## 10. Zero-cost boundaries

The pilot can be built and tested with free tiers, but these are external constraints:

- Free AI quotas can be limited, changed, or unavailable in some regions.
- Free managed-service quotas can be exceeded as usage grows.
- Public iPhone App Store distribution requires a paid Apple Developer Program membership.
- Full public Google Play distribution requires a paid Play Console registration.
- Any future paid provider, higher AI quota, reliable background processing, or professional monitoring requires a budget decision.

The architecture keeps each of these replaceable. No learner-facing feature depends on a live AI response, so the product remains usable while the research job is paused.

## 11. Launch recommendation

Operate the project from India, make the English app available globally, and consider the United States a priority user market. This is a product-operation choice, not legal advice; before a true public launch, the applicable privacy, app-store, and business requirements must be reviewed for the selected legal entity and markets.

## 12. Implementation order

1. Set up the Flutter app shell and Firebase project.
2. Add Google Sign-In and protected learner records.
3. Add the Today concept reader, completion, and five-per-day limit.
4. Add the You page: progress, history, settings, and account deletion.
5. Add device-local daily reminders and research-update push handling.
6. Run the AI pipeline to build and store the verified concept library; no manual writing of 115 full lessons is required.
7. Build the private scheduled research job and automated verification workflow.
8. Run a controlled pilot, inspect anonymous errors and completion data, then decide whether to fund public distribution.
