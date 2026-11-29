"""
Generate enterprise-scale datasets for 200 employees organized in teams.

Output:
  jira_enterprise.csv    ~6000 rows  (tasks assigned across all 200 employees)
  outlook_enterprise.csv ~15000 rows (meetings reflecting team structure)

Run: python generate_enterprise.py
"""

import csv
import hashlib
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)

# ── Date range ────────────────────────────────────────────────────────────────
START = datetime(2022, 1, 1)
END   = datetime(2025, 12, 31)

WORK_START = 9
WORK_END   = 18

# ── Teams and their projects ──────────────────────────────────────────────────
TEAMS = {
    "backend":          {"size": 28, "projects": ["platform-core", "api-gateway", "versatile-data-kit"]},
    "frontend":         {"size": 24, "projects": ["web-portal", "customer-portal", "mobile-app"]},
    "devops":           {"size": 18, "projects": ["devops-automation", "platform-core", "security-framework"]},
    "data-engineering": {"size": 26, "projects": ["data-pipeline", "analytics-engine", "versatile-data-kit"]},
    "qa":               {"size": 20, "projects": ["testing-framework", "web-portal", "mobile-app"]},
    "product":          {"size": 16, "projects": ["customer-portal", "reporting-service", "web-portal"]},
    "security":         {"size": 14, "projects": ["security-framework", "api-gateway", "platform-core"]},
    "mobile":           {"size": 22, "projects": ["mobile-app", "api-gateway", "customer-portal"]},
    "data-science":     {"size": 24, "projects": ["ml-platform", "analytics-engine", "data-pipeline"]},
    "architecture":     {"size": 8,  "projects": ["platform-core", "ml-platform", "api-gateway"]},
}
# Total = 200

PROJECTS = [
    "platform-core", "api-gateway", "versatile-data-kit", "web-portal",
    "customer-portal", "mobile-app", "devops-automation", "data-pipeline",
    "analytics-engine", "testing-framework", "reporting-service",
    "security-framework", "ml-platform",
]

# ── Name pools ────────────────────────────────────────────────────────────────
FIRST_NAMES = [
    "Alice","Bob","Carlos","Diana","Emma","Frank","Grace","Hassan","Isabelle","James",
    "Karim","Laura","Mohamed","Nina","Omar","Priya","Quentin","Rachel","Sarah","Thomas",
    "Uma","Victor","Wendy","Xavier","Yasmine","Zoe","Antoine","Badr","Claire","David",
    "Elena","Francois","Gabriel","Helen","Ivan","Julia","Kevin","Lena","Marc","Nadia",
    "Olivier","Pierre","Rania","Sofiane","Taha","Ursula","Vincent","Wafa","Yann","Zineb",
    "Adam","Beatrice","Cedric","Dorothee","Ethan","Fatima","Guillaume","Hannah","Ibrahim",
    "Jade","Khalid","Lucie","Mathieu","Nour","Pablo","Qiong","Roberto","Sylvie","Theo",
    "Valentina","William","Xin","Youssef","Amina","Benjamin","Charlotte","Denis","Elise",
    "Felix","Ghislaine","Hugo","Ines","Jerome","Khadija","Louis","Margot","Nicolas","Oceane",
    "Pascal","Quentin","Raphael","Stephanie","Tristan","Valerie","Zacharie","Aisha","Benoit",
    "Chloe","Damien","Emilie","Florian","Geraldine","Hamid","Irene","Jean","Kenza","Lionel",
    "Melissa","Nathan","Ophelie","Philippe","Romain","Severine","Thibault","Veronique",
]

