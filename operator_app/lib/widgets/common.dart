import 'package:flutter/material.dart';
import '../theme/app_theme.dart';
import '../models/models.dart';
import 'brand.dart';

export 'brand.dart';

/// Gold pill, night-green label: the website's `.btn--gold`.
class PrimaryButton extends StatelessWidget {
  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;
  final bool loading;
  final bool expand;

  const PrimaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
    this.loading = false,
    this.expand = true,
  });

  @override
  Widget build(BuildContext context) {
    final child = loading
        ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2.4, color: AppColors.night))
        : Row(
            mainAxisSize: MainAxisSize.min,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (icon != null) ...[Icon(icon, size: 18, color: AppColors.night), const SizedBox(width: 8)],
              Flexible(
                child: Text(label,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                        color: AppColors.night, fontWeight: FontWeight.w700, fontSize: 15, fontFamily: AppFonts.body)),
              ),
            ],
          );

    final button = ElevatedButton(
      onPressed: loading ? null : onPressed,
      style: ElevatedButton.styleFrom(
        backgroundColor: AppColors.gold,
        foregroundColor: AppColors.night,
        disabledBackgroundColor: AppColors.gold.withValues(alpha: 0.55),
        elevation: 0,
        minimumSize: const Size(0, 52),
        padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 15),
        shape: const StadiumBorder(),
      ),
      child: child,
    );

    return expand ? SizedBox(width: double.infinity, child: button) : button;
  }
}

/// Outlined pill: the website's "All quiet places →" style.
class GhostButton extends StatelessWidget {
  final String label;
  final VoidCallback? onPressed;
  final Color borderColor;
  final Color textColor;

  const GhostButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.borderColor = AppColors.lineOnDark,
    this.textColor = AppColors.textOnDark,
  });

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: double.infinity,
      child: OutlinedButton(
        onPressed: onPressed,
        style: OutlinedButton.styleFrom(
          foregroundColor: textColor,
          minimumSize: const Size(0, 50),
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
          side: BorderSide(color: borderColor, width: 1.2),
          shape: const StadiumBorder(),
        ),
        child: Text(label,
            style: TextStyle(color: textColor, fontWeight: FontWeight.w700, fontSize: 14.5, fontFamily: AppFonts.body)),
      ),
    );
  }
}

/// White card, 18px corners, the website's soft two-layer shadow.
/// On a dark [color] it drops the shadow and uses a hairline instead.
class SmartCard extends StatelessWidget {
  final Widget child;
  final EdgeInsets padding;
  final Color color;
  final VoidCallback? onTap;
  final Color? borderColor;

  const SmartCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(16),
    this.color = AppColors.card,
    this.onTap,
    this.borderColor,
  });

  @override
  Widget build(BuildContext context) {
    final dark = color.computeLuminance() < 0.2;
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(AppShape.radius),
        boxShadow: dark ? null : AppShape.shadow1,
      ),
      child: Material(
        color: color,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppShape.radius),
          side: BorderSide(color: borderColor ?? (dark ? AppColors.lineOnDark : AppColors.granite100.withValues(alpha: 0.6))),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(onTap: onTap, child: Padding(padding: padding, child: child)),
      ),
    );
  }
}

/// Filter chip: night-green when chosen, white with a hairline otherwise.
class PillTag extends StatelessWidget {
  final String label;
  final bool selected;
  final VoidCallback? onTap;

  const PillTag({super.key, required this.label, this.selected = false, this.onTap});

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      selected: selected,
      child: GestureDetector(
        onTap: onTap,
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 180),
          curve: const Cubic(.2, .7, .2, 1),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
          decoration: BoxDecoration(
            color: selected ? AppColors.night : AppColors.spray,
            borderRadius: BorderRadius.circular(AppShape.pill),
            border: Border.all(color: selected ? AppColors.night : AppColors.granite100),
          ),
          child: Text(
            label,
            style: TextStyle(
              color: selected ? Colors.white : AppColors.granite700,
              fontWeight: FontWeight.w700,
              fontSize: 13,
              fontFamily: AppFonts.body,
            ),
          ),
        ),
      ),
    );
  }
}

