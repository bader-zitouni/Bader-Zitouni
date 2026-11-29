"""
Generate enterprise-scale GitLab commits dataset for 200 employees.

Columns match the existing gitlab_commits.csv format:
  commit_id, author_name, author_email, created_at, title, project_ref, web_url

Run: python generate_gitlab.py
Output: gitlab_enterprise.csv
"""

import csv
import hashlib
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(99)

START = datetime(2022, 1, 1)
END   = datetime(2025, 12, 31)

GITLAB_BASE_URL = "https://gitlab.company.internal"

# ── Team -> projects mapping (same as Jira) ───────────────────────────────────
TEAM_PROJECTS = {
    "backend":          ["platform-core", "api-gateway", "versatile-data-kit"],
    "frontend":         ["web-portal", "customer-portal", "mobile-app"],
    "devops":           ["devops-automation", "platform-core", "security-framework"],
    "data-engineering": ["data-pipeline", "analytics-engine", "versatile-data-kit"],
    "qa":               ["testing-framework", "web-portal", "mobile-app"],
    "product":          ["customer-portal", "reporting-service", "web-portal"],
    "security":         ["security-framework", "api-gateway", "platform-core"],
    "mobile":           ["mobile-app", "api-gateway", "customer-portal"],
    "data-science":     ["ml-platform", "analytics-engine", "data-pipeline"],
    "architecture":     ["platform-core", "ml-platform", "api-gateway"],
}