LAST_NAMES = [
    "Martin","Bernard","Dubois","Thomas","Robert","Richard","Petit","Durand","Leroy","Moreau",
    "Simon","Laurent","Lefebvre","Michel","Garcia","David","Bertrand","Roux","Vincent","Fournier",
    "Morel","Girard","Andre","Mercier","Dupont","Lambert","Bonnet","Martinez","Legrand","Garnier",
    "Faure","Rousseau","Blanc","Guerin","Muller","Henry","Roussel","Nicolas","Perrin","Morin",
    "Mathieu","Clement","Gauthier","Dumont","Lopez","Fontaine","Chevalier","Robin","Masson","Schmitt",
    "Adam","Brun","Noël","Picard","Vidal","Lucas","Marchand","Colin","Denis","Aubert",
    "Renard","Maille","Charpentier","Bourgeois","Baron","Breton","Rey","Arnaud","Moran","Gilles",
    "Carpentier","Poulain","Carre","Barbier","Huet","Lacroix","Renaud","Michaud","Hubert","Roy",
    "Benoit","Leclercq","Delacroix","Paris","Joubert","Lesage","Allard","Leclerc","Vallet","Boyer",
    "Vasseur","Guillaume","Perrot","Labbe","Lemaire","Gosselin","Collet","Masse","Pereira","Noel",
]

LOCATIONS = ["Teams", "Salle A", "Salle B", "Salle C", "Zoom", "Google Meet",
             "Bureau 3F", "Bureau 2F", "Salle Conf 1", "Online", "Auditorium"]

# ── Jira task templates per team ──────────────────────────────────────────────
TASK_TEMPLATES = {
    "backend": [
        "Implement REST endpoint for {feature}",
        "Fix bug in {service} service authentication",
        "Refactor {module} module for performance",
        "Add unit tests for {module} controller",
        "Migrate {service} to new database schema",
        "Review PR: {feature} implementation",
        "Investigate {service} memory leak",
        "Update {module} API documentation",
    ],
    "frontend": [
        "Design UI component for {feature} page",
        "Fix layout bug on {feature} dashboard",
        "Implement {feature} form validation",
        "Migrate {module} component to TypeScript",
        "Add accessibility support to {feature}",
        "Performance optimization for {feature} list view",
        "Write E2E test for {feature} workflow",
        "Update {feature} styles to new design system",
    ],
    "devops": [
        "Setup CI/CD pipeline for {service}",
        "Configure Kubernetes deployment for {service}",
        "Automate backup for {module} database",
        "Monitor and alert setup for {service}",
        "Upgrade {module} infrastructure to v2",
        "Incident response: {service} downtime",
        "Optimize Docker image for {service}",
        "Write Terraform module for {module}",
    ],
    "data-engineering": [
        "Build ETL pipeline for {feature} data",
        "Optimize {module} data warehouse queries",
        "Implement data quality checks for {feature}",
        "Migrate {module} to Apache Spark",
        "Design schema for {feature} analytics",
        "Fix data ingestion bug in {service}",
        "Create data catalog for {module}",
        "Automate {feature} reporting pipeline",
    ],
    "qa": [
        "Write test plan for {feature} release",
        "Execute regression tests for {service}",
        "Automate test cases for {feature}",
        "Report and track bug in {module}",
        "Performance test for {service} API",
        "Validate {feature} against requirements",
        "Setup test environment for {module}",
        "Review test coverage for {service}",
    ],
    "product": [
        "Define requirements for {feature}",
        "Create user stories for {module} epic",
        "Conduct user research for {feature}",
        "Prioritize {module} backlog",
        "Write PRD for {feature}",
        "Coordinate {feature} release plan",
        "Stakeholder review for {module}",
        "Define KPIs for {feature} launch",
    ],
    "security": [
        "Security audit for {service}",
        "Implement OAuth2 for {module}",
        "Penetration testing {service} API",
        "Fix CVE vulnerability in {module}",
        "Review access controls for {service}",
        "Implement encryption for {feature} data",
        "Security training for {module} team",
        "Compliance check for {feature}",
    ],
    "mobile": [
        "Implement {feature} screen on iOS",
        "Fix crash on {feature} page Android",
        "Integrate {service} API in mobile app",
        "Optimize {feature} load time on mobile",
        "Write unit tests for {module} module",
        "Release {feature} to App Store",
        "Implement push notifications for {feature}",
        "Fix offline mode for {module}",
    ],
    "data-science": [
        "Train model for {feature} prediction",
        "Evaluate {module} ML model accuracy",
        "Feature engineering for {feature} dataset",
        "Deploy {module} model to production",
        "Build dashboard for {feature} insights",
        "Research {feature} algorithm improvements",
        "Clean and prepare {module} training data",
        "A/B test {feature} recommendation model",
    ],
    "architecture": [
        "Design microservices architecture for {feature}",
        "Review {module} system design",
        "Define API contracts for {service}",
        "Evaluate technology stack for {feature}",
        "Create architecture decision record for {module}",
        "Lead technical spike on {feature}",
        "Review scalability of {service}",
        "Define data model for {module}",
    ],
}

