import 'package:flutter/material.dart';

import '../models/video.dart';
import '../services/auth.dart';
import '../services/catalog_service.dart';
import '../widgets/video_card.dart';
import 'player_screen.dart';

class HomeScreen extends StatefulWidget {
  final String catalogUrl;
  const HomeScreen({super.key, required this.catalogUrl});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  late final CatalogService _service = CatalogService(widget.catalogUrl);
  Catalog? _catalog;
  Map<String, Duration> _progress = {};
  Object? _error;
  String _query = '';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final c = await _service.load();
      final p = await ProgressStore.all(c.videos.map((v) => v.id));
      if (!mounted) return;
      setState(() {
        _catalog = c;
        _progress = p;
        _error = null;
      });
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = e;
          if (e is UnauthorizedException) _catalog = null;
        });
      }
    }
  }

  Future<void> _open(Video v) async {
    await Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => PlayerScreen(video: v)),
    );
    final p = await ProgressStore.all(_catalog!.videos.map((v) => v.id));
    if (mounted) setState(() => _progress = p);
  }

  Future<void> _askToken() async {
    final ctrl = TextEditingController(text: Auth.token);
    final value = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Mã truy cập'),
        content: TextField(
          controller: ctrl,
          autofocus: true,
          decoration: const InputDecoration(hintText: 'Nhập mã được cấp'),
          onSubmitted: (s) => Navigator.pop(ctx, s),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Huỷ')),
          FilledButton(onPressed: () => Navigator.pop(ctx, ctrl.text), child: const Text('Lưu')),
        ],
      ),
    );
    if (value != null) {
      await Auth.save(value);
      setState(() => _error = null);
      await _load();
    }
  }

  /// Gom video theo series, giữ thứ tự xuất hiện; trong series xếp theo số tập.
  List<MapEntry<String, List<Video>>> _groupBySeries(List<Video> videos) {
    final groups = <String, List<Video>>{};
    for (final v in videos) {
      groups.putIfAbsent(v.series ?? 'Video khác', () => []).add(v);
    }
    for (final list in groups.values) {
      list.sort((a, b) => (a.episode ?? 0).compareTo(b.episode ?? 0));
    }
    return groups.entries.toList();
  }

  @override
  Widget build(BuildContext context) {
    final catalog = _catalog;
    if (catalog == null) return Scaffold(body: Center(child: _statusView()));

    final q = _query.toLowerCase();
    final results = q.isEmpty
        ? const <Video>[]
        : catalog.videos.where((v) => v.fullTitle.toLowerCase().contains(q)).toList();
    final continueWatching =
        catalog.videos.where((v) => _progress.containsKey(v.id)).toList();
    final groups = _groupBySeries(catalog.videos);
    var autofocusUsed = false;
    bool takeAutofocus() => autofocusUsed ? false : (autofocusUsed = true);

    return Scaffold(
      body: RefreshIndicator(
        onRefresh: _load,
        child: CustomScrollView(
          slivers: [
            SliverAppBar(
              floating: true,
              title: Text(catalog.title),
              actions: [
                SizedBox(
                  width: 240,
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    child: TextField(
                      decoration: const InputDecoration(
                        hintText: 'Tìm video',
                        prefixIcon: Icon(Icons.search),
                        isDense: true,
                        border: OutlineInputBorder(),
                      ),
                      onChanged: (s) => setState(() => _query = s),
                    ),
                  ),
                ),
                IconButton(
                  tooltip: 'Mã truy cập',
                  icon: const Icon(Icons.key),
                  onPressed: _askToken,
                ),
              ],
            ),
            if (q.isNotEmpty) ...[
              _header('Kết quả (${results.length})'),
              _grid(results, autofocus: takeAutofocus()),
            ] else ...[
              if (continueWatching.isNotEmpty) ...[
                _header('Xem tiếp'),
                _row(continueWatching, showSeries: true, autofocus: takeAutofocus()),
              ],
              for (final g in groups) ...[
                _header('${g.key}  ·  ${g.value.length} tập'),
                _row(g.value, autofocus: takeAutofocus()),
              ],
              const SliverToBoxAdapter(child: SizedBox(height: 32)),
            ],
          ],
        ),
      ),
    );
  }

  Widget _statusView() {
    if (_error == null) return const CircularProgressIndicator();
    final unauthorized = _error is UnauthorizedException;
    return Column(mainAxisSize: MainAxisSize.min, children: [
      Icon(unauthorized ? Icons.lock : Icons.cloud_off, size: 48),
      const SizedBox(height: 12),
      Text(
        unauthorized
            ? (Auth.token.isEmpty ? 'Nhập mã truy cập để xem video' : '$_error')
            : 'Không tải được danh sách video\n$_error',
        textAlign: TextAlign.center,
      ),
      const SizedBox(height: 16),
      FilledButton(
        autofocus: true,
        onPressed: unauthorized ? _askToken : _load,
        child: Text(unauthorized ? 'Nhập mã' : 'Thử lại'),
      ),
    ]);
  }

  Widget _header(String text) => SliverToBoxAdapter(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 20, 16, 10),
          child: Text(text, style: Theme.of(context).textTheme.titleLarge),
        ),
      );

  Widget _row(List<Video> videos, {bool showSeries = false, bool autofocus = false}) =>
      SliverToBoxAdapter(
        child: SizedBox(
          height: 200,
          child: ListView.separated(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
            scrollDirection: Axis.horizontal,
            itemCount: videos.length,
            separatorBuilder: (_, __) => const SizedBox(width: 12),
            itemBuilder: (_, i) => SizedBox(
              width: 260,
              child: VideoCard(
                video: videos[i],
                progress: _progress[videos[i].id],
                showSeries: showSeries,
                autofocus: autofocus && i == 0,
                onTap: () => _open(videos[i]),
              ),
            ),
          ),
        ),
      );

  Widget _grid(List<Video> videos, {bool autofocus = false}) => SliverPadding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 32),
        sliver: SliverGrid.builder(
          gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
            maxCrossAxisExtent: 300,
            mainAxisSpacing: 16,
            crossAxisSpacing: 12,
            childAspectRatio: 260 / 200,
          ),
          itemCount: videos.length,
          itemBuilder: (_, i) => VideoCard(
            video: videos[i],
            progress: _progress[videos[i].id],
            showSeries: true,
            autofocus: autofocus && i == 0,
            onTap: () => _open(videos[i]),
          ),
        ),
      );
}
