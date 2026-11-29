import 'package:flutter/material.dart';
import 'package:fl_chart/fl_chart.dart';
import '../../models/water_usage.dart';

class LineChartWidget extends StatelessWidget {
  final List<WaterUsage> waterUsage;

  const LineChartWidget({super.key, required this.waterUsage});

  @override
  Widget build(BuildContext context) {
    // Extract data for the chart
    List<FlSpot> spots = [];
    for (int i = 0; i < waterUsage.length; i++) {
      spots.add(FlSpot(i.toDouble(), waterUsage[i].diff.toDouble()));
    }

    return Card(
      elevation: 4,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: Padding(
        padding: const EdgeInsets.all(12.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              "Water Usage Over Time",
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 10),
            Expanded(
              child: LineChart(
                LineChartData(
                  gridData: FlGridData(show: false), // Masquer les lignes de grille
                  titlesData: FlTitlesData(
                    bottomTitles: AxisTitles(
                      sideTitles: SideTitles(
                        showTitles: true,
                        getTitlesWidget: (value, meta) {
                          int index = value.toInt();
                          if (index >= 0 && index < waterUsage.length) {
                            // Show only HH:MM from datetime
                            String dt = waterUsage[index].datetime;
                            // Defensive: handle both "DD/MM/YYYY HH:MM:SS" and "YYYY-MM-DD HH:MM:SS"
                            String time = dt.contains(' ') ? dt.split(' ')[1].substring(0, 5) : dt;
                            return Text(time, style: const TextStyle(fontSize: 12));
                          }
                          return const Text('');
                        },
                      ),
                    ),
                    leftTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)), // Masquer les titres verticaux
                  ),
                  borderData: FlBorderData(show: false), // Masquer les bordures
                  lineBarsData: [
                    LineChartBarData(
                      spots: spots,
                      isCurved: true, // Courbe lisse
                      color: Colors.blue, // Violet clair pour la courbe
                      barWidth: 3,
                      isStrokeCapRound: true,
                      belowBarData: BarAreaData(
                        show: true,
                        color: Colors.blue.withOpacity(0.3), // Ombre sous la courbe
                      ),
                      dotData: FlDotData(show: false), // Masquer les points sur la courbe
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}