# Public datasets for Jira + GitLab workload analysis

There is no single official dataset that links **the same project** on Jira and GitLab with full history.  
For your PFE, use one of these approaches:

## 1. Your own project (recommended)

Use your live APIs (already configured in `.env`):

- Jira: `JIRA_BASE_URL`, `JIRA_PROJECT_KEY=KAN`
- GitLab: `GITLAB_PROJECT_ID=zitouni.badr1103-group/zitouni.badr1103-project`

Ingest into SQLite:

```http
POST /traces/ingest
```

Then open the calendar and run **AI Timeline** on a day.

---

## 2. Public GitLab datasets (commits, issues, MRs)

| Dataset | Link | Content |
|--------|------|---------|
| **GitLab.com public API** | https://docs.gitlab.com/ee/api/ | Any public project (e.g. `gitlab-org/gitlab`) |
| **GHTorrent (GitHub, adaptable)** | https://ghtorrent.org/ | Commits, issues (GitHub; methodology applies to GitLab) |
| **Software Heritage** | https://www.softwareheritage.org/ | Source code history (not Jira) |
| **MSR Mining Challenge** | https://2024.msrconf.org/ | Research datasets (often GitHub + issues) |

Example public GitLab project for API tests:

- https://gitlab.com/gitlab-org/gitlab
- https://gitlab.com/gnome/gimp

---

## 3. Public Jira / issue-tracking datasets

| Dataset | Link | Notes |
|--------|------|-------|
| **Atlassian Community samples** | https://developer.atlassian.com/cloud/jira/platform/rest/v3/intro/ | API docs + sandbox project |
| **Kaggle – Jira Issue Tracking** | https://www.kaggle.com/search?q=jira+issue | CSV exports, no live API |
| **Promise / OSS defect datasets** | https://promise.site/ | Bugs + metrics (not Jira API) |
| **Apache Jira instances** | e.g. https://issues.apache.org/jira/ | Real Jira, read-only for many projects |

---

## 4. Linked Jira + Git (research corpora)

These are used in software analytics papers; linkage is often **commit message → issue key** (e.g. `KAN-11`):

| Resource | Link |
|----------|------|
| **JIRA-Repositories (GitHub)** | https://github.com/JIRA-Project/JIRA |
| **CoREBench / defect–commit links** | Search "defect commit linkage dataset" on Zenodo |
| **Zenodo MSR artifacts** | https://zenodo.org/search?q=mining+software+repositories |
| **OpenScience for Apache projects** | Jira + Git mirrors on GitHub |

---

## 5. Practical strategy for your AI model

1. **Ingest** your real Jira + GitLab traces (`POST /traces/ingest`).
2. **Export** JSON files (`POST /traces/person-history/export-files`).
3. **Train / prompt** Ollama on daily timelines (`POST /ai/day-timeline`).
4. Optionally enrich with a public Kaggle Jira CSV for extra issue patterns (not linked to your GitLab).

---

## 6. API endpoints in this project

| Feature | Endpoint |
|---------|----------|
| Ingest all sources | `POST /traces/ingest` |
| Calendar month view | `GET /calendar/?member=&month=` |
| AI day timeline (JSON) | `POST /ai/day-timeline` |
| Team overview | `GET /team/overview?month=` |
| Alerts | `GET /team/alerts?month=` |
| Load prediction | `GET /team/prediction?member=&month=` |
| Period comparison | `GET /team/comparison?member=&month1=&month2=` |
| Manager day notes | `GET/POST /comments/` |
