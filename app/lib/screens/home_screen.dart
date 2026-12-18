import 'package:flutter/material.dart';

import '../models/video.dart';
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
      if (mounted) setState(() => _error = e);
    }
  }

  Future<void> _open(Video v) async {
    await Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => PlayerScreen(video: v)),
    );
    final p = await ProgressStore.all(_catalog!.videos.map((v) => v.id));
    if (mounted) setState(() => _progress = p);
  }

  @override
  Widget build(BuildContext context) {
    final catalog = _catalog;
    if (catalog == null) {
      return Scaffold(
        body: Center(
          child: _error == null
              ? const CircularProgressIndicator()
              : Column(mainAxisSize: MainAxisSize.min, children: [
                  const Icon(Icons.cloud_off, size: 48),
                  const SizedBox(height: 12),
                  Text('Không tải được danh sách video\n$_error', textAlign: TextAlign.center),
                  const SizedBox(height: 16),
                  FilledButton(autofocus: true, onPressed: _load, child: const Text('Thử lại')),
                ]),
        ),
      );
    }

    final q = _query.toLowerCase();
    final videos = q.isEmpty
        ? catalog.videos
        : catalog.videos.where((v) => v.title.toLowerCase().contains(q)).toList();
    final continueWatching = catalog.videos.where((v) => _progress.containsKey(v.id)).toList();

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
                  width: 260,
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 12),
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
              ],
            ),
            if (continueWatching.isNotEmpty && q.isEmpty) ...[
              _header(context, 'Xem tiếp'),
              SliverToBoxAdapter(
                child: SizedBox(
                  height: 210,
                  child: ListView.separated(
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    scrollDirection: Axis.horizontal,
                    itemCount: continueWatching.length,
                    separatorBuilder: (_, __) => const SizedBox(width: 12),
                    itemBuilder: (_, i) {
                      final v = continueWatching[i];
                      return SizedBox(
                        width: 280,
                        child: VideoCard(
                          video: v,
                          progress: _progress[v.id],
                          autofocus: i == 0,
                          onTap: () => _open(v),
                        ),
                      );
                    },
                  ),
                ),
              ),
            ],
            _header(context, q.isEmpty ? 'Tất cả video' : 'Kết quả (${videos.length})'),
            SliverPadding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 32),
              sliver: SliverGrid.builder(
                gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                  maxCrossAxisExtent: 320,
                  mainAxisSpacing: 16,
                  crossAxisSpacing: 12,
                  childAspectRatio: 280 / 210,
                ),
                itemCount: videos.length,
                itemBuilder: (_, i) => VideoCard(
                  video: videos[i],
                  progress: _progress[videos[i].id],
                  autofocus: continueWatching.isEmpty && i == 0,
                  onTap: () => _open(videos[i]),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _header(BuildContext context, String text) => SliverToBoxAdapter(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 20, 16, 12),
          child: Text(text, style: Theme.of(context).textTheme.titleLarge),
        ),
      );
}
