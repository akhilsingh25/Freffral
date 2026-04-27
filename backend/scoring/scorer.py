"""Freffral — Referral Confidence Scorer

Scores connections 0-100 based on likelihood of successful referral.
"""

import json
from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Session, select
from rapidfuzz import fuzz
from models import Connection, Education, WorkHistory, UserProfile, ReferralScore, MutualConnection
from utils import normalize_company


# Score weights
WEIGHTS = {
    "layer": 0.30,
    "college": 0.20,
    "company_overlap": 0.15,
    "mutual": 0.15,
    "role": 0.15,
    "recency": 0.05,
}


def score_layer(connection: Connection) -> float:
    """Score based on connection degree. L1=100, L2=40, L3=10."""
    layer_scores = {1: 100, 2: 40, 3: 10}
    return layer_scores.get(connection.layer, 5)


def score_college_overlap(connection: Connection, user: UserProfile, session: Session) -> float:
    """Score based on shared alma mater."""
    if not user or not user.education_json:
        return 0
    
    try:
        user_schools = json.loads(user.education_json)
    except (json.JSONDecodeError, TypeError):
        return 0
    
    if not user_schools:
        return 0
    
    # Get connection's education
    educations = session.exec(
        select(Education).where(Education.connection_id == connection.id)
    ).all()
    
    if not educations:
        # Try from JSON field
        if connection.education_json:
            try:
                conn_schools = json.loads(connection.education_json)
            except (json.JSONDecodeError, TypeError):
                return 0
        else:
            return 0
    else:
        conn_schools = [e.school_name for e in educations]
    
    # Fuzzy match schools — scale with number of matches
    matches = 0
    for user_school in user_schools:
        for conn_school in conn_schools:
            if fuzz.token_sort_ratio(user_school.lower(), conn_school.lower()) > 80:
                matches += 1

    if matches == 0:
        return 0
    elif matches == 1:
        return 70
    elif matches == 2:
        return 90
    else:
        return 100


def score_company_overlap(connection: Connection, user: UserProfile, session: Session) -> float:
    """Score based on shared past companies."""
    if not user or not user.experience_json:
        return 0
    
    try:
        user_companies = json.loads(user.experience_json)
    except (json.JSONDecodeError, TypeError):
        return 0
    
    if not user_companies:
        return 0
    
    # Get connection's work history
    work_histories = session.exec(
        select(WorkHistory).where(WorkHistory.connection_id == connection.id)
    ).all()
    
    if not work_histories:
        if connection.experience_json:
            try:
                conn_companies = json.loads(connection.experience_json)
            except (json.JSONDecodeError, TypeError):
                return 0
        else:
            return 0
    else:
        conn_companies = [w.company_name for w in work_histories]
    
    # Fuzzy match companies — scale with number of matches
    matches = 0
    for user_co in user_companies:
        for conn_co in conn_companies:
            if fuzz.token_sort_ratio(user_co.lower(), conn_co.lower()) > 80:
                matches += 1

    if matches == 0:
        return 0
    elif matches == 1:
        return 60
    elif matches == 2:
        return 85
    else:
        return 100


def score_mutual_connections(connection: Connection, session: Session) -> float:
    """Score based on number of mutual connections."""
    count = len(session.exec(
        select(MutualConnection).where(
            (MutualConnection.connection_a_id == connection.id) |
            (MutualConnection.connection_b_id == connection.id)
        )
    ).all())
    if count == 0:
        return 0
    elif count <= 2:
        return 30
    elif count <= 5:
        return 60
    elif count <= 10:
        return 80
    else:
        return 100


def score_recency(connection: Connection) -> float:
    """Score based on how recently connected."""
    if not connection.connected_on:
        return 50
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    conn_date = connection.connected_on.replace(tzinfo=None) if connection.connected_on.tzinfo else connection.connected_on
    days_since = (now - conn_date).days
    if days_since < 30:
        return 100
    elif days_since < 180:
        return 80
    elif days_since < 365:
        return 60
    elif days_since < 730:
        return 40
    else:
        return 20


