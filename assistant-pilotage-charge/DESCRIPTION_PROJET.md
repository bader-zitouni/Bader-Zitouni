# Assistant de pilotage de la charge — Description technique complète

> **Comment utiliser ce document (à lire en premier).**
> Ce fichier est le contexte complet d'un projet de fin d'études (PFE) réalisé par Badr Zitouni chez **Vermeg**
> (école : Esprit). Il sert à préparer un **entretien technique**. Quand une question sur le projet est posée :
> 1. répondre **uniquement à partir de ce document** (il a été écrit en lisant le code réel) ;
> 2. donner une réponse **orale, courte et structurée** (30–60 s), puis les détails si demandés ;
> 3. être **honnête sur les limites** (section 15) : mieux vaut les assumer et expliquer comment les corriger que les cacher ;
> 4. si l'information n'est pas dans ce document, le dire au lieu de l'inventer.
>
> Les chemins de fichiers sont relatifs à la racine du dépôt (`pfe-assistant-charge/`).

---

## 1. Vue d'ensemble

**Titre** : Conception et implémentation d'un MVP d'assistant intelligent de pilotage de la charge basé sur les traces numériques.

**Problème** : le pilotage de la charge des collaborateurs repose sur du **déclaratif** (timesheets, reporting manuel) : peu fiable,
tardif, incapable d'anticiper surcharge ou sous-activité. Pourtant chaque collaborateur laisse des **traces numériques objectives**
dans Jira, GitLab et Outlook, non exploitées de façon centralisée.

**Solution** : une plateforme web qui
1. **collecte** automatiquement les traces (Jira = tâches, GitLab = commits, Outlook = réunions) ;
2. **calcule** des indicateurs objectifs par (employé, jour) : taux d'activité, taux de dispersion, charge par projet… ;
3. **prédit** un niveau de charge quotidien par **Machine Learning** (`Low / Normal / High / Overloaded`) ;
4. **détecte** des anomalies RH par règles métier (surcharge de réunions, inactivité dev, réunionite, chute d'activité, déséquilibre) ;
5. **reconstruit** la journée d'un employé (timeline heure par heure, avec créneaux « prédits » là où il n'y a pas de trace) ;
6. propose un **chatbot RH « ARIA »** (LLM local via Ollama + RAG simplifié) répondant en langage naturel aux questions du manager ;
7. offre des **tableaux de bord** (équipes, heatmap, alertes, comparaison de périodes, gestion de tâches/notes manager).

**Utilisateur cible** : un **manager unique** (compte autorisé par email dans la config). Pas de multi-utilisateurs/rôles dans cette version.

**Principe de confidentialité** : le LLM tourne **en local** (Ollama, `llama3.2`) → aucune donnée d'activité individuelle ne part chez un fournisseur d'IA externe.

**Chiffres clés** : 202 employés, 11 équipes ; 55 894 réunions Outlook ; 8 650 commits GitLab ; 6 116 tickets Jira ; période 2022-01 → 2026-09 ;
14 features ML ; 4 classes ; ≈ 99,9 % d'accuracy (sur labels générés par règle — voir section 10.5) ; sync toutes les 10 min.

---

## 2. Stack technique

| Couche | Technologies (versions de `backend/requirements.txt`, `frontend/package.json`) |
|---|---|
| Backend API | **Python 3.10+**, **FastAPI 0.115**, Uvicorn 0.30 (ASGI), Pydantic 2.9 |
| Persistance | **SQLAlchemy 2.0** ; **SQLite** par défaut (`sqlite:///./workload_assistant.db`), **PostgreSQL** via `DATABASE_URL` (psycopg2-binary) |
| Données/ML | **pandas 2.2**, numpy 2.1, **scikit-learn 1.5.2**, joblib ; modèle **XGBoost** entraîné hors ligne (Google Colab) |
| LLM | **Ollama** (local) : `llama3.2:3b` si présent, sinon `llama3.2:1b` |
| Planification | **APScheduler 3.10** (`BackgroundScheduler`, toutes les 10 min) |
| Connecteurs | `httpx` (GitLab REST v4, Jira Cloud REST v3, Microsoft Graph), **MSAL** (auth Azure AD app-only) |
| Auth | JWT HS256 via `python-jose` |
| Frontend | **React 18.3 + TypeScript 5.6 + Vite 6** (plugin SWC). Aucune lib UI/graphique/routeur : CSS maison (~4 200 lignes) |
| Config | Variables d'environnement (`.env` **à la racine du projet**, chargé via `python-dotenv`) |

> ⚠️ `xgboost` n'est **pas** listé dans `backend/requirements.txt` alors que le `.pkl` déployé est un `XGBClassifier` (voir section 15).

---

## 3. Architecture globale

```
 ┌──────────┐  ┌──────────┐  ┌───────────────────┐
 │  Jira    │  │  GitLab  │  │ Outlook (MS Graph)│      SOURCES EXTERNES
 │ REST v3  │  │ REST v4  │  │  calendarView     │
 └────┬─────┘  └────┬─────┘  └─────────┬─────────┘
      │ httpx       │ httpx            │ httpx + MSAL (client credentials)
      ▼             ▼                  ▼
 ┌────────────────────────────────────────────────┐
 │ services/csv_sync.py  (dédup, alias identités) │  ◄── APScheduler (10 min) via ingest_runner.run_full_ingest()
 └───────────────────────┬────────────────────────┘      + POST /traces/ingest (manuel)
                         ▼
        datasets/*.csv  = SOURCE DE VÉRITÉ des traces
   (jira_enterprise / gitlab_enterprise / outlook_enterprise / employees)
                         │ pandas + lru_cache (services/csv_loader.py)
      ┌──────────────────┼───────────────────────────────┐
      ▼                  ▼                               ▼
 services/workload.py   routers/hr_analytics.py     services/day_timeline.py
 (14 features + XGBoost) (dashboard, heatmap,        services/employee_events.py
                          alertes)                   (timeline + créneaux prédits)
      │                  │                               │
      └────────┬─────────┴───────────────┬───────────────┘
               ▼                         ▼
     services/hr_chat.py (ARIA)   services/ai_calendar.py
     RAG simplifié + Ollama       rapports Ollama en streaming
               │                         │
               └──────── FastAPI (routers/*) ────────► JSON / text-stream
                                   │
                          BDD applicative (SQLite/PostgreSQL)
                          users, employees, teams, manual_tasks,
                          day_comments, activity_sources
                                   ▲
                    React SPA (Vite) — JWT en localStorage
```

