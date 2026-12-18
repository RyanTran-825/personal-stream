import 'package:flutter/material.dart';

import '../models/video.dart';
import '../services/auth.dart';

/// Thẻ video. Có trạng thái "đang được chọn" rõ ràng để dùng remote TV (D-pad).
class VideoCard extends StatefulWidget {
  final Video video;
  final Duration? progress;
  final bool autofocus;
  final bool showSeries;
  final VoidCallback onTap;

  const VideoCard({
    super.key,
    required this.video,
    required this.onTap,
    this.progress,
    this.autofocus = false,
    this.showSeries = false,
  });

  @override
  State<VideoCard> createState() => _VideoCardState();
}

class _VideoCardState extends State<VideoCard> {
  bool _focused = false;

  @override
  Widget build(BuildContext context) {
    final v = widget.video;
    final scheme = Theme.of(context).colorScheme;
    final ratio = (widget.progress != null && v.duration.inSeconds > 0)
        ? widget.progress!.inSeconds / v.duration.inSeconds
        : null;

    return AnimatedScale(
      scale: _focused ? 1.05 : 1.0,
      duration: const Duration(milliseconds: 120),
      child: InkWell(
        autofocus: widget.autofocus,
        onTap: widget.onTap,
        onFocusChange: (f) {
          setState(() => _focused = f);
          if (f) Scrollable.ensureVisible(context, alignment: 0.5, duration: const Duration(milliseconds: 200));
        },
        borderRadius: BorderRadius.circular(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            AspectRatio(
              aspectRatio: 16 / 9,
              child: Container(
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(
                    color: _focused ? scheme.primary : Colors.transparent,
                    width: 3,
                  ),
                ),
                clipBehavior: Clip.antiAlias,
                child: Stack(fit: StackFit.expand, children: [
                  Image.network(
                    v.thumbUrl.toString(),
                    headers: Auth.headers,
                    fit: BoxFit.cover,
                    errorBuilder: (_, __, ___) => Container(
                      color: scheme.surfaceContainerHighest,
                      child: const Icon(Icons.movie, size: 40),
                    ),
                  ),
                  Positioned(
                    right: 6,
                    bottom: 8,
                    child: _badge('${v.bestQuality}  ${formatDuration(v.duration)}'),
                  ),
                  if (ratio != null)
                    Align(
                      alignment: Alignment.bottomCenter,
                      child: LinearProgressIndicator(
                        value: ratio.clamp(0.0, 1.0),
                        minHeight: 4,
                        backgroundColor: Colors.black45,
                      ),
                    ),
                ]),
              ),
            ),
            const SizedBox(height: 8),
            Text(
              widget.showSeries ? v.fullTitle : v.title,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                fontWeight: _focused ? FontWeight.w600 : FontWeight.w500,
                color: _focused ? scheme.primary : null,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _badge(String text) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
        decoration: BoxDecoration(color: Colors.black87, borderRadius: BorderRadius.circular(4)),
        child: Text(text, style: const TextStyle(fontSize: 12, color: Colors.white)),
      );
}
