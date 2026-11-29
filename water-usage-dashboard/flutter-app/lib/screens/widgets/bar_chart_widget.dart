import 'package:flutter/material.dart';
import 'package:fl_chart/fl_chart.dart';
import '../../models/water_usage.dart';

class BarChartWidget extends StatelessWidget {
  final List<WaterUsage> waterUsage;

  const BarChartWidget({super.key, required this.waterUsage});

  @override
  Widget build(BuildContext context) {
    // Group data by userKey
    Map<String, double> userUsage = {};
    for (var entry in waterUsage) {
      userUsage.update(entry.userKey, (value) => value + entry.diff, ifAbsent: () => entry.diff.toDouble());
    }

    List<BarChartGroupData> barGroups = [];
    int index = 0;
    userUsage.forEach((userKey, usage) {
      barGroups.add(
        BarChartGroupData(
          x: index++,
          barRods: [
            BarChartRodData(
              toY: usage,
              color: Colors.blue,
              width: 16,
              borderRadius: BorderRadius.circular(4),
            ),
          ],
        ),
      );
    });

    return Card(
      elevation: 4,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: Padding(
        padding: const EdgeInsets.all(12.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              "Water Usage by User",
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 10),
            Expanded(
              child: BarChart(
                BarChartData(
                  gridData: FlGridData(show: false),
                  titlesData: FlTitlesData(
                    bottomTitles: AxisTitles(
                      sideTitles: SideTitles(
                        showTitles: true,
                        getTitlesWidget: (value, meta) {
                          return Text(userUsage.keys.toList()[value.toInt()].substring(0, 4), style: const TextStyle(fontSize: 12));
                        },
                      ),
                    ),
                    leftTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                  ),
                  borderData: FlBorderData(show: false),
                  barGroups: barGroups,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}