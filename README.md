# Projects

This repository contains two independent projects, one per folder.

| Folder | Description | Stack |
| --- | --- | --- |
| [assistant-pilotage-charge](assistant-pilotage-charge/) | PFE: MVP of an intelligent workload-management assistant based on digital traces | FastAPI (Python), React + TypeScript + Vite |
| [water-usage-dashboard](water-usage-dashboard/) | Water-usage monitoring dashboard | NestJS + MongoDB, Flutter, Python |

## water-usage-dashboard layout

- `backend/`: NestJS API. Copy `.env.example` to `.env` and fill in your own values.
- `flutter-app/`: Flutter application, with the Python service `app.py`.
- `water_usage.json`: water-usage data.