class RatingBadge extends StatelessWidget {
  final double rating;
  final int? reviews;
  final Color color;
  const RatingBadge({super.key, required this.rating, this.reviews, this.color = AppColors.textOnLight});

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        const Icon(Icons.star_rounded, size: 17, color: AppColors.gold),
        const SizedBox(width: 3),
        Text(rating.toStringAsFixed(1),
            style: TextStyle(color: color, fontWeight: FontWeight.w800, fontSize: 13, fontFamily: AppFonts.body)),
        if (reviews != null) ...[
          const SizedBox(width: 3),
          Text('($reviews)',
              style: TextStyle(color: color.withValues(alpha: 0.65), fontSize: 13, fontFamily: AppFonts.body)),
        ],
      ],
    );
  }
}

/// Where a photo sits. Shows [imageUrl] when the backend has one; otherwise
/// the website's placeholder: a tinted brick wall with the gold frieze across
/// it and the category's icon, faint, in the middle.
class PhotoBlock extends StatelessWidget {
  final PlaceholderPhoto photo;
  final double? height;
  final BorderRadius radius;
  final String? imageUrl;
  final bool frieze;

  const PhotoBlock({
    super.key,
    required this.photo,
    this.height,
    this.radius = const BorderRadius.all(Radius.circular(AppShape.radius)),
    this.imageUrl,
    this.frieze = true,
  });

  @override
  Widget build(BuildContext context) {
    final placeholder = _Placeholder(photo: photo, height: height, frieze: frieze);
    return ClipRRect(
      borderRadius: radius,
      child: SizedBox(
        height: height,
        width: double.infinity,
        child: (imageUrl == null || imageUrl!.isEmpty)
            ? placeholder
            : Image.network(
                imageUrl!,
                fit: BoxFit.cover,
                errorBuilder: (_, __, ___) => placeholder,
                loadingBuilder: (_, child, progress) => progress == null ? child : placeholder,
              ),
      ),
    );
  }
}

class _Placeholder extends StatelessWidget {
  final PlaceholderPhoto photo;
  final double? height;
  final bool frieze;
  const _Placeholder({required this.photo, this.height, this.frieze = true});

  @override
  Widget build(BuildContext context) {
    final top = photo.gradient.first;
    final bottom = photo.gradient.length > 1 ? photo.gradient.last : Color.lerp(top, AppColors.night, 0.7)!;
    return LayoutBuilder(builder: (context, c) {
      final h = c.maxHeight.isFinite ? c.maxHeight : (height ?? 180);
      return Stack(
        fit: StackFit.expand,
        children: [
          DecoratedBox(
            decoration: BoxDecoration(
              gradient: RadialGradient(
                center: const Alignment(0.55, -0.7),
                radius: 1.2,
                colors: [Color.lerp(top, Colors.white, 0.12)!, top, bottom],
                stops: const [0, 0.45, 1],
              ),
            ),
          ),
          const CustomPaint(painter: BrickPainter()),
          if (frieze)
            Positioned(
              left: 0,
              right: 0,
              top: h * 0.68,
              child: const Frieze(),
            ),
          if (frieze)
            Positioned(
              left: 0,
              right: 0,
              bottom: 0,
              height: h * 0.32 - 4,
              child: ColoredBox(color: Colors.black.withValues(alpha: 0.28)),
            ),
          Align(
            alignment: Alignment(0, frieze ? -0.25 : 0),
            child: Icon(photo.icon, size: (h * 0.24).clamp(26, 64), color: Colors.white.withValues(alpha: 0.28)),
          ),
        ],
      );
    });
  }
}

