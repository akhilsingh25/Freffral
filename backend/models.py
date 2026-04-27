"""Freffral — Database Models"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from sqlmodel import SQLModel, Field


class Connection(SQLModel, table=True):
    """A person in your network (L1 or L2)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    first_name: str
    last_name: str
    full_name: str = Field(index=True)
    email: Optional[str] = None
    current_company: Optional[str] = Field(default=None, index=True)
    current_position: Optional[str] = None
    headline: Optional[str] = None
    location: Optional[str] = None
    connected_on: Optional[datetime] = None
    layer: int = Field(default=1)  # 1 = direct, 2 = friend-of-friend
    source: str = Field(default="csv")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Education & work history stored as JSON strings
    education_json: Optional[str] = None
    experience_json: Optional[str] = None


class Company(SQLModel, table=True):
    """Companies extracted from connection data."""
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    normalized_name: str = Field(index=True)  # lowercase, stripped
    industry: Optional[str] = None
    employee_count: Optional[int] = None


class Education(SQLModel, table=True):
    """Education records for overlap scoring."""
    id: Optional[int] = Field(default=None, primary_key=True)
    connection_id: int = Field(foreign_key="connection.id", index=True)
    school_name: str = Field(index=True)
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    start_year: Optional[int] = None
    end_year: Optional[int] = None


class WorkHistory(SQLModel, table=True):
    """Past work experience for company-overlap scoring."""
    id: Optional[int] = Field(default=None, primary_key=True)
    connection_id: int = Field(foreign_key="connection.id", index=True)
    company_name: str = Field(index=True)
    title: Optional[str] = None
    start_year: Optional[int] = None
    end_year: Optional[int] = None


class MutualConnection(SQLModel, table=True):
    """Tracks mutual connections between two people."""
    id: Optional[int] = Field(default=None, primary_key=True)
    connection_a_id: int = Field(foreign_key="connection.id", index=True)
    connection_b_id: int = Field(foreign_key="connection.id", index=True)


class ReferralScore(SQLModel, table=True):
    """Cached referral confidence scores."""
    id: Optional[int] = Field(default=None, primary_key=True)
    connection_id: int = Field(foreign_key="connection.id", index=True)
    target_company: str = Field(index=True)
    score: float  # 0-100
    layer_score: float
    college_score: float
    company_overlap_score: float
    mutual_score: float
    role_score: float
    recency_score: float
    computed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class UserProfile(SQLModel, table=True):
    """The user's own profile for overlap comparison."""
    id: Optional[int] = Field(default=None, primary_key=True)
    full_name: str
    email: Optional[str] = None
    current_company: Optional[str] = None
    current_position: Optional[str] = None
    education_json: Optional[str] = None  # JSON list of schools
    experience_json: Optional[str] = None  # JSON list of past companies
    industry: Optional[str] = None
    skills_json: Optional[str] = None  # JSON list of skills
    certifications_json: Optional[str] = None  # JSON list of {name, authority, date}
