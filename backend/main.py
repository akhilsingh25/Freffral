"""Freffral — FastAPI Main Application"""

import os
import json
import logging
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, Depends, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select, func
from pydantic import BaseModel

from database import init_db, get_session
from models import Connection, Company, UserProfile
from utils import normalize_company
from importers.csv_importer import import_csv
from scoring.scorer import find_referrers
from parsers.job_parser import parse_job_url

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize DB on startup."""
    init_db()
    logger.info("Freffral started — DB initialized")
    yield


app = FastAPI(
    title="Freffral",
    description="Find referrals from your LinkedIn network",
    version="0.1.0",
    lifespan=lifespan,
)


# --- Request/Response Models ---

class JobURLRequest(BaseModel):
    url: str
    target_role: Optional[str] = None

class UserProfileRequest(BaseModel):
    full_name: str
    email: Optional[str] = None
    current_company: Optional[str] = None
    current_position: Optional[str] = None
    schools: Optional[list[str]] = None
    past_companies: Optional[list[str]] = None


# --- API Routes ---

@app.post("/api/import/csv")
async def upload_csv(file: UploadFile = File(...), session: Session = Depends(get_session)):
    """Upload LinkedIn connections CSV."""
    if not file.filename.endswith(".csv"):
        raise HTTPException(400, "File must be a CSV")

    content = await file.read()
    result = import_csv(content, session)
    return {"status": "success", **result}


@app.post("/api/import/linkedin-zip")
async def upload_linkedin_zip(file: UploadFile = File(...), session: Session = Depends(get_session)):
    """Upload full LinkedIn data export ZIP to auto-populate user profile."""
    if not file.filename.endswith(".zip"):
        raise HTTPException(400, "File must be a ZIP archive")

    from importers.linkedin_profile_importer import import_profile_from_zip

    content = await file.read()
    try:
        result = import_profile_from_zip(content, session)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.error(f"LinkedIn ZIP import failed: {e}")
        raise HTTPException(500, f"Failed to process ZIP: {e}")

    return {"status": "success", **result}


class LinkedInDirRequest(BaseModel):
    path: str


@app.post("/api/import/linkedin-dir")
def import_linkedin_dir(req: LinkedInDirRequest, session: Session = Depends(get_session)):
    """Import profile data from an extracted LinkedIn export directory (local use)."""
    from importers.linkedin_profile_importer import import_profile_from_dir

    try:
        result = import_profile_from_dir(req.path, session)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.error(f"LinkedIn dir import failed: {e}")
        raise HTTPException(500, f"Failed to process directory: {e}")

    return {"status": "success", **result}


@app.post("/api/profile")
def set_user_profile(req: UserProfileRequest, session: Session = Depends(get_session)):
    """Set/update the user's own profile for overlap scoring."""
    existing = session.exec(select(UserProfile)).first()
    
    if existing:
        existing.full_name = req.full_name
        existing.email = req.email
        existing.current_company = req.current_company
        existing.current_position = req.current_position
        existing.education_json = json.dumps(req.schools) if req.schools else None
        existing.experience_json = json.dumps(req.past_companies) if req.past_companies else None
        session.add(existing)
    else:
        profile = UserProfile(
            full_name=req.full_name,
            email=req.email,
            current_company=req.current_company,
            current_position=req.current_position,
            education_json=json.dumps(req.schools) if req.schools else None,
            experience_json=json.dumps(req.past_companies) if req.past_companies else None,
        )
        session.add(profile)
    
    session.commit()
    return {"status": "profile_saved"}


@app.get("/api/profile")
def get_user_profile(session: Session = Depends(get_session)):
    """Get current user profile."""
    profile = session.exec(select(UserProfile)).first()
    if not profile:
        return {"profile": None}
    return {
        "profile": {
            "full_name": profile.full_name,
            "email": profile.email,
            "current_company": profile.current_company,
            "current_position": profile.current_position,
            "industry": profile.industry,
            "schools": json.loads(profile.education_json) if profile.education_json else [],
            "past_companies": json.loads(profile.experience_json) if profile.experience_json else [],
            "skills": json.loads(profile.skills_json) if profile.skills_json else [],
            "certifications": json.loads(profile.certifications_json) if profile.certifications_json else [],
        }
    }


@app.get("/api/search/company")
def search_company(
    name: str = Query(..., min_length=1),
    role: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
    session: Session = Depends(get_session)
):
    """Find potential referrers at a company."""
    results = find_referrers(name, session, target_role=role, limit=limit)
    return {"company": name, "referrers": results, "count": len(results)}


@app.post("/api/search/job-url")
async def search_job_url(req: JobURLRequest, session: Session = Depends(get_session)):
    """Parse a job posting URL and find referrers."""
    parsed = await parse_job_url(req.url)
    
    if not parsed.get("company"):
        error_msg = parsed.get("error", "Could not extract company from URL")
        raise HTTPException(400, f"{error_msg}: {req.url}")
    
    results = find_referrers(
        parsed["company"],
        session,
        target_role=req.target_role or parsed.get("role"),
    )
    
    return {
        "parsed": parsed,
        "referrers": results,
        "count": len(results),
    }


@app.get("/api/connections")
def list_connections(
    layer: Optional[int] = None,
    company: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    session: Session = Depends(get_session)
):
    """List all imported connections."""
    query = select(Connection)
    if layer:
        query = query.where(Connection.layer == layer)
    if company:
        norm = normalize_company(company)
        all_conns = session.exec(query).all()
        filtered = [
            c for c in all_conns
            if c.current_company and normalize_company(c.current_company) == norm
        ]
        return {
            "connections": [
                {
                    "id": c.id, "name": c.full_name, "company": c.current_company,
                    "position": c.current_position, "email": c.email,
                    "layer": c.layer, "source": c.source,
                }
                for c in filtered[:limit]
            ],
            "total": len(filtered),
        }

    connections = session.exec(query.limit(limit)).all()
    total = session.exec(select(func.count(Connection.id))).one()

    return {
        "connections": [
            {
                "id": c.id, "name": c.full_name, "company": c.current_company,
                "position": c.current_position, "email": c.email,
                "layer": c.layer, "source": c.source,
            }
            for c in connections
        ],
        "total": total,
    }


@app.get("/api/companies")
def list_companies(
    q: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session)
):
    """List or search companies in your network."""
    if q:
        norm = normalize_company(q)
        companies = session.exec(select(Company)).all()
        from rapidfuzz import fuzz
        matches = [
            c for c in companies
            if fuzz.token_sort_ratio(normalize_company(c.name), norm) > 60
        ]
        matches.sort(key=lambda c: fuzz.token_sort_ratio(normalize_company(c.name), norm), reverse=True)
        return {
            "companies": [{"id": c.id, "name": c.name} for c in matches[:limit]],
            "count": len(matches),
        }
    
    companies = session.exec(select(Company).limit(limit)).all()
    return {"companies": [{"id": c.id, "name": c.name} for c in companies]}


@app.get("/api/stats")
def get_stats(session: Session = Depends(get_session)):
    """Dashboard stats."""
    connections = session.exec(select(Connection)).all()
    companies = session.exec(select(func.count(Company.id))).one()
    l1 = sum(1 for c in connections if c.layer == 1)
    l2 = sum(1 for c in connections if c.layer == 2)

    return {
        "total_connections": len(connections),
        "l1_connections": l1,
        "l2_connections": l2,
        "total_companies": companies,
    }


# --- Serve Frontend ---

app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