/// A status chip ("Confirmed", "Live"…).
class StatusPill extends StatelessWidget {
  final String label;
  final Color bg;
  final Color fg;
  const StatusPill({super.key, required this.label, required this.bg, required this.fg});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(AppShape.pill)),
      child: Text(label, style: TextStyle(color: fg, fontWeight: FontWeight.w700, fontSize: 12, fontFamily: AppFonts.body)),
    );
  }
}

/// The website's section opening: a gold eyebrow over a serif heading, with
/// an optional outlined "See all →" pill on the right.
class SectionHeading extends StatelessWidget {
  final String title;
  final String? eyebrow;
  final String? action;
  final VoidCallback? onAction;
  final Color color;

  const SectionHeading({
    super.key,
    required this.title,
    this.eyebrow,
    this.action,
    this.onAction,
    this.color = AppColors.textOnLight,
  });

  @override
  Widget build(BuildContext context) {
    final dark = color.computeLuminance() > 0.5;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (eyebrow != null) ...[Eyebrow(eyebrow!, onDark: dark), const SizedBox(height: 6)],
              Text(title, style: Theme.of(context).textTheme.headlineMedium?.copyWith(color: color)),
            ],
          ),
        ),
        if (action != null) ...[
          const SizedBox(width: 12),
          LinkPill(label: action!, onTap: onAction, onDark: dark),
        ],
      ],
    );
  }
}

/// Small outlined pill with an arrow: "See every host →".
class LinkPill extends StatelessWidget {
  final String label;
  final VoidCallback? onTap;
  final bool onDark;
  const LinkPill({super.key, required this.label, this.onTap, this.onDark = false});

  @override
  Widget build(BuildContext context) {
    final fg = onDark ? Colors.white : AppColors.night;
    return Material(
      color: Colors.transparent,
      shape: StadiumBorder(side: BorderSide(color: onDark ? AppColors.lineOnDark : AppColors.granite300)),
      child: InkWell(
        customBorder: const StadiumBorder(),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
          child: Row(mainAxisSize: MainAxisSize.min, children: [
            Text(label, style: TextStyle(color: fg, fontWeight: FontWeight.w700, fontSize: 13, fontFamily: AppFonts.body)),
            const SizedBox(width: 6),
            Icon(Icons.arrow_forward_rounded, size: 15, color: fg),
          ]),
        ),
      ),
    );
  }
}

/// How busy a place is, as on the website's cards: four rising bars and a word.
enum Crowd { quiet, steady, busy, saturated }

class CrowdPill extends StatelessWidget {
  final Crowd level;
  final bool onPhoto;
  final String? suffix;
  const CrowdPill({super.key, this.level = Crowd.quiet, this.onPhoto = true, this.suffix});

  /// Reads the backend's word for it; null when there is nothing to show.
  static Crowd? parse(String? value) {
    switch ((value ?? '').toLowerCase()) {
      case 'quiet':
        return Crowd.quiet;
      case 'steady':
        return Crowd.steady;
      case 'busy':
        return Crowd.busy;
      case 'saturated':
      case 'full':
        return Crowd.saturated;
    }
    return null;
  }

  static const _labels = {Crowd.quiet: 'Quiet', Crowd.steady: 'Steady', Crowd.busy: 'Busy', Crowd.saturated: 'Full'};
  static const _colors = {
    Crowd.quiet: AppColors.crowdQuiet,
    Crowd.steady: AppColors.crowdSteady,
    Crowd.busy: AppColors.crowdBusy,
    Crowd.saturated: AppColors.crowdSaturated,
  };

