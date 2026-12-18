class Video {
  final String id;
  final String title;
  final Duration duration;
  final List<String> qualities;
  final Uri hlsUrl;
  final Uri thumbUrl;
  final DateTime? addedAt;
  final String? series;
  final int? episode;

  const Video({
    required this.id,
    required this.title,
    required this.duration,
    required this.qualities,
    required this.hlsUrl,
    required this.thumbUrl,
    this.addedAt,
    this.series,
    this.episode,
  });

  /// Đường dẫn trong catalog là tương đối, ghép với URL của chính catalog.json.
  factory Video.fromJson(Map<String, dynamic> j, Uri base) => Video(
        id: j['id'] as String,
        title: (j['title'] ?? j['id']) as String,
        duration: Duration(seconds: (j['duration'] as num?)?.round() ?? 0),
        qualities: List<String>.from(j['qualities'] ?? const []),
        hlsUrl: base.resolve(j['hls'] as String),
        thumbUrl: base.resolve(j['thumb'] as String),
        addedAt: DateTime.tryParse(j['added_at'] as String? ?? ''),
        series: j['series'] as String?,
        episode: (j['episode'] as num?)?.toInt(),
      );

  /// Tên đầy đủ khi đứng một mình (tìm kiếm, xem tiếp): "Series · Tập 3"
  String get fullTitle => series == null ? title : '$series · $title';

  String get bestQuality => qualities.isEmpty ? '' : qualities.last;
}

class Catalog {
  final String title;
  final List<Video> videos;
  const Catalog(this.title, this.videos);
}

String formatDuration(Duration d) {
  final h = d.inHours, m = d.inMinutes % 60, s = d.inSeconds % 60;
  String two(int n) => n.toString().padLeft(2, '0');
  return h > 0 ? '$h:${two(m)}:${two(s)}' : '$m:${two(s)}';
}
