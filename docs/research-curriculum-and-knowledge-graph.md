# Research, Curriculum, and Knowledge-Graph Design

**Product:** Evidence-based daily learning app
**V1 path:** Marketing & Consumer Psychology
**Status:** Draft for review

## 1. Purpose

This document defines how the product turns scientific research into short, trustworthy lessons without becoming a paper repository, a public wiki, or an AI chatbot.

The V1 curriculum target is **115 concepts**. At one concept per day, this is roughly sixteen weeks of learning. This is ambitious but appropriate for professionals who want meaningful depth. The system must never lower its publication standard simply to meet the target; a concept stays unavailable until it passes verification.

## 2. Core decisions

| Decision | V1 rule |
| --- | --- |
| Language | English only |
| Research sources | Cite reliable open and paywalled research; link only to legal accessible versions when possible |
| Evidence priority | Meta-analyses and systematic reviews first; strong experiments next; observational studies only when appropriate |
| Mixed evidence | Teach only when the concept remains useful; state uncertainty plainly |
| New findings | Must pass the same evidence standard; novelty never outranks reliability |
| Practical examples | Include them, but separate research findings from possible application |
| Research monitoring | Check weekly; notify only for meaningful changes to a concept's conclusion or advice |
| Publication confidence | High confidence required; questionable citations, retractions, weak support, or unresolved conflict hold publication |
| Corrections | Show a visible update notice when the published interpretation changes |

## 3. Evidence policy

### What counts as strong support

The system begins with the highest appropriate level of evidence for the question being taught:

1. Meta-analyses and systematic reviews
2. Strong experimental research, including randomized studies when suitable
3. High-quality observational studies when experiments are impractical or inappropriate
4. Theory papers, expert opinions, and single studies only as context—not as proof of a broad claim

Study count alone is not a strength score. Ten weak studies do not automatically outweigh one rigorous synthesis. The system evaluates study design, relevance, population, outcome quality, agreement between studies, recency, retractions, and important limitations.

### Plain-language evidence labels

Each concept uses one of these labels:

- **Well supported:** multiple strong, relevant sources reach a broadly consistent conclusion.
- **Promising but uncertain:** useful evidence exists, but important gaps, limits, or disagreement remain.
- **Mixed evidence:** credible studies disagree or effects vary materially by setting, population, or measurement.
- **Insufficient evidence:** the available evidence cannot support a useful learner-facing conclusion; this concept is normally held from publication.

The label is an explanation of confidence, not a claim of certainty.

### Claim rules

- Every material claim must connect to one or more verified sources.
- Correlation must not be described as causation without suitable causal evidence.
- Practical application must be visibly separate from the research finding.
- Medical, therapeutic, legal, and financial claims are out of scope.
- The system must not invent a citation, a result, a sample size, or an author conclusion.
- A retracted or seriously disputed study is excluded from supporting evidence and can trigger a review of affected concepts.

## 4. AI-operated research pipeline

The product is automated, but automation is a sequence of small checks rather than one model deciding everything. This gives us better traceability and makes failures easier to find and correct.

```mermaid
flowchart LR
  A[Weekly source collection] --> B[Normalize records]
  B --> C[Remove duplicates and bad records]
  C --> D[Classify study type and relevance]
  D --> E[Attach evidence to a concept]
  E --> F[Assess evidence and limitations]
  F --> G[Draft bite-sized concept]
  G --> H[Validate claims, citations, and curriculum fit]
  H -- Pass --> I[Publish a version]
  H -- Hold --> J[Retry, defer, or reject]
  I --> K[Monitor for meaningful changes]
  K --> A
```

### Step 1: Collect source records

The system pulls metadata and legally available research links from sources such as OpenAlex, PubMed, Crossref, and Semantic Scholar. It stores the source of every record, retrieval date, identifiers, title, authors, abstract where available, publication date, and access link.

### Step 2: Normalize and deduplicate

The same paper often appears in several databases. The system matches stable identifiers first—such as DOI or PubMed ID—and then uses title, author, and date checks when an identifier is missing. It rejects incomplete or suspicious records from the automated publishing path.

### Step 3: Classify and filter

The system decides whether a record is relevant to Marketing & Consumer Psychology and identifies its study type. It separates reviews, experiments, observational research, commentary, corrections, retractions, and unrelated work. A source without enough information to classify safely is held back.

### Step 4: Build an evidence set

The system attaches relevant research to an existing concept or proposes a new concept. It groups evidence around a specific, learner-useful claim rather than merely matching keywords. A concept must remain narrow enough to teach in five to eight minutes.

### Step 5: Assess evidence

The system evaluates the evidence set using the hierarchy above and records:

- What conclusion is supported
- How confident the system is and why
- Important limitations, conflicting results, and boundary conditions
- The landmark studies most useful for a learner to inspect

