import 'package:flutter/material.dart';
import 'package:pie_chart/pie_chart.dart';
import '../../models/water_usage.dart';

class PieChartWidget extends StatelessWidget {
  final List<WaterUsage> waterUsage;

  const PieChartWidget({super.key, required this.waterUsage});

  @override
  Widget build(BuildContext context) {
    // Group data by userKey for pie chart
    Map<String, double> userUsage = {};
    for (var entry in waterUsage) {
      userUsage.update(entry.userKey, (value) => value + entry.diff, ifAbsent: () => entry.diff.toDouble());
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
              "Water Usage by User (Pie)",
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 10),
            Expanded(
              child: PieChart(
                dataMap: userUsage,
                colorList: const [Colors.purple, Colors.grey, Colors.blue, Colors.green, Colors.orange, Colors.red],
                chartValuesOptions: const ChartValuesOptions(showChartValuesInPercentage: true),
                legendOptions: const LegendOptions(showLegends: true),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
