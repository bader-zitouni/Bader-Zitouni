# Projects

This repository contains three independent projects, one per folder.

| Folder | Description | Stack |
| --- | --- | --- |
| [assistant-pilotage-charge](assistant-pilotage-charge/) | PFE: MVP of an intelligent workload-management assistant based on digital traces | FastAPI (Python), React + TypeScript + Vite |
| [water-usage-dashboard](water-usage-dashboard/) | Water-usage monitoring dashboard | NestJS + MongoDB, Flutter, Python |
| [fruit-market](fruit-market/) | Desktop application for a fruit market, with orders and transport reservations | Java, JavaFX, MySQL |

## water-usage-dashboard layout

- `backend/`: NestJS API. Copy `.env.example` to `.env` and fill in your own values.
- `flutter-app/`: Flutter application, with the Python service `app.py`.
- `water_usage.json`: water-usage data.

## fruit-market layout

- `src/`: Java sources, FXML views, styles and images. The entry point is `main.Main`.
- `jar/`: third-party libraries.
- `Screenshot/`: application screenshots.
- `.idea/`, `FruitMarket.iml`: IntelliJ IDEA project files. Point the JavaFX library path to your own JavaFX SDK.

The application expects a MySQL database named `projet_pi` on `localhost` (connection settings in `src/utils/MyDabase.java`). To send reservation e-mails, set the `MAIL_USERNAME` and `MAIL_PASSWORD` environment variables to a Gmail address and its app password.
