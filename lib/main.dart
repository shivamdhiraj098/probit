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
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF1E3A8A),
          surface: Colors.white,
        ),
        scaffoldBackgroundColor: const Color(0xFFF8FAFC),
        cardTheme: CardThemeData(
          color: Colors.white,
          elevation: 0,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
            side: const BorderSide(color: Color(0xFFE2E8F0)),
          ),
          margin: EdgeInsets.zero,
        ),
        appBarTheme: const AppBarTheme(
          backgroundColor: Colors.white,
          foregroundColor: Color(0xFF0F172A),
          elevation: 0,
          scrolledUnderElevation: 1,
        ),
        dividerColor: const Color(0xFFE2E8F0),
      ),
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
    final level = LearnerLevel.fromCompletedCount(_completedCount);

    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (context) {
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(24, 8, 24, 32),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    CircleAvatar(
                      radius: 24,
                      backgroundColor: Theme.of(context).colorScheme.primaryContainer,
                      child: Text(
                        _initials(user?.displayName),
                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
                      ),
                    ),
                    const SizedBox(width: 16),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            user?.displayName ?? 'Learner',
                            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                  fontWeight: FontWeight.w700,
                                ),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            user?.email ?? 'No email available',
                            style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                  color: Theme.of(context).colorScheme.outline,
                                ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 20),
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: level.badgeColor.withValues(alpha: 0.08),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: level.badgeColor.withValues(alpha: 0.25)),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(level.icon, color: level.badgeColor, size: 24),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              'Level ${level.levelNumber}: ${level.title}',
                              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                                    fontWeight: FontWeight.bold,
                                    color: level.badgeColor,
                                  ),
                            ),
                          ),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                            decoration: BoxDecoration(
                              color: level.badgeColor,
                              borderRadius: BorderRadius.circular(12),
                            ),
                            child: Text(
                              'Level ${level.levelNumber}',
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 11,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      ClipRRect(
                        borderRadius: BorderRadius.circular(4),
                        child: LinearProgressIndicator(
                          value: level.progressFraction(_completedCount),
                          backgroundColor: const Color(0xFFE2E8F0),
                          valueColor: AlwaysStoppedAnimation<Color>(level.badgeColor),
                          minHeight: 6,
                        ),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        level.progressLabel(_completedCount),
                        style: Theme.of(context).textTheme.bodySmall?.copyWith(
                              color: const Color(0xFF475569),
                              fontWeight: FontWeight.w500,
                            ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 20),
                _ProgressRow(
                  label: 'Today\'s status',
                  value: _completed ? 'Complete' : 'Not yet',
                ),
                const SizedBox(height: 8),
                _ProgressRow(
                  label: 'Completed',
                  value:
                      '$_completedCount ${_completedCount == 1 ? 'paper' : 'papers'}',
                ),
                const SizedBox(height: 8),
                _ProgressRow(
                  label: 'Current level',
                  value: 'Level ${level.levelNumber} (${level.title})',
                ),
                const SizedBox(height: 8),
                const _ProgressRow(label: 'Library', value: 'Growing daily'),
                const SizedBox(height: 20),
                OutlinedButton.icon(
                  onPressed: () {
                    Navigator.of(context).pop();
                    _signOut();
                  },
                  icon: const Icon(Icons.logout, size: 18),
                  label: const Text('Sign out'),
                  style: OutlinedButton.styleFrom(
                    minimumSize: const Size(double.infinity, 44),
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  void _showApplicationModal(BuildContext context, Concept concept) {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) {
        return DraggableScrollableSheet(
          initialChildSize: 0.75,
          minChildSize: 0.4,
          maxChildSize: 0.95,
          expand: false,
          builder: (context, scrollController) {
            return _ApplicationGuidanceView(
              concept: concept,
              scrollController: scrollController,
            );
          },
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
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 760),
            child: SingleChildScrollView(
              controller: _scrollController,
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 24),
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
                            style: Theme.of(context).textTheme.titleLarge?.copyWith(
                                  fontWeight: FontWeight.w700,
                                ),
                          ),
                          const SizedBox(height: 8),
                          const Text(
                            'Your next lesson is ready. We keep the path simple: one concept, one summary, one clear next step.',
                            style: TextStyle(height: 1.5),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 16),
                  Card(
                    color: const Color(0xFFEEF4FF),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                      side: const BorderSide(color: Color(0xFFC7D7FE)),
                    ),
                    child: Padding(
                      padding: const EdgeInsets.all(20),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text(
                            'Today’s paper summary',
                            style: TextStyle(
                              fontWeight: FontWeight.w700,
                              fontSize: 12,
                              letterSpacing: 0.8,
                              color: Color(0xFF1D4ED8),
                            ),
                          ),
                          const SizedBox(height: 8),
                          Text(
                            concept.title,
                            style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                                  fontWeight: FontWeight.w700,
                                  color: const Color(0xFF0F172A),
                                ),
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
                                child: Text(
                                  heroIntro,
                                  style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                                        color: const Color(0xFF334155),
                                        height: 1.5,
                                      ),
                                ),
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
              FilledButton.tonalIcon(
                onPressed: () => _showApplicationModal(context, concept),
                icon: const Icon(Icons.work_outline),
                label: const Text('See how this applies'),
                style: FilledButton.styleFrom(
                  padding: const EdgeInsets.symmetric(vertical: 16),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
              ),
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
    this.professionalApplications = const {},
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

    final rawProfApps = data['professionalApplications'];
    final Map<String, String> profApps = {};
    if (rawProfApps is Map) {
      for (final entry in rawProfApps.entries) {
        final key = entry.key.toString().trim();
        final val = entry.value.toString().trim();
        if (key.isNotEmpty && val.isNotEmpty) {
          profApps[key] = val;
        }
      }
    }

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
      professionalApplications: profApps,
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
  final Map<String, String> professionalApplications;
}

class ConceptSource {
  const ConceptSource({required this.title, required this.url});

  final String title;
  final String url;
}

class LearnerLevel {
  const LearnerLevel({
    required this.levelNumber,
    required this.title,
    required this.icon,
    required this.badgeColor,
    required this.nextLevelCount,
    required this.currentLevelMin,
  });

  final int levelNumber;
  final String title;
  final IconData icon;
  final Color badgeColor;
  final int nextLevelCount;
  final int currentLevelMin;

  static LearnerLevel fromCompletedCount(int count) {
    if (count >= 30) {
      return const LearnerLevel(
        levelNumber: 5,
        title: 'Domain Fellow',
        icon: Icons.workspace_premium,
        badgeColor: Color(0xFF7C3AED),
        nextLevelCount: 30,
        currentLevelMin: 30,
      );
    } else if (count >= 15) {
      return const LearnerLevel(
        levelNumber: 4,
        title: 'Evidence Specialist',
        icon: Icons.military_tech,
        badgeColor: Color(0xFFD97706),
        nextLevelCount: 30,
        currentLevelMin: 15,
      );
    } else if (count >= 5) {
      return const LearnerLevel(
        levelNumber: 3,
        title: 'Research Practitioner',
        icon: Icons.psychology,
        badgeColor: Color(0xFF2563EB),
        nextLevelCount: 15,
        currentLevelMin: 5,
      );
    } else if (count >= 1) {
      return const LearnerLevel(
        levelNumber: 2,
        title: 'Active Reader',
        icon: Icons.auto_stories,
        badgeColor: Color(0xFF059669),
        nextLevelCount: 5,
        currentLevelMin: 1,
      );
    } else {
      return const LearnerLevel(
        levelNumber: 1,
        title: 'Novice Observer',
        icon: Icons.menu_book,
        badgeColor: Color(0xFF475569),
        nextLevelCount: 1,
        currentLevelMin: 0,
      );
    }
  }

  double progressFraction(int completedCount) {
    if (levelNumber == 5) return 1.0;
    final needed = nextLevelCount - currentLevelMin;
    if (needed <= 0) return 1.0;
    final current = completedCount - currentLevelMin;
    return (current / needed).clamp(0.0, 1.0);
  }

  String progressLabel(int completedCount) {
    if (levelNumber == 5) {
      return 'Maximum tier reached';
    }
    return '$completedCount of $nextLevelCount papers to Level ${levelNumber + 1}';
  }
}

class _ApplicationGuidanceView extends StatelessWidget {
  const _ApplicationGuidanceView({
    required this.concept,
    required this.scrollController,
  });

  final Concept concept;
  final ScrollController scrollController;

  static const Map<String, String> _professionLabels = {
    'marketing': 'Marketing & Communications',
    'medicine': 'Healthcare & Clinical Practice',
    'psychology': 'Psychology & Behavioral Science',
    'education': 'Education & Training',
    'product_design': 'Product Design & UX',
    'business': 'Business & Executive Strategy',
  };

  static const Map<String, IconData> _professionIcons = {
    'marketing': Icons.campaign_outlined,
    'medicine': Icons.medical_services_outlined,
    'psychology': Icons.psychology_outlined,
    'education': Icons.school_outlined,
    'product_design': Icons.design_services_outlined,
    'business': Icons.business_center_outlined,
  };

  @override
  Widget build(BuildContext context) {
    final hasVerifiedProfApps = concept.professionalApplications.isNotEmpty;

    return Padding(
      padding: const EdgeInsets.fromLTRB(24, 8, 24, 24),
      child: ListView(
        controller: scrollController,
        children: [
          Text(
            'How this applies',
            style: Theme.of(context).textTheme.titleLarge?.copyWith(
                  fontWeight: FontWeight.w700,
                  color: const Color(0xFF0F172A),
                ),
          ),
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: const Color(0xFFF1F5F9),
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: const Color(0xFFE2E8F0)),
            ),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.info_outline, size: 18, color: Color(0xFF64748B)),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    'Practical translations across disciplines: These scenarios illustrate how the study’s core behavioural principles can be applied in practice. The original authors did not directly test every profession listed below.',
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: const Color(0xFF475569),
                          height: 1.45,
                        ),
                  ),
                ),
              ],
            ),
          ),
          if (concept.application.trim().isNotEmpty) ...[
            const SizedBox(height: 20),
            Text(
              'Author recommendations for practice',
              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.w700,
                    color: const Color(0xFF1E293B),
                  ),
            ),
            const SizedBox(height: 8),
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: const Color(0xFFE2E8F0)),
              ),
              child: Text(
                concept.application,
                style: const TextStyle(height: 1.55, fontSize: 14.5),
              ),
            ),
          ],
          const SizedBox(height: 20),
          Text(
            'Profession-specific breakdown',
            style: Theme.of(context).textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.w700,
                  color: const Color(0xFF1E293B),
                ),
          ),
          const SizedBox(height: 10),
          if (hasVerifiedProfApps)
            for (final entry in concept.professionalApplications.entries) ...[
              _buildProfessionCard(context, entry.key, entry.value),
              const SizedBox(height: 12),
            ]
          else ...[
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: const Color(0xFFF8FAFC),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: const Color(0xFFE2E8F0)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: const [
                      Icon(Icons.lock_clock_outlined, size: 18, color: Color(0xFF64748B)),
                      SizedBox(width: 8),
                      Text(
                        'Verified guidance pending',
                        style: TextStyle(
                          fontWeight: FontWeight.w600,
                          fontSize: 14,
                          color: Color(0xFF334155),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Detailed profession-specific application breakdowns are not yet verified for this paper. Refer to the verified practical guidance above.',
                    style: TextStyle(
                      fontStyle: FontStyle.italic,
                      color: Color(0xFF64748B),
                      fontSize: 13.5,
                      height: 1.4,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildProfessionCard(BuildContext context, String key, String content) {
    final label = _professionLabels[key] ??
        key
            .replaceAll('_', ' ')
            .split(' ')
            .map((w) => w.isNotEmpty ? '${w[0].toUpperCase()}${w.substring(1)}' : '')
            .join(' ');
    final icon = _professionIcons[key] ?? Icons.work_outline;

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFFE2E8F0)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, size: 20, color: const Color(0xFF2563EB)),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  label,
                  style: const TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 15,
                    color: Color(0xFF0F172A),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            content,
            style: const TextStyle(
              height: 1.55,
              fontSize: 14,
              color: Color(0xFF1E293B),
            ),
          ),
        ],
      ),
    );
  }
}
