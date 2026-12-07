import 'package:flutter/material.dart';
import '../theme/app_theme.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';
import 'register_screen.dart';
import 'operator_home_shell.dart';
import 'admin_home_shell.dart';

/// Operator / admin sign-in. This screen — and everything reachable from
/// it — never appears in the traveler app.
class LoginScreen extends StatefulWidget {
  final UserRole role;
  const LoginScreen({super.key, required this.role});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _obscure = true;
  bool _loading = false;
  String? _error;

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  /// Checks the username and password with the backend. Only a correct pair
  /// for an account with this role gets past this screen.
  Future<void> _signIn() async {
    FocusScope.of(context).unfocus();
    if (_email.text.trim().isEmpty || _password.text.isEmpty) {
      setState(() => _error = 'Enter your username and password.');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      await ApiService.login(_email.text, _password.text, widget.role);
      if (!mounted) return;
      Navigator.of(context).pushAndRemoveUntil(
        MaterialPageRoute(
          builder: (_) => widget.role == UserRole.admin ? const AdminHomeShell() : const OperatorHomeShell(),
        ),
        (route) => false,
      );
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isAdmin = widget.role == UserRole.admin;
    return Scaffold(
      backgroundColor: AppColors.ink,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(24, 20, 24, 28),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              IconButton(
                onPressed: () => Navigator.pop(context),
                icon: const Icon(Icons.arrow_back_ios_new_rounded, color: AppColors.textOnDark, size: 18),
                padding: EdgeInsets.zero,
              ),
              const SizedBox(height: 12),
              const BrandWordmark(),
              const SizedBox(height: 28),
              Text(isAdmin ? 'Administrator sign in' : 'Operator sign in', style: AppTheme.onDarkTextTheme.displayMedium),
              const SizedBox(height: 6),
              Text(
                isAdmin
                    ? 'Restricted access for Smart Dzimbabwe platform staff.'
                    : 'Manage your listings, bookings and payouts.',
                style: AppTheme.onDarkTextTheme.bodyMedium,
              ),
              const SizedBox(height: 28),
              Expanded(
                child: ListView(
                  children: [
                    _darkField(controller: _email, label: 'Username or email', icon: Icons.alternate_email_rounded),
                    const SizedBox(height: 14),
                    _darkField(
                      controller: _password,
                      label: 'Password',
                      icon: Icons.lock_outline_rounded,
                      obscure: _obscure,
                      suffix: IconButton(
                        icon: Icon(_obscure ? Icons.visibility_off_outlined : Icons.visibility_outlined,
                            color: AppColors.textOnDarkMuted, size: 19),
                        onPressed: () => setState(() => _obscure = !_obscure),
                      ),
                    ),
                    if (_error != null) ...[
                      const SizedBox(height: 14),
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: AppColors.red.withValues(alpha: 0.16),
                          borderRadius: BorderRadius.circular(AppShape.radiusSm),
                        ),
                        child: Text(_error!,
                            style: const TextStyle(color: Colors.white, fontFamily: AppFonts.body, fontSize: 13.5)),
                      ),
                    ],
                    const SizedBox(height: 14),
                    Text(
                      isAdmin
                          ? 'Forgot your password? Another platform admin can reset it in the staff console.'
                          : 'Forgot your password? Ask Smart Dzimbabwe support to reset it.',
                      style: AppTheme.onDarkTextTheme.bodySmall,
                    ),
                  ],
                ),
              ),
              PrimaryButton(label: isAdmin ? 'Sign in' : 'Sign in to dashboard', onPressed: _signIn, loading: _loading),
              if (!isAdmin) ...[
                const SizedBox(height: 14),
                Center(
                  child: Wrap(children: [
                    Text("New operator? ", style: AppTheme.onDarkTextTheme.bodyMedium),
                    GestureDetector(
                      onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const RegisterScreen())),
                      child: const Text('Register your business',
                          style: TextStyle(color: AppColors.gold, fontFamily: 'HankenGrotesk', fontWeight: FontWeight.w700, fontSize: 13.5)),
                    ),
                  ]),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _darkField({
    required TextEditingController controller,
    required String label,
    required IconData icon,
    bool obscure = false,
    Widget? suffix,
  }) {
    return TextField(
      controller: controller,
      obscureText: obscure,
      autocorrect: false,
      enableSuggestions: !obscure,
      onSubmitted: obscure ? (_) => _signIn() : null,
      style: const TextStyle(color: AppColors.textOnDark, fontFamily: 'HankenGrotesk'),
      decoration: InputDecoration(
        filled: true,
        fillColor: AppColors.inkPanel,
        prefixIcon: Icon(icon, color: AppColors.textOnDarkMuted, size: 19),
        suffixIcon: suffix,
        labelText: label,
        labelStyle: const TextStyle(color: AppColors.textOnDarkMuted, fontFamily: 'HankenGrotesk', fontSize: 13),
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide.none),
        enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: const BorderSide(color: AppColors.lineOnDark)),
        focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: const BorderSide(color: AppColors.gold, width: 1.6)),
      ),
    );
  }
}
