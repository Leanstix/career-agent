from typing import Literal
from pydantic import BaseModel, Field, HttpUrl, model_validator

Source = Literal['manual', 'jobberman', 'glassdoor', 'greenhouse']
Arrangement = Literal['remote', 'hybrid', 'onsite', 'unknown']

class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    headline: str = Field(min_length=1, max_length=200)
    country: str = Field(min_length=2, max_length=2)
    skills: list[str] = Field(default_factory=list, max_length=100)
    experience_years: float = Field(ge=0, le=70)
    evidence: list[str] = Field(default_factory=list, max_length=100)
    min_monthly_salary: int = Field(default=0, ge=0)
    currency: str = Field(default='NGN', min_length=3, max_length=3)
    remote_only: bool = True

class Job(BaseModel):
    source: Source = 'manual'
    external_id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    url: HttpUrl
    description: str = Field(min_length=1, max_length=30000)
    required_skills: list[str] = Field(default_factory=list, max_length=100)
    min_years: float | None = Field(default=None, ge=0, le=70)
    location: str | None = Field(default=None, max_length=500)
    eligible_countries: list[str] | None = None
    arrangement: Arrangement = 'unknown'
    monthly_salary_min: int | None = Field(default=None, ge=0)
    monthly_salary_max: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    @model_validator(mode='after')
    def validate_salary(self):
        if self.monthly_salary_min is not None or self.monthly_salary_max is not None:
            if not self.currency:
                raise ValueError('salary currency required')
        if self.monthly_salary_min is not None and self.monthly_salary_max is not None:
            if self.monthly_salary_min > self.monthly_salary_max:
                raise ValueError('invalid salary range')
        return self

class ApplicationRequest(BaseModel):
    job_id: str