def score_role_relevance(connection: Connection, target_role: Optional[str] = None) -> float:
    """Score based on role similarity to target position, including seniority matching."""
    if not target_role or not connection.current_position:
        return 50  # Neutral when no role info

    target_lower = target_role.lower().strip()
    conn_lower = connection.current_position.lower().strip()

    # Token-level matching: extract meaningful keywords from both roles
    stop_words = {'at', 'in', 'the', 'a', 'an', 'and', 'or', 'of', 'for', 'to', '-', '–', '—', ',', '|', '/', 'senior', 'junior', 'lead', 'staff', 'principal', 'associate', 'head', 'director', 'manager', 'vp', 'chief'}
    def extract_tokens(role):
        return {t.strip('(),.') for t in role.split() if len(t.strip('(),.')) > 1 and t.strip('(),.') not in stop_words}

    target_tokens = extract_tokens(target_lower)
    conn_tokens = extract_tokens(conn_lower)

    if not target_tokens:
        return 50

    # Token overlap score (0-100)
    overlap = target_tokens & conn_tokens
    token_score = (len(overlap) / max(len(target_tokens), 1)) * 100

    # Full fuzzy score (0-100)
    fuzzy_score = fuzz.token_sort_ratio(target_lower, conn_lower)

    # Seniority bonus: check if similar seniority level
    seniority_keywords = {
        'senior': {'senior', 'sr.', 'sr', 'lead', 'staff', 'principal', 'head', 'director', 'vp', 'chief', 'manager', 'architect'},
        'mid': {'engineer', 'developer', 'designer', 'analyst', 'consultant', 'scientist', 'manager', 'pm'},
        'junior': {'junior', 'jr.', 'jr', 'associate', 'assistant', 'intern', 'graduate', 'trainee'},
    }
    def get_seniority(tokens):
        if tokens & seniority_keywords['senior']: return 'senior'
        if tokens & seniority_keywords['junior']: return 'junior'
        if tokens & seniority_keywords['mid']: return 'mid'
        return None

    target_seniority = get_seniority(target_tokens)
    conn_seniority = get_seniority(conn_tokens)
    seniority_bonus = 15 if target_seniority and target_seniority == conn_seniority else 0

    # Combined score: 40% fuzzy + 40% token overlap + 20% seniority
    combined = fuzzy_score * 0.4 + token_score * 0.4 + seniority_bonus
    return min(100, round(combined, 1))


def compute_score(
    connection: Connection,
    target_company: str,
    session: Session,
    target_role: Optional[str] = None
) -> ReferralScore:
    """Compute composite referral confidence score."""
    user = session.exec(select(UserProfile)).first()
    
    layer = score_layer(connection)
    college = score_college_overlap(connection, user, session)
    company_overlap = score_company_overlap(connection, user, session)
    mutual = score_mutual_connections(connection, session)
    role = score_role_relevance(connection, target_role)
    recency = score_recency(connection)

    composite = (
        layer * WEIGHTS["layer"] +
        college * WEIGHTS["college"] +
        company_overlap * WEIGHTS["company_overlap"] +
        mutual * WEIGHTS["mutual"] +
        role * WEIGHTS["role"] +
        recency * WEIGHTS["recency"]
    )

    score = ReferralScore(
        connection_id=connection.id,
        target_company=target_company,
        score=round(composite, 1),
        layer_score=layer,
        college_score=college,
        company_overlap_score=company_overlap,
        mutual_score=mutual,
        role_score=role,
        recency_score=recency,
    )
    
    return score


def find_referrers(
    company_name: str,
    session: Session,
    target_role: Optional[str] = None,
    limit: int = 20
) -> list[dict]:
    """
    Find and score all connections at a target company.
    Returns ranked list of potential referrers.
    """
    normalized = normalize_company(company_name)
    
    # Find connections at the company (fuzzy match)
    all_connections = session.exec(select(Connection)).all()
    matches = []
    
    for conn in all_connections:
        if not conn.current_company:
            continue
        
        conn_norm = normalize_company(conn.current_company)
        
        # Exact normalized match or fuzzy match
        if conn_norm == normalized or fuzz.token_sort_ratio(conn_norm, normalized) > 80:
            score = compute_score(conn, company_name, session, target_role)
            
            matches.append({
                "id": conn.id,
                "name": conn.full_name,
                "company": conn.current_company,
                "position": conn.current_position,
                "email": conn.email,
                "layer": conn.layer,
                "source": conn.source,
                "score": score.score,
                "breakdown": {
                    "layer": score.layer_score,
                    "college": score.college_score,
                    "company_overlap": score.company_overlap_score,
                    "mutual": score.mutual_score,
                    "role": score.role_score,
                    "recency": score.recency_score,
                },
            })
    
    # Sort by score descending
    matches.sort(key=lambda x: x["score"], reverse=True)
    return matches[:limit]
