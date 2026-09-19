import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';
import 'package:google_sign_in/google_sign_in.dart';
import 'package:url_launcher/link.dart';

import 'firebase_options.dart';

const _serverClientId =
    '147325938681-qgeb1na8t5lped2uupe63vrfaoooohj6.apps.googleusercontent.com';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Firebase.initializeApp(options: DefaultFirebaseOptions.currentPlatform);
  if (!kIsWeb) {
    await GoogleSignIn.instance.initialize(serverClientId: _serverClientId);
  }
  runApp(const ProbitApp());
}

class ProbitApp extends StatelessWidget {
  const ProbitApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Probit',
      theme: ThemeData(colorSchemeSeed: Colors.indigo, useMaterial3: true),
      home: StreamBuilder<User?>(
        stream: FirebaseAuth.instance.authStateChanges(),
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Scaffold(
              body: Center(child: CircularProgressIndicator()),
            );
          }

          final user = snapshot.data;
          return user == null ? const SignInPage() : TodayPage(user: user);
        },
      ),
    );
  }
}

class SignInPage extends StatefulWidget {
  const SignInPage({super.key});

  @override
  State<SignInPage> createState() => _SignInPageState();
}

class _SignInPageState extends State<SignInPage> {
  bool _signingIn = false;
  String? _error;

  Future<void> _signIn() async {
    setState(() {
      _signingIn = true;
      _error = null;
    });

    try {
      if (kIsWeb) {
        await FirebaseAuth.instance.signInWithPopup(GoogleAuthProvider());
      } else {
        final account = await GoogleSignIn.instance.authenticate();
        final token = account.authentication.idToken;
        if (token == null) {
          throw StateError('Google did not return an ID token.');
        }
        await FirebaseAuth.instance.signInWithCredential(
          GoogleAuthProvider.credential(idToken: token),
        );
      }
    } on GoogleSignInException catch (error) {
      if (error.code != GoogleSignInExceptionCode.canceled && mounted) {
        setState(() => _error = 'Google Sign-In failed. Please try again.');
      }
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Sign-in failed. Please try again.');
      }
    } finally {
      if (mounted) setState(() => _signingIn = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: Padding(
            padding: const EdgeInsets.all(32),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text('Probit', style: Theme.of(context).textTheme.displaySmall),
                const SizedBox(height: 12),
                const Text(
                  'A few minutes of evidence-based learning, every day.',
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 32),
                FilledButton.icon(
                  onPressed: _signingIn ? null : _signIn,
                  icon: const Icon(Icons.login),
                  label: Text(
                    _signingIn ? 'Signing in...' : 'Continue with Google',
                  ),
                ),
                if (_error != null) ...[
                  const SizedBox(height: 16),
                  Text(_error!, textAlign: TextAlign.center),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class TodayPage extends StatefulWidget {
  const TodayPage({
    super.key,
    required this.user,
    this.initialConcept,
    this.initialCompleted,
    this.onCompleted,
  });

  final User? user;
  final Concept? initialConcept;
  final bool? initialCompleted;
  final VoidCallback? onCompleted;

  @override
  State<TodayPage> createState() => _TodayPageState();
}

class _TodayPageState extends State<TodayPage> {
  final ScrollController _scrollController = ScrollController();
  Concept? _concept;
  bool _loadingConcept = true;
  bool _completed = false;
  bool _savingCompletion = false;
  int _completedCount = 0;
  Timer? _desktopReadingTimer;

  @override
  void initState() {
    super.initState();
    _scrollController.addListener(_onScroll);
    if (widget.initialConcept != null) {
      _concept = widget.initialConcept;
      _loadingConcept = false;
      _completed = widget.initialCompleted ?? false;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        _checkDesktopAutoCompletion();
      });
    } else {
      unawaited(_saveLearnerProfile());
      unawaited(_loadConcept());
    }
  }

  @override
  void dispose() {
    _desktopReadingTimer?.cancel();
    _scrollController.removeListener(_onScroll);
    _scrollController.dispose();
    super.dispose();
  }

  void _onScroll() {
    if (_completed || _savingCompletion || _concept == null) return;
    if (!_scrollController.hasClients) return;
    final position = _scrollController.position;
    final maxScroll = position.maxScrollExtent;
    final currentScroll = position.pixels;

    if (maxScroll > 20 && currentScroll >= maxScroll - 40) {
      unawaited(_completeToday());
    }
  }

  void _checkDesktopAutoCompletion() {
    if (!mounted || _completed || _savingCompletion || _concept == null) return;
    if (!_scrollController.hasClients) return;
    final maxScroll = _scrollController.position.maxScrollExtent;
    if (maxScroll <= 20) {
      _desktopReadingTimer?.cancel();
      _desktopReadingTimer = Timer(const Duration(seconds: 5), () {
        if (mounted && !_completed && !_savingCompletion && _concept != null) {
          unawaited(_completeToday());
        }
      });
    }
  }

  Future<void> _loadConcept() async {
    try {
      const defaultConceptId = 'default-options-shape-choice';
      var targetConceptId = defaultConceptId;

      try {
        final configSnapshot = await FirebaseFirestore.instance
            .collection('app_config')
            .doc('today')
            .get();
        if (configSnapshot.exists) {
          final configuredId = configSnapshot.data()?['conceptId'] as String?;
          if (configuredId != null && configuredId.trim().isNotEmpty) {
            targetConceptId = configuredId.trim();
          }
        }
      } catch (configError) {
        debugPrint('Could not load today config, using fallback: $configError');
      }

      var snapshot = await FirebaseFirestore.instance
          .collection('concepts')
          .doc(targetConceptId)
          .get();

      if (!snapshot.exists && targetConceptId != defaultConceptId) {
        snapshot = await FirebaseFirestore.instance
            .collection('concepts')
            .doc(defaultConceptId)
            .get();
      }

      if (!snapshot.exists) return;

      final concept = Concept.fromDocument(snapshot);
      if (mounted) setState(() => _concept = concept);
      await _loadProgress(concept.id);

      if (mounted) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          _checkDesktopAutoCompletion();
        });
      }
    } catch (error) {
      debugPrint('Could not load today\'s concept: $error');
    } finally {
      if (mounted) setState(() => _loadingConcept = false);
    }
  }

