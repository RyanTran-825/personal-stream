import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:media_kit/media_kit.dart';
import 'package:media_kit_video/media_kit_video.dart' as mkv;

import '../models/video.dart';
import '../services/auth.dart';
import '../services/catalog_service.dart';

class PlayerScreen extends StatefulWidget {
  final Video video;
  const PlayerScreen({super.key, required this.video});

  @override
  State<PlayerScreen> createState() => _PlayerScreenState();
}

class _PlayerScreenState extends State<PlayerScreen> {
  // Bộ đệm lớn giúp phát mượt khi mạng chập chờn
  late final Player _player = Player(
    configuration: const PlayerConfiguration(bufferSize: 64 * 1024 * 1024),
  );
  late final mkv.VideoController _controller = mkv.VideoController(_player);
  final _focus = FocusNode();
  Timer? _saveTimer;
  String? _osd; // thông báo nhỏ khi tua/tạm dừng bằng remote
  Timer? _osdTimer;

  @override
  void initState() {
    super.initState();
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
    _start();
    _saveTimer =
        Timer.periodic(const Duration(seconds: 10), (_) => _saveProgress());
  }

  Future<void> _start() async {
    final resume = await ProgressStore.get(widget.video.id);
    await _player.open(Media(widget.video.hlsUrl.toString(), httpHeaders: Auth.headers), play: false);
    if (resume > Duration.zero) {
      // chờ biết thời lượng rồi mới tua tới chỗ xem dở
      await _player.stream.duration.firstWhere((d) => d > Duration.zero);
      await _player.seek(resume);
      _flash('Xem tiếp từ ${formatDuration(resume)}');
    }
    await _player.play();
  }

  Future<void> _saveProgress() => ProgressStore.save(
      widget.video.id, _player.state.position, _player.state.duration);

  void _flash(String text) {
    setState(() => _osd = text);
    _osdTimer?.cancel();
    _osdTimer = Timer(const Duration(milliseconds: 1500), () {
      if (mounted) setState(() => _osd = null);
    });
  }

  void _seekBy(int seconds) {
    final target = _player.state.position + Duration(seconds: seconds);
    final clamped = target < Duration.zero ? Duration.zero : target;
    _player.seek(clamped);
    _flash(
        '${seconds > 0 ? '+' : ''}${seconds}s  •  ${formatDuration(clamped)}');
  }

  // Điều khiển bằng remote TV / bàn phím
  KeyEventResult _onKey(FocusNode node, KeyEvent e) {
    if (e is! KeyDownEvent && e is! KeyRepeatEvent)
      return KeyEventResult.ignored;
    final k = e.logicalKey;
    if (k == LogicalKeyboardKey.arrowRight ||
        k == LogicalKeyboardKey.mediaFastForward) {
      _seekBy(10);
    } else if (k == LogicalKeyboardKey.arrowLeft ||
        k == LogicalKeyboardKey.mediaRewind) {
      _seekBy(-10);
    } else if (k == LogicalKeyboardKey.arrowUp) {
      _seekBy(60);
    } else if (k == LogicalKeyboardKey.arrowDown) {
      _seekBy(-60);
    } else if (e is KeyDownEvent &&
        (k == LogicalKeyboardKey.select ||
            k == LogicalKeyboardKey.enter ||
            k == LogicalKeyboardKey.space ||
            k == LogicalKeyboardKey.mediaPlayPause)) {
      _player.playOrPause();
      _flash(_player.state.playing ? 'Tạm dừng' : 'Phát');
    } else {
      return KeyEventResult.ignored;
    }
    return KeyEventResult.handled;
  }

  @override
  void dispose() {
    _saveTimer?.cancel();
    _osdTimer?.cancel();
    _saveProgress();
    _player.dispose();
    _focus.dispose();
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      body: Focus(
        focusNode: _focus,
        autofocus: true,
        onKeyEvent: _onKey,
        child: Stack(children: [
          Positioned.fill(child: mkv.Video(controller: _controller)),
          // nút quay lại + tiêu đề
          SafeArea(
            child: Row(children: [
              IconButton(
                icon: const Icon(Icons.arrow_back, color: Colors.white),
                onPressed: () => Navigator.of(context).pop(),
              ),
              Expanded(
                child: Text(widget.video.fullTitle,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(color: Colors.white, fontSize: 16)),
              ),
            ]),
          ),
          if (_osd != null)
            Align(
              alignment: const Alignment(0, -0.6),
              child: Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                decoration: BoxDecoration(
                    color: Colors.black54,
                    borderRadius: BorderRadius.circular(20)),
                child: Text(_osd!,
                    style: const TextStyle(color: Colors.white, fontSize: 18)),
              ),
            ),
        ]),
      ),
    );
  }
}
