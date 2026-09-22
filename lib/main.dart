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
          return user == null ? const SignInPage() : AppRootGate(user: user);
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

class AppRootGate extends StatelessWidget {
  const AppRootGate({
    super.key,
    required this.user,
    this.initialUserData,
  });

  final User? user;
  final Map<String, dynamic>? initialUserData;

  @override
  Widget build(BuildContext context) {
    if (initialUserData != null) {
      final onboardingCompleted = initialUserData!['onboardingCompleted'] == true;
      if (!onboardingCompleted) {
        return OnboardingPage(user: user, isFirstTime: true);
      }
      final rawProfile = initialUserData!['profile'] as Map<String, dynamic>?;
      final profile =
          rawProfile != null ? UserProfile.fromMap(rawProfile) : null;
      return TodayPage(user: user, initialProfile: profile);
    }

    final currentUser = user;
    if (currentUser == null) {
      return const OnboardingPage(user: null, isFirstTime: true);
    }

    return StreamBuilder<DocumentSnapshot<Map<String, dynamic>>>(
      stream: FirebaseFirestore.instance
          .collection('users')
          .doc(currentUser.uid)
          .snapshots(),
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) {
          return const Scaffold(
            body: Center(child: CircularProgressIndicator()),
          );
        }

        final data = snapshot.data?.data();
        final onboardingCompleted = data?['onboardingCompleted'] == true;

        if (!onboardingCompleted) {
          return OnboardingPage(user: currentUser, isFirstTime: true);
        }

        final rawProfile = data?['profile'] as Map<String, dynamic>?;
        final profile =
            rawProfile != null ? UserProfile.fromMap(rawProfile) : null;

        return TodayPage(user: currentUser, initialProfile: profile);
      },
    );
  }
}

class OnboardingPage extends StatefulWidget {
  const OnboardingPage({
    super.key,
    required this.user,
    this.isFirstTime = true,
    this.initialProfile,
    this.onSaved,
    this.scrollController,
  });

  final User? user;
  final bool isFirstTime;
  final UserProfile? initialProfile;
  final ValueChanged<UserProfile>? onSaved;
  final ScrollController? scrollController;

  @override
  State<OnboardingPage> createState() => _OnboardingPageState();
}