  Future<void> _saveLearnerProfile() async {
    final user = widget.user;
    if (user == null) return;

    try {
      await FirebaseFirestore.instance.collection('users').doc(user.uid).set({
        'displayName': user.displayName,
        'email': user.email,
        'photoURL': user.photoURL,
        'providerIds': user.providerData
            .map((provider) => provider.providerId)
            .toList(),
        'lastSeenAt': FieldValue.serverTimestamp(),
      }, SetOptions(merge: true));
    } catch (error) {
      debugPrint('Could not save learner profile: $error');
    }
  }

  Future<void> _loadProgress(String conceptId) async {
    final user = widget.user;
    if (user == null) return;

    try {
      final snapshot = await FirebaseFirestore.instance
          .collection('users')
          .doc(user.uid)
          .get();
      final ids =
          (snapshot.data()?['completedConceptIds'] as List?)
              ?.whereType<String>()
              .toSet() ??
          <String>{};
      if (mounted) {
        setState(() {
          _completed = ids.contains(conceptId);
          _completedCount = ids.length;
        });
      }
    } catch (error) {
      debugPrint('Could not load learner progress: $error');
    }
  }

  Future<void> _completeToday() async {
    final concept = _concept;
    if (concept == null || _completed || _savingCompletion) return;
    setState(() => _savingCompletion = true);

    try {
      widget.onCompleted?.call();
      final user = widget.user;
      if (user != null) {
        await FirebaseFirestore.instance.collection('users').doc(user.uid).set({
          'completedConceptIds': FieldValue.arrayUnion([concept.id]),
          'lastCompletedAt': FieldValue.serverTimestamp(),
        }, SetOptions(merge: true));
      }
      if (mounted) {
        setState(() {
          _completed = true;
          _completedCount += 1;
        });
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(const SnackBar(content: Text('Concept complete.')));
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Could not save progress. Please try again.'),
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _savingCompletion = false);
    }
  }

  String _initials(String? name) {
    final parts = (name ?? '')
        .trim()
        .split(RegExp(r'\s+'))
        .where((part) => part.isNotEmpty);
    final letters = parts.take(2).map((part) => part[0].toUpperCase()).join();
    return letters.isEmpty ? 'P' : letters;
  }

