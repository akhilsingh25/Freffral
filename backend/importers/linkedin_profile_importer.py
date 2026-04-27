"""Freffral — LinkedIn Profile Importer

Extracts user profile data from the full LinkedIn data export ZIP.
Parses Profile, Education, Positions, Skills, Email, Certifications CSVs.
"""

import csv
import io
import json
import zipfile
import logging
from typing import Optional
from sqlmodel import Session, select
from models import UserProfile

logger = logging.getLogger(__name__)

# CSVs we parse (safe, user's own data)
PROFILE_CSVS = {
    "Profile.csv",
    "Email Addresses.csv",
    "Education.csv",
    "Positions.csv",
    "Skills.csv",
    "Certifications.csv",
}

# CSVs we explicitly skip for privacy
SKIP_CSVS = {
    "messages.csv", "SearchQueries.csv", "Ads Clicked.csv", "Ad_Targeting.csv",
    "Inferences_about_you.csv", "ImportedContacts.csv", "Logins.csv", "Reactions.csv",
    "Comments.csv", "Shares.csv", "Votes.csv", "Endorsement_Received_Info.csv",
    "Endorsement_Given_Info.csv", "Recommendations_Given.csv", "Connections.csv",
    "Invitations.csv", "Saved_Items.csv", "SavedJobAlerts.csv", "Learning.csv",
    "Security Challenges.csv", "PhoneNumbers.csv", "Whatsapp Phone Numbers.csv",
    "Rich_Media.csv", "Private_identity_asset.csv", "Member_Follows.csv",
    "Hashtag_Follows.csv", "Registration.csv", "Company Follows.csv",
    "Job Seeker Preferences.csv", "Job Applications.csv",
    "Job Applicant Saved Answers.csv", "Job Applicant Saved Screening Question Responses.csv",
    "learning_coach_messages.csv", "learning_role_play_messages.csv",
    "guide_messages.csv", "LearningCoachMessages.csv", "LAN Ads Engagement.csv",
    "Verifications.csv", "Profile Summary.csv",
}

MONTH_MAP = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}


def _parse_linkedin_date(date_str: str) -> Optional[str]:
    """Parse LinkedIn date format like 'Apr 2023' or '2022' into YYYY-MM."""
    if not date_str or not date_str.strip():
        return None
    date_str = date_str.strip()
    # Format: "Apr 2023"
    parts = date_str.split()
    if len(parts) == 2 and parts[0] in MONTH_MAP:
        return f"{parts[1]}-{MONTH_MAP[parts[0]]:02d}"
    # Format: "2022"
    if date_str.isdigit() and len(date_str) == 4:
        return date_str
    return date_str


def _parse_profile_csv(text: str) -> dict:
    """Parse Profile.csv — basic user info."""
    reader = csv.DictReader(io.StringIO(text))
    row = next(reader, {})
    return {
        "firstName": row.get("First Name", "").strip(),
        "lastName": row.get("Last Name", "").strip(),
        "headline": row.get("Headline", "").strip(),
        "industry": row.get("Industry", "").strip(),
        "summary": row.get("Summary", "").strip(),
        "location": row.get("Geo Location", "").strip(),
    }


def _parse_email_csv(text: str) -> Optional[str]:
    """Parse Email Addresses.csv — get primary email."""
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        if row.get("Primary", "").strip().lower() == "yes":
            return row.get("Email Address", "").strip()
    # Fallback to first email
    reader = csv.DictReader(io.StringIO(text))
    row = next(reader, {})
    return row.get("Email Address", "").strip() or None


def _parse_education_csv(text: str) -> list[str]:
    """Parse Education.csv — list of school names."""
    reader = csv.DictReader(io.StringIO(text))
    schools = []
    for row in reader:
        school = row.get("School Name", "").strip()
        if school and school not in schools:
            schools.append(school)
    return schools


def _parse_positions_csv(text: str) -> dict:
    """Parse Positions.csv — current and past companies/positions."""
    reader = csv.DictReader(io.StringIO(text))
    positions = []
    for row in reader:
        company = row.get("Company Name", "").strip()
        title = row.get("Title", "").strip()
        started = _parse_linkedin_date(row.get("Started On", ""))
        finished = _parse_linkedin_date(row.get("Finished On", ""))
        if company:
            positions.append({
                "company": company,
                "title": title,
                "started": started,
                "finished": finished,
                "current": not bool(finished),  # No end date = current role
            })

    # Current company/position = most recent without finished date
    current_company = None
    current_position = None
    past_companies = []

    for p in positions:
        if p["current"]:
            if not current_company:
                current_company = p["company"]
                current_position = p["title"]
        else:
            if p["company"] not in past_companies:
                past_companies.append(p["company"])

    return {
        "current_company": current_company,
        "current_position": current_position,
        "past_companies": past_companies,
    }


