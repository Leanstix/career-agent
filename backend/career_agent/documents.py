from io import BytesIO
from xml.sax.saxutils import escape
from docx import Document
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from .schemas import Profile, Job

def prepare(profile: Profile, job: Job) -> dict:
    required = {s.casefold().strip() for s in job.required_skills}
    skills = sorted(profile.skills, key=lambda s: s.casefold().strip() not in required)
    return {'name': profile.name, 'headline': profile.headline, 'skills': skills,
            'evidence': profile.evidence, 'experience_years': profile.experience_years,
            'cover_letter': f'Dear Hiring Team,\nI am applying for the {job.title} role at {job.company}. '
            f'My background is in {profile.headline}. My relevant skills include '
            f'{", ".join(s for s in skills if s.casefold().strip() in required) or "the experience outlined in my résumé"}.\n'
            f'Thank you for considering my application.\n{profile.name}'}

def lines(snapshot):
    return [snapshot['name'], snapshot['headline'], 'Skills', ', '.join(snapshot['skills']),
            'Experience', f"{snapshot['experience_years']:g} years", *snapshot['evidence']]

def export(snapshot, fmt):
    stream = BytesIO()
    if fmt == 'docx':
        document = Document()
        for i, line in enumerate(lines(snapshot)):
            document.add_heading(line, 0) if i == 0 else document.add_paragraph(line)
        document.save(stream)
    elif fmt == 'pdf':
        styles = getSampleStyleSheet()
        story = []
        for i, line in enumerate(lines(snapshot)):
            story.extend([Paragraph(escape(line), styles['Title' if i == 0 else 'BodyText']), Spacer(1, 6)])
        SimpleDocTemplate(stream).build(story)
    else:
        raise ValueError('Unsupported format')
    return stream.getvalue()
