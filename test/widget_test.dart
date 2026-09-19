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
    summary: 'When given a default choice, most people stick with it.',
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
    await tester.fling(find.byType(SingleChildScrollView), const Offset(0, -800), 2000);
    await tester.pumpAndSettle();
    await tester.fling(find.byType(SingleChildScrollView), const Offset(0, -800), 2000);
    await tester.pumpAndSettle();

    // 3. Reaching the end triggers completion
    expect(completedCallbackTriggered, isTrue);
    expect(find.text("Today's lesson completed."), findsOneWidget);
  });

  testWidgets('desktop layout: does not complete immediately; auto-completes after reading duration', (tester) async {
    // Set a very tall widescreen desktop viewport (1920 x 2000) where content fits without scrolling
    tester.view.physicalSize = const Size(1920, 2000);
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

    // 1. Concept summary
    expect(find.text('Today’s concept'), findsOneWidget);
    expect(find.text('Default options shape choices'), findsOneWidget);

    // 2. What research found (Empirical findings)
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

    // Tap expansion tile to expand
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
}