# ── Commit message templates per team ─────────────────────────────────────────
COMMIT_TEMPLATES = {
    "backend": [
        "feat: add {feature} endpoint to {module} controller",
        "fix: resolve null pointer in {module} service",
        "refactor: extract {module} logic into separate service",
        "chore: update dependencies for {module} module",
        "perf: optimize {module} database queries",
        "test: add unit tests for {module} controller",
        "fix: handle edge case in {feature} validation",
        "feat: implement pagination for {module} list API",
        "refactor: rename {module} methods to follow naming convention",
        "fix: correct {feature} response status codes",
        "chore: remove deprecated {module} endpoints",
        "feat: add caching layer to {module} service",
        "fix: {module} authentication token expiry bug",
        "perf: reduce {feature} API response time by 40pct",
        "docs: update {module} API documentation",
    ],
    "frontend": [
        "feat: implement {feature} component with responsive layout",
        "fix: resolve {feature} rendering issue on Safari",
        "style: update {module} styles to match design system",
        "refactor: migrate {module} component to React hooks",
        "feat: add dark mode support for {feature} page",
        "fix: {feature} form validation not triggering on submit",
        "perf: lazy load {module} assets to improve load time",
        "test: add Cypress tests for {feature} user flow",
        "feat: implement {module} skeleton loading state",
        "fix: correct z-index issue in {feature} modal",
        "chore: upgrade React to latest version in {module}",
        "feat: add keyboard navigation to {feature} dropdown",
        "fix: memory leak in {module} event listeners",
        "style: fix {feature} button alignment on mobile",
        "refactor: split {module} into smaller sub-components",
    ],
    "devops": [
        "chore: update {module} Docker base image to Alpine 3.18",
        "fix: correct {feature} Kubernetes resource limits",
        "feat: add {module} health check endpoint to deployment",
        "chore: rotate {feature} secrets in Vault",
        "fix: {module} CI pipeline failing on merge to main",
        "feat: implement blue-green deployment for {module}",
        "chore: upgrade Terraform provider for {feature}",
        "fix: {module} pod restart loop due to OOM",
        "feat: add {feature} monitoring dashboard in Grafana",
        "chore: clean up unused {module} cloud resources",
        "fix: {feature} load balancer health check timeout",
        "feat: automate {module} certificate renewal",
        "chore: update {feature} Helm chart to v3",
        "fix: {module} log aggregation missing ERROR level",
        "feat: set up disaster recovery for {feature} database",
    ],
    "data-engineering": [
        "feat: implement {feature} ETL pipeline with Airflow",
        "fix: {module} data ingestion dropping null records",
        "perf: optimize {feature} Spark job by 60pct",
        "feat: add data quality checks for {module} pipeline",
        "fix: {feature} schema mismatch in data warehouse",
        "chore: update {module} pipeline schedule to hourly",
        "feat: implement incremental load for {feature} table",
        "fix: {module} duplicates in daily aggregation job",
        "refactor: rewrite {feature} transformation logic in PySpark",
        "feat: add {module} data lineage tracking",
        "fix: {feature} timestamp timezone conversion error",
        "perf: partition {module} table by date for faster queries",
        "feat: implement {feature} real-time streaming with Kafka",
        "fix: {module} pipeline failing on weekends",
        "chore: archive old {feature} raw data to cold storage",
    ],
    "qa": [
        "test: add regression tests for {feature} release",
        "fix: update {module} test fixtures for new schema",
        "test: implement E2E test suite for {feature} workflow",
        "chore: upgrade Selenium version for {module} tests",
        "test: add load tests for {feature} API under 1000 rps",
        "fix: {module} flaky test due to timing issue",
        "test: add negative test cases for {feature} validation",
        "chore: clean up obsolete {module} test cases",
        "test: increase code coverage for {feature} to 80pct",
        "fix: {module} test environment configuration error",
        "test: add contract tests for {feature} API",
        "chore: update {module} test data generators",
        "test: implement chaos testing for {feature} service",
        "fix: {module} integration test database cleanup",
        "test: add accessibility tests for {feature} UI",
    ],
    "product": [
        "docs: update {feature} product requirements document",
        "chore: add {module} user story acceptance criteria",
        "docs: write {feature} release notes for v2.1",
        "chore: update {module} roadmap Q3 priorities",
        "docs: create {feature} onboarding guide",
        "chore: refine {module} backlog items with estimates",
        "docs: document {feature} KPI definitions",
        "chore: update {module} competitive analysis",
        "docs: add {feature} FAQ to knowledge base",
        "chore: prepare {module} demo script for stakeholders",
    ],
    "security": [
        "fix: patch CVE-2024-1234 in {module} dependency",
        "feat: implement rate limiting for {feature} API",
        "fix: {module} SQL injection vulnerability in search",
        "feat: add MFA support for {feature} login flow",
        "chore: rotate {module} API keys and secrets",
        "fix: {feature} XSS vulnerability in user input",
        "feat: implement {module} audit logging",
        "chore: update {feature} SSL certificates",
        "fix: {module} privilege escalation vulnerability",
        "feat: add SAST scanning to {feature} CI pipeline",
        "fix: {module} insecure direct object reference",
        "chore: conduct {feature} dependency vulnerability scan",
        "feat: implement {module} data encryption at rest",
        "fix: {feature} CORS misconfiguration",
        "chore: update {module} security headers policy",
    ],
    "mobile": [
        "feat: implement {feature} screen with native animations",
        "fix: {module} crash on iOS 17 landscape mode",
        "perf: reduce {feature} app startup time by 30pct",
        "feat: add biometric auth to {module} login",
        "fix: {feature} push notifications not received on Android",
        "refactor: migrate {module} to SwiftUI",
        "feat: implement offline mode for {feature}",
        "fix: {module} memory warning on low-end devices",
        "chore: update {feature} app icons for iOS 17",
        "feat: add {module} deep linking support",
        "fix: {feature} scroll performance on Android 14",
        "test: add unit tests for {module} business logic",
        "feat: implement {feature} widget for home screen",
        "fix: {module} image caching causing storage bloat",
        "chore: upgrade {feature} SDK to latest version",
    ],
    "data-science": [
        "feat: train {feature} prediction model v2",
        "fix: {module} model overfitting on validation set",
        "perf: optimize {feature} inference pipeline latency",
        "feat: implement {module} A/B testing framework",
        "fix: {feature} feature engineering data leakage bug",
        "chore: retrain {module} model with 2024 data",
        "feat: add explainability dashboard for {feature} model",
        "fix: {module} prediction API timeout under load",
        "feat: implement {feature} recommendation engine v3",
        "chore: version {module} model artifacts in MLflow",
        "fix: {feature} data drift causing model degradation",
        "feat: add {module} online learning capability",
        "fix: {feature} batch prediction job memory overflow",
        "chore: document {module} model training procedure",
        "feat: implement {feature} anomaly detection module",
    ],
    "architecture": [
        "docs: create ADR for {feature} service decomposition",
        "feat: prototype {module} event-driven architecture",
        "docs: update {feature} system design diagrams",
        "chore: evaluate {module} technology alternatives",
        "docs: define {feature} API contract standards",
        "feat: implement {module} service mesh proof of concept",
        "docs: write {feature} migration strategy document",
        "chore: review {module} scalability benchmarks",
        "docs: update {feature} data flow documentation",
        "feat: design {module} multi-region deployment strategy",
    ],
}

