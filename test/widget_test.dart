import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:probit/main.dart';

Concept _createMockConcept({
  List<String> whatResearchFound = const [
    'Default options increased selection rates across 58 trials.',
  ],
  List<String> limitations = const [
    'Effects diminished when choices involved high financial stakes.',
  ],
}) {
  return Concept(
    id: 'test-default-options',
    title: 'Default options shape choices',
    introSentence: 'When given a default choice, most people stick with it.',
    summary:
        'When given a default choice, most people stick with it. Behavioral scientists study why people frequently accept preselected settings in digital environments, consumer contracts, and organizational workflows. Across dozens of empirical experiments, researchers find that default options significantly increase adoption rates because they conserve mental effort and carry an implied endorsement from the choice architect. Cognitive structure (how knowledge is organized in the mind) plays an essential role in how novices evaluate complex trade-offs when facing decision fatigue. When individuals lack domain familiarity, thinking through all available options requires substantial cognitive effort, making standard alternatives far more appealing. System designers can use this insight to set responsible standards that support long-term consumer welfare without restricting user autonomy. However, defaults must never replace informed consent or clear transparency. In critical financial and medical decisions, individuals frequently override preselected options when high personal stakes or distinct personal preferences are present. Understanding these dynamics helps professionals distinguish between simple inertia and deliberate user choice across varied operational contexts.',
    evidenceSummary: 'Meta-analysis of 58 studies and 73,675 participants.',
    evidenceLevel: 'Meta-analysis',
    whatResearchFound: whatResearchFound,
    whyItMatters: 'Defaults conserve mental effort and serve as implied endorsements.',
    application: 'Audit default options across client touchpoints.',
    limitations: limitations,
    takeaway: 'Defaults are decisions made in advance for your audience.',
    reviewedOn: '2026-09-08',
    sources: const [
      ConceptSource(
        title: 'Jachimowicz et al. (2019)',
        url: 'https://doi.org/10.1017/bpp.2018.43',
      ),
    ],
  );
}