def _parse_skills_csv(text: str) -> list[str]:
    """Parse Skills.csv — list of skill names."""
    reader = csv.DictReader(io.StringIO(text))
    return [row.get("Name", "").strip() for row in reader if row.get("Name", "").strip()]


def _parse_certifications_csv(text: str) -> list[dict]:
    """Parse Certifications.csv."""
    reader = csv.DictReader(io.StringIO(text))
    certs = []
    for row in reader:
        name = row.get("Name", "").strip()
        authority = row.get("Authority", "").strip()
        date = row.get("Date", "").strip()
        if name:
            certs.append({"name": name, "authority": authority, "date": date})
    return certs


def import_profile_from_zip(zip_content: bytes, session: Session) -> dict:
    """
    Extract and import user profile data from LinkedIn data export ZIP.
    Parses safe CSVs in memory — no files written to disk.
    """
    result = {
        "profile_imported": False,
        "email_found": False,
        "schools_found": 0,
        "positions_found": 0,
        "skills_found": 0,
        "certifications_found": 0,
        "files_parsed": [],
        "files_skipped": [],
    }

    try:
        with zipfile.ZipFile(io.BytesIO(zip_content), "r") as zf:
            all_names = {n.split("/")[-1] for n in zf.namelist() if n.endswith(".csv")}

            profile_data = {}
            email = None
            schools = []
            positions_data = {}
            skills = []
            certifications = []

            # Parse each relevant CSV
            for csv_name in all_names:
                if csv_name in SKIP_CSVS:
                    result["files_skipped"].append(csv_name)
                    continue

                if csv_name not in PROFILE_CSVS:
                    result["files_skipped"].append(csv_name)
                    continue

                # Find the file in ZIP (may be in a subdirectory)
                zip_path = None
                for name in zf.namelist():
                    if name.endswith(csv_name):
                        zip_path = name
                        break
                if not zip_path:
                    continue

                text = zf.read(zip_path).decode("utf-8-sig")
                result["files_parsed"].append(csv_name)

                if csv_name == "Profile.csv":
                    profile_data = _parse_profile_csv(text)
                elif csv_name == "Email Addresses.csv":
                    email = _parse_email_csv(text)
                    if email:
                        result["email_found"] = True
                elif csv_name == "Education.csv":
                    schools = _parse_education_csv(text)
                    result["schools_found"] = len(schools)
                elif csv_name == "Positions.csv":
                    positions_data = _parse_positions_csv(text)
                    result["positions_found"] = (
                        len(positions_data.get("past_companies", []))
                        + (1 if positions_data.get("current_company") else 0)
                    )
                elif csv_name == "Skills.csv":
                    skills = _parse_skills_csv(text)
                    result["skills_found"] = len(skills)
                elif csv_name == "Certifications.csv":
                    certifications = _parse_certifications_csv(text)
                    result["certifications_found"] = len(certifications)

            # Build full name
            first = profile_data.get("firstName", "")
            last = profile_data.get("lastName", "")
            full_name = f"{first} {last}".strip() or None

            # Upsert user profile
            existing = session.exec(select(UserProfile)).first()

            if existing:
                if full_name:
                    existing.full_name = full_name
                if email:
                    existing.email = email
                if profile_data.get("headline"):
                    existing.current_position = existing.current_position or profile_data["headline"]
                if profile_data.get("industry"):
                    existing.industry = profile_data["industry"]
                if positions_data.get("current_company"):
                    existing.current_company = positions_data["current_company"]
                if positions_data.get("current_position") and not existing.current_position:
                    existing.current_position = positions_data["current_position"]
                if schools:
                    existing.education_json = json.dumps(schools)
                if positions_data.get("past_companies"):
                    existing.experience_json = json.dumps(positions_data["past_companies"])
                if skills:
                    existing.skills_json = json.dumps(skills)
                if certifications:
                    existing.certifications_json = json.dumps(certifications)
                session.add(existing)
            else:
                profile = UserProfile(
                    full_name=full_name or "LinkedIn User",
                    email=email,
                    current_company=positions_data.get("current_company"),
                    current_position=positions_data.get("current_position") or profile_data.get("headline"),
                    education_json=json.dumps(schools) if schools else None,
                    experience_json=json.dumps(positions_data.get("past_companies")) if positions_data.get("past_companies") else None,
                    industry=profile_data.get("industry"),
                    skills_json=json.dumps(skills) if skills else None,
                    certifications_json=json.dumps(certifications) if certifications else None,
                )
                session.add(profile)

            session.commit()
            result["profile_imported"] = True

    except zipfile.BadZipFile:
        raise ValueError("File is not a valid ZIP archive")
    except Exception as e:
        logger.error(f"ZIP profile import failed: {e}")
        raise

    return result


