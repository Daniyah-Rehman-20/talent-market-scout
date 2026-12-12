"""Merge spelling variants so each skill is counted once per posting."""
import re
from collections import Counter

ALIASES = {
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "postgre sql": "PostgreSQL",
    "js": "JavaScript", "javascript": "JavaScript", "ecmascript": "JavaScript",
    "ts": "TypeScript", "typescript": "TypeScript",
    "node": "Node.js", "nodejs": "Node.js", "node.js": "Node.js", "node js": "Node.js",
    "react": "React", "reactjs": "React", "react.js": "React", "react js": "React",
    "ms excel": "Excel", "microsoft excel": "Excel", "excel": "Excel", "advanced excel": "Excel",
    "power bi": "Power BI", "powerbi": "Power BI", "microsoft power bi": "Power BI",
    "k8s": "Kubernetes", "kubernetes": "Kubernetes",
    "aws": "AWS", "amazon web services": "AWS",
    "gcp": "GCP", "google cloud": "GCP", "google cloud platform": "GCP",
    "azure": "Azure", "microsoft azure": "Azure",
    "ml": "Machine Learning", "machine learning": "Machine Learning",
    "nlp": "NLP", "natural language processing": "NLP",
    "golang": "Go", "c sharp": "C#", "c#": "C#", "dotnet": ".NET", ".net": ".NET", "net": ".NET",
    "ci/cd": "CI/CD", "cicd": "CI/CD", "ci cd": "CI/CD",
    "mysql": "MySQL", "my sql": "MySQL", "mongodb": "MongoDB", "mongo db": "MongoDB",
    "sql": "SQL", "structured query language": "SQL",
    "python": "Python", "python3": "Python", "tableau": "Tableau",
}
_NON_WORD = re.compile(r"[^a-z0-9+#./]+")


def skill_key(raw: str) -> str:
    return _NON_WORD.sub(" ", raw.lower()).strip()


def canonical(raw: str) -> tuple[str, str]:
    """Return (merge_key, preferred_display_name)."""
    key = skill_key(raw)
    if key in ALIASES:
        name = ALIASES[key]
        return skill_key(name), name
    return key, raw.strip()


def count_skills(per_posting: list[list[str]], top_n: int = 15):
    """per_posting: one list of raw skill strings per posting.
    Each posting counts a skill at most once. Returns [(display, postings)]."""
    counts: Counter = Counter()
    spellings: dict[str, Counter] = {}
    for skills in per_posting:
        seen = set()
        for raw in skills:
            if not raw or not raw.strip():
                continue
            key, display = canonical(raw)
            if not key or key in seen:
                continue
            seen.add(key)
            counts[key] += 1
            spellings.setdefault(key, Counter())[display] += 1
    out = []
    for key, n in counts.most_common(top_n):
        out.append((spellings[key].most_common(1)[0][0], n))
    return out
