# Script voix off — Démo vidéo (3 min 29)

Rythme visé : ~2,2 mots/seconde (voix off posée). Chaque bloc est volontairement un peu plus court que sa fenêtre pour laisser des respirations et absorber les écarts entre voix de synthèse.

## Version minutée (pour caler sur la vidéo)

| Temps | À l'écran | Texte |
|---|---|---|
| 0:00 – 0:10 | Page de connexion (email « badr » refusé : format invalide) | Bonjour, voici la démonstration de l'Assistant de pilotage de la charge, développé chez Vermeg. L'accès est réservé au manager, avec validation de l'adresse email. |
| 0:10 – 0:30 | Dashboard : indicateurs + graphique d'activité quotidienne | Une fois connecté, le manager choisit un collaborateur et un mois. Le tableau de bord agrège automatiquement ses traces Jira, GitLab et Outlook : nombre d'activités, temps tracé, jours actifs, et activité quotidienne par source. |
| 0:30 – 0:50 | Calendrier du mois, répartition par source, clic sur le vendredi 10 juillet | Le calendrier mensuel et la répartition par source donnent une vision immédiate de la charge. En cliquant sur un jour, on obtient le niveau de charge prédit par le modèle de machine learning, ici « Normal », avec le détail des réunions, des commits et des tâches. |
| 0:50 – 1:10 | Timeline heure par heure | La timeline reconstitue la journée heure par heure : tickets Jira, commits GitLab et réunions Outlook. Les créneaux sans trace sont complétés par des hypothèses, clairement marquées « AI inferred », comme la pause déjeuner ou le travail focalisé. |
| 1:10 – 1:20 | Onglet Équipes | L'onglet Équipes offre une vue synthétique par équipe : score moyen, tendance et collaborateurs en surcharge. |
| 1:20 – 1:30 | Heatmap de présence | La heatmap de présence montre l'intensité d'activité jour après jour sur l'année, filtrable par équipe. |
| 1:30 – 1:40 | Alertes RH | Le moteur d'alertes détecte, avec des règles explicables, les surcharges de réunions ou l'inactivité de développement, et propose une action recommandée. |
| 1:40 – 1:50 | Fiche d'un collaborateur | La fiche détaillée d'un collaborateur présente sa répartition par source, son score de développement et sa présence mensuelle. |
| 1:50 – 2:00 | Fenêtre « Assigner une nouvelle tâche » | Le manager peut aussi assigner une tâche, avec priorité et échéance, pour rééquilibrer la charge. |
| 2:00 – 2:10 | Onglet Comparaison | L'onglet Comparaison met en regard deux périodes, par employé, par équipe ou globalement, pour mesurer l'évolution. |
| 2:10 – 2:30 | Ouverture d'ARIA, message « Bonjour, je suis ARIA », envoi de « bonjour » | Enfin, ARIA, l'assistant RH conversationnel. Il fonctionne en local grâce à Ollama : aucune donnée individuelle ne quitte l'infrastructure. Des questions rapides sont proposées, et l'on peut aussi écrire librement. |
| 2:30 – 3:00 | Réponse d'ARIA qui s'affiche en streaming (statistiques en temps réel) | ARIA répond en direct. Il s'appuie sur des chiffres déjà calculés par l'application : le modèle rédige, mais il n'invente pas les données. L'ensemble repose sur FastAPI, un modèle XGBoost et une interface React. |
| 3:00 – 3:29 | Question « Quels employés sont à risque de burn-out ? » puis réponse | Par exemple, à la question « quels employés sont à risque de burn-out ? », ARIA analyse les données du mois et propose des actions concrètes. Voilà l'idée du projet : transformer les traces numériques en aide à la décision pour le manager. Merci de votre attention. |

## Version continue (à coller dans le site de synthèse vocale)

Bonjour, voici la démonstration de l'Assistant de pilotage de la charge, développé chez Vermeg. L'accès est réservé au manager, avec validation de l'adresse email.

Une fois connecté, le manager choisit un collaborateur et un mois. Le tableau de bord agrège automatiquement ses traces Jira, GitLab et Outlook : nombre d'activités, temps tracé, jours actifs, et activité quotidienne par source.

Le calendrier mensuel et la répartition par source donnent une vision immédiate de la charge. En cliquant sur un jour, on obtient le niveau de charge prédit par le modèle de machine learning, ici « Normal », avec le détail des réunions, des commits et des tâches.

La timeline reconstitue la journée heure par heure : tickets Jira, commits GitLab et réunions Outlook. Les créneaux sans trace sont complétés par des hypothèses, clairement marquées « AI inferred », comme la pause déjeuner ou le travail focalisé.

L'onglet Équipes offre une vue synthétique par équipe : score moyen, tendance et collaborateurs en surcharge.

La heatmap de présence montre l'intensité d'activité jour après jour sur l'année, filtrable par équipe.

Le moteur d'alertes détecte, avec des règles explicables, les surcharges de réunions ou l'inactivité de développement, et propose une action recommandée.

La fiche détaillée d'un collaborateur présente sa répartition par source, son score de développement et sa présence mensuelle.

Le manager peut aussi assigner une tâche, avec priorité et échéance, pour rééquilibrer la charge.

L'onglet Comparaison met en regard deux périodes, par employé, par équipe ou globalement, pour mesurer l'évolution.

Enfin, ARIA, l'assistant RH conversationnel. Il fonctionne en local grâce à Ollama : aucune donnée individuelle ne quitte l'infrastructure. Des questions rapides sont proposées, et l'on peut aussi écrire librement.

ARIA répond en direct. Il s'appuie sur des chiffres déjà calculés par l'application : le modèle rédige, mais il n'invente pas les données. L'ensemble repose sur FastAPI, un modèle XGBoost et une interface React.

Par exemple, à la question « quels employés sont à risque de burn-out ? », ARIA analyse les données du mois et propose des actions concrètes. Voilà l'idée du projet : transformer les traces numériques en aide à la décision pour le manager. Merci de votre attention.

## Notes de calage

- Les timecodes sont estimés à partir d'images extraites toutes les 10 s : à ±3 s près. Si l'outil de synthèse vocale permet de couper par paragraphe, génère un fichier audio par bloc de la version minutée, puis place-les sur la timeline.
- Si la voix est plus longue que la fenêtre, accélère-la de 5 à 10 % plutôt que de couper du texte.
- La vidéo est muette (piste audio vide) : la voix off peut donc être posée directement dessus.
