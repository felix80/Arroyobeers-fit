import 'package:flutter/material.dart';

/// Groups the loaded history, including pages appended by the parent.
class ActivityHistory extends StatelessWidget {
  const ActivityHistory({super.key, required this.entries,this.onSensors});
  final void Function(Map)? onSensors;
  final List<dynamic> entries;

  static const _months = [
    'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
    'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
  ];

  static String _date(Map e) => e['date']?.toString() ?? '';
  static String _formattedDate(Map e) {
    final date = DateTime.tryParse(_date(e));
    if (date == null) return _date(e).isEmpty ? 'Sin fecha' : _date(e);
    return '${date.day.toString().padLeft(2, '0')}/${date.month.toString().padLeft(2, '0')}/${date.year}';
  }

  String _details(Map e){
    final details=<String>['${e['minutes']} min · ${e['distance_km']} km'];
    final metrics=<String>[
      if(e['avg_power']!=null) 'Potencia media: ${e['avg_power']} W',
      if(e['normalized_power']!=null) 'NP: ${e['normalized_power']} W',
      if(e['avg_hr']!=null) 'FC: ${e['avg_hr']} ppm',
      if(e['avg_cadence']!=null) 'Cadencia: ${e['avg_cadence']} rpm',
      if(e['elevation_m']!=null) 'Desnivel: ${e['elevation_m']} m',
      if(e['effective_ftp']!=null) 'FTP histórico: ${e['effective_ftp']} W',
      if(e['metrics']?['if']!=null) 'IF: ${e['metrics']['if']}',
      'TSS: ${e['metrics']?['tss']??'No disponible'}',
    ];
    details.addAll(metrics);
    if(e['source']=='fit')details.add('Archivo FIT');
    if(e['source']=='garmin')details.add('Garmin Connect · Importación automática');
    return details.join('\n');
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final rows = entries.cast<Map>().toList()
      ..sort((a, b) {
        final byDate = _date(b).compareTo(_date(a));
        if (byDate != 0) return byDate;
        return ((b['id'] as int?) ?? 0).compareTo((a['id'] as int?) ?? 0);
      });
    final children = <Widget>[];
    String? lastYear, lastMonth;
    for (final (index, row) in rows.indexed) {
      final date = DateTime.tryParse(_date(row));
      final year = date?.year.toString() ?? 'Sin fecha';
      final month = date == null ? '' : _months[date.month - 1];
      if (year != lastYear) {
        children.add(Padding(
          key: ValueKey('year-$year'),
          padding: const EdgeInsets.only(top: 16, bottom: 4, left: 4),
          child: Text(year, style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold)),
        ));
        lastYear = year;
        lastMonth = null;
      }
      if (month.isNotEmpty && month != lastMonth) {
        children.add(Padding(
          key: ValueKey('month-$year-$month'),
          padding: const EdgeInsets.only(top: 8, bottom: 4, left: 12),
          child: Text(month, style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.primary)),
        ));
        lastMonth = month;
      }
      children.add(Card(
        key: ValueKey('activity-${row['id'] ?? index}'),
        child: ExpansionTile(
          title: Text(row['title']?.toString() ?? ''),
          subtitle: Text(_formattedDate(row)),
          expandedCrossAxisAlignment: CrossAxisAlignment.start,
          childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
          children: [Text(_details(row)),if(row["source"]=="garmin"&&onSensors!=null)TextButton(onPressed:()=>onSensors!(row),child:const Text("Revisar sensores"))],
        ),
      ));
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: children);
  }
}