### Step 6: Draft the lesson

The AI writes the concept in plain English. It creates separate sections for the research finding and practical application so that a marketing example is never presented as if it were a scientifically proven guarantee.

### Step 7: Verify before publishing

Before publication, separate verification checks must confirm that:

- cited records exist and match the stated paper;
- claims do not exceed what the sources support;
- evidence labels match the recorded assessment;
- limitations and uncertainty appear when required;
- landmark-study descriptions are accurate;
- the concept has valid prerequisite placement;
- links are legal and appropriate to show to users.

Failure at any required check holds the concept. The system can retry with additional source retrieval or reject it; it cannot silently publish an unverified lesson.

### Step 8: Monitor and update

The system repeats source checks weekly. It creates an update only when new evidence changes a concept's conclusion, confidence label, practical implication, or a material source correction occurs. A new study that does not materially change the evidence position does not create a learner notification.

## 5. Curriculum design

The curriculum begins with how people notice, remember, judge, and choose. It then moves to the professional applications of those mechanisms: persuasion, brands, advertising, experience design, and measurement. This order lets learners understand *why* a practice may work before learning *how* to use it.

| Stage | Focus | Concepts |
| --- | --- | ---: |
| 1 | Evidence literacy and causal thinking for professionals | 5 |
| 2 | Attention, perception, memory, and learning | 14 |
| 3 | Judgment, decision-making, and choice architecture | 16 |
| 4 | Motivation, persuasion, and social influence | 16 |
| 5 | Consumer identity, context, and segmentation | 12 |
| 6 | Branding, value, and pricing | 15 |
| 7 | Advertising, creative effectiveness, and messaging | 15 |
| 8 | Customer experience, retention, and growth | 13 |
| 9 | Measurement, experimentation, and responsible practice | 9 |
|  | **Total** | **115** |

The app does not show learners this full map or a future-topic list. It uses the structure internally to select the next appropriate concept. The detailed 115-concept catalogue is a later content-design artifact; it should be created only after the knowledge graph and publication rules are approved.

## 6. Knowledge graph

A knowledge graph is a structured map of how learning concepts, evidence, and prerequisites connect. It stops the curriculum from becoming a loose list of articles.

### Main records

| Record | Meaning |
| --- | --- |
| Learning path | Marketing & Consumer Psychology |
| Curriculum stage | One of the nine ordered areas above |
| Concept | A single teachable idea, such as a specific decision-making principle |
| Prerequisite link | A rule that one concept must be completed before another is recommended |
| Evidence source | A verified paper, review, correction, or retraction record |
| Evidence assessment | The recorded strength, limitations, and conclusion for a concept's evidence set |
| Concept version | The exact learner-facing lesson published at a point in time |
| Research update | A meaningful change linked to a concept version and evidence assessment |
| Verification audit | The automated checks performed before a version was published |

### Required relationships

```mermaid
flowchart TD
  P[Learning path] --> S[Curriculum stage]
  S --> C[Concept]
  C -->|requires| R[Prerequisite concept]
  C -->|supported or limited by| E[Evidence source]
  C --> A[Evidence assessment]
  A --> V[Published concept version]
  V --> U[Research update]
  V --> Q[Verification audit]
```

Every learner-facing lesson must connect to an evidence assessment, a version, and a verification audit. That traceability is what lets us explain an update later rather than replacing content without a record.

## 7. Publication and correction states

| State | Meaning |
| --- | --- |
| Draft | The system has proposed a concept or revision. |
| Collecting evidence | Sources are being found, normalized, and assessed. |
| Held | A required check failed, evidence is unresolved, or confidence is too low. |
| Ready to publish | All required automated checks passed. |
| Published | Learners can see this concept version. |
| Updated | A newer version changed the evidence position or learner guidance. |
| Retracted | The concept is removed from normal learning and replaced with a clear correction notice. |

The product owner can pause automated publishing or retract a concept in an emergency. This is a narrow safety control, not an editorial workflow.

## 8. Risks and safeguards

| Risk | Safeguard |
| --- | --- |
| AI invents a claim or citation | Verify source identifiers and claim-to-source alignment before publishing. |
| A new paper creates false excitement | Require meaningful change to the complete evidence assessment, not one paper. |
| Too much content overwhelms learners | Show only the current concept and a single continue action. |
| 115 concepts lower quality | Hold or delay concepts that do not pass verification; do not weaken gates to fill the catalogue. |
| A research correction is missed | Run scheduled source checks and keep source, version, and audit history. |
| Practical advice overstates evidence | Separate research finding from application and state limitations. |

## 9. Next design input

The next documentation step will turn this logic into a database schema, backend architecture, APIs, mobile architecture, and a minimal owner safety-control surface. Before that, this design needs your approval.