FEATURES = ["user-auth","dashboard","reporting","notifications","search","payment","analytics",
            "export","import","settings","profile","admin","audit","workflow","integration"]
SERVICES = ["core","gateway","auth","billing","notification","search","cache","queue","storage","proxy"]
MODULES  = ["user","project","task","team","report","config","metrics","logs","alerts","permissions"]

PRIORITIES = ["Low","Medium","High","Critical"]
PRIORITY_WEIGHTS = [0.15, 0.50, 0.28, 0.07]

TYPES = ["Story","Task","Bug","Epic","Sub-task"]
TYPE_WEIGHTS = [0.30, 0.35, 0.25, 0.05, 0.05]

STATUSES_OPEN   = ["opened","in_progress","in_review"]
STATUSES_CLOSED = ["closed","done","cancelled"]

MEETING_TEMPLATES = [
    {"subject": "Daily Standup - {team}",         "type": "Standup",       "duration": 15,  "scope": "team",       "recurrence": "daily"},
    {"subject": "Sprint Planning - {team}",        "type": "Planning",      "duration": 90,  "scope": "team",       "recurrence": "biweekly"},
    {"subject": "Sprint Review - {team}",          "type": "Review",        "duration": 60,  "scope": "team",       "recurrence": "biweekly"},
    {"subject": "Sprint Retrospective - {team}",   "type": "Retrospective", "duration": 45,  "scope": "team",       "recurrence": "biweekly"},
    {"subject": "Backlog Grooming - {team}",       "type": "Grooming",      "duration": 60,  "scope": "team",       "recurrence": "biweekly"},
    {"subject": "1-on-1 with Manager",             "type": "1-on-1",        "duration": 30,  "scope": "individual", "recurrence": "weekly"},
    {"subject": "Technical Design Review",         "type": "Design",        "duration": 60,  "scope": "cross-team", "recurrence": "random"},
    {"subject": "Cross-team Sync",                 "type": "Sync",          "duration": 45,  "scope": "cross-team", "recurrence": "random"},
    {"subject": "Architecture Review",             "type": "Design",        "duration": 90,  "scope": "cross-team", "recurrence": "random"},
    {"subject": "All-Hands Meeting",               "type": "All-Hands",     "duration": 60,  "scope": "company",    "recurrence": "monthly"},
    {"subject": "Code Review Session",             "type": "Code Review",   "duration": 45,  "scope": "team",       "recurrence": "random"},
    {"subject": "Incident Post-Mortem",            "type": "Post-Mortem",   "duration": 60,  "scope": "cross-team", "recurrence": "random"},
    {"subject": "Product Demo",                    "type": "Demo",          "duration": 60,  "scope": "cross-team", "recurrence": "random"},
    {"subject": "Training Session",                "type": "Training",      "duration": 120, "scope": "team",       "recurrence": "random"},
    {"subject": "Security Review",                 "type": "Review",        "duration": 60,  "scope": "cross-team", "recurrence": "random"},
]


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_username(first: str, last: str, existing: set) -> str:
    base = f"{first[0].lower()}{last.lower().replace(' ', '')}"
    base = base.replace("'", "").replace("-", "")[:12]
    u = base
    i = 1
    while u in existing:
        u = f"{base}{i}"
        i += 1
    existing.add(u)
    return u


def all_weekdays(start: datetime, end: datetime):
    cur = start
    while cur <= end:
        if cur.weekday() < 5:
            yield cur
        cur += timedelta(days=1)


def rand_work_time(date: datetime) -> datetime:
    hour   = random.randint(WORK_START, WORK_END - 2)
    minute = random.choice([0, 15, 30, 45])
    return date.replace(hour=hour, minute=minute, second=0, microsecond=0)