void main() {
  testWidgets('shows the Probit sign-in page', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: SignInPage()));

    expect(find.text('Probit'), findsOneWidget);
    expect(find.text('Continue with Google'), findsOneWidget);
  });

  testWidgets('confirms manual completion button is removed and calm indicator is present', (tester) async {
    final concept = _createMockConcept();

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: false,
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Verify manual button is removed
    expect(find.text('Mark concept complete'), findsNothing);
    expect(find.widgetWithText(FilledButton, 'Mark concept complete'), findsNothing);

    // Verify initial calm indicator
    expect(find.text("Read to the end to complete today's lesson."), findsOneWidget);
  });

  testWidgets('mobile layout: does not auto-complete initially; auto-completes on scroll to bottom', (tester) async {
    // Set a compact mobile viewport (375 x 350) so content overflows and strictly requires scrolling
    tester.view.physicalSize = const Size(375, 350);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    final concept = _createMockConcept();
    var completedCallbackTriggered = false;

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: false,
          onCompleted: () {
            completedCallbackTriggered = true;
          },
        ),
      ),
    );
    await tester.pumpAndSettle();

    // 1. Initial layout check: Must not complete immediately before user scrolls
    expect(completedCallbackTriggered, isFalse);
    // 2. Scroll down towards the end of the lesson
    for (var i = 0; i < 4; i++) {
      await tester.fling(find.byType(SingleChildScrollView), const Offset(0, -800), 2000);
      await tester.pumpAndSettle();
    }

    // 3. Reaching the end triggers completion
    expect(completedCallbackTriggered, isTrue);
    expect(find.text("Today's lesson completed."), findsOneWidget);
  });

  testWidgets('desktop layout: does not complete immediately; auto-completes after reading duration', (tester) async {
    // Set a very tall widescreen desktop viewport (1920 x 3000) where content fits without scrolling
    tester.view.physicalSize = const Size(1920, 3000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    final concept = _createMockConcept();
    var completedCallbackTriggered = false;

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: false,
          onCompleted: () {
            completedCallbackTriggered = true;
          },
        ),
      ),
    );
    await tester.pump();

    // 1. Verify it does NOT complete immediately on initial layout
    expect(completedCallbackTriggered, isFalse);
    expect(find.text("Read to the end to complete today's lesson."), findsOneWidget);

    // 2. Advance time partially (2 seconds) - should still not be completed
    await tester.pump(const Duration(seconds: 2));
    expect(completedCallbackTriggered, isFalse);

    // 3. Advance time past the 5-second reading threshold
    await tester.pump(const Duration(seconds: 4));
    await tester.pumpAndSettle();

    // 4. Now completed
    expect(completedCallbackTriggered, isTrue);
    expect(find.text("Today's lesson completed."), findsOneWidget);
  });

  testWidgets('progress persistence: already completed concept displays completed state and does not re-trigger', (tester) async {
    final concept = _createMockConcept();
    var completedCallbackTriggered = false;

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: true,
          onCompleted: () {
            completedCallbackTriggered = true;
          },
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Displays completed state immediately
    expect(find.text("Today's lesson completed."), findsOneWidget);
    expect(find.text("Read to the end to complete today's lesson."), findsNothing);
    expect(completedCallbackTriggered, isFalse);
  });

  group('Academic term clarification fallback', () {
    test('preserves existing parenthetical explanation in stored content', () {
      const text =
          'Discriminant validity (evidence that two concepts are genuinely different) was established.';
      expect(formatSimpleEnglishSummary(text), equals(text));
    });

    test('adds plain-English clarification in parentheses on first occurrence for bare term', () {
      const text = 'The researchers evaluated discriminant validity across three product categories.';
      final result = formatSimpleEnglishSummary(text);
      expect(
        result,
        equals(
          'The researchers evaluated discriminant validity (evidence that two concepts are genuinely different) across three product categories.',
        ),
      );
    });

    test('does not duplicate parenthetical clarification on repeated terms', () {
      const text =
          'Discriminant validity was checked first. Later, discriminant validity was confirmed again.';
      final result = formatSimpleEnglishSummary(text);
      final count = 'evidence that two concepts are genuinely different'
          .allMatches(result)
          .length;
      expect(count, equals(1));
    });

    test('leaves unrelated content completely untouched', () {
      const text = 'Simple and clear pricing structures increase consumer confidence.';
      expect(formatSimpleEnglishSummary(text), equals(text));
    });
  });

  testWidgets('displays intellectually separate sections with distinct labels', (tester) async {
    final concept = _createMockConcept();

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: false,
        ),
      ),
    );
    await tester.pumpAndSettle();

    // 1. Concept hero card (label, title, intro sentence only)
    expect(find.text('Today’s paper summary'), findsOneWidget);
    expect(find.text('Default options shape choices'), findsOneWidget);
    expect(
      find.text('When given a default choice, most people stick with it.'),
      findsOneWidget,
    );

    // 2. Summary section (separate card immediately below hero card)
    expect(find.text('Summary'), findsOneWidget);
    expect(
      find.textContaining(
        'Cognitive structure (how knowledge is organized in the mind)',
      ),
      findsOneWidget,
    );

    // 3. What research found (Empirical findings)
    expect(find.text('What research found'), findsOneWidget);
    expect(find.text('Empirical findings (what the study observed)'), findsOneWidget);
    expect(
      find.text('Default options increased selection rates across 58 trials.'),
      findsOneWidget,
    );

    // 3. Why it matters (Conceptual interpretation)
    expect(find.text('Why it matters'), findsOneWidget);
    expect(
      find.text('Conceptual interpretation (significance of the findings)'),
      findsOneWidget,
    );
    expect(
      find.text('Defaults conserve mental effort and serve as implied endorsements.'),
      findsOneWidget,
    );

    // 4. How you might apply it (Professional recommendation)
    expect(find.text('How you might apply it'), findsOneWidget);
    expect(
      find.text('Professional recommendation (practical guidance)'),
      findsOneWidget,
    );
    expect(
      find.text('Audit default options across client touchpoints.'),
      findsOneWidget,
    );

    // 5. Limitations and uncertainty (Scientific boundary conditions)
    expect(find.text('Limitations and uncertainty'), findsOneWidget);
    expect(
      find.text('Boundary conditions (where these findings may not apply)'),
      findsOneWidget,
    );
    expect(
      find.text('Effects diminished when choices involved high financial stakes.'),
      findsOneWidget,
    );

    // 6. Expandable sources tile
    expect(find.text('Sources and review details'), findsOneWidget);

    // 7. What you should remember (Takeaway)
    expect(find.text('What you should remember'), findsOneWidget);
    expect(
      find.text('Defaults are decisions made in advance for your audience.'),
      findsOneWidget,
    );
  });

  testWidgets('handles missing whatResearchFound without deriving from evidenceSummary', (tester) async {
    final concept = _createMockConcept(whatResearchFound: const []);

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: false,
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Section remains with clear fallback, without deriving from evidenceSummary
    expect(find.text('What research found'), findsOneWidget);
    expect(
      find.text('Detailed findings are not available for this lesson.'),
      findsOneWidget,
    );
    // Evidence summary is NOT shown in findings
    expect(
      find.text('Default options increased selection rates across 58 trials.'),
      findsNothing,
    );
  });

  testWidgets('sources and review details expand to display evidence scope and publication links', (tester) async {
    final concept = _createMockConcept();

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: false,
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Initially collapsed
    expect(find.text('Evidence scope'), findsNothing);

    // Scroll expansion tile into view and tap to expand
    await tester.ensureVisible(find.text('Sources and review details'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Sources and review details'));
    await tester.pumpAndSettle();

    // Now expanded details are visible
    expect(find.text('Evidence scope'), findsOneWidget);
    expect(
      find.text('Meta-analysis of 58 studies and 73,675 participants.'),
      findsOneWidget,
    );
    expect(find.text('Reviewed on: 2026-09-08'), findsOneWidget);
    expect(find.text('Jachimowicz et al. (2019)'), findsOneWidget);
  });

  testWidgets('hero card displays only label, title, and intro sentence; summary card displays full text', (tester) async {
    final concept = _createMockConcept();

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: false,
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Verify hero card container
    final heroCardFinder = find.ancestor(
      of: find.text('Today’s paper summary'),
      matching: find.byType(Card),
    );
    expect(heroCardFinder, findsOneWidget);

    // Hero card contains title and intro sentence
    expect(
      find.descendant(
        of: heroCardFinder,
        matching: find.text('Default options shape choices'),
      ),
      findsOneWidget,
    );
    expect(
      find.descendant(
        of: heroCardFinder,
        matching: find.text('When given a default choice, most people stick with it.'),
      ),
      findsOneWidget,
    );
    // Hero card does NOT contain full summary body or "Summary" header
    expect(
      find.descendant(of: heroCardFinder, matching: find.text('Summary')),
      findsNothing,
    );
    expect(
      find.descendant(
        of: heroCardFinder,
        matching: find.textContaining('Behavioral scientists study why people frequently accept'),
      ),
      findsNothing,
    );

    // Verify separate summary card
    final summaryHeaderFinder = find.text('Summary');
    expect(summaryHeaderFinder, findsOneWidget);
    final summaryCardFinder = find.ancestor(
      of: summaryHeaderFinder,
      matching: find.byType(Card),
    );
    expect(summaryCardFinder, findsOneWidget);
    expect(summaryCardFinder, isNot(heroCardFinder));
    expect(
      find.descendant(
        of: summaryCardFinder,
        matching: find.textContaining('Cognitive structure (how knowledge is organized in the mind)'),
      ),
      findsOneWidget,
    );
  });

  test('Concept.sanitizeIntroSentence enforces <= 25 words and falls back safely from full summary', () {
    const fullSummary =
        'When given a default choice, most people stick with it. Behavioral scientists study why people '
        'frequently accept preselected settings in digital environments, consumer contracts, and organizational workflows. '
        'Across dozens of empirical experiments, researchers find that default options significantly increase adoption rates.';

    // Valid short hook sentence (<= 25 words) remains intact
    expect(
      Concept.sanitizeIntroSentence(
        'When given a default choice, most people stick with it.',
        fullSummary,
      ),
      equals('When given a default choice, most people stick with it.'),
    );

    // Identical to full summary is sanitized to first sentence (<= 25 words)
    final sanitizedFromFull = Concept.sanitizeIntroSentence(fullSummary, fullSummary);
    expect(sanitizedFromFull, equals('When given a default choice, most people stick with it.'));
    expect(sanitizedFromFull.split(RegExp(r'\s+')).length, lessThanOrEqualTo(25));

    // Overly long intro sentence (> 25 words) is sanitized to first sentence of summary
    const overlyLongIntro =
        'This is an exceptionally long introduction sentence that rambles on and on with way too many words '
        'to ever be considered an acceptable hook for the hero card at all.';
    final sanitizedFromLong = Concept.sanitizeIntroSentence(overlyLongIntro, fullSummary);
    expect(sanitizedFromLong, equals('When given a default choice, most people stick with it.'));
    expect(sanitizedFromLong.split(RegExp(r'\s+')).length, lessThanOrEqualTo(25));

    // If first sentence is also > 25 words, caps at 24 words with a period
    const summaryWithLongFirstSentence =
        'Behavioral scientists studying consumer decision making across digital and traditional retail environments discovered that preselected default options dramatically shape choices regardless of financial incentives.';
    final capped = Concept.sanitizeIntroSentence(summaryWithLongFirstSentence, summaryWithLongFirstSentence);
    expect(capped.split(RegExp(r'\s+')).length, lessThanOrEqualTo(25));
    expect(capped.endsWith('.'), isTrue);
  });

  testWidgets('hero card never displays full summary even if introSentence in model was populated with full summary', (tester) async {
    const fullSummary =
        'When given a default choice, most people stick with it. Behavioral scientists study why people '
        'frequently accept preselected settings in digital environments, consumer contracts, and organizational workflows. '
        'Across dozens of empirical experiments, researchers find that default options significantly increase adoption rates '
        'because they conserve mental effort and carry an implied endorsement from the choice architect. Cognitive structure '
        '(how knowledge is organized in the mind) plays an essential role in how novices evaluate complex trade-offs when '
        'facing decision fatigue. When individuals lack domain familiarity, thinking through all available options requires '
        'substantial cognitive effort, making standard alternatives far more appealing. System designers can use this insight '
        'to set responsible standards that support long-term consumer welfare without restricting user autonomy. However, '
        'defaults must never replace informed consent or clear transparency. In critical financial and medical decisions, '
        'individuals frequently override preselected options when high personal stakes or distinct personal preferences are '
        'present. Understanding these dynamics helps professionals distinguish between simple inertia and deliberate user '
        'choice across varied operational contexts.';

    // Construct a concept where introSentence contains the full 187-word summary
    final corruptedConcept = Concept(
      id: 'corrupted-intro-concept',
      title: 'Default options shape choices',
      introSentence: fullSummary,
      summary: fullSummary,
      evidenceSummary: 'Meta-analysis of 58 studies and 73,675 participants.',
      evidenceLevel: 'Meta-analysis',
      whatResearchFound: const ['Default options increased selection rates across 58 trials.'],
      whyItMatters: 'Defaults conserve mental effort and serve as implied endorsements.',
      application: 'Audit default options across client touchpoints.',
      limitations: const ['Effects diminished when choices involved high financial stakes.'],
      takeaway: 'Defaults are decisions made in advance for your audience.',
      reviewedOn: '2026-09-08',
      sources: const [
        ConceptSource(
          title: 'Jachimowicz et al. (2019)',
          url: 'https://doi.org/10.1017/bpp.2018.43',
        ),
      ],
    );

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: corruptedConcept,
          initialCompleted: false,
        ),
      ),
    );
    await tester.pumpAndSettle();

    final heroCardFinder = find.ancestor(
      of: find.text('Today’s paper summary'),
      matching: find.byType(Card),
    );
    expect(heroCardFinder, findsOneWidget);

    // Hero card must only display the sanitized hook sentence (<= 25 words)
    expect(
      find.descendant(
        of: heroCardFinder,
        matching: find.text('When given a default choice, most people stick with it.'),
      ),
      findsOneWidget,
    );

    // Hero card must NOT display the full summary or subsequent sentences
    expect(
      find.descendant(
        of: heroCardFinder,
        matching: find.textContaining('Behavioral scientists study why people frequently accept'),
      ),
      findsNothing,
    );
    expect(
      find.descendant(
        of: heroCardFinder,
        matching: find.text(fullSummary),
      ),
      findsNothing,
    );

    // Separate summary card still displays the complete summary
    final summaryCardFinder = find.ancestor(
      of: find.text('Summary'),
      matching: find.byType(Card),
    );
    expect(summaryCardFinder, findsOneWidget);
    expect(
      find.descendant(
        of: summaryCardFinder,
        matching: find.textContaining('Behavioral scientists study why people frequently accept'),
      ),
      findsOneWidget,
    );
  });

  testWidgets('profile menu displays user name, progress, completed count, and level badge', (tester) async {
    final concept = _createMockConcept();

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: true,
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Tap profile button in AppBar
    await tester.tap(find.byTooltip('Profile and progress'));
    await tester.pumpAndSettle();

    // Verify profile sheet header
    expect(find.text('Learner'), findsOneWidget);
    expect(find.text('No email available'), findsOneWidget);

    // Verify level badge
    expect(find.textContaining('Level 1: Novice Observer'), findsOneWidget);
    expect(find.text('Level 1'), findsOneWidget);
    expect(find.text('0 of 1 papers to Level 2'), findsOneWidget);

    // Verify progress rows
    expect(find.text("Today's status"), findsOneWidget);
    expect(find.text('Complete'), findsOneWidget);
    expect(find.text('0 papers'), findsOneWidget);
    expect(find.text('Current level'), findsOneWidget);
    expect(find.text('Level 1 (Novice Observer)'), findsOneWidget);
    expect(find.text('Sign out'), findsOneWidget);
  });

  testWidgets('See how this applies button opens modal with safe fallback when professionalApplications is empty', (tester) async {
    final concept = _createMockConcept();

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: false,
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Verify button exists
    final buttonFinder = find.widgetWithText(FilledButton, 'See how this applies');
    expect(buttonFinder, findsOneWidget);

    // Scroll button into view if needed and tap
    await tester.ensureVisible(buttonFinder);
    await tester.pumpAndSettle();
    await tester.tap(buttonFinder);
    await tester.pumpAndSettle();

    // Verify application modal title
    expect(find.text('How this applies'), findsOneWidget);

    // Verify epistemic disclaimer
    expect(
      find.textContaining('Practical translations across disciplines: These scenarios illustrate how the study’s core behavioural principles can be applied in practice.'),
      findsOneWidget,
    );

    // Verify author recommendations from concept.application
    expect(find.text('Author recommendations for practice'), findsOneWidget);
    expect(
      find.descendant(
        of: find.byType(DraggableScrollableSheet),
        matching: find.text('Audit default options across client touchpoints.'),
      ),
      findsOneWidget,
    );

    // Verify safe fallback message because professionalApplications is empty
    expect(find.text('Profession-specific breakdown'), findsOneWidget);
    expect(find.text('Verified guidance pending'), findsOneWidget);
    expect(
      find.text('Detailed profession-specific application breakdowns are not yet verified for this paper. Refer to the verified practical guidance above.'),
      findsOneWidget,
    );
  });

  testWidgets('See how this applies button displays verified profession cards when professionalApplications is present', (tester) async {
    final concept = Concept(
      id: 'test-with-prof-apps',
      title: 'Default options shape choices',
      introSentence: 'When given a default choice, most people stick with it.',
      summary:
          'When given a default choice, most people stick with it. Behavioral scientists study why people frequently accept preselected settings in digital environments, consumer contracts, and organizational workflows. Across dozens of empirical experiments, researchers find that default options significantly increase adoption rates because they conserve mental effort and carry an implied endorsement from the choice architect. Cognitive structure (how knowledge is organized in the mind) plays an essential role in how novices evaluate complex trade-offs when facing decision fatigue. When individuals lack domain familiarity, thinking through all available options requires substantial cognitive effort, making standard alternatives far more appealing. System designers can use this insight to set responsible standards that support long-term consumer welfare without restricting user autonomy. However, defaults must never replace informed consent or clear transparency. In critical financial and medical decisions, individuals frequently override preselected options when high personal stakes or distinct personal preferences are present. Understanding these dynamics helps professionals distinguish between simple inertia and deliberate user choice across varied operational contexts.',
      evidenceSummary: 'Meta-analysis of 58 studies and 73,675 participants.',
      evidenceLevel: 'Meta-analysis',
      whatResearchFound: const ['Default options increased selection rates across 58 trials.'],
      whyItMatters: 'Defaults conserve mental effort and serve as implied endorsements.',
      application: 'Audit default options across client touchpoints.',
      limitations: const ['Effects diminished when choices involved high financial stakes.'],
      takeaway: 'Defaults are decisions made in advance for your audience.',
      reviewedOn: '2026-09-08',
      sources: const [
        ConceptSource(
          title: 'Jachimowicz et al. (2019)',
          url: 'https://doi.org/10.1017/bpp.2018.43',
        ),
      ],
      professionalApplications: const {
        'marketing': 'Audit digital opt-in flows to ensure defaults respect user interest.',
        'product_design': 'Structure onboarding choices so the safest setting is preselected.',
        'medicine': 'Require active confirmation for critical organ donation preferences.',
      },
    );

    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: false,
        ),
      ),
    );
    await tester.pumpAndSettle();

    final buttonFinder = find.widgetWithText(FilledButton, 'See how this applies');
    await tester.ensureVisible(buttonFinder);
    await tester.pumpAndSettle();
    await tester.tap(buttonFinder);
    await tester.pumpAndSettle();

    // Verify verified profession cards are displayed
    expect(find.text('Marketing & Communications'), findsOneWidget);
    expect(
      find.text('Audit digital opt-in flows to ensure defaults respect user interest.'),
      findsOneWidget,
    );
    expect(find.text('Product Design & UX'), findsOneWidget);
    expect(
      find.text('Structure onboarding choices so the safest setting is preselected.'),
      findsOneWidget,
    );
    expect(find.text('Healthcare & Clinical Practice'), findsOneWidget);
    expect(
      find.text('Require active confirmation for critical organ donation preferences.'),
      findsOneWidget,
    );

    // Fallback message must NOT be displayed
    expect(find.text('Verified guidance pending'), findsNothing);
  });

  testWidgets('responsive layout: renders cleanly on both mobile and desktop viewports', (tester) async {
    final concept = _createMockConcept();

    // 1. Mobile viewport (375 x 667)
    tester.view.physicalSize = const Size(375, 667);
    tester.view.devicePixelRatio = 1.0;
    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: false,
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Today’s paper summary'), findsOneWidget);
    expect(find.text('Summary'), findsOneWidget);

    // 2. Desktop viewport (1200 x 800)
    tester.view.physicalSize = const Size(1200, 800);
    await tester.pumpWidget(
      MaterialApp(
        home: TodayPage(
          user: null,
          initialConcept: concept,
          initialCompleted: false,
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Today’s paper summary'), findsOneWidget);
    expect(find.text('Summary'), findsOneWidget);

    // Reset
    tester.view.resetPhysicalSize();
  });

  group('Personalization and Onboarding Tests', () {
    test('UserProfile: model serialization and sector/tier inference', () {
      final p1 = UserProfile(
        designation: 'UX Designer',
        sectorOrRole: 'Technology / B2B SaaS',
        ageRange: '25–34',
        experienceLevel: 'Associate / Junior (1–3 years)',
      );
      expect(p1.sectorCategory, 'technology');
      expect(p1.experienceTier, 'junior');

      final map = p1.toMap();
      final p1Roundtrip = UserProfile.fromMap(map);
      expect(p1Roundtrip.designation, 'UX Designer');
      expect(p1Roundtrip.sectorOrRole, 'Technology / B2B SaaS');
      expect(p1Roundtrip.sectorCategory, 'technology');
      expect(p1Roundtrip.ageRange, '25–34');
      expect(p1Roundtrip.experienceLevel, 'Associate / Junior (1–3 years)');
      expect(p1Roundtrip.experienceTier, 'junior');

      // Check other inferences
      final p2 = UserProfile(
        designation: 'Brand Director',
        sectorOrRole: 'Consumer Goods & FMCG',
        ageRange: '45–54',
        experienceLevel: 'Executive / Director / Veteran (12+ years)',
      );
      expect(p2.sectorCategory, 'fmcg');
      expect(p2.experienceTier, 'executive');

      final p3 = UserProfile(
        designation: 'Research Fellow',
        sectorOrRole: 'Higher Education & Academic Research',
        ageRange: '20–24',
        experienceLevel: 'Student / Early Explorer (0–1 years)',
      );
      expect(p3.sectorCategory, 'academic');
      expect(p3.experienceTier, 'beginner');
    });

    test('formatSimpleEnglishSummary: tailors vocabulary scaffolding based on experienceTier', () {
      const summaryWithGlossing =
          'When given a default choice, most people stick with it. Cognitive structure (how knowledge is organized in the mind) plays an essential role.';

      // For beginners and juniors: parenthetical definitions (glossing) are retained
      final beginnerSummary = formatSimpleEnglishSummary(summaryWithGlossing, 'beginner');
      expect(beginnerSummary, contains('(how knowledge is organized in the mind)'));

      final juniorSummary = formatSimpleEnglishSummary(summaryWithGlossing, 'junior');
      expect(juniorSummary, contains('(how knowledge is organized in the mind)'));

      // For senior and executive: technical terms are streamlined without introductory glossing
      final seniorSummary = formatSimpleEnglishSummary(summaryWithGlossing, 'senior');
      expect(seniorSummary, isNot(contains('(how knowledge is organized in the mind)')));
      expect(seniorSummary, contains('Cognitive structure plays an essential role.'));

      final execSummary = formatSimpleEnglishSummary(summaryWithGlossing, 'executive');
      expect(execSummary, isNot(contains('(how knowledge is organized in the mind)')));
    });

    testWidgets('OnboardingPage: mandatory first-time enforcement (no skip, submit disabled until complete)', (tester) async {
      UserProfile? savedProfile;

      await tester.pumpWidget(
        MaterialApp(
          home: OnboardingPage(
            user: null,
            isFirstTime: true,
            onSaved: (p) => savedProfile = p,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Verify header and guidance
      expect(find.text('Personalize Your Daily Research Paper'), findsOneWidget);
      expect(find.text('Complete Onboarding & Enter Probit'), findsOneWidget);

      // Verify NO Skip button
      expect(find.textContaining('Skip'), findsNothing);

      // Verify submit button is disabled initially
      final submitButtonFinder = find.widgetWithText(FilledButton, 'Complete Onboarding & Enter Probit');
      expect(tester.widget<FilledButton>(submitButtonFinder).onPressed, isNull);

      // Fill in designation
      await tester.enterText(find.byType(TextFormField), 'Growth Strategist');
      await tester.pumpAndSettle();
      expect(tester.widget<FilledButton>(submitButtonFinder).onPressed, isNull);

      // Select sector from Dropdown
      await tester.tap(find.byType(DropdownButtonFormField<String>));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Technology / B2B SaaS').last);
      await tester.pumpAndSettle();
      expect(tester.widget<FilledButton>(submitButtonFinder).onPressed, isNull);

      // Select age range ChoiceChip
      await tester.tap(find.widgetWithText(ChoiceChip, '25–34'));
      await tester.pumpAndSettle();
      expect(tester.widget<FilledButton>(submitButtonFinder).onPressed, isNull);

      // Select experience level
      await tester.tap(find.text('Mid-level Practitioner (3–7 years)'));
      await tester.pumpAndSettle();

      // Submit button must now be enabled
      expect(tester.widget<FilledButton>(submitButtonFinder).onPressed, isNotNull);

      // Tap submit and verify callback received the profile
      await tester.tap(submitButtonFinder);
      await tester.pumpAndSettle();

      expect(savedProfile, isNotNull);
      expect(savedProfile!.designation, 'Growth Strategist');
      expect(savedProfile!.sectorOrRole, 'Technology / B2B SaaS');
      expect(savedProfile!.sectorCategory, 'technology');
      expect(savedProfile!.ageRange, '25–34');
      expect(savedProfile!.experienceLevel, 'Mid-level Practitioner (3–7 years)');
      expect(savedProfile!.experienceTier, 'intermediate');
    });

    testWidgets('OnboardingPage: allows editing from profile menu (cancel button present, initial values loaded)', (tester) async {
      final existingProfile = UserProfile(
        designation: 'Product Marketing Manager',
        sectorOrRole: 'Agency, Advertising & Media',
        ageRange: '35–44',
        experienceLevel: 'Senior / Lead (7–12 years)',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: OnboardingPage(
              user: null,
              isFirstTime: false,
              initialProfile: existingProfile,
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Update Personalization Profile'), findsOneWidget);
      expect(find.text('Cancel'), findsOneWidget);
      expect(find.text('Save Profile Changes'), findsOneWidget);
      expect(find.text('Product Marketing Manager'), findsOneWidget);
    });

    testWidgets('TodayPage: renders personalized methodology primer for junior tier, hides for senior tier', (tester) async {
      final concept = _createMockConcept();

      // 1. Beginner profile: Methodology Primer is displayed
      final juniorProfile = UserProfile(
        designation: 'Junior Marketer',
        sectorOrRole: 'Consumer Goods & FMCG',
        ageRange: '20–24',
        experienceLevel: 'Associate / Junior (1–3 years)',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: TodayPage(
            key: const Key('junior-today'),
            user: null,
            initialConcept: concept,
            initialCompleted: false,
            initialProfile: juniorProfile,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Methodology Primer for Learners'), findsOneWidget);
      expect(find.text('Role Perspective: Junior Marketer'), findsOneWidget);

      // 2. Senior profile: Methodology Primer is omitted to keep presentation concise
      final seniorProfile = UserProfile(
        designation: 'VP of Marketing',
        sectorOrRole: 'Consumer Goods & FMCG',
        ageRange: '45–54',
        experienceLevel: 'Executive / Director / Veteran (12+ years)',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: TodayPage(
            key: const Key('senior-today'),
            user: null,
            initialConcept: concept,
            initialCompleted: false,
            initialProfile: seniorProfile,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Methodology Primer for Learners'), findsNothing);
      expect(find.text('Role Perspective: VP of Marketing'), findsOneWidget);
    });

    testWidgets('TodayPage: pins matching profession card with recommendation badge in See how this applies modal', (tester) async {
      final concept = Concept(
        id: 'test-personalization-guidance',
        title: 'Default options shape choices',
        introSentence: 'When given a default choice, most people stick with it.',
        summary: 'Defaults conserve mental effort and serve as implied endorsements.',
        evidenceSummary: 'Meta-analysis of 58 studies and 73,675 participants.',
        evidenceLevel: 'Meta-analysis',
        whatResearchFound: const ['Default options increased selection rates.'],
        whyItMatters: 'Defaults conserve mental effort.',
        application: 'Audit default options across touchpoints.',
        limitations: const ['Effects diminished when stakes are high.'],
        takeaway: 'Defaults are decisions made in advance.',
        reviewedOn: '2026-09-08',
        sources: const [
          ConceptSource(
            title: 'Jachimowicz et al. (2019)',
            url: 'https://doi.org/10.1017/bpp.2018.43',
          ),
        ],
        professionalApplications: const {
          'marketing': 'Audit digital opt-in flows to ensure defaults respect user interest.',
          'product_design': 'Structure onboarding choices so the safest setting is preselected.',
          'medicine': 'Require active confirmation for critical organ donation preferences.',
        },
      );

      final techProfile = UserProfile(
        designation: 'Lead UI/UX Architect',
        sectorOrRole: 'Technology / B2B SaaS',
        ageRange: '25–34',
        experienceLevel: 'Senior / Lead (7–12 years)',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: TodayPage(
            user: null,
            initialConcept: concept,
            initialCompleted: false,
            initialProfile: techProfile,
          ),
        ),
      );
      await tester.pumpAndSettle();

      final buttonFinder = find.widgetWithText(FilledButton, 'See how this applies');
      await tester.ensureVisible(buttonFinder);
      await tester.pumpAndSettle();
      await tester.tap(buttonFinder);
      await tester.pumpAndSettle();

      // Product Design & UX is recommended for Technology sector
      expect(find.text('Recommended for your sector (Technology / B2B SaaS)'), findsOneWidget);
      expect(find.text('Product Design & UX'), findsOneWidget);
    });
  });

  group('Cache Invalidation & Onboarding Fresh Load Regression Tests', () {
    test('web/index.html force-unregisters legacy service workers and purges stale CacheStorage', () {
      final indexHtml = File('web/index.html').readAsStringSync();
      expect(indexHtml, contains('navigator.serviceWorker.getRegistrations()'));
      expect(indexHtml, contains('registrations[i].unregister()'));
      expect(indexHtml, contains('caches.delete(cacheNames[i])'));
    });

    test('web/flutter_service_worker.js self-destructs and unregisters legacy service workers', () {
      final swJs = File('web/flutter_service_worker.js').readAsStringSync();
      expect(swJs, contains('self.registration.unregister()'));
      expect(swJs, contains('self.skipWaiting()'));
    });

    test('firebase.json configures no-cache and revalidation headers for bundles and service workers', () {
      final firebaseJson = File('firebase.json').readAsStringSync();
      expect(firebaseJson, contains('flutter_service_worker.js'));
      expect(firebaseJson, contains('main.dart.js'));
      expect(firebaseJson, contains('flutter_bootstrap.js'));
      expect(firebaseJson, contains('index.html'));
      expect(firebaseJson, contains('version.json'));
      expect(firebaseJson, contains('no-cache, no-store, must-revalidate'));
    });

    testWidgets('AppRootGate: fresh user with empty document data routes to mandatory OnboardingPage', (tester) async {
      await tester.pumpWidget(
        const MaterialApp(
          home: AppRootGate(
            user: null,
            initialUserData: <String, dynamic>{},
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Probit Onboarding'), findsOneWidget);
      expect(find.text('Personalize Your Daily Research Paper'), findsOneWidget);
      expect(find.text('Complete Onboarding & Enter Probit'), findsOneWidget);
    });

    testWidgets('AppRootGate: user with onboardingCompleted=false routes to mandatory OnboardingPage', (tester) async {
      await tester.pumpWidget(
        const MaterialApp(
          home: AppRootGate(
            user: null,
            initialUserData: <String, dynamic>{
              'onboardingCompleted': false,
            },
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Probit Onboarding'), findsOneWidget);
      expect(find.text('Personalize Your Daily Research Paper'), findsOneWidget);
      expect(find.text('Complete Onboarding & Enter Probit'), findsOneWidget);
    });
  });
}
