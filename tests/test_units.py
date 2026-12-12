from scout import confidence
from scout.models import StatedSalary
from scout.salary import to_annual, trim_outliers, posting_pay
from scout.models import Posting
from scout.skills import count_skills


def test_skill_variants_merge_and_count_once_per_posting():
    top = dict(count_skills([["Postgres", "PostgreSQL", "SQL"], ["postgresql", "Python"], ["sql"]]))
    assert top["PostgreSQL"] == 2          # two postings, even though posting 1 listed it twice
    assert top["SQL"] == 2


def test_salary_hourly_monthly_and_annual():
    assert to_annual(45, "us") == (45 * 2080, True)       # hourly
    assert to_annual(6_000, "us") == (72_000, True)       # monthly
    assert to_annual(90_000, "us") == (90_000, False)
    assert to_annual(60_000, "in", "monthly") == (720_000, True)
    assert to_annual(3, "us")[0] is None                  # implausible even after scaling


def test_predicted_salary_is_not_a_disclosure():
    p = Posting(id="1", title="x", salary_min=90_000, salary_max=100_000, salary_predicted=True)
    assert posting_pay(p, None, "us")[0] is None


def test_stated_salary_from_description_used_when_api_has_none():
    p = Posting(id="1", title="x")
    annual, conv, from_desc = posting_pay(p, StatedSalary(min=40, max=50, period="hourly"), "us")
    assert annual == 45 * 2080 and from_desc


def test_outlier_trim_keeps_small_samples():
    assert trim_outliers([1, 100, 100_000])[1] == 0
    kept, dropped = trim_outliers([90, 95, 100, 105, 110, 5_000])
    assert dropped == 1


def test_confidence_thresholds():
    assert confidence.tag(5) == "Low"
    assert confidence.tag(20) == "Medium"
    assert confidence.tag(50) == "High"
    assert confidence.tag(50, spread=0.9) == "Medium"
    assert confidence.tag(50, coverage=0.5) == "Medium"
