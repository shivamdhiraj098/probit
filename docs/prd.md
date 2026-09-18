# Product Requirements Document (PRD)

**Product:** Evidence-based daily learning app
**V1 path:** Marketing & Consumer Psychology
**Status:** Draft for review
**Related document:** [Product Vision](product-vision.md)

## 1. Purpose

This document defines what Version 1 must do, what it must not do, and how we will know whether it works. It is written before implementation so that product decisions are clear before technology decisions are made.

## 2. V1 outcome

V1 should help a busy professional complete a trustworthy, useful learning concept in five to eight minutes and return for the next concept without having to choose or plan a curriculum.

The product should feel calm and focused. It should not behave like an endless content feed.

## 3. Users and roles

### Learner

The learner signs in, selects the Marketing & Consumer Psychology path, completes daily concepts, reviews evidence, and tracks progress.

### AI content system

The AI content system collects research, removes duplicates, evaluates evidence, drafts concepts, checks citations and limitations, places concepts in the curriculum, and creates research updates. It is the operating workflow for V1, rather than a large human editorial team.

### Product owner

The product owner has a deliberately small set of secure emergency controls: pause automated publishing, retract a published concept, and view automated audit records. These controls exist for safety and accountability; they are not a community-editing system.

## 4. V1 scope

### Included

- Google Sign-In
- One learning path: Marketing & Consumer Psychology
- One active learning path per learner
- A prerequisite-aware curriculum
- One recommended daily concept
- Up to five concept completions per calendar day
- Concept reading experience designed for five to eight minutes
- Concept history and progress tracking
- Evidence summary and strength indicator
- Supporting-paper counts grouped by evidence type
- Up to three landmark studies per concept
- Links to original papers where available
- Research-update notifications for meaningful changes in evidence
- AI-operated content verification and publishing workflow
- Founder-only emergency publication controls

### Excluded

- General Psychology, Design, and Fitness paths
- Multiple active learning paths
- Paper search, bulk paper browsing, or a paper repository
- AI chat or question answering
- Notes, comments, social interaction, or sharing
- Offline access
- Advertisements, paid plans, and enterprise features
- Personalized medical, legal, financial, or therapeutic advice

## 5. Core user journey

1. The learner signs in with Google.
2. The learner confirms the Marketing & Consumer Psychology path.
3. The app presents the next appropriate concept.
4. The learner reads the concept and its evidence summary.
5. The learner can inspect limitations, landmark studies, and original-paper links.
6. The learner marks the concept complete.
7. The app records completion, updates progress, and recommends the next concept.
8. If the evidence for a prior concept changes meaningfully, the learner receives a research-update notification and can read what changed.

## 6. Functional requirements

### FR-01: Sign-in

The system must allow a learner to create and access an account using Google Sign-In. A learner must not need to create a separate password for V1.

### FR-02: Learning-path selection

The system must show Marketing & Consumer Psychology as the only available V1 path. A learner may have only one active path. The data model should not prevent additional paths in a later version.

### FR-03: Curriculum recommendation

The system must recommend concepts according to prerequisite relationships and the learner's completion history. It must not select a concept solely because it is popular, recent, or randomly chosen.

If a prerequisite is incomplete, a dependent concept must not be recommended as the learner's next required concept.

### FR-04: Daily limit

The system must recommend at least one available concept per day and must stop counting completions after five concepts in the same calendar day. The product must define the calendar timezone before implementation.

### FR-05: Concept content

Every published concept must contain:

- Title
- Estimated reading time
- Core idea
- Why it matters
- Scientific consensus or current evidence position
- Evidence-strength label and plain-language explanation
- Practical applications
- Limitations and uncertainty
- No more than three landmark studies
- A short explanation of what those studies showed
- References and original-paper links where available

### FR-06: Evidence display

The system must show supporting evidence grouped by type, such as meta-analyses, systematic reviews, randomized trials, and other appropriate studies. Counts must be traceable to the underlying records and must not imply that a larger count automatically means stronger evidence.

### FR-07: Completion and history

The learner must be able to mark a concept complete only after reaching the end of the concept experience or an equivalent completion action. The system must retain completion date, concept identity, and the relevant concept version.

### FR-08: Progress

The learner must be able to see concepts completed, current curriculum position, and recent learning activity. Progress must remain understandable without requiring academic or technical knowledge.