def import_profile_from_dir(dir_path: str, session: Session) -> dict:
    """
    Import user profile data from an extracted LinkedIn data export directory.
    Reads CSV files directly from the filesystem (local use only).
    """
    import os

    result = {
        "profile_imported": False,
        "email_found": False,
        "schools_found": 0,
        "positions_found": 0,
        "skills_found": 0,
        "certifications_found": 0,
        "files_parsed": [],
        "files_skipped": [],
    }

    if not os.path.isdir(dir_path):
        raise ValueError(f"Directory not found: {dir_path}")

    profile_data = {}
    email = None
    schools = []
    positions_data = {}
    skills = []
    certifications = []

    # Walk directory and nested subdirectories for CSV files
    for root, dirs, files in os.walk(dir_path):
        for fname in files:
            if not fname.endswith(".csv"):
                continue

            if fname in SKIP_CSVS:
                result["files_skipped"].append(fname)
                continue
            if fname not in PROFILE_CSVS:
                result["files_skipped"].append(fname)
                continue

            fpath = os.path.join(root, fname)
            try:
                with open(fpath, "r", encoding="utf-8-sig") as f:
                    text = f.read()
            except Exception as e:
                logger.warning(f"Could not read {fpath}: {e}")
                continue

            result["files_parsed"].append(fname)

            if fname == "Profile.csv":
                profile_data = _parse_profile_csv(text)
            elif fname == "Email Addresses.csv":
                email = _parse_email_csv(text)
                if email:
                    result["email_found"] = True
            elif fname == "Education.csv":
                schools = _parse_education_csv(text)
                result["schools_found"] = len(schools)
            elif fname == "Positions.csv":
                positions_data = _parse_positions_csv(text)
                result["positions_found"] = (
                    len(positions_data.get("past_companies", []))
                    + (1 if positions_data.get("current_company") else 0)
                )
            elif fname == "Skills.csv":
                skills = _parse_skills_csv(text)
                result["skills_found"] = len(skills)
            elif fname == "Certifications.csv":
                certifications = _parse_certifications_csv(text)
                result["certifications_found"] = len(certifications)

    if not result["files_parsed"]:
        raise ValueError("No supported CSV files found in directory")

    # Upsert user profile
    first = profile_data.get("firstName", "")
    last = profile_data.get("lastName", "")
    full_name = f"{first} {last}".strip() or None

    existing = session.exec(select(UserProfile)).first()

    if existing:
        if full_name:
            existing.full_name = full_name
        if email:
            existing.email = email
        if profile_data.get("headline"):
            existing.current_position = existing.current_position or profile_data["headline"]
        if profile_data.get("industry"):
            existing.industry = profile_data["industry"]
        if positions_data.get("current_company"):
            existing.current_company = positions_data["current_company"]
        if positions_data.get("current_position") and not existing.current_position:
            existing.current_position = positions_data["current_position"]
        if schools:
            existing.education_json = json.dumps(schools)
        if positions_data.get("past_companies"):
            existing.experience_json = json.dumps(positions_data["past_companies"])
        if skills:
            existing.skills_json = json.dumps(skills)
        if certifications:
            existing.certifications_json = json.dumps(certifications)
        session.add(existing)
    else:
        profile = UserProfile(
            full_name=full_name or "LinkedIn User",
            email=email,
            current_company=positions_data.get("current_company"),
            current_position=positions_data.get("current_position") or profile_data.get("headline"),
            education_json=json.dumps(schools) if schools else None,
            experience_json=json.dumps(positions_data.get("past_companies")) if positions_data.get("past_companies") else None,
            industry=profile_data.get("industry"),
            skills_json=json.dumps(skills) if skills else None,
            certifications_json=json.dumps(certifications) if certifications else None,
        )
        session.add(profile)

    session.commit()
    result["profile_imported"] = True
    return result
