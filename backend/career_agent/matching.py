import re
from .schemas import Job, Profile

def match(profile: Profile, job: Job) -> dict:
    rejected, review = [], []
    if job.eligible_countries is None:
        review.append('Geographic eligibility unverified')
    elif profile.country.upper() not in {c.upper() for c in job.eligible_countries}:
        rejected.append('Country not eligible')
    if profile.remote_only and job.arrangement not in ('remote', 'unknown'):
        rejected.append('Not remote')
    if profile.remote_only and job.arrangement == 'unknown':
        review.append('Work arrangement unverified')
    if profile.min_monthly_salary:
        if not job.currency or job.currency.upper() != profile.currency.upper():
            review.append('Salary currency missing or different; no FX conversion')
        elif job.monthly_salary_max is not None and job.monthly_salary_max < profile.min_monthly_salary:
            rejected.append('Maximum salary below minimum')
        elif job.monthly_salary_min is None or job.monthly_salary_min < profile.min_monthly_salary:
            review.append('Salary floor unverified')
    skills = {s.strip().casefold() for s in profile.skills if s.strip()}
    required = {s.strip().casefold() for s in job.required_skills if s.strip()}
    missing = sorted(required - skills)
    if not required:
        review.append('Required skills unspecified')
    if missing:
        review.append('Some required skills missing')
    if job.min_years is None:
        review.append('Minimum experience unspecified')
    elif profile.experience_years < job.min_years:
        review.append('Experience below stated minimum')
    skill_score = len(required & skills) / len(required) if required else 0
    exp_score = (0 if job.min_years is None else
                 min(1, profile.experience_years / job.min_years) if job.min_years else 1)
    # Mentions are evidence for review, not inferred requirements or eligibility.
    mentions = sorted(s for s in skills if len(s) >= 2 and re.search(r'(?<![\w])' + re.escape(s) + r'(?![\w])', job.description.casefold()))
    return {'score': 0 if rejected else round(70 * skill_score + 30 * exp_score, 1),
            'status': 'rejected' if rejected else 'review' if review else 'eligible',
            'reasons': rejected + review, 'missing_skills': missing, 'mentioned_candidate_skills': mentions}