### FR-09: Research updates

The system must support a published update linked to a concept, describing what changed, which evidence caused the change, and whether the recommended interpretation changed. Minor or irrelevant new papers must not automatically notify learners.

### FR-10: Automated content verification

An unpublished concept must pass automated verification states before it becomes visible to learners. At minimum, the system must check source identity, claim-to-evidence alignment, evidence strength, limitations, landmark-study accuracy, and curriculum placement. Each result must be retained in an audit record.

### FR-11: Notifications

The system may notify a learner about a meaningful research update. V1 must not send engagement notifications designed only to increase app opens. Notification permission, frequency, and opt-out behavior must be specified before implementation.

### FR-12: Owner-only safety controls

Only the product owner may pause automated publishing or retract a published concept. Learners must never be able to alter published evidence, automated verification results, or curriculum relationships.

## 7. Content and evidence rules

- A concept is the primary learning unit; papers are supporting evidence.
- A claim must be supported by one or more cited sources.
- The writing must distinguish strong evidence, mixed evidence, limited evidence, and unknown evidence.
- Correlation must not be presented as causation without appropriate causal evidence.
- The concept must state meaningful limitations and boundary conditions.
- AI-generated text must remain unpublished until it passes the automated verification gates.
- Retracted, inaccessible, duplicated, or incorrectly identified papers must not be presented as reliable supporting evidence.
- Research sources may include OpenAlex, PubMed, Crossref, Semantic Scholar, and other appropriate open sources, subject to source-quality and licensing review.

## 8. Non-functional requirements

### Trustworthiness

Published content must be traceable to source records and versioned so that a later correction does not erase the history of what learners previously saw.

### Privacy and security

The system must collect only data needed for sign-in, learning progress, notifications, and operations. Learner progress must not be publicly visible. Internal roles must use least-privilege access.

### Performance

The daily concept and progress screens should feel responsive on a normal mobile connection. Exact response-time targets will be set after the target devices and hosting approach are selected.

### Availability and recovery

Published concepts and learner progress should survive ordinary service failures. Backup, restoration, and incident-response targets must be defined before launch.

### Accessibility

The mobile experience should support readable text, sufficient contrast, scalable text, screen readers, and controls that do not depend only on color.

### Maintainability

Content, evidence, curriculum relationships, and application behavior should be separable so that editors can update research without requiring a new mobile release.

## 9. Success measures

The following measures should be finalized with numeric targets before implementation:

- Activation: percentage of new learners who select the path and begin their first concept
- Completion: percentage of started concepts completed
- Habit: number of active learning days per learner over a defined period
- Understanding: learner-reported clarity and usefulness after a concept
- Trust: learner-reported confidence in the evidence and transparency of limitations
- Quality: percentage of published concepts passing editorial audit without a material citation or claim error
- Update quality: percentage of research updates judged meaningful and correctly explained
- Safety: number of material misinformation incidents and time to correct them

We should not optimize for raw app opens or time spent. Those numbers can increase while learning quality gets worse.

## 10. Acceptance criteria for V1 readiness

V1 is ready for a controlled release when:

- A new learner can sign in, select the only path, complete a concept, and find it in history.
- The next concept respects prerequisites and the daily five-concept limit.
- Every learner-visible concept has complete required fields, valid references, and an automated verification audit record.
- A concept can be corrected or updated without losing its version history.
- A meaningful research update can be reviewed, published, and linked to the affected concept.
- Unauthorized users cannot publish or edit evidence.
- Progress remains correct after sign-out, sign-in on another device, and ordinary service retries.
- The experience is usable with accessibility settings enabled on the supported mobile devices.
- Backup and recovery have been tested before public launch.

## 11. Decisions required before architecture

The following choices must be answered before the technical architecture is finalized:

1. Which country or countries will V1 serve first?
2. What timezone defines the daily five-concept limit?
3. What automated thresholds and policies apply when evidence is mixed?
4. What is the minimum launch curriculum size?
5. Which mobile platforms and minimum operating-system versions are required?
6. What notification behavior is acceptable to learners?
7. What retention, deletion, and account-export rules are required?
8. Which success-measure targets define a controlled-release pass?

These are intentionally visible decisions, not hidden assumptions.