  @override
  Widget build(BuildContext context) {
    final filled = level.index + 1;
    final on = onPhoto ? const Color(0xFF7FD3A6) : _colors[level]!;
    final off = onPhoto ? Colors.white.withValues(alpha: 0.3) : AppColors.granite300;
    final text = onPhoto ? Colors.white : _colors[level]!;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
      decoration: BoxDecoration(
        color: onPhoto ? AppColors.night.withValues(alpha: 0.72) : Colors.transparent,
        borderRadius: BorderRadius.circular(AppShape.pill),
      ),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        for (var i = 0; i < 4; i++)
          Container(
            width: 3,
            height: 4.0 + i * 2.4,
            margin: const EdgeInsets.only(right: 2),
            decoration: BoxDecoration(color: i < filled ? on : off, borderRadius: BorderRadius.circular(1)),
          ),
        const SizedBox(width: 5),
        Text('${_labels[level]}${suffix == null ? '' : ' · $suffix'}',
            style: TextStyle(color: text, fontWeight: FontWeight.w700, fontSize: 12, fontFamily: AppFonts.body)),
      ]),
    );
  }
}

/// The small dark chip on a photo's top-left corner: icon and category.
class PhotoChip extends StatelessWidget {
  final String label;
  final IconData icon;
  const PhotoChip({super.key, required this.label, required this.icon});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
      decoration: BoxDecoration(color: AppColors.night.withValues(alpha: 0.72), borderRadius: BorderRadius.circular(AppShape.pill)),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(icon, size: 13, color: Colors.white),
        const SizedBox(width: 5),
        Text(label, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 12, fontFamily: AppFonts.body)),
      ]),
    );
  }
}

/// The dashed rule the website draws above a card's price row.
class DashedRule extends StatelessWidget {
  final Color color;
  const DashedRule({super.key, this.color = AppColors.granite100});

  @override
  Widget build(BuildContext context) {
    return SizedBox(height: 1, width: double.infinity, child: CustomPaint(painter: _DashPainter(color)));
  }
}

class _DashPainter extends CustomPainter {
  final Color color;
  _DashPainter(this.color);

  @override
  void paint(Canvas canvas, Size size) {
    final p = Paint()
      ..color = color
      ..strokeWidth = 1;
    for (double x = 0; x < size.width; x += 6) {
      canvas.drawLine(Offset(x, 0), Offset((x + 3).clamp(0, size.width), 0), p);
    }
  }

  @override
  bool shouldRepaint(_DashPainter old) => old.color != color;
}

/// A price as the website sets it: serif figure, small muted unit.
class PriceTag extends StatelessWidget {
  final double amount;
  final String unit;
  final double size;
  final Color color;
  const PriceTag({super.key, required this.amount, this.unit = 'person', this.size = 22, this.color = AppColors.night});

  @override
  Widget build(BuildContext context) {
    final whole = amount == amount.roundToDouble();
    return Text.rich(TextSpan(children: [
      TextSpan(
        text: '\$${amount.toStringAsFixed(whole ? 0 : 2)}',
        style: TextStyle(fontFamily: AppFonts.display, fontSize: size, color: color, letterSpacing: -0.3),
      ),
      TextSpan(
        text: ' / $unit',
        style: TextStyle(
            fontFamily: AppFonts.body, fontSize: 13, color: color.withValues(alpha: 0.6), fontWeight: FontWeight.w500),
      ),
    ]));
  }
}

/// Dashboard figure, as in the website's host portal: a small label with an
/// icon over a serif amount. Sits on a night-green panel.
class StatTile extends StatelessWidget {
  final String value;
  final String label;
  final IconData icon;
  final Color accent;
  const StatTile({super.key, required this.value, required this.label, required this.icon, this.accent = AppColors.gold});

  @override
  Widget build(BuildContext context) {
    return SmartCard(
      color: AppColors.night2,
      borderColor: AppColors.lineOnDark,
      padding: const EdgeInsets.fromLTRB(13, 12, 13, 13),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(children: [
            Icon(icon, size: 13, color: accent),
            const SizedBox(width: 5),
            Expanded(
              child: Text(label.toUpperCase(),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                      fontFamily: AppFonts.body, fontSize: 10, fontWeight: FontWeight.w700, letterSpacing: 1, color: accent)),
            ),
          ]),
          const SizedBox(height: 8),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(value, style: AppTheme.onDarkTextTheme.headlineMedium),
          ),
        ],
      ),
    );
  }
}