FEATURES = ["user-auth", "dashboard", "reporting", "notifications", "search",
            "payment", "analytics", "export", "import", "settings", "profile",
            "admin", "audit", "workflow", "integration", "onboarding", "billing"]
MODULES  = ["user", "project", "task", "team", "report", "config", "metrics",
            "logs", "alerts", "permissions", "cache", "queue", "storage", "auth"]

BRANCHES = ["main", "develop", "feature/{slug}", "hotfix/{slug}", "release/v{v}"]


# ── Helpers ───────────────────────────────────────────────────────────────────

def sha1_hex(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def rand_commit_id(author: str, ts: datetime, salt: int) -> str:
    return sha1_hex(f"{author}{ts.isoformat()}{salt}{random.random()}")


def rand_datetime(start: datetime, end: datetime) -> datetime:
    delta = int((end - start).total_seconds())
    secs  = random.randint(0, delta)
    dt    = start + timedelta(seconds=secs)
    # bias toward work hours Mon-Fri
    if dt.weekday() >= 5:
        dt += timedelta(days=(7 - dt.weekday()))
    hour = random.choices(
        range(8, 20),
        weights=[1,3,5,6,6,5,4,3,3,4,3,2],
        k=1
    )[0]
    return dt.replace(hour=hour, minute=random.randint(0, 59),
                      second=random.randint(0, 59), microsecond=0)


def make_email(username: str) -> str:
    return f"{username}@company.internal"


def make_fullname(first: str, last: str) -> str:
    return f"{first} {last}"


def commits_per_person(team: str) -> int:
    """Return number of commits for this employee — varies by team and workload."""
    base = {
        "backend":          55,
        "frontend":         48,
        "devops":           40,
        "data-engineering": 50,
        "qa":               30,
        "product":          10,
        "security":         35,
        "mobile":           45,
        "data-science":     38,
        "architecture":     20,
    }.get(team, 30)
    factor = random.choices(
        [0.3, 0.6, 1.0, 1.4, 2.0],
        weights=[0.08, 0.17, 0.50, 0.18, 0.07],
    )[0]
    return max(5, int(base * factor))


# ── Generate ──────────────────────────────────────────────────────────────────

def generate(employees: list[dict]) -> list[dict]:
    rows = []

    for emp in employees:
        team      = emp["team"]
        username  = emp["username"]
        full_name = make_fullname(emp["first"], emp["last"])
        email     = make_email(username)
        projects  = TEAM_PROJECTS.get(team, ["platform-core"])
        templates = COMMIT_TEMPLATES.get(team, COMMIT_TEMPLATES["backend"])
        n_commits = commits_per_person(team)

        for i in range(n_commits):
            project = random.choice(projects)
            ts      = rand_datetime(START, END)

            msg = random.choice(templates).format(
                feature=random.choice(FEATURES),
                module=random.choice(MODULES),
            )

            commit_id = rand_commit_id(username, ts, i)
            project_ref = f"company-group/{project}"
            web_url = (
                f"{GITLAB_BASE_URL}/company-group/{project}"
                f"/-/commit/{commit_id}"
            )

            rows.append({
                "commit_id":   commit_id,
                "author_name": full_name,
                "author_email":email,
                "created_at":  ts.strftime("%Y-%m-%dT%H:%M:%S.000+00:00"),
                "title":       msg,
                "project_ref": project_ref,
                "web_url":     web_url,
            })

    rows.sort(key=lambda r: r["created_at"])
    return rows


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    base = Path(__file__).parent

    employees = list(csv.DictReader((base / "employees.csv").open(encoding="utf-8")))
    print(f"Loaded {len(employees)} employees")

    print("Generating GitLab commits...")
    rows = generate(employees)

    out_path = base / "gitlab_enterprise.csv"
    fields   = ["commit_id", "author_name", "author_email",
                "created_at", "title", "project_ref", "web_url"]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    print(f"Done: {len(rows)} commits written -> gitlab_enterprise.csv")

    # Quick stats
    from collections import Counter
    authors = Counter(r["author_email"] for r in rows)
    projects = Counter(r["project_ref"] for r in rows)
    print(f"Unique authors  : {len(authors)}")
    print(f"Unique projects : {len(projects)}")
    print(f"Date range      : {rows[0]['created_at'][:10]} -> {rows[-1]['created_at'][:10]}")
    print("Top 5 projects:")
    for p, c in projects.most_common(5):
        print(f"  {p:<45} {c} commits")


if __name__ == "__main__":
    main()