**Décision d'architecture clé** : les **CSV sont l'unique source de vérité des traces externes**. Un ancien pipeline écrivait aussi
les mêmes données dans une table `Activity` en base (deux appels API par source, deux référentiels d'identité) ; il a été supprimé
(`db.py::_ORPHAN_TABLES` fait un `DROP TABLE IF EXISTS` des anciennes tables). La **BDD ne garde que ce que l'application produit** :
comptes, tâches manuelles, notes du manager, fraîcheur des synchros, miroir du référentiel employés.

---

## 4. Arborescence utile

```
backend/
  app/
    main.py                 # create_app(): CORS, routers, hooks startup/shutdown
    db.py                   # engine, SessionLocal, init_db() (create_all + migrations ALTER TABLE), get_db()
    models.py               # 6 tables SQLAlchemy
    workload_model.pkl      # bundle joblib : {model, label_encoder, features, model_name, accuracy, f1_score}
    routers/
      auth.py  traces.py  calendar.py  ai_calendar.py  hr_analytics.py
      tasks_manual.py  comments.py  indicators.py  health.py
    services/
      csv_loader.py         # lecture + cache (lru_cache) des 3 CSV
      csv_sync.py           # API externes -> CSV, dédup, employees.csv, miroir DB
      ingest_runner.py      # orchestre un cycle de synchro + fraîcheur par source
      scheduler.py          # APScheduler
      gitlab_client.py  jira_client.py  outlook_client.py
      workload.py           # features + prédiction ML
      day_timeline.py       # timeline JSON + prédiction heuristique des créneaux vides
      employee_events.py    # assemble les événements d'un employé sur un jour/une plage
      ai_calendar.py        # prompts + streaming Ollama (rapports jour/mois)
      hr_chat.py            # ARIA : intent + contexte RAG + streaming
      auth_service.py       # JWT + upsert_user
  verify_model_accuracy.py  # relit accuracy/F1 depuis le .pkl
datasets/
  employees.csv jira_enterprise.csv outlook_enterprise.csv gitlab_enterprise.csv
  generate_enterprise.py generate_gitlab.py      # générateurs de données synthétiques (seed fixée)
  workload_model_training.ipynb                  # notebook d'entraînement (Colab)
frontend/src/  main.tsx  pages/{App,LoginPage}.tsx  ui/*.tsx  styles.css
scripts/       seed_gitlab_history.py seed_jira_backdated.py seed_outlook_calendar.py test_day_timeline.py
rapport/       rapport LaTeX (chap0…chap7) ; diagrammes/ (UML, séquences, matrice de confusion…)
docs/DATASETS.md   FONCTIONS_PROJET.txt (inventaire de toutes les fonctions du backend)
```

---

## 5. Les données

### 5.1 Origine : synthétique + réel
- **~200 employés synthétiques** générés par `datasets/generate_enterprise.py` (Jira + Outlook) et `datasets/generate_gitlab.py` (commits),
  avec `random.seed` fixée (42 / 99) → reproductible. 10 équipes : backend 28, data-engineering 26, frontend 24, data-science 24, mobile 22,
  qa 20, devops 18, product 16, security 14, architecture 8.
- **Données réelles** synchronisées depuis de vrais comptes (Jira projet `KAN`, un projet GitLab, un calendrier Outlook via Microsoft Graph).
  Les contributeurs découverts sont ajoutés à `employees.csv` avec l'équipe **`pfe-real`** (2 personnes) pour les distinguer.
- Des scripts (`scripts/seed_*.py`) ont servi à injecter de l'historique daté dans les vrais outils pour avoir de quoi tester.
- **Pourquoi du synthétique ?** Pas d'accès aux données réelles d'une entreprise (confidentialité, RGPD) ; il fallait un volume suffisant pour entraîner/valider le pipeline.

### 5.2 Schémas CSV
| Fichier | Colonnes | Volumétrie |
|---|---|---|
| `employees.csv` | `username, first, last, team, is_lead` | 202 lignes |
| `jira_enterprise.csv` | `key, title, type, status, priority, labels, assignee, created_date, started_date, completed_date, total_duration, active_duration, source, project` | 6 116 (5 644 `jira`, 450 `gitlab_issue`, 22 `gitlab_mr`), 14 projets |
| `outlook_enterprise.csv` | `subject, organizer, attendees(;-séparés), start_datetime, end_datetime, duration_minutes, meeting_type, location, team` | 55 894 (dont 39 710 « 1-on-1 », 10 500 « Standup ») |
| `gitlab_enterprise.csv` | `commit_id, author_name, author_email, created_at, title, project_ref, web_url` | 8 650, 14 projets |

`username` = clé d'identité commune : pour GitLab c'est la partie locale de l'email auteur (`author_email.split('@')[0]`).

### 5.3 Chargement (`services/csv_loader.py`)
- `get_jira()/get_outlook()/get_gitlab()` : `pandas.read_csv` + parsing dates, **mis en cache** par `functools.lru_cache(maxsize=1)` ;
  `csv_sync.py` appelle `.cache_clear()` après chaque modification pour rafraîchir.
- **Règle métier Jira `STALE_TICKET_DAYS = 90`** : un ticket sans `completed_date` est borné à `started_date + 90 j` (à défaut `created_date`).
  Avant, il restait « actif » indéfiniment (borne 2030) et gonflait la charge d'un assigné des années plus tard.

---

## 6. Ingestion / synchronisation

**Déclenchement** : `main.py` → hook `startup` → `init_db()` puis `start_scheduler()`.
`scheduler.py` : `BackgroundScheduler(timezone="UTC")`, `IntervalTrigger(minutes=SYNC_INTERVAL_MINUTES, défaut 10)`,
`max_instances=1` (pas de chevauchement), `coalesce=True` (les exécutions ratées sont fusionnées), 1er run immédiat (`next_run_time=now`).
Désactivable : `DISABLE_SYNC_SCHEDULER=true`. Déclenchement manuel : `POST /traces/ingest`.

**Cycle** (`ingest_runner.run_full_ingest`) : pour `jira → outlook → gitlab`, appel de `sync_*_to_csv()` dans un `try/except` **isolé par source**
(une source en panne n'arrête pas les autres), puis `_stamp_sync_result()` écrit date/statut/message dans `activity_sources` (alimente le badge « Live »
du front), puis `sync_employees_to_db()`.

| Source | Client | Détails |
|---|---|---|
| **GitLab** | `gitlab_client.py` | REST v4, `PRIVATE-TOKEN`. `list_all_commits` suit la **pagination** via en-têtes (`max_pages=100`). Dédup par `commit_id`. **Append-only** dans le CSV. |
| **Jira** | `jira_client.py` | Cloud REST v3, Basic auth (email + API token). `POST /rest/api/3/search/jql` (IDs) puis `POST /issue/bulkfetch` avec `expand: changelog`. `started_date` = 1er changement de statut hors « à faire/to do/backlog/open/new » ; `completed_date` = dernier passage à « terminé/done/closed/résolu/resolved ». Upsert par `key` (un ticket **change** après création → mis à jour, CSV réécrit). |
| **Outlook** | `outlook_client.py` | **Microsoft Graph `calendarView`**, fenêtre `OUTLOOK_SYNC_DAYS_BACK` (défaut 400 j), pagination `$top=100`. **Auth app-only** (OAuth2 *client credentials*, MSAL `ConfidentialClientApplication`, permission applicative `Calendars.Read` avec consentement admin) → token auto-renouvelé ; repli : token délégué collé à la main (expire ~1 h). Dédup par `(subject, start, organizer)`. Type de réunion **déduit par mots-clés** du sujet (`_infer_meeting_type`). |

**Résolution d'identité** (`_resolve_username`) : une même personne a des emails différents selon l'outil → variable `IDENTITY_ALIASES="email1:username,email2:username"`.
Sans alias : partie locale de l'email ; sans email : nom d'affichage assaini.

**Découverte d'employés** : tout nouvel auteur/assigné/participant est ajouté à `employees.csv` (équipe `pfe-real`), puis miroir en base.

---

## 7. Base de données (`backend/app/models.py`, `db.py`)

| Table | Rôle | Colonnes / contraintes notables |
|---|---|---|
| `users` | comptes manager | `email` unique, `name`, `avatar_url`, `role` (défaut `manager`), `google_id`/`apple_id` (vestiges d'un ancien SSO) |
| `teams` | équipes normalisées | `name` unique |
| `employees` | **miroir** de `employees.csv` | PK `username`, `first_name`, `last_name`, FK `team_id → teams.id`, `is_lead` |
| `manual_tasks` | tâches assignées par le manager | FK `employee_username → employees`, FK `manager_email → users.email`, `title`, `description`, `due_date`, `priority` (low/medium/high/urgent), `status` (todo/in_progress/done/cancelled) |
| `day_comments` | notes du manager sur une journée d'employé | FK employé + FK manager, `date` (indexée), `text` |
| `activity_sources` | fraîcheur de synchro par source | `name` unique, `last_synced_at`, `last_sync_status` (ok/error), `last_sync_message` |

- **Pourquoi un miroir `employees` en base alors que le CSV est la vérité ?** Pour avoir de **vraies clés étrangères** (intégrité référentielle) depuis `manual_tasks`/`day_comments`
  au lieu d'une chaîne libre ; resynchronisé au démarrage et à chaque cycle.
- **Migrations** : `init_db()` fait `Base.metadata.create_all` + des `ALTER TABLE` conditionnels (SQLite via `PRAGMA table_info`, PostgreSQL via `information_schema`)
  + `DROP COLUMN resource_id` hérité de l'ancien schéma. **Alembic est dans `requirements.txt` mais il n'y a pas de dossier de migrations** : c'est une solution de POC
  (le code le dit : « pour un projet long terme, on remplacera par Alembic »).
- Sessions : dépendance FastAPI `get_db()` (une session/requête, fermée en `finally`) ; SQLite avec `check_same_thread=False`.
- ⚠️ L'URL SQLite par défaut est **relative** (`./workload_assistant.db`) → l'emplacement dépend du dossier de lancement (il existe deux fichiers `.db`, racine et `backend/`).

---

## 8. Authentification & sécurité

**Flux** (`routers/auth.py`, `services/auth_service.py`) :
1. `POST /auth/login {email}` : normalise l'email, contrôle **côté serveur** (non vide → 422, format → 422, ≠ `ALLOWED_MANAGER_EMAIL` → **403**) — la validation front est rejouée car un appel direct à l'API la contournerait.
2. `upsert_user` crée/met à jour la ligne `users`, puis `create_token` émet un **JWT HS256** : claims `sub`(email), `name`, `avatar`, `role`, `exp` (**7 jours**), signé avec `JWT_SECRET_KEY`.
3. Le front stocke le token dans **`localStorage`** (`auth_token`) ; au chargement, `GET /auth/me` valide la session.
4. Les endpoints protégés lisent `Authorization: Bearer <token>` (`get_current_user` → `decode_token`, renvoie `None` si invalide/expiré → 401).

**Mesures en place** : validation serveur systématique (priorités/statuts des tâches, existence de l'employé → 422 « Employé inconnu ») ; secrets en variables d'environnement ; `/traces/config` renvoie
la *présence* des identifiants, jamais leur valeur ; CORS restreint (localhost/127.0.0.1/192.168.x.x/10.x.x.x, avec credentials) ; LLM local.

**Faiblesses connues (à assumer)** :
- **Pas de mot de passe** : le « login » est une allow-list d'email. Quiconque connaît l'email du manager obtient un token. Acceptable pour un MVP de démo, pas pour la prod.
- `JWT_SECRET_KEY` a une **valeur de repli de dev codée en dur** dans `auth_service.py`.
- **Seuls `/tasks/manual` et `/comments` exigent un JWT**. `/ai/*`, `/hr/*`, `/calendar/*`, `/traces/*` sont accessibles sans token côté API (l'écran de login protège l'UI, pas l'API).
- JWT en `localStorage` = exposé à un XSS (alternative : cookie `HttpOnly`).
- Pas de révocation de token ni de refresh token.
- Ancien SSO Google/Apple supprimé (colonnes `google_id`/`apple_id` restées dans `users`).

---

## 9. Indicateurs et formules

### 9.1 Indicateurs journaliers par (employé, jour) — `services/workload.py::compute_features`
Constantes : `WORK_DAY_MINUTES=480`, `COMMIT_MINUTES=30`, `TASK_MINUTES=60`.

```
taux_activite   = (meeting_minutes + commit_count*30 + jira_active_tasks*60) / 480
taux_dispersion = jira_projects_active + projects_committed        # nb de projets distincts touchés
```
- **Outlook** : l'employé est *organisateur* OU présent dans `attendees` (split sur `;`) ; `meeting_count`, `meeting_minutes` (somme), `meeting_types` (nb de types distincts).
- **GitLab** : commits du jour de l'auteur ; `commit_count`, `projects_committed`.
- **Jira** : tickets de l'assigné avec `started_date ≤ jour ≤ completed_date` → `jira_active_tasks` ; `jira_completed_tasks` (complétés ce jour), `jira_high_priority` (priorité High/Critical), `jira_projects_active`.
- **Calendaires** : `day_of_week` (0=lundi), `is_monday`, `is_friday` (la charge n'est pas uniforme sur la semaine : lancement de sprint le lundi, clôtures/démos le vendredi).

### 9.2 Vues agrégées mensuelles (dashboard RH, ARIA, `/ai/csv-overview`)
- Minutes estimées = `Jira×30 + GitLab×45 + minutes_Outlook_réelles` (⚠️ **pondération différente** de celle du modèle ML — voir 15).
- Moyenne/jour = minutes / **jours ouvrés du mois** (lundi–vendredi) — *sauf `/ai/csv-overview` qui divise par les jours actifs*.
- **Dev score (0–100)** = `min(100, round((GitLab×3 + Jira×2 + Outlook×0,5) / 6))`.
- **Niveaux de charge** (en minutes/jour, = pourcentage d'une journée de 480 min) :

| Niveau | Seuil | % de 480 min |
|---|---|---|
| Overloaded / Surchargé | > 528 | > 110 % |
| High / Charge haute | > 360 | > 75 % |
| Normal | 144 – 360 | 30 – 75 % |
| Low / Faible | < 144 | < 30 % |

- Un ticket Jira est compté dans le mois de sa `created_date` (approximation).
- Tendance d'équipe (`/hr/team-dashboard`) : delta du score moyen vs mois précédent ; `up` si > +2, `down` si < −2, sinon `stable`.

---

## 10. Modèle de Machine Learning

### 10.1 Objectif
Classifier, pour un couple (employé, jour), le niveau de charge en 4 classes : `Low`, `Normal`, `High`, `Overloaded`.
Classification **supervisée multi-classes** sur données tabulaires.

### 10.2 Jeu de données d'entraînement (`datasets/workload_model_training.ipynb`, Google Colab)
- Une ligne = un (employé, date) apparaissant dans **au moins une** des 3 sources (jointure externe puis `fillna(0)`), jours ouvrés 2022-01-01 → 2025-12-31.
- **14 features** : `meeting_count, meeting_minutes, meeting_types, commit_count, projects_committed, jira_active_tasks, jira_completed_tasks, jira_high_priority, jira_projects_active, taux_activite, taux_dispersion, day_of_week, is_monday, is_friday`.

### 10.3 Étiquetage — **par règle** (pas de vérité terrain manager)
Faute de jugements réels de managers, les labels sont générés par une règle à seuils, avec un léger bruit gaussien N(0, 0,05) sur `taux_activite` (`np.random.seed(42)`) :
```
Overloaded : ta > 1.3  OU  meeting_minutes > 360  OU (meeting_minutes > 240 ET commits >= 3)
High       : ta > 0.85 OU  jira_high_priority >= 3 OU (meeting_minutes > 180 ET commits >= 2) OU dispersion >= 5
Normal     : ta > 0.35 OU  meeting_minutes > 60  OU  commits >= 1
Low        : sinon
```
(`ta` = `taux_activite`.) Cette approche « labels par règle » est courante en prototypage académique, mais elle a des conséquences (10.5).

### 10.4 Entraînement et sélection
- Split **80/20 stratifié** aléatoire (`train_test_split(test_size=0.2, random_state=42, stratify=y)`).
- Deux modèles comparés, le meilleur sur **F1 pondéré** est exporté :
  - **Random Forest** : `n_estimators=200, max_depth=12, min_samples_leaf=5, class_weight='balanced'`.
  - **XGBoost** : `n_estimators=300, max_depth=6, learning_rate=0.1, subsample=0.8, colsample_bytree=0.8, eval_metric='mlogloss'`.
- **Le `.pkl` actuellement déployé est un `XGBClassifier`** (`model_name = "XGBoost"`), accuracy test **0,9992**, F1 pondéré **0,9991**
  (relu depuis `backend/app/workload_model.pkl`). ⚠️ Le **rapport LaTeX et le résumé disent « Random Forest »** — à connaître pour l'entretien (voir Q&R).
- Importances (XGBoost) : `meeting_minutes` 0,357 ; `projects_committed` 0,220 ; `commit_count` 0,189 ; `taux_activite` 0,140 ; puis `meeting_count` 0,042, `meeting_types` 0,024…
- Export : `joblib.dump({'model','label_encoder','features','model_name','accuracy','f1_score'}, 'workload_model.pkl')`.
  Le bundle embarque **l'encodeur de labels et l'ordre exact des features** → aucune désynchronisation colonnes/entraînement à l'inférence.
  Classes de l'encodeur (ordre alphabétique) : `High, Low, Normal, Overloaded`.

### 10.5 Ce que signifie « 99,9 % » (point critique)
Les labels sont une **fonction déterministe des features** (`taux_activite`, `meeting_minutes`, `jira_high_priority`…) qui sont **aussi les entrées du modèle**.
Le modèle **réapprend la règle** ; le score mesure sa capacité à imiter cette règle, **pas** sa capacité à prédire une charge « réellement ressentie ».
Le pipeline de bout en bout (features → entraînement → sérialisation → inférence) est validé ; la validité prédictive réelle reste **à confirmer** avec des labels observés
(retours managers, enquêtes, absences/burn-out). `backend/verify_model_accuracy.py` le rappelle explicitement.

### 10.6 Inférence (`predict_workload`)
`_load_model()` (cache `lru_cache`) → `compute_features` → `DataFrame([indicators])[features]` → `predict` + `predict_proba` → `label_encoder.inverse_transform`.
Sortie : `label`, `confidence` (= proba max ×100), `probabilities` par classe, `color`, et tous les `indicators` (explicabilité : on montre *pourquoi*).
`predict_team_day(date, team)` applique cela à toute l'équipe (exceptions ignorées par employé).
**Séparation des rôles** : le **ML calcule le score**, le **LLM ne fait que rédiger** un rapport à partir de ce score (il ne décide jamais du niveau).

---

## 11. Moteur d'alertes RH (`routers/hr_analytics.py::_build_alerts`)
Règles **déterministes** (sans IA), comparaison mois courant vs mois précédent, seuils relatifs à l'équipe (P75 du nombre de réunions). `avg_meet` = minutes de réunion / jour ouvré.

| Type | Sévérité | Condition |
|---|---|---|
| `surcharge_reunions` | critical | `avg_meet > 160` min/jour |
| `surcharge_reunions` | high | `110 < avg_meet ≤ 160` |
| `inactivite_dev` | high | 0 commit & 0 ticket **et** ≥ 20 réunions |
| `reunionite` | medium | réunions > P75 de l'équipe **et** dev ≤ 1 **et** ≥ 30 réunions |
| `chute_dev` | medium | activité dev mois−1 ≥ 3 **et** baisse ≥ 2 |
| `desequilibre` | medium | dev ≥ 3 **et** réunions ≥ P75 **et** `avg_meet > 80` |

Chaque alerte porte `title`, `description`, `metric`, `severity` et une **action recommandée** ; tri par sévérité puis métrique ; mode `period=all` (agrégat sur tout l'historique) ou `period=month`.
Autres endpoints RH : `/hr/team-dashboard` (score moyen, tendance, top performer, compteurs surcharge par équipe), `/hr/heatmap` (activités/jour sur une année, filtre équipe).

---

## 12. Calendrier intelligent / timeline d'une journée

Pipeline : `employee_events.load_events_for_day` → `day_timeline.build_day_timeline`.
- **Événements** : réunions Outlook (durée réelle), commits GitLab (durée 1 min, horodatés), tickets Jira actifs.
  ⚠️ Jira n'a pas d'heure intra-journée → les tickets sont **répartis régulièrement** sur 9h–18h (`_spread_minutes`), durée forfaitaire 60 min, décalés de 15 min en cas de collision. C'est une **mise en scène**, pas une mesure.
- **Fenêtre de travail** 09:00–18:00 (`WORKDAY_START_HOUR/END_HOUR`) ; seuils `TIMELINE_PREDICT_GAP_MIN=15` (trou minimal pour créer un créneau prédit) et `TIMELINE_IDLE_GAP_MIN=30` (trou de fin de journée).
- **Créneaux « prédits »** (`_predict_gap_label`) : moteur de **règles heuristiques** (pas de ML) qui devine l'activité probable d'un trou à partir de l'événement **précédent et suivant** :
  déjeuner (12:00–13:30, ≤ 90 min) ; démarrage matinal ; après tâche Jira « In Progress » → *Focused work* ; après tâche terminée → *Post-task review* ; avant commit → *Focused work* ;
  après commit → *Post-commit review* ; avant/après réunion → *Meeting prep / Follow-up* ; fin de journée ; repli *Offline work*. Chaque entrée a un `kind` (`activity` | `predicted` | `idle`) pour que l'UI distingue **réel** vs **inféré**.
- Endpoints : `/ai/day-timeline` et `/ai/employee-calendar` (JSON, pas de LLM, rapide) ; `/ai/employee-calendar/stream` (timeline + **une phrase de synthèse Ollama**) — le récit est déterministe, le LLM n'ajoute qu'une synthèse, ce qui limite les hallucinations.

---

## 13. ARIA — chatbot RH (`services/hr_chat.py`)

**Pipeline en 4 étapes** :
1. **Petite conversation ?** `_is_casual` (salutations ou ≤ 3 mots sans mot-clé métier) → réponse directe **sans injecter de données**.
2. **Détection d'intention** `_detect_intent` par **mots-clés** : `team` (nom d'équipe), `compare`, `burnout`, `top`, `alert`, `low`, `overview` (la dernière condition vraie l'emporte).
3. **Construction du contexte (« RAG simplifié »)** `_build_context` : agrège les CSV du mois avec pandas (Jira/GitLab/Outlook par employé → score, minutes, présence %, niveau d'alerte) et formate **uniquement** les lignes pertinentes (top 10, alertes, bloc d'équipe, comparaison A/B, profil individuel + moyenne d'équipe, ou vue globale).
4. **Prompt + streaming** : system prompt (persona « ARIA », règles : français, **« n'invente aucune donnée »**, citer les chiffres, recommandations seulement si la question l'exige), **historique borné aux 8 derniers messages**, contexte encadré `[DONNÉES RH — mois] … [FIN DONNÉES]`, puis `ollama.chat(stream=True)` → générateur → `StreamingResponse(text/plain)`. Le front lit le flux avec `fetch` + `ReadableStream.getReader()` + `TextDecoder` (`HRChat.tsx`), d'où l'effet « token par token ».

**Pourquoi « RAG simplifié » ?** Ce n'est pas du RAG vectoriel : pas d'embeddings ni de base vectorielle. La « récupération » est une **agrégation structurée** de données tabulaires sélectionnée par intention. Choix justifié : les données sont **chiffrées et structurées** (le calcul exact doit venir de pandas, pas du LLM), et le contexte tient dans la fenêtre d'un petit modèle 1B/3B.
**Garde-fous** : le LLM reçoit des chiffres déjà calculés ; interdiction d'inventer dans le prompt ; modèle local. **Pas de vérification automatique** de la réponse après génération.
**Modèle** : `_get_model()` interroge `ollama.list()` et prend `llama3.2:3b` si présent, sinon `llama3.2:1b` (repli si Ollama indisponible). `services/ai_calendar.py` utilise `OLLAMA_MODEL` (défaut `llama3.2:1b`) pour les rapports jour/mois (rapport journalier en 4 sections : Workload Level / Activity Summary / Risk Signals / Manager Recommendation).

---

## 14. API (préfixes dans `main.py`)

| Préfixe | Endpoints principaux | Auth JWT |
|---|---|---|
| `/health` | `GET /` | non |
| `/auth` | `POST /login`, `GET /me` | — |
| `/traces` | `POST /ingest`, `GET /sync-status`, `GET /config`, `GET /gitlab/commits`, `/gitlab/issues`, `/gitlab/merge-requests`, `/jira/issues`, `/person-history`, `POST /person-history/export-files`, stubs `/outlook` `/teams` `/git` | non |
| `/calendar` | `GET /?member=&month=&source=`, `GET /members` | non |
| `/ai` | `POST /daily-report/predict`, `POST /daily-report/stream`, `GET /daily-report/team`, `POST /day-timeline`, `POST /day`, `POST /analyze`, `GET /employee-calendar`, `GET /employee-calendar/stream`, `GET /csv-overview`, `GET /csv-comparison`, `GET /employees`, `GET /teams`, `POST /chat` | non |
| `/hr` | `GET /team-dashboard`, `GET /heatmap`, `GET /alerts` | non |
| `/tasks/manual` | `GET /`, `POST /`, `PATCH /{id}`, `DELETE /{id}` | **oui** |
| `/comments` | `GET /`, `POST /`, `DELETE /{id}` | **oui** |
| `/indicators` | `GET /summary` (valeurs factices — mock) | non |

Réponses **streamées** en `text/plain; charset=utf-8` pour tout ce qui passe par Ollama ; JSON pour le reste. Documentation OpenAPI auto sur `/docs` (FastAPI).
Choix REST : ressources = noms, verbes HTTP = actions, codes cohérents (201 création, 204 suppression, 401/403/422 pour auth/validation, 503 si Ollama/modèle indisponible).

---

## 15. Frontend (React + TypeScript + Vite)

- **`App.tsx`** : composant racine ; état d'auth (`user`, `token`) ; au montage, restaure la session via `GET /auth/me` avec le JWT du `localStorage` ; sinon affiche `LoginPage`, sinon `DashboardLayout`.
- **`DashboardLayout.tsx`** (~890 lignes) : coquille + navigation à **8 onglets** : Dashboard (calendrier + timeline d'un employé), Équipes, Heatmap, Alertes RH, Recherche, Tâches, Vue Équipe, Comparaison.
- Composants : `TeamDashboard`, `PresenceHeatmap`, `HRAlerts`, `EmployeeSearch`, `TaskAssignPanel` (CRUD tâches), `TeamOverview`, `ComparisonPanel` (2 mois côte à côte), `HRChat` (ARIA), `SyncStatusBadge` (badge « Live » alimenté par `/traces/sync-status`).
- Pas de Redux/React Query/routeur/lib de graphiques : `useState`/`useEffect` + `fetch` ; visualisations (heatmap, barres) faites **à la main en CSS/SVG**. Base d'API : `VITE_API_BASE_URL` (défaut `http://127.0.0.1:8000`).
- Pour l'UI : *« orientée aide à la décision plutôt que reporting administratif »* (alertes actionnables, niveaux colorés, actions recommandées).

---

## 16. Limites, incohérences et dette technique (à connaître AVANT l'entretien)

**Méthodologie ML**
1. **Labels par règle + features qui définissent la règle** → 99,9 % = capacité à retrouver la règle, pas de validation réelle (fuite d'information « label leakage » assumée, voir 10.5).
2. **Split aléatoire** (pas temporel, pas par employé) : des jours voisins du même employé peuvent se retrouver en train et en test ; pas de validation croisée.
3. **Écart entraînement / inférence sur les features Jira** : dans le notebook, chaque ticket n'est enregistré que sur son **jour de début et son jour de fin** (donc `jira_active_tasks` ≈ nb de tickets qui commencent/finissent ce jour), alors que `workload.py` compte **tous les tickets actifs sur l'intervalle** `[started, completed]`. De plus, le loader borne les tickets non clos à 90 jours alors que le notebook les laissait ouverts jusqu'au 2026-12-31. Distribution différente à l'inférence → *training/serving skew*.
4. **Deux définitions de « charge »** : (a) labels ML par règle sur `taux_activite` (seuils 0,35/0,85/1,3 → 168/408/624 min), (b) niveaux d'alerte RH par minutes/jour (144/360/528). Et **deux pondérations temporelles** (ML : commit 30 / ticket 60 ; agrégats & ARIA : commit 45 / ticket 30). Documenté dans le rapport comme dette technique à unifier.
5. **Rapport vs code** : le rapport annonce « Random Forest », le `.pkl` est **XGBoost** (le notebook compare les deux et garde le meilleur F1).
6. **Déploiement du modèle fragile** : `xgboost` absent de `requirements.txt` (le `.pkl` ne se charge pas sans) ; `.pkl` entraîné avec scikit-learn **1.6.1** alors que `requirements.txt` fixe **1.5.2** (warning `InconsistentVersionWarning`). Un `.pkl` (pickle) doit être considéré comme code exécutable : ne charger que des fichiers de confiance.

**Données / pipeline**
7. **CSV comme base de données** : lecture pandas + `lru_cache`, écriture sans verrou → pas de concurrence sûre (scheduler vs requêtes), un cache par worker Uvicorn, ne passe pas à l'échelle. Cible : tables SQL/PostgreSQL ou entrepôt + index.
8. **Jira sync limitée** à `maxResults=100` sans pagination (`nextPageToken` non géré) → au-delà de 100 tickets, tickets non récupérés.
9. **Jira `total_duration/active_duration` non calculés** à la synchro (colonnes vides pour les lignes réelles).
10. **Ingestion par polling (10 min)**, pas de webhooks/temps réel. **Teams non intégré** (prévu au cahier des charges comme optionnel).
11. Données majoritairement **synthétiques** : les distributions (ex. 71 % de réunions « 1-on-1 ») reflètent le générateur, pas une entreprise réelle.
12. L'unité « minutes » est **estimée** (forfaits par commit/ticket) : aucune des sources ne mesure le temps de travail réel.

**Sécurité** : voir section 8 (pas de mot de passe, API majoritairement non protégée, secret JWT de repli, JWT en localStorage).

**Qualité / code**
13. **Pas de suite de tests automatisés** (pas de dossier `tests/` pytest) : un script `scripts/test_day_timeline.py` et de la validation manuelle. À améliorer : tests unitaires des features/alertes, tests d'API (`TestClient`), CI.
14. **Routes cassées dans `routers/traces.py`** : `/traces/jira/issues` et `/traces/person-history` appellent `JiraClient.search_issues(_with_activity)` et `OutlookClient.list_events`, **méthodes inexistantes** (reliquat d'un refactor) → erreur si appelées. Le pipeline principal (sync CSV) n'est pas concerné.
15. **Bugs mineurs repérés** : `hr_analytics.py` et `hr_chat.py` lisent `first_name/last_name` et comparent `is_lead == "yes"` alors que `employees.csv` contient `first/last` et `True/False` → noms complets vides et « leads » jamais détectés dans ces vues (les autres routes gèrent correctement `first/last` et `"True"`). `/indicators/summary` est un mock.
16. Duplication de code d'agrégation (Jira/GitLab/Outlook par employé) entre `hr_analytics.py`, `hr_chat.py` et `ai_calendar.py` → à factoriser dans un module d'indicateurs unique.
17. **ARIA** : intention par **mots-clés** (pas sémantique) ; `_is_casual` peut classer à tort une question courte utile (« meilleur backend ») comme conversation légère (pas de données injectées) ; petits modèles 1B/3B → qualité/consistance limitées ; pas de mesure d'exactitude des réponses.
18. **Éthique / RGPD** : surveiller l'activité individuelle est sensible (finalité, proportionnalité, transparence, information des salariés, consentement/CSE, minimisation, durée de conservation). Le projet est un outil d'**aide à la décision** ; les indicateurs sont des **signaux** à vérifier par un échange humain, pas des verdicts.

---

## 17. Pistes d'amélioration (à proposer spontanément)
- Collecter de **vrais labels** (auto-évaluation quotidienne 1–5, retours manager, absences, turnover) → réentraîner, valider par **split temporel** / validation croisée groupée par employé, mesurer PR-AUC/recall sur `Overloaded`, calibrer les probabilités.
- Unifier la définition du coût-temps et la **couche indicateurs** (un seul module) ; supprimer le *training/serving skew* (même fonction de features en entraînement et en prod, ex. *feature store* ou module partagé).
- Remplacer les CSV par **PostgreSQL** (+ Alembic), tables `activities` normalisées, indexes ; ingestion incrémentale et **webhooks** Jira/GitLab/Graph *change notifications*.
- **Auth robuste** : SSO OIDC (Azure AD/Entra), RBAC (manager/RH/admin), protection de **toutes** les routes via `Depends`, cookie `HttpOnly`, secret JWT obligatoire, refresh tokens.
- **Tests + CI/CD** (pytest, tests d'API, GitHub Actions/GitLab CI), conteneurisation (Docker Compose : api + front + postgres + ollama), monitoring/logs structurés.
- ARIA : classification d'intention par **embeddings / LLM function-calling (tool use)** ; vrai RAG si texte non structuré ; évaluation automatique des réponses ; modèle plus grand si GPU.
- MLOps : versionner le modèle (MLflow), surveiller la **dérive** des features, réentraînement planifié.

---

## 18. Comment lancer le projet (démo)
```bash
# 1) Config : copier .env.example -> .env à la RACINE du projet et renseigner (GitLab / Jira / Outlook / JWT_SECRET_KEY / ALLOWED_MANAGER_EMAIL)
#    Sans clés API, l'app fonctionne quand même avec les CSV existants (la synchro renvoie "not configured").
# 2) Backend  (depuis backend/)
pip install -r requirements.txt   # + xgboost (manquant dans requirements)
uvicorn app.main:app --reload     # API sur http://127.0.0.1:8000  — docs sur /docs
# 3) LLM local
ollama pull llama3.2:3b           # (ou llama3.2:1b)
# 4) Frontend (depuis frontend/)
npm install && npm run dev        # http://localhost:5173
```
Variables utiles : `SYNC_INTERVAL_MINUTES`, `DISABLE_SYNC_SCHEDULER`, `OLLAMA_MODEL`, `DATABASE_URL`, `DATASETS_DIR`, `WORKLOAD_MODEL_PATH`, `WORKDAY_START_HOUR`, `WORKDAY_END_HOUR`, `OUTLOOK_SYNC_DAYS_BACK`, `IDENTITY_ALIASES`.

---

## 19. Questions d'entretien probables — réponses prêtes

**Q1. Pitch en 30 secondes ?**
Une plateforme qui remplace le pilotage déclaratif de la charge par des **traces objectives** (Jira, GitLab, Outlook) : collecte automatique toutes les 10 min, indicateurs par employé/jour, **modèle ML** qui classe la charge en 4 niveaux, **moteur d'alertes** (surcharge de réunions, inactivité, chute…), **chatbot ARIA** local (Ollama) et **dashboards React**. FastAPI + pandas + XGBoost + React.

**Q2. Pourquoi FastAPI ?**
Async/ASGI, **validation automatique via Pydantic**, documentation OpenAPI générée (`/docs`), injection de dépendances (`Depends(get_db)`), `StreamingResponse` natif pour le streaming du LLM, excellent écosystème data/ML en Python (pandas, scikit-learn) → un seul langage du connecteur au modèle.

**Q3. Pourquoi des CSV comme source de vérité plutôt que la base ?**
Décision de simplification : un ancien pipeline écrivait les mêmes données en base ET en CSV (deux appels API par source, deux identités pour la même personne). J'ai gardé les CSV car ils sont **exactement ce qu'utilisent le modèle, ARIA et les dashboards**, et parce que le jeu de données synthétique existait déjà sous cette forme. Limites assumées : pas de concurrence sûre, pas d'index, pas scalable → cible PostgreSQL. La BDD garde ce que l'app *produit* (comptes, tâches, notes, fraîcheur de synchro).

**Q4. Comment fonctionne la synchronisation ? Que se passe-t-il si une source tombe ?**
APScheduler `BackgroundScheduler`, intervalle 10 min, `max_instances=1` + `coalesce=True` pour éviter les chevauchements. Chaque source dans son propre `try/except` : une panne Jira n'empêche pas GitLab/Outlook. L'issue (ok/error + message) est écrite dans `activity_sources` et affichée en badge « Live/périmé ». Déduplication : `commit_id` (GitLab), `key` avec upsert (Jira, car les tickets évoluent), `(sujet, début, organisateur)` (Outlook).

**Q5. Comment authentifiez-vous l'accès à Outlook/Microsoft Graph ?**
OAuth 2.0 **client credentials** (app-only) avec **MSAL** : une *app registration* Azure AD avec la permission **applicative** `Calendars.Read` consentie par un admin ; le token est obtenu automatiquement (`acquire_token_for_client`, scope `.default`) → pas de collage manuel. Repli dev : token délégué (expire ~1 h). Endpoint `calendarView` avec pagination.

**Q6. Quelles features et pourquoi ?**
14 features journalières : volume et durée des réunions, diversité des types, commits et projets, tâches Jira actives/terminées/prioritaires, projets Jira actifs, `taux_activite`, `taux_dispersion`, jour de semaine + lundi/vendredi. Elles couvrent **charge de collaboration, production, priorité et fragmentation du contexte** (la dispersion sur plusieurs projets est un facteur de fatigue cognitive).

**Q7. Quel algorithme, pourquoi, et quelles métriques ?**
Classification multi-classes tabulaire. Je compare **Random Forest et XGBoost** (méthodes d'ensemble d'arbres : bonnes sur tabulaire, gèrent les non-linéarités et interactions, pas besoin de normalisation) et je garde le meilleur F1 pondéré : le `.pkl` déployé est **XGBoost** (accuracy 99,92 %, F1 99,91 %). *Note à dire franchement : le rapport mentionne Random Forest, le notebook compare les deux et c'est XGBoost qui a été exporté.* Métriques : accuracy, F1 pondéré, précision/rappel par classe, matrice de confusion ; on surveille surtout le **rappel de `Overloaded`** (un faux négatif coûte plus cher).

**Q8. 99,9 % ce n'est pas suspect ? (overfitting / fuite)**
Oui, et je l'assume. Les labels viennent d'une **règle déterministe** sur les mêmes features (pas de vérité terrain manager) : le modèle réapprend la règle. Ce score valide le **pipeline de bout en bout**, pas la validité prédictive réelle. Pour aller plus loin : labels réels (auto-évaluation, retours managers, absences), split **temporel**/groupé par employé, calibrage des probabilités, comparaison à une baseline (la règle elle-même).

**Q9. Comment évite-t-on le training/serving skew ?**
Le `.pkl` embarque la **liste ordonnée des features** et l'encodeur de labels → l'ordre des colonnes est garanti. Mais je dois reconnaître un écart : dans le notebook les tickets Jira ne sont enregistrés que sur leur jour de début/fin, alors que `workload.py` compte tous les jours actifs. Correctif : une **fonction de features unique** partagée entre notebook et backend, et un test qui compare les distributions.

**Q10. Comment le modèle est-il servi ?**
`joblib.load` une seule fois (`lru_cache`), features calculées à la volée depuis les CSV, `predict` + `predict_proba` → label, confiance, probabilités par classe et indicateurs. Latence faible (pas d'appel LLM). Entraînement hors ligne sur Colab ; pas de réentraînement automatique (MLOps = piste d'amélioration).

**Q11. Rôle du LLM vs rôle du ML ?**
**Le ML décide du niveau, le LLM rédige.** Le chiffre est calculé de manière déterministe (pandas + XGBoost) ; le LLM reçoit ces valeurs dans le prompt pour produire un rapport lisible. Cela limite les hallucinations et garde les résultats traçables.

**Q12. Comment fonctionne ARIA ? Est-ce du vrai RAG ?**
Pipeline : détection d'intention (mots-clés) → agrégation des données pertinentes via pandas → injection dans le prompt (`[DONNÉES RH]…[FIN DONNÉES]`) avec system prompt anti-invention et historique borné à 8 messages → génération **streamée** par Ollama. C'est un **RAG « simplifié »** : la récupération est une agrégation structurée, pas une recherche vectorielle, car les données sont tabulaires et le calcul doit rester exact. Limites : intention par mots-clés, petits modèles locaux, pas d'évaluation automatique des réponses. Évolution : *function calling / tool use* pour laisser le LLM choisir la requête.

**Q13. Pourquoi Ollama / un LLM local ?**
**Confidentialité** (les données d'activité individuelles ne quittent pas l'infrastructure), pas de coût par requête, pas de dépendance à un fournisseur. Contrepartie : modèles 1B/3B moins puissants et besoin de ressources locales.

**Q14. Comment fonctionne le streaming ?**
Le service est un **générateur Python** qui `yield` chaque token d'`ollama.chat(stream=True)` ; FastAPI l'enveloppe dans une `StreamingResponse(text/plain)`. Côté React, `fetch` puis `res.body.getReader()` + `TextDecoder` accumulent les chunks dans l'état → affichage progressif (meilleure latence perçue).

**Q15. Comment la timeline « devine » ce que l'employé faisait ?**
Ce n'est **pas de l'IA** : un moteur de règles heuristiques regarde l'événement précédent et suivant d'un trou ≥ 15 min (ex. après un ticket « In Progress » et avant un commit → « Focused work »). Chaque bloc est marqué `kind=predicted` pour que l'UI le distingue du **réel**. Transparence importante : ce sont des **hypothèses**, pas des mesures ; les tickets Jira, sans heure, sont répartis artificiellement sur la journée.

**Q16. Comment détectez-vous burn-out / réunionite ?**
Règles métier explicites et **explicables** (section 11) : ex. > 160 min/jour de réunions = critique ; « réunionite » = plus de réunions que 75 % de l'équipe **et** quasi aucune production. Avantage sur un modèle opaque : le manager comprend *pourquoi* l'alerte est levée et reçoit une **action recommandée**. Ce sont des signaux, pas des diagnostics.

**Q17. Sécurité : comment protégez-vous l'API ?**
JWT HS256 (7 j), validation **côté serveur** (jamais uniquement côté client), secrets en variables d'environnement, CORS restreint, allow-list du manager, LLM local. **Limites assumées** : pas de mot de passe, seules les routes tâches/notes exigent le token, secret de repli en dev, token en `localStorage`. Roadmap : OIDC/Entra ID, RBAC, `Depends` global, cookie `HttpOnly`.

**Q18. Qu'est-ce qu'un JWT ? Pourquoi HS256 ?**
Jeton signé `header.payload.signature` (base64url) contenant des claims (`sub`, `exp`…). HS256 = signature **symétrique** HMAC-SHA256 avec un secret partagé côté serveur : simple pour un seul service ; en multi-services on préférerait RS256/ES256 (clé publique de vérification). Le serveur est **stateless** (pas de session), mais un JWT ne peut pas être révoqué avant expiration sans liste de révocation.

**Q19. Comment gérez-vous le schéma de base et les migrations ?**
SQLAlchemy 2.0 déclaratif ; `init_db()` = `create_all` + `ALTER TABLE` conditionnels compatibles SQLite/PostgreSQL. C'est un compromis POC ; en production : **Alembic** (déjà dans les dépendances) avec migrations versionnées.

**Q20. Pourquoi une table `employees` miroir du CSV ?**
Pour l'**intégrité référentielle** : `manual_tasks.employee_username` et `day_comments.employee_username` sont de vraies **clés étrangères** ; on ne peut plus assigner une tâche à un employé inexistant (la route renvoie 422 « Employé inconnu »).

**Q21. Comment gérez-vous la même personne avec plusieurs emails ?**
Variable `IDENTITY_ALIASES` (mapping email → username canonique) appliquée par `_resolve_username` dans toutes les synchros ; sinon partie locale de l'email, sinon nom d'affichage assaini. Sans cela l'activité d'une personne serait éclatée entre plusieurs « employés ».

**Q22. Que faire si le nombre d'employés/événements est × 100 ?**
Sortir des CSV : PostgreSQL + index (employé, date), agrégations SQL/matérialisées, ingestion incrémentale (watermark `updated_since`) ou webhooks, cache Redis, file de tâches (Celery/RQ) à la place d'APScheduler in-process, plusieurs workers Uvicorn/Gunicorn, pré-calcul des features par lot (job nocturne) au lieu de calcul à la volée.

**Q23. Comment testez-vous ?**
Honnêtement : validation manuelle + un script (`test_day_timeline.py`) + vérification du modèle (`verify_model_accuracy.py`) + cas de cohérence métier. Il manque une suite **pytest** automatisée : je testerais en priorité `compute_features` (cas limites : jour sans trace, ticket sans date de fin), `_build_alerts` (seuils exacts) et les routes avec `TestClient` + une base SQLite en mémoire, avec CI.

**Q24. Quelle est la plus grosse difficulté rencontrée ?**
(À personnaliser avec ton vécu.) Pistes vraies dans le code : réconcilier les **identités** entre outils ; obtenir un accès **Graph app-only** (consentement admin) ; éviter que des **tickets sans date de fin gonflent la charge** (règle des 90 jours) ; passer d'un **double pipeline** (BDD + CSV) à une source unique de vérité ; faire du **streaming** de bout en bout (Ollama → FastAPI → React).

**Q25. Quelles considérations éthiques / RGPD ?**
Suivi d'activité individuel = donnée personnelle sensible : finalité claire (pilotage de charge et prévention de la surcharge, pas surveillance disciplinaire), **transparence** envers les salariés, minimisation (pas de contenu de mails/code, seulement des métadonnées : sujet, horaires, titres de commits), accès restreint au manager, durée de conservation, consultation des instances représentatives. Les indicateurs sont des **signaux d'aide à la décision** — l'humain tranche. LLM local = pas de transfert à un tiers.

**Q26. Différence entre `accuracy` et `F1` ? Pourquoi F1 pondéré ?**
Accuracy = part de bonnes prédictions, trompeuse si classes déséquilibrées. F1 = moyenne harmonique précision/rappel ; **pondéré** = moyenne des F1 par classe pondérée par leur effectif. Pour ce cas d'usage, je regarderais surtout le **rappel de `Overloaded`**.

**Q27. Pourquoi RF/XGBoost et pas un réseau de neurones ?**
Données **tabulaires de taille modérée** : les arbres boostés sont généralement au moins aussi bons, plus rapides à entraîner, peu sensibles à l'échelle des variables, et plus **interprétables** (importance des features). Un réseau apporterait de la complexité sans gain démontrable ici.

**Q28. Qu'est-ce que le `taux_activite` et pourquoi 30 et 60 minutes ?**
Somme d'équivalents-minutes (réunions réelles + 30 min/commit + 60 min/tâche active) sur 480 min. Les forfaits sont une **approximation délibérée** (aucune source ne mesure le temps réel) qui donne une variable unique et comparable entre employés. Ils sont paramétrables et pourraient être calibrés statistiquement (ou sur des données de time-tracking réelles).

**Q29. Où sont les incohérences connues dans votre projet ?** *(à dire proactivement si on te pousse)*
Deux pondérations (30/60 vs 45/30) ; rapport « Random Forest » vs `.pkl` XGBoost ; `xgboost` absent des requirements ; features Jira différentes entre entraînement et production ; routes `/traces` cassées après refactor ; pas de tests ; API partiellement non authentifiée. → Toutes listées en section 16 avec le correctif envisagé.

**Q30. Si vous aviez 2 mois de plus ?**
1) Vrais labels + validation temporelle ; 2) unification des indicateurs et suppression du skew ; 3) PostgreSQL + Alembic + Docker Compose ; 4) auth OIDC + RBAC + toutes routes protégées ; 5) tests + CI ; 6) intégration Teams ; 7) ARIA en *tool use* ; 8) monitoring de dérive du modèle.

---

## 20. Aide-mémoire des chiffres et noms
- **Formules** : `taux_activite=(réunions_min + 30·commits + 60·tâches_actives)/480` ; `dev_score=min(100,(3·GitLab+2·Jira+0,5·Outlook)/6)`.
- **Seuils charge (min/jour)** : Overloaded > 528 ; High > 360 ; Normal 144–360 ; Low < 144.
- **Alertes** : réunions > 160 (critical) / > 110 (high) min/jour ; inactivité = 0 dev & ≥ 20 réunions ; réunionite = > P75 équipe & dev ≤ 1 & ≥ 30 réunions.
- **ML** : 14 features, 4 classes, split 80/20 stratifié seed 42, RF (200 arbres, prof. 12) vs XGB (300 arbres, prof. 6, lr 0,1) ; **déployé : XGBoost**, acc 0,9992, F1 0,9991.
- **Sync** : 10 min, `max_instances=1`, `coalesce=True` ; Outlook 400 jours en arrière ; Jira ticket non clos → borne 90 jours.
- **JWT** : HS256, 7 jours. **LLM** : `llama3.2:3b` (repli `1b`), historique ARIA 8 messages.
- **Front** : React 18.3, TS 5.6, Vite 6, 8 onglets, aucune lib de graphiques. **Back** : FastAPI 0.115, SQLAlchemy 2.0, 6 tables.