def rand_date(start: datetime, end: datetime) -> datetime:
    delta = (end - start).days
    return start + timedelta(days=random.randint(0, delta))


def jira_key(team: str, counter: list) -> str:
    prefix = team[:3].upper()
    counter[0] += 1
    return f"{prefix}-{counter[0]:04d}"


# ── Build employee roster ─────────────────────────────────────────────────────

def build_employees() -> list[dict]:
    used_usernames = set()
    used_names = set()
    employees = []

    # Keep the two original employees in backend and data-engineering
    employees.append({"username": "murphp15", "first": "Murphy", "last": "P",
                       "team": "backend", "is_lead": False})
    employees.append({"username": "tozka",    "first": "Tozka",  "last": "A",
                       "team": "data-engineering", "is_lead": False})
    used_usernames.add("murphp15")
    used_usernames.add("tozka")

    team_counts = {t: 0 for t in TEAMS}
    team_counts["backend"] += 1
    team_counts["data-engineering"] += 1

    first_pool = FIRST_NAMES * 4
    last_pool  = LAST_NAMES  * 4
    random.shuffle(first_pool)
    random.shuffle(last_pool)
    name_idx = 0

    for team, cfg in TEAMS.items():
        needed = cfg["size"] - team_counts[team]
        lead_assigned = False
        for i in range(needed):
            while True:
                fn = first_pool[name_idx % len(first_pool)]
                ln = last_pool[name_idx % len(last_pool)]
                name_idx += 1
                if (fn, ln) not in used_names:
                    used_names.add((fn, ln))
                    break
            uname = make_username(fn, ln, used_usernames)
            is_lead = (not lead_assigned)
            lead_assigned = True
            employees.append({
                "username": uname,
                "first":    fn,
                "last":     ln,
                "team":     team,
                "is_lead":  is_lead,
            })

    return employees


# ── Generate Jira tasks ───────────────────────────────────────────────────────

def generate_jira(employees: list[dict]) -> list[dict]:
    rows = []
    counter = [0]

    # Load original rows and reassign to employees proportionally
    orig_path = Path(__file__).parent / "GFG_FINAL.csv"
    orig_rows = list(csv.DictReader(orig_path.open(encoding="utf-8")))
    orig_rows = [r for r in orig_rows if (r.get("created_date") or "").strip()]

    team_employees = {}
    for e in employees:
        team_employees.setdefault(e["team"], []).append(e["username"])

    # Redistribute original rows across all employees
    for i, row in enumerate(orig_rows):
        all_users = [e["username"] for e in employees]
        row["assignee"] = all_users[i % len(all_users)]
        row["key"] = jira_key("VDK", counter)
        rows.append(row)

    # Generate synthetic tasks for each team
    tasks_per_employee = 25  # avg tasks per person
    for emp in employees:
        team = emp["team"]
        projects = TEAMS[team]["projects"]
        templates = TASK_TEMPLATES.get(team, TASK_TEMPLATES["backend"])

        # Vary workload: some overloaded, some normal, some under-loaded
        workload_factor = random.choices([0.5, 1.0, 1.5, 2.0], weights=[0.15, 0.50, 0.25, 0.10])[0]
        n_tasks = max(5, int(tasks_per_employee * workload_factor))

        for _ in range(n_tasks):
            template = random.choice(templates)
            title = template.format(
                feature=random.choice(FEATURES),
                service=random.choice(SERVICES),
                module=random.choice(MODULES),
            )
            project = random.choice(projects)
            created = rand_date(START, END)

            # Realistic status & dates
            status = random.choices(
                STATUSES_OPEN + STATUSES_CLOSED,
                weights=[0.1, 0.2, 0.1, 0.2, 0.3, 0.1]
            )[0]

            started = None
            completed = None
            total_dur = ""
            active_dur = ""

            if status not in ["opened"]:
                started = created + timedelta(days=random.randint(0, 5))
                if status in STATUSES_CLOSED:
                    duration_days = random.randint(1, 30)
                    completed = started + timedelta(days=duration_days)
                    total_dur  = str(duration_days * random.randint(360, 480))  # minutes
                    active_dur = str(int(int(total_dur) * random.uniform(0.4, 0.9)))

            labels = random.choice([
                "enhancement", "bug", "tech-debt", "feature", "maintenance",
                "security", "performance", "documentation", ""
            ])

            rows.append({
                "key":            jira_key(team[:3].upper(), counter),
                "title":          title,
                "type":           random.choices(TYPES, weights=TYPE_WEIGHTS)[0],
                "status":         status,
                "priority":       random.choices(PRIORITIES, weights=PRIORITY_WEIGHTS)[0],
                "labels":         labels,
                "assignee":       emp["username"],
                "created_date":   created.strftime("%Y-%m-%d"),
                "started_date":   started.strftime("%Y-%m-%d") if started else "",
                "completed_date": completed.strftime("%Y-%m-%d") if completed else "",
                "total_duration": total_dur,
                "active_duration":active_dur,
                "source":         "jira",
                "project":        project,
            })

    random.shuffle(rows)
    return rows


