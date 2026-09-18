# User Flows and Information Architecture

**Product:** Evidence-based daily learning app
**V1 path:** Marketing & Consumer Psychology
**Status:** Draft for review

## 1. Design intent

The learner should move from opening the app to learning in seconds. There is no topic catalogue, endless feed, or planning task. The next concept stays hidden until the current concept is completed, which keeps the experience focused and preserves the curriculum order.

V1 supports both Android and iPhone. The learner experience is mobile-first; the small product-owner safety console is separate from the mobile app.

## 2. Learner flow

```mermaid
flowchart TD
  A[Open app] --> B{Signed in?}
  B -- No --> C[Welcome: verified historical quote and Google Sign-In]
  C --> D[Google Sign-In]
  D --> E[Open today's concept]
  B -- Yes --> E
  E --> F[Read concept]
  F --> G[Reach the end]
  G --> H[Mark complete automatically]
  H --> I{Completed five concepts today?}
  I -- No --> J[Show completion moment and Continue button]
  J --> K[Open next appropriate concept]
  I -- Yes --> L[Show daily-limit message]
  L --> M[Return tomorrow]
```

### Welcome and sign-in

The first screen contains a short, verified quote from a historical figure and a Google Sign-In button directly beneath it. Quotes must be short, accurately attributed, and sourced from material that the product may legally use. They are visual atmosphere, not learning content and not a feed.

There are no onboarding questionnaires, role questions, or learning-goal forms. After sign-in, the learner enters the daily concept directly.

### Daily learning

The app opens directly on today's appropriate concept. The concept is selected by the prerequisite-aware curriculum and the learner's completion history.

The concept screen contains, in reading order:

1. Title and estimated reading time
2. Core idea
3. Why it matters
4. Evidence summary and evidence-strength explanation
5. Practical applications
6. Limitations and uncertainty
7. Expandable evidence details, landmark studies, references, and original-paper links

Completion happens automatically when the learner reaches the end of the concept. The completion event must only fire after the full content has been rendered and the learner has reached the final section; it must be safe against accidental scrolling or duplicate events.

After completion, the app shows a brief completion moment. It does not reveal a list of future topics. If the learner has remaining daily capacity, a single **Continue** action opens the next appropriate concept. This action is the only way to proceed; the name or topic of the next concept remains hidden until it opens.

After five completions in the defined local calendar day, the app shows that today's learning is complete and returns the learner to the next available daily concept the following day.

### Progress and profile

Progress and profile are intentionally one permanent destination, called **You**. It provides:

- Current progress through the Marketing & Consumer Psychology curriculum
- Completed-concept history
- Recent learning activity
- Google account details and sign-out
- Notification preferences

The learner cannot change or add learning paths in V1.

### Research updates

When a meaningful evidence change affects a completed or active concept, the learner can receive a device notification. Selecting it opens the affected concept's research-update view.

The **You** destination also contains an in-app updates list, so a learner can find updates even if device notifications are disabled. An update explains what changed, why it matters, the evidence behind it, and whether practical guidance changed.

## 3. Navigation map

The app uses two permanent destinations only:

```mermaid
flowchart LR
  H[Today] <--> C[Concept]
  C --> E[Expandable evidence details]
  C --> U[Research update view]
  H <--> Y[You: progress, history, updates, profile]
```

| Destination | Purpose | Always available |
| --- | --- | --- |
| Today | Opens the current concept or the daily-limit state | Yes |
| You | Combines progress, history, research updates, profile, and settings | Yes |
| Evidence details | Shows landmark studies, references, and original-paper links for the open concept | From concept only |
| Research update | Explains a meaningful change to the open or selected concept | From concept, notification, or updates list |

This small navigation structure is intentional. A separate Progress tab or profile tab would add navigation without adding a different job for the learner.

## 4. AI-operated content flow

The product uses an automated internal workflow rather than a human editor team or public contribution system.

```mermaid
flowchart LR
  A[Research sources] --> B[Collect and deduplicate]
  B --> C[Group evidence by concept]
  C --> D[Evaluate strength and limitations]
  D --> E[Draft lesson and references]
  E --> F[Automated verification gates]
  F -- Pass --> G[Publish or update concept]
  F -- Fail --> H[Hold and retry or reject]
  G --> I[Learner app]
  G --> J[Audit record]
  K[Product owner] --> L[Emergency pause or retract]
  L --> G
```

The product owner does not write everyday lessons or operate a large dashboard. The owner-only controls exist solely to stop publishing or retract a concept when an automated failure, legal issue, or serious factual error requires intervention.

## 5. State and edge-case rules

- A learner who has no available concept because of a daily limit sees the daily-limit state, not an empty page.
- A learner who signs in on a second device sees the same completed history and current curriculum position.
- A concept that is retracted cannot be opened as a normal lesson. Learners who completed it can see a clear correction notice in history.
- A research update is not sent for every new paper; it appears only after the automated system determines that the evidence position changed meaningfully.
- A failed original-paper link does not prevent the concept from loading; the app clearly labels it unavailable and retains the source citation.
- The app must not mark a concept complete repeatedly because of re-opening, fast scrolling, or a temporary network failure.

## 6. Decisions deferred to later documentation

- The exact approved quote collection and attribution process
- The daily-limit timezone and how travel across timezones behaves
- The exact wording and visual design of the completion moment
- The AI verification thresholds that permit publication or trigger a research update
- The product-owner authentication method and emergency-control audit policy
