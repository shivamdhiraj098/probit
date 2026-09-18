import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:probit/main.dart';

Concept _createMockConcept() {
  return const Concept(
    id: 'test-default-options',
    title: 'Default options shape choices',
    summary: 'When given a default choice, most people stick with it.',
    evidenceSummary: 'Meta-analysis of 58 studies and 73,675 participants.',
    evidenceLevel: 'Meta-analysis',
    whyItMatters: 'Defaults conserve mental effort and serve as implied endorsements.',
    application: 'Audit default options across client touchpoints.',
    takeaway: 'Defaults are decisions made in advance for your audience.',
    reviewedOn: '2026-09-08',
    sources: [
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
}