  void _showProfileSheet() {
    final user = widget.user;
    if (user == null) return;
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (context) {
        return Padding(
          padding: const EdgeInsets.fromLTRB(24, 8, 24, 32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Profile & Progress',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: 16),
              Text(user.displayName ?? 'Learner'),
              const SizedBox(height: 4),
              Text(user.email ?? 'No email available'),
              const SizedBox(height: 16),
              _ProgressRow(
                label: 'Today',
                value: _completed ? 'Complete' : 'Not yet',
              ),
              const SizedBox(height: 8),
              _ProgressRow(
                label: 'Completed',
                value:
                    '$_completedCount ${_completedCount == 1 ? 'concept' : 'concepts'}',
              ),
              const SizedBox(height: 8),
              const _ProgressRow(label: 'Library', value: 'Growing daily'),
            ],
          ),
        );
      },
    );
  }

  Future<void> _signOut() => FirebaseAuth.instance.signOut();

  @override
  Widget build(BuildContext context) {
    final user = widget.user;
    final concept = _concept;

    if (_loadingConcept) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }

    if (concept == null) {
      return Scaffold(
        appBar: AppBar(
          title: const Text('Today'),
          actions: [
            IconButton(
              onPressed: _showProfileSheet,
              icon: CircleAvatar(
                radius: 14,
                child: Text(_initials(user?.displayName)),
              ),
              tooltip: 'Profile and progress',
            ),
            IconButton(
              onPressed: _signOut,
              icon: const Icon(Icons.logout_outlined),
              tooltip: 'Sign out',
            ),
          ],
        ),
        body: const Center(
          child: Padding(
            padding: EdgeInsets.all(24),
            child: Text(
              'No verified lesson is available right now. Please check back shortly.',
              textAlign: TextAlign.center,
            ),
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: const Text('Today'),
        actions: [
          IconButton(
            onPressed: _showProfileSheet,
            icon: CircleAvatar(
              radius: 14,
              child: Text(_initials(user?.displayName)),
            ),
            tooltip: 'Profile and progress',
          ),
          IconButton(
            onPressed: _signOut,
            icon: const Icon(Icons.logout_outlined),
            tooltip: 'Sign out',
          ),
        ],
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          controller: _scrollController,
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Welcome${user?.displayName == null ? '' : ', ${user!.displayName}'}',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      const SizedBox(height: 8),
                      const Text(
                        'Your next lesson is ready. We keep the path simple: one concept, one summary, one clear next step.',
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 16),
              Card(
                color: Theme.of(context).colorScheme.primaryContainer,
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Today’s concept',
                        style: TextStyle(fontWeight: FontWeight.w600),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        concept.title,
                        style: Theme.of(context).textTheme.headlineSmall,
                      ),
                      Builder(
                        builder: (context) {
                          final heroIntro = Concept.sanitizeIntroSentence(
                            concept.introSentence,
                            concept.summary,
                          );
                          if (heroIntro.isEmpty) return const SizedBox.shrink();
                          return Padding(
                            padding: const EdgeInsets.only(top: 12),
                            child: Text(heroIntro),
                          );
                        },
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 16),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Summary',
                        style: TextStyle(fontWeight: FontWeight.w600),
                      ),
                      const SizedBox(height: 12),
                      Text(formatSimpleEnglishSummary(concept.summary)),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 16),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'What research found',
                        style: TextStyle(fontWeight: FontWeight.w600),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'Empirical findings (what the study observed)',
                        style: Theme.of(context).textTheme.bodySmall?.copyWith(
                              color: Theme.of(context).colorScheme.outline,
                            ),
                      ),
                      const SizedBox(height: 12),
                      if (concept.whatResearchFound.isNotEmpty)
                        for (final item in concept.whatResearchFound)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Text('• ', style: TextStyle(fontWeight: FontWeight.bold)),
                                Expanded(child: Text(item)),
                              ],
                            ),
                          )
                      else
                        const Text(
                          'Detailed findings are not available for this lesson.',
                          style: TextStyle(fontStyle: FontStyle.italic),
                        ),
                    ],
                  ),
                ),
              ),
              if (concept.whyItMatters.trim().isNotEmpty) ...[
                const SizedBox(height: 16),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Why it matters',
                          style: TextStyle(fontWeight: FontWeight.w600),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Conceptual interpretation (significance of the findings)',
                          style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                color: Theme.of(context).colorScheme.outline,
                              ),
                        ),
                        const SizedBox(height: 12),
                        Text(concept.whyItMatters),
                      ],
                    ),
                  ),
                ),
              ],
              if (concept.application.trim().isNotEmpty) ...[
                const SizedBox(height: 16),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'How you might apply it',
                          style: TextStyle(fontWeight: FontWeight.w600),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Professional recommendation (practical guidance)',
                          style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                color: Theme.of(context).colorScheme.outline,
                              ),
                        ),
                        const SizedBox(height: 12),
                        Text(concept.application),
                      ],
                    ),
                  ),
                ),
              ],
              if (concept.limitations.isNotEmpty) ...[
                const SizedBox(height: 16),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Limitations and uncertainty',
                          style: TextStyle(fontWeight: FontWeight.w600),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Boundary conditions (where these findings may not apply)',
                          style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                color: Theme.of(context).colorScheme.outline,
                              ),
                        ),
                        const SizedBox(height: 12),
                        for (final item in concept.limitations)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Text('• ', style: TextStyle(fontWeight: FontWeight.bold)),
                                Expanded(child: Text(item)),
                              ],
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
              ],
              const SizedBox(height: 16),
              Card(
                child: ExpansionTile(
                  title: const Text(
                    'Sources and review details',
                    style: TextStyle(fontWeight: FontWeight.w600),
                  ),
                  subtitle: Text(
                    concept.evidenceLevel.isNotEmpty
                        ? 'Study methodology: ${concept.evidenceLevel}'
                        : 'Evidence scope and review details',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (concept.evidenceSummary.isNotEmpty) ...[
                            Text(
                              'Evidence scope',
                              style: Theme.of(context).textTheme.labelMedium?.copyWith(
                                    fontWeight: FontWeight.w600,
                                  ),
                            ),
                            const SizedBox(height: 4),
                            Text(concept.evidenceSummary),
                            const SizedBox(height: 12),
                          ],
                          if (concept.reviewedOn.isNotEmpty) ...[
                            Text(
                              'Reviewed on: ${concept.reviewedOn}',
                              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                    color: Theme.of(context).colorScheme.outline,
                                  ),
                            ),
                            const SizedBox(height: 8),
                          ],
                          if (concept.sources.isNotEmpty) ...[
                            Text(
                              'Publications',
                              style: Theme.of(context).textTheme.labelMedium?.copyWith(
                                    fontWeight: FontWeight.w600,
                                  ),
                            ),
                            const SizedBox(height: 4),
                            for (final source in concept.sources)
                              Link(
                                uri: Uri.parse(source.url),
                                builder: (context, followLink) => TextButton.icon(
                                  onPressed: followLink,
                                  icon: const Icon(Icons.open_in_new, size: 16),
                                  label: Text(source.title),
                                ),
                              ),
                          ],
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'What you should remember',
                        style: TextStyle(fontWeight: FontWeight.w600),
                      ),
                      const SizedBox(height: 12),
                      Text(concept.takeaway),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 24),
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Center(
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        _completed
                            ? Icons.check_circle
                            : Icons.check_circle_outline,
                        size: 18,
                        color: _completed
                            ? Colors.green.shade700
                            : Theme.of(context).colorScheme.outline,
                      ),
                      const SizedBox(width: 8),
                      Flexible(
                        child: Text(
                          _completed
                              ? 'Today\'s lesson completed.'
                              : 'Read to the end to complete today\'s lesson.',
                          style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                                color: _completed
                                    ? Colors.green.shade700
                                    : Theme.of(context).colorScheme.outline,
                                fontWeight: _completed
                                    ? FontWeight.w600
                                    : FontWeight.normal,
                              ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ProgressRow extends StatelessWidget {
  const _ProgressRow({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Text(label),
        Text(value, style: const TextStyle(fontWeight: FontWeight.w600)),
      ],
    );
  }
}

const Map<String, String> safeAcademicGlossaryFallback = {
  'discriminant validity': 'evidence that two concepts are genuinely different',
  'convergent validity': 'evidence that two related measures agree with each other',
  'meta-analysis': 'a study combining data from multiple experiments',
};

String formatSimpleEnglishSummary(String text) {
  if (text.isEmpty) return text;
  var result = text;

  for (final entry in safeAcademicGlossaryFallback.entries) {
    final term = entry.key;
    final explanation = entry.value;

    final pattern = RegExp(
      '\\b(${RegExp.escape(term)})\\b',
      caseSensitive: false,
    );

    final match = pattern.firstMatch(result);
    if (match != null) {
      final matchEnd = match.end;
      final remainder = result.substring(matchEnd).trimLeft();
      if (remainder.startsWith('(')) {
        continue;
      }
      if (result.toLowerCase().contains(explanation.toLowerCase())) {
        continue;
      }

      final originalTerm = match.group(1)!;
      final start = match.start;
      result =
          '${result.substring(0, start)}$originalTerm ($explanation)${result.substring(matchEnd)}';
    }
  }

  return result;
}

class Concept {
  const Concept({
    required this.id,
    required this.title,
    this.introSentence = '',
    required this.summary,
    required this.evidenceSummary,
    required this.evidenceLevel,
    this.whatResearchFound = const [],
    required this.whyItMatters,
    required this.application,
    this.limitations = const [],
    required this.takeaway,
    required this.reviewedOn,
    required this.sources,
  });

  factory Concept.fromDocument(
    DocumentSnapshot<Map<String, dynamic>> document,
  ) {
    final data = document.data()!;
    final sources = (data['sources'] as List? ?? const [])
        .whereType<Map>()
        .map(
          (source) => ConceptSource(
            title: source['title'] as String? ?? 'Source',
            url: source['url'] as String? ?? '',
          ),
        )
        .where((source) => source.url.isNotEmpty)
        .toList();

    final whatFound = (data['whatResearchFound'] as List? ?? const [])
        .whereType<String>()
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();

    final limits = (data['limitations'] as List? ?? const [])
        .whereType<String>()
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();

    final summary = data['summary'] as String? ?? '';
    final introSentence = sanitizeIntroSentence(
      data['introSentence'] as String?,
      summary,
    );

    return Concept(
      id: document.id,
      title: data['title'] as String? ?? '',
      introSentence: introSentence,
      summary: summary,
      evidenceSummary: data['evidenceSummary'] as String? ?? '',
      evidenceLevel: data['evidenceLevel'] as String? ?? '',
      whatResearchFound: whatFound,
      whyItMatters: data['whyItMatters'] as String? ?? '',
      application: data['application'] as String? ?? '',
      limitations: limits,
      takeaway: data['takeaway'] as String? ?? '',
      reviewedOn: data['reviewedOn'] as String? ?? '',
      sources: sources,
    );
  }

  static String sanitizeIntroSentence(String? rawIntro, String summary) {
    final cleanSummary = summary.trim();
    var intro = (rawIntro ?? '').trim();
    final introWords =
        intro.split(RegExp(r'\s+')).where((w) => w.isNotEmpty).toList();
    final isTooLong = introWords.length > 25;
    final isFullSummary = cleanSummary.isNotEmpty && intro == cleanSummary;

    if (intro.isEmpty || isTooLong || isFullSummary) {
      if (cleanSummary.isNotEmpty) {
        final match = RegExp(r'^.*?[.!?](?:\s|$)').firstMatch(cleanSummary);
        final firstSent = match != null ? match.group(0)!.trim() : '';
        final firstSentWords =
            firstSent.split(RegExp(r'\s+')).where((w) => w.isNotEmpty).toList();
        if (firstSentWords.isNotEmpty && firstSentWords.length <= 25) {
          intro = firstSent;
        } else {
          final summaryWords = cleanSummary
              .split(RegExp(r'\s+'))
              .where((w) => w.isNotEmpty)
              .toList();
          final takeCount = summaryWords.length < 24 ? summaryWords.length : 24;
          intro =
              '${summaryWords.take(takeCount).join(' ').replaceAll(RegExp(r'[,;:—–.-]+$'), '')}.';
        }
      } else {
        intro = '';
      }
    }
    return intro;
  }

  final String id;
  final String title;
  final String introSentence;
  final String summary;
  final String evidenceSummary;
  final String evidenceLevel;
  final List<String> whatResearchFound;
  final String whyItMatters;
  final String application;
  final List<String> limitations;
  final String takeaway;
  final String reviewedOn;
  final List<ConceptSource> sources;
}

class ConceptSource {
  const ConceptSource({required this.title, required this.url});

  final String title;
  final String url;
}
