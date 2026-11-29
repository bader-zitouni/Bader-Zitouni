# Projects

This repository contains four independent projects, one per folder.

| Folder | Description | Stack |
| --- | --- | --- |
| [assistant-pilotage-charge](assistant-pilotage-charge/) | PFE: MVP of an intelligent workload-management assistant based on digital traces | FastAPI (Python), React + TypeScript + Vite |
| [water-usage-dashboard](water-usage-dashboard/) | Water-usage monitoring dashboard | NestJS + MongoDB, Flutter, Python |
| [fruit-market](fruit-market/) | Desktop application for a fruit market, with orders and transport reservations | Java, JavaFX, MySQL |
| [wssm-mobile-app](wssm-mobile-app/) | Water-consumption anomaly detection on smart-meter readings, using an LSTM autoencoder | Python, TensorFlow, pandas |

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

## wssm-mobile-app layout

- `.gradle/`: the anomaly detection script `lstm_anomaly_detection.py`, its `requirements.txt`, and result files (CSV and plot).
- `.idea/`: Android Studio project settings. The `app` module they reference is not included.

The dataset `swm_trialA_1K.csv` (about 1.1 GB) is not included. Place your own copy locally and set `file_path` in the script to its location. The script also needs `openpyxl` to write its Excel report.