/// Minimal bar chart so dashboards need no chart library.
class MiniBarChart extends StatelessWidget {
  final List<double> values;
  final Color color;
  final double height;
  const MiniBarChart({super.key, required this.values, this.color = AppColors.msasa, this.height = 90});

  @override
  Widget build(BuildContext context) {
    if (values.isEmpty) return SizedBox(height: height);
    final maxV = values.reduce((a, b) => a > b ? a : b);
    return SizedBox(
      height: height,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: values
            .map((v) => Expanded(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 3),
                    child: AnimatedContainer(
                      duration: const Duration(milliseconds: 300),
                      height: maxV <= 0 ? 4 : height * (v / maxV).clamp(0.05, 1.0),
                      decoration: BoxDecoration(
                        color: color,
                        borderRadius: const BorderRadius.vertical(top: Radius.circular(5)),
                      ),
                    ),
                  ),
                ))
            .toList(),
      ),
    );
  }
}

/// The website's "where the money goes" bar: one rounded track split into
/// coloured parts, with a legend row per part.
class SplitBar extends StatelessWidget {
  final List<({String label, double amount, Color color})> parts;
  final bool onDark;
  const SplitBar({super.key, required this.parts, this.onDark = false});

  @override
  Widget build(BuildContext context) {
    final total = parts.fold<double>(0, (s, p) => s + p.amount);
    final text = onDark ? Colors.white : AppColors.inkText;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        ClipRRect(
          borderRadius: BorderRadius.circular(AppShape.radiusSm),
          child: SizedBox(
            height: 12,
            child: Row(
              children: [
                for (final p in parts)
                  if (p.amount > 0)
                    Expanded(
                      flex: (p.amount / (total <= 0 ? 1 : total) * 1000).round().clamp(1, 1000),
                      child: Container(color: p.color, margin: const EdgeInsets.only(right: 2)),
                    ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 10),
        for (final p in parts)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: Row(children: [
              Container(width: 10, height: 10, decoration: BoxDecoration(color: p.color, borderRadius: BorderRadius.circular(2))),
              const SizedBox(width: 8),
              Expanded(child: Text(p.label, style: TextStyle(fontFamily: AppFonts.body, fontSize: 13, color: text))),
              Text('\$${p.amount.toStringAsFixed(2)}',
                  style: TextStyle(fontFamily: AppFonts.mono, fontSize: 12.5, color: text, fontWeight: FontWeight.w500)),
            ]),
          ),
      ],
    );
  }
}

/// The website's mobile bottom bar: white, a hairline on top, labels in
/// granite and the current tab in msasa green.
class PortalNavBar extends StatelessWidget {
  final int index;
  final List<({IconData icon, IconData active, String label})> items;
  final ValueChanged<int> onTap;
  const PortalNavBar({super.key, required this.index, required this.items, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: const BoxDecoration(
        color: Color(0xF7FFFFFF),
        border: Border(top: BorderSide(color: AppColors.granite100)),
      ),
      child: SafeArea(
        top: false,
        child: Row(
          children: List.generate(items.length, (i) {
            final active = i == index;
            final item = items[i];
            final color = active ? AppColors.msasa : AppColors.granite700;
            return Expanded(
              child: Semantics(
                selected: active,
                button: true,
                label: item.label,
                excludeSemantics: true,
                child: InkWell(
                  onTap: () => onTap(i),
                  child: Padding(
                    padding: const EdgeInsets.only(top: 9, bottom: 8),
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      Icon(active ? item.active : item.icon, color: color, size: 22),
                      const SizedBox(height: 2),
                      FittedBox(
                        fit: BoxFit.scaleDown,
                        child: Text(item.label,
                            style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w700, fontFamily: AppFonts.body)),
                      ),
                    ]),
                  ),
                ),
              ),
            );
          }),
        ),
      ),
    );
  }
}