# ── Generate Outlook meetings ─────────────────────────────────────────────────

def generate_outlook(employees: list[dict]) -> list[dict]:
    rows = []
    weekdays = list(all_weekdays(START, END))

    team_members: dict[str, list[str]] = {}
    team_leads:   dict[str, str]       = {}
    all_usernames = [e["username"] for e in employees]

    for e in employees:
        team_members.setdefault(e["team"], []).append(e["username"])
        if e["is_lead"]:
            team_leads[e["team"]] = e["username"]

    for tpl in MEETING_TEMPLATES:
        scope = tpl["scope"]
        rec   = tpl["recurrence"]

        if rec == "daily":
            dates = weekdays
        elif rec == "weekly":
            dates = [d for d in weekdays if d.weekday() == 0]
        elif rec == "biweekly":
            mondays = [d for d in weekdays if d.weekday() == 0]
            dates   = mondays[::2]
        elif rec == "monthly":
            seen = set()
            dates = []
            for d in weekdays:
                key = (d.year, d.month)
                if key not in seen:
                    seen.add(key)
                    dates.append(d)
        else:
            n = max(15, (END - START).days // 30)
            dates = sorted(random.sample(weekdays, k=min(n, len(weekdays))))

        for date in dates:
            if scope == "team":
                # One meeting per team
                for team, members in team_members.items():
                    if not members:
                        continue
                    lead = team_leads.get(team, members[0])
                    start_dt = rand_work_time(date)
                    duration = tpl["duration"] + random.choice([-15, 0, 0, 15])
                    duration = max(15, duration)
                    end_dt   = start_dt + timedelta(minutes=duration)
                    if end_dt.hour >= WORK_END:
                        start_dt -= timedelta(hours=1)
                        end_dt    = start_dt + timedelta(minutes=duration)

                    others = [m for m in members if m != lead]
                    rows.append({
                        "subject":          tpl["subject"].format(team=team),
                        "organizer":        lead,
                        "attendees":        ";".join(others),
                        "start_datetime":   start_dt.strftime("%Y-%m-%d %H:%M"),
                        "end_datetime":     end_dt.strftime("%Y-%m-%d %H:%M"),
                        "duration_minutes": duration,
                        "meeting_type":     tpl["type"],
                        "location":         random.choice(LOCATIONS),
                        "team":             team,
                    })

            elif scope == "individual":
                # 1-on-1: each employee with their lead
                for team, members in team_members.items():
                    lead = team_leads.get(team, members[0])
                    for member in members:
                        if member == lead:
                            continue
                        start_dt = rand_work_time(date)
                        duration = tpl["duration"]
                        end_dt   = start_dt + timedelta(minutes=duration)
                        if end_dt.hour >= WORK_END:
                            start_dt -= timedelta(hours=1)
                            end_dt    = start_dt + timedelta(minutes=duration)
                        rows.append({
                            "subject":          tpl["subject"],
                            "organizer":        lead,
                            "attendees":        member,
                            "start_datetime":   start_dt.strftime("%Y-%m-%d %H:%M"),
                            "end_datetime":     end_dt.strftime("%Y-%m-%d %H:%M"),
                            "duration_minutes": duration,
                            "meeting_type":     tpl["type"],
                            "location":         random.choice(LOCATIONS),
                            "team":             team,
                        })

            elif scope == "cross-team":
                # Pick 3-6 random participants from different teams
                teams_picked = random.sample(list(team_members.keys()), k=min(4, len(team_members)))
                participants = []
                for t in teams_picked:
                    participants.extend(random.sample(team_members[t], k=min(2, len(team_members[t]))))
                if not participants:
                    continue
                organizer = random.choice(participants)
                attendees = [p for p in participants if p != organizer]
                start_dt  = rand_work_time(date)
                duration  = tpl["duration"]
                end_dt    = start_dt + timedelta(minutes=duration)
                if end_dt.hour >= WORK_END:
                    start_dt -= timedelta(hours=1)
                    end_dt    = start_dt + timedelta(minutes=duration)
                rows.append({
                    "subject":          tpl["subject"].format(team=""),
                    "organizer":        organizer,
                    "attendees":        ";".join(attendees),
                    "start_datetime":   start_dt.strftime("%Y-%m-%d %H:%M"),
                    "end_datetime":     end_dt.strftime("%Y-%m-%d %H:%M"),
                    "duration_minutes": duration,
                    "meeting_type":     tpl["type"],
                    "location":         random.choice(LOCATIONS),
                    "team":             "cross-team",
                })

            elif scope == "company":
                # All-hands: everyone
                lead      = list(team_leads.values())[0]
                all_atts  = [u for u in all_usernames if u != lead]
                start_dt  = rand_work_time(date)
                duration  = tpl["duration"]
                end_dt    = start_dt + timedelta(minutes=duration)
                rows.append({
                    "subject":          tpl["subject"],
                    "organizer":        lead,
                    "attendees":        ";".join(all_atts),
                    "start_datetime":   start_dt.strftime("%Y-%m-%d %H:%M"),
                    "end_datetime":     end_dt.strftime("%Y-%m-%d %H:%M"),
                    "duration_minutes": duration,
                    "meeting_type":     tpl["type"],
                    "location":         "Auditorium",
                    "team":             "all",
                })

    rows.sort(key=lambda r: r["start_datetime"])
    return rows


# ── Write employees roster ────────────────────────────────────────────────────

def write_employees(employees: list[dict], dst: Path):
    with dst.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["username", "first", "last", "team", "is_lead"])
        w.writeheader()
        w.writerows(employees)
    print(f"Employees: {len(employees)} written -> {dst.name}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    base = Path(__file__).parent

    print("Building 200-employee roster...")
    employees = build_employees()
    write_employees(employees, base / "employees.csv")

    teams_summary = {}
    for e in employees:
        teams_summary[e["team"]] = teams_summary.get(e["team"], 0) + 1
    for team, count in teams_summary.items():
        lead = next((e["username"] for e in employees if e["team"] == team and e["is_lead"]), "?")
        print(f"  {team:<20} {count:>3} people   lead: {lead}")

    print(f"\nGenerating Jira tasks...")
    jira_rows = generate_jira(employees)
    jira_fields = ["key","title","type","status","priority","labels","assignee",
                   "created_date","started_date","completed_date",
                   "total_duration","active_duration","source","project"]
    jira_path = base / "jira_enterprise.csv"
    with jira_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=jira_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(jira_rows)
    print(f"  Jira: {len(jira_rows)} tasks written -> jira_enterprise.csv")

    print(f"\nGenerating Outlook meetings...")
    outlook_rows = generate_outlook(employees)
    outlook_fields = ["subject","organizer","attendees","start_datetime",
                      "end_datetime","duration_minutes","meeting_type","location","team"]
    outlook_path = base / "outlook_enterprise.csv"
    with outlook_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=outlook_fields)
        w.writeheader()
        w.writerows(outlook_rows)
    print(f"  Outlook: {len(outlook_rows)} meetings written -> outlook_enterprise.csv")

    print("\nDone. Use these files:")
    print("  employees.csv         - full employee roster with teams")
    print("  jira_enterprise.csv   - Jira tasks for all 200 employees")
    print("  outlook_enterprise.csv - Outlook meetings reflecting team structure")


if __name__ == "__main__":
    main()