class _OnboardingPageState extends State<OnboardingPage> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _designationController;
  String? _selectedSector;
  String? _selectedAgeRange;
  String? _selectedExperience;
  bool _saving = false;
  String? _error;

  static const List<String> availableSectors = [
    'Technology / B2B SaaS',
    'E-commerce & Retail',
    'Financial Services & Fintech',
    'Healthcare & Biotech',
    'Consumer Goods & FMCG',
    'Agency, Advertising & Media',
    'Management Consulting & Strategy',
    'Higher Education & Academic Research',
    'Other / Independent Business',
  ];

  static const List<String> availableAgeRanges = [
    'Under 20',
    '20–24',
    '25–34',
    '35–44',
    '45–54',
    '55+',
  ];

  static const List<String> availableExperienceLevels = [
    'Student / Early Explorer (0–1 years)',
    'Associate / Junior (1–3 years)',
    'Mid-level Practitioner (3–7 years)',
    'Senior / Lead (7–12 years)',
    'Executive / Director / Veteran (12+ years)',
  ];

  @override
  void initState() {
    super.initState();
    _designationController = TextEditingController(
      text: widget.initialProfile?.designation ?? '',
    );
    _selectedSector = widget.initialProfile?.sectorOrRole;
    _selectedAgeRange = widget.initialProfile?.ageRange;
    _selectedExperience = widget.initialProfile?.experienceLevel;

    _designationController.addListener(() {
      setState(() {});
    });
  }

  @override
  void dispose() {
    _designationController.dispose();
    super.dispose();
  }

  bool get _isFormValid {
    final des = _designationController.text.trim();
    return des.length >= 2 &&
        _selectedSector != null &&
        _selectedSector!.isNotEmpty &&
        _selectedAgeRange != null &&
        _selectedAgeRange!.isNotEmpty &&
        _selectedExperience != null &&
        _selectedExperience!.isNotEmpty;
  }

  Future<void> _submit() async {
    if (!_isFormValid || _saving) return;

    setState(() {
      _saving = true;
      _error = null;
    });

    final profile = UserProfile(
      designation: _designationController.text.trim(),
      sectorOrRole: _selectedSector!,
      ageRange: _selectedAgeRange!,
      experienceLevel: _selectedExperience!,
    );

    try {
      final user = widget.user;
      if (user != null) {
        final now = FieldValue.serverTimestamp();
        await FirebaseFirestore.instance.collection('users').doc(user.uid).set({
          'onboardingCompleted': true,
          if (widget.isFirstTime) 'onboardingCompletedAt': now,
          'profileUpdatedAt': now,
          'profile': profile.toMap(),
        }, SetOptions(merge: true));
      }

      widget.onSaved?.call(profile);

      if (!widget.isFirstTime && mounted) {
        Navigator.of(context).pop();
      } else if (mounted) {
        setState(() {
          _saving = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = 'Could not save your profile. Please try again.';
          _saving = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final content = ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 640),
      child: SingleChildScrollView(
        controller: widget.scrollController,
        padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 28),
        child: Form(
          key: _formKey,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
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
                      Row(
                        children: [
                          Container(
                            padding: const EdgeInsets.all(8),
                            decoration: BoxDecoration(
                              color: const Color(0xFF1E3A8A),
                              borderRadius: BorderRadius.circular(8),
                            ),
                            child: const Icon(
                              Icons.tune,
                              color: Colors.white,
                              size: 20,
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(
                              widget.isFirstTime
                                  ? 'Personalize Your Daily Research Paper'
                                  : 'Update Personalization Profile',
                              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                    fontWeight: FontWeight.w700,
                                    color: const Color(0xFF1E3A8A),
                                  ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      Text(
                        widget.isFirstTime
                            ? 'Welcome! Probit delivers one bite-sized, peer-reviewed marketing paper every day. Tell us about your background so we can tailor the terminology, background depth, and application context to your role.'
                            : 'Adjust how research summaries and practical takeaways are tailored to your current role and domain.',
                        style: const TextStyle(
                          fontSize: 13.5,
                          height: 1.5,
                          color: Color(0xFF334155),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 24),
              Text(
                '1. Designation or Job Title *',
                style: Theme.of(context).textTheme.titleSmall?.copyWith(
                      fontWeight: FontWeight.w700,
                      color: const Color(0xFF0F172A),
                    ),
              ),
              const SizedBox(height: 6),
              TextFormField(
                controller: _designationController,
                decoration: const InputDecoration(
                  hintText: 'e.g. Brand Strategist, Marketing Lead, Student',
                  border: OutlineInputBorder(),
                  contentPadding: EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                ),
                textCapitalization: TextCapitalization.words,
              ),
              const SizedBox(height: 20),
              Text(
                '2. Sector, Field, or Business Type *',
                style: Theme.of(context).textTheme.titleSmall?.copyWith(
                      fontWeight: FontWeight.w700,
                      color: const Color(0xFF0F172A),
                    ),
              ),
              const SizedBox(height: 6),
              DropdownButtonFormField<String>(
                isExpanded: true,
                initialValue: availableSectors.contains(_selectedSector) ? _selectedSector : null,
                decoration: const InputDecoration(
                  hintText: 'Select your sector or business type',
                  border: OutlineInputBorder(),
                  contentPadding: EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                ),
                items: availableSectors.map((sector) {
                  return DropdownMenuItem<String>(
                    value: sector,
                    child: Text(sector),
                  );
                }).toList(),
                onChanged: (val) {
                  setState(() => _selectedSector = val);
                },
              ),
              const SizedBox(height: 20),
              Text(
                '3. Age Range *',
                style: Theme.of(context).textTheme.titleSmall?.copyWith(
                      fontWeight: FontWeight.w700,
                      color: const Color(0xFF0F172A),
                    ),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: availableAgeRanges.map((age) {
                  final isSelected = _selectedAgeRange == age;
                  return ChoiceChip(
                    label: Text(age),
                    selected: isSelected,
                    onSelected: (selected) {
                      setState(() {
                        _selectedAgeRange = selected ? age : null;
                      });
                    },
                  );
                }).toList(),
              ),
              const SizedBox(height: 20),
              Text(
                '4. Experience Level *',
                style: Theme.of(context).textTheme.titleSmall?.copyWith(
                      fontWeight: FontWeight.w700,
                      color: const Color(0xFF0F172A),
                    ),
              ),
              const SizedBox(height: 8),
              Column(
                children: availableExperienceLevels.map((exp) {
                  final isSelected = _selectedExperience == exp;
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: InkWell(
                      onTap: () {
                        setState(() => _selectedExperience = exp);
                      },
                      borderRadius: BorderRadius.circular(8),
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                        decoration: BoxDecoration(
                          color: isSelected ? const Color(0xFFEFF6FF) : Colors.white,
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(
                            color: isSelected ? const Color(0xFF2563EB) : const Color(0xFFCBD5E1),
                            width: isSelected ? 1.5 : 1,
                          ),
                        ),
                        child: Row(
                          children: [
                            Icon(
                              isSelected ? Icons.radio_button_checked : Icons.radio_button_unchecked,
                              color: isSelected ? const Color(0xFF2563EB) : const Color(0xFF94A3B8),
                              size: 18,
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                exp,
                                style: TextStyle(
                                  fontSize: 13.5,
                                  fontWeight: isSelected ? FontWeight.w600 : FontWeight.normal,
                                  color: isSelected ? const Color(0xFF1E3A8A) : const Color(0xFF334155),
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  );
                }).toList(),
              ),
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFF8FAFC),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: const Color(0xFFE2E8F0)),
                ),
                child: Row(
                  children: const [
                    Icon(Icons.lock_outline, size: 16, color: Color(0xFF64748B)),
                    SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'Stored privately under your personal account. Never shared publicly.',
                        style: TextStyle(
                          fontSize: 12,
                          color: Color(0xFF64748B),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              if (_error != null) ...[
                const SizedBox(height: 14),
                Text(
                  _error!,
                  style: const TextStyle(color: Colors.red, fontSize: 13),
                  textAlign: TextAlign.center,
                ),
              ],
              const SizedBox(height: 24),
              if (widget.isFirstTime)
                FilledButton.icon(
                  onPressed: _isFormValid && !_saving ? _submit : null,
                  icon: _saving
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                        )
                      : const Icon(Icons.arrow_forward),
                  label: Text(
                    _saving ? 'Saving profile...' : 'Complete Onboarding & Enter Probit',
                  ),
                  style: FilledButton.styleFrom(
                    padding: const EdgeInsets.symmetric(vertical: 16),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                  ),
                )
              else
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: _saving ? null : () => Navigator.of(context).pop(),
                        child: const Text('Cancel'),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: FilledButton(
                        onPressed: _isFormValid && !_saving ? _submit : null,
                        child: Text(_saving ? 'Saving...' : 'Save Profile Changes'),
                      ),
                    ),
                  ],
                ),
            ],
          ),
        ),
      ),
    );

    if (widget.isFirstTime) {
      return PopScope(
        canPop: false,
        child: Scaffold(
          appBar: AppBar(
            automaticallyImplyLeading: false,
            title: const Text('Probit Onboarding'),
          ),
          body: SafeArea(
            child: Center(child: content),
          ),
        ),
      );
    }

    return content;
  }
}

class TodayPage extends StatefulWidget {
  const TodayPage({
    super.key,
    required this.user,
    this.initialConcept,
    this.initialCompleted,
    this.initialProfile,
    this.onCompleted,
  });

  final User? user;
  final Concept? initialConcept;
  final bool? initialCompleted;
  final UserProfile? initialProfile;
  final VoidCallback? onCompleted;

  @override
  State<TodayPage> createState() => _TodayPageState();
}

class _TodayPageState extends State<TodayPage> {
  final ScrollController _scrollController = ScrollController();
  Concept? _concept;
  UserProfile? _userProfile;
  bool _loadingConcept = true;
  bool _completed = false;
  bool _savingCompletion = false;
  int _completedCount = 0;
  Timer? _desktopReadingTimer;

  @override
  void initState() {
    super.initState();
    _userProfile = widget.initialProfile;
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
  void didUpdateWidget(covariant TodayPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.initialProfile != oldWidget.initialProfile) {
      _userProfile = widget.initialProfile;
    }
    if (widget.initialConcept != oldWidget.initialConcept) {
      _concept = widget.initialConcept;
    }
    if (widget.initialCompleted != oldWidget.initialCompleted) {
      _completed = widget.initialCompleted ?? false;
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
      final data = snapshot.data();
      final ids =
          (data?['completedConceptIds'] as List?)
              ?.whereType<String>()
              .toSet() ??
          <String>{};
      final rawProfile = data?['profile'] as Map<String, dynamic>?;
      if (mounted) {
        setState(() {
          _completed = ids.contains(conceptId);
          _completedCount = ids.length;
          if (_userProfile == null && rawProfile != null) {
            _userProfile = UserProfile.fromMap(rawProfile);
          }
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
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: const Color(0xFFE2E8F0)),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Expanded(
                            child: Text(
                              'Your personalization profile',
                              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                                    fontWeight: FontWeight.w700,
                                    color: const Color(0xFF0F172A),
                                  ),
                            ),
                          ),
                          const SizedBox(width: 8),
                          TextButton.icon(
                            onPressed: () {
                              Navigator.of(context).pop();
                              _showEditProfileModal();
                            },
                            icon: const Icon(Icons.edit_outlined, size: 16),
                            label: const Text('Edit profile'),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      if (_userProfile != null) ...[
                        _ProfileFieldRow(label: 'Designation', value: _userProfile!.designation),
                        const SizedBox(height: 6),
                        _ProfileFieldRow(label: 'Sector', value: _userProfile!.sectorOrRole),
                        const SizedBox(height: 6),
                        _ProfileFieldRow(label: 'Experience', value: _userProfile!.experienceLevel),
                        const SizedBox(height: 6),
                        _ProfileFieldRow(label: 'Age Range', value: _userProfile!.ageRange),
                      ] else ...[
                        const Text(
                          'Profile details pending configuration.',
                          style: TextStyle(color: Color(0xFF64748B), fontSize: 13),
                        ),
                      ],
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

  void _showEditProfileModal() {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) {
        return DraggableScrollableSheet(
          initialChildSize: 0.9,
          minChildSize: 0.5,
          maxChildSize: 0.95,
          expand: false,
          builder: (context, scrollController) {
            return OnboardingPage(
              user: widget.user,
              isFirstTime: false,
              initialProfile: _userProfile,
              scrollController: scrollController,
              onSaved: (updatedProfile) {
                if (mounted) {
                  setState(() => _userProfile = updatedProfile);
                }
              },
            );
          },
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
              userProfile: _userProfile,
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
                      Text(formatSimpleEnglishSummary(concept.summary, _userProfile?.experienceTier)),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 16),
              if (_userProfile != null && (_userProfile!.experienceTier == 'beginner' || _userProfile!.experienceTier == 'junior')) ...[
                Card(
                  color: const Color(0xFFF1F5F9),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                    side: const BorderSide(color: Color(0xFFCBD5E1)),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Icon(Icons.lightbulb_outline, size: 20, color: Color(0xFF1E3A8A)),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'Methodology Primer for Learners',
                                style: Theme.of(context).textTheme.labelLarge?.copyWith(
                                      fontWeight: FontWeight.bold,
                                      color: const Color(0xFF1E3A8A),
                                    ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                _getMethodologyPrimerText(concept.evidenceLevel),
                                style: const TextStyle(
                                  fontSize: 13,
                                  color: Color(0xFF334155),
                                  height: 1.45,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 16),
              ],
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
                        if (_userProfile != null) ...[
                          const SizedBox(height: 14),
                          Container(
                            padding: const EdgeInsets.all(14),
                            decoration: BoxDecoration(
                              color: const Color(0xFFEEF4FF),
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(color: const Color(0xFFC7D7FE)),
                            ),
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Icon(Icons.work_outline, size: 18, color: Color(0xFF1E40AF)),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        'Role Perspective: ${_userProfile!.designation}',
                                        style: const TextStyle(
                                          fontSize: 12,
                                          fontWeight: FontWeight.bold,
                                          color: Color(0xFF1E40AF),
                                        ),
                                      ),
                                      const SizedBox(height: 4),
                                      Text(
                                        _getRolePerspectiveText(_userProfile!.sectorCategory, _userProfile!.designation),
                                        style: const TextStyle(
                                          fontSize: 13,
                                          color: Color(0xFF1E3A8A),
                                          height: 1.45,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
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

  String _getMethodologyPrimerText(String evidenceLevel) {
    final el = evidenceLevel.toLowerCase();
    if (el.contains('meta-analysis') || el.contains('systematic review')) {
      return 'This paper aggregates findings across dozens of independent empirical investigations to identify robust, statistically significant effect sizes.';
    }
    if (el.contains('experiment') || el.contains('trial') || el.contains('randomized')) {
      return 'This study employs controlled experimental methodology with random assignment to isolate causal effects from confounding variables.';
    }
    if (el.contains('survey') || el.contains('observational') || el.contains('correlat')) {
      return 'This research uses quantitative observational data to evaluate associations between behavioral factors in real-world contexts.';
    }
    return 'This peer-reviewed research uses formal academic methodology ($evidenceLevel) to test underlying behavioral mechanisms.';
  }

  String _getRolePerspectiveText(String sectorCategory, String designation) {
    final title = designation.isNotEmpty ? designation : 'professional';
    switch (sectorCategory) {
      case 'technology':
        return 'As a $title in tech and product design, consider how user interface conversational cues, automated messaging, and algorithmic interactions set user expectations.';
      case 'retail':
      case 'fmcg':
        return 'In retail and consumer goods as a $title, evaluate how point-of-sale communication, customer service tone, and packaging narratives shape customer trust.';
      case 'healthcare':
        return 'In healthcare as a $title, consider how empathetic communication protocols and transparent informational framing affect patient engagement.';
      case 'finance':
        return 'In financial services as a $title, focus on how transparent, reliable messaging reduces perceived risk and builds institutional credibility.';
      case 'consulting':
        return 'In consulting and strategy as a $title, analyze how client-facing recommendations translate these behavioral principles into measurable organizational initiatives.';
      case 'academic':
        return 'In academic and research settings as a $title, examine how the study’s theoretical framework and measurement constructs relate to adjacent behavioral literature.';
      case 'marketing':
      default:
        return 'In marketing and brand leadership as a $title, consider how these findings inform your creative positioning, messaging clarity, and relationship-building campaigns.';
    }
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

class UserProfile {
  UserProfile({
    required this.designation,
    required this.sectorOrRole,
    required this.ageRange,
    required this.experienceLevel,
    String? sectorCategory,
    String? experienceTier,
  })  : sectorCategory = sectorCategory ?? _inferSectorCategory(sectorOrRole),
        experienceTier = experienceTier ?? _inferExperienceTier(experienceLevel);

  final String designation;
  final String sectorOrRole;
  final String sectorCategory;
  final String ageRange;
  final String experienceLevel;
  final String experienceTier;

  factory UserProfile.fromMap(Map<String, dynamic> map) {
    return UserProfile(
      designation: (map['designation'] as String? ?? '').trim(),
      sectorOrRole: (map['sectorOrRole'] as String? ?? '').trim(),
      sectorCategory: (map['sectorCategory'] as String? ?? '').trim(),
      ageRange: (map['ageRange'] as String? ?? '').trim(),
      experienceLevel: (map['experienceLevel'] as String? ?? '').trim(),
      experienceTier: (map['experienceTier'] as String? ?? '').trim(),
    );
  }

  Map<String, dynamic> toMap() {
    return {
      'designation': designation,
      'sectorOrRole': sectorOrRole,
      'sectorCategory': sectorCategory,
      'ageRange': ageRange,
      'experienceLevel': experienceLevel,
      'experienceTier': experienceTier,
    };
  }

  static String _inferSectorCategory(String sector) {
    final s = sector.toLowerCase();
    if (s.contains('tech') ||
        s.contains('saas') ||
        s.contains('software') ||
        s.contains('product design') ||
        s.contains('digital product')) {
      return 'technology';
    }
    if (s.contains('retail') ||
        s.contains('e-commerce') ||
        s.contains('ecommerce') ||
        s.contains('store')) {
      return 'retail';
    }
    if (s.contains('fmcg') ||
        s.contains('consumer goods') ||
        s.contains('packaged goods')) {
      return 'fmcg';
    }
    if (s.contains('health') ||
        s.contains('biotech') ||
        s.contains('pharma') ||
        s.contains('medicine') ||
        s.contains('clinical')) {
      return 'healthcare';
    }
    if (s.contains('finan') ||
        s.contains('bank') ||
        s.contains('fintech') ||
        s.contains('invest')) {
      return 'finance';
    }
    if (s.contains('consult') ||
        s.contains('strategy') ||
        s.contains('advisory')) {
      return 'consulting';
    }
    if (s.contains('market') ||
        s.contains('advert') ||
        s.contains('brand') ||
        s.contains('agency') ||
        s.contains('media')) {
      return 'marketing';
    }
    if (s.contains('educat') ||
        s.contains('academ') ||
        s.contains('research') ||
        s.contains('student') ||
        s.contains('profess') ||
        s.contains('univers')) {
      return 'academic';
    }
    return 'general';
  }

  static String _inferExperienceTier(String level) {
    final l = level.toLowerCase();
    if (l.contains('student') ||
        l.contains('early explorer') ||
        l.contains('0–1') ||
        l.contains('0-1')) {
      return 'beginner';
    }
    if (l.contains('associate') ||
        l.contains('junior') ||
        l.contains('1–3') ||
        l.contains('1-3')) {
      return 'junior';
    }
    if (l.contains('mid-level') ||
        l.contains('practitioner') ||
        l.contains('3–7') ||
        l.contains('3-7')) {
      return 'intermediate';
    }
    if (l.contains('senior') ||
        l.contains('lead') ||
        l.contains('7–12') ||
        l.contains('7-12')) {
      return 'senior';
    }
    if (l.contains('executive') ||
        l.contains('director') ||
        l.contains('veteran') ||
        l.contains('12+')) {
      return 'executive';
    }
    return 'intermediate';
  }
}

class _ProfileFieldRow extends StatelessWidget {
  const _ProfileFieldRow({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 90,
          child: Text(
            label,
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w500,
              color: Color(0xFF64748B),
            ),
          ),
        ),
        Expanded(
          child: Text(
            value,
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w600,
              color: Color(0xFF1E293B),
            ),
          ),
        ),
      ],
    );
  }
}

const Map<String, String> safeAcademicGlossaryFallback = {
  'discriminant validity': 'evidence that two concepts are genuinely different',
  'convergent validity': 'evidence that two related measures agree with each other',
  'meta-analysis': 'a study combining data from multiple experiments',
  'cognitive structure': 'how knowledge is organized in the mind',
};

String formatSimpleEnglishSummary(String text, [String? experienceTier]) {
  if (text.isEmpty) return text;
  var result = text;

  if (experienceTier == 'senior' || experienceTier == 'executive') {
    // For senior / executive audience, remove parenthetical glossing of standard terms to keep presentation concise
    for (final entry in safeAcademicGlossaryFallback.entries) {
      final term = entry.key;
      final explanation = entry.value;
      final glossedPattern = RegExp(
        '\\b(${RegExp.escape(term)})\\s*\\(${RegExp.escape(explanation)}\\)',
        caseSensitive: false,
      );
      result = result.replaceAllMapped(glossedPattern, (m) => m.group(1)!);
    }
    return result;
  }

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
    this.userProfile,
  });

  final Concept concept;
  final ScrollController scrollController;
  final UserProfile? userProfile;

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

  static const Map<String, List<String>> _sectorToProfKeys = {
    'technology': ['product_design', 'business'],
    'marketing': ['marketing', 'business'],
    'retail': ['marketing', 'business'],
    'fmcg': ['marketing', 'business'],
    'healthcare': ['medicine', 'psychology'],
    'finance': ['business', 'marketing'],
    'consulting': ['business', 'marketing'],
    'academic': ['education', 'psychology'],
  };

  List<MapEntry<String, String>> _orderedApplications() {
    final entries = concept.professionalApplications.entries.toList();
    if (userProfile == null) return entries;

    final targetKeys = _sectorToProfKeys[userProfile!.sectorCategory] ?? ['marketing'];
    entries.sort((a, b) {
      final aMatch = targetKeys.contains(a.key);
      final bMatch = targetKeys.contains(b.key);
      if (aMatch && !bMatch) return -1;
      if (!aMatch && bMatch) return 1;
      return 0;
    });
    return entries;
  }

  bool _isRecommended(String key) {
    if (userProfile == null) return false;
    final targetKeys = _sectorToProfKeys[userProfile!.sectorCategory] ?? ['marketing'];
    return targetKeys.contains(key);
  }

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
            for (final entry in _orderedApplications()) ...[
              _buildProfessionCard(
                context,
                entry.key,
                entry.value,
                isRecommended: _isRecommended(entry.key),
              ),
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

  Widget _buildProfessionCard(
    BuildContext context,
    String key,
    String content, {
    bool isRecommended = false,
  }) {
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
        color: isRecommended ? const Color(0xFFF0FDF4) : Colors.white,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: isRecommended ? const Color(0xFF86EFAC) : const Color(0xFFE2E8F0),
          width: isRecommended ? 1.5 : 1.0,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (isRecommended && userProfile != null) ...[
            Container(
              margin: const EdgeInsets.only(bottom: 8),
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
              decoration: BoxDecoration(
                color: const Color(0xFFDCFCE7),
                borderRadius: BorderRadius.circular(6),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.star, size: 14, color: Color(0xFF15803D)),
                  const SizedBox(width: 4),
                  Flexible(
                    child: Text(
                      'Recommended for your sector (${userProfile!.sectorOrRole.isNotEmpty ? userProfile!.sectorOrRole : userProfile!.designation})',
                      style: const TextStyle(
                        fontSize: 11.5,
                        fontWeight: FontWeight.w600,
                        color: Color(0xFF15803D),
                      ),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
            ),
          ],
          Row(
            children: [
              Icon(icon, size: 20, color: isRecommended ? const Color(0xFF15803D) : const Color(0xFF2563EB)),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  label,
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 15,
                    color: isRecommended ? const Color(0xFF14532D) : const Color(0xFF0F172A),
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
