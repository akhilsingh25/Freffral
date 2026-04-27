"""Freffral — LinkedIn CSV Importer"""

import csv
import io
from sqlmodel import Session, select
from models import Connection, Company
from utils import normalize_company, parse_date


def import_csv(file_content: bytes, session: Session) -> dict:
    """
    Import LinkedIn connections CSV.
    
    LinkedIn CSV columns: First Name, Last Name, Email Address, Company, Position, Connected On
    """
    text = file_content.decode("utf-8-sig")  # Handle BOM
    
    # LinkedIn CSVs often have 3 lines of introductory "Notes:" before the actual headers
    lines = text.splitlines()
    start_idx = 0
    for i, line in enumerate(lines):
        if "First Name" in line and "Last Name" in line:
            start_idx = i
            break
            
    # Re-join from the header line onwards
    clean_text = "\n".join(lines[start_idx:])
    
    reader = csv.DictReader(io.StringIO(clean_text))
    
    imported = 0
    skipped = 0
    companies_added = 0
    
    for row in reader:
        first_name = row.get("First Name", "").strip()
        last_name = row.get("Last Name", "").strip()
        
        if not first_name and not last_name:
            skipped += 1
            continue
        
        full_name = f"{first_name} {last_name}".strip()
        email = row.get("Email Address", "").strip() or None
        company = row.get("Company", "").strip() or None
        position = row.get("Position", "").strip() or None
        connected_on = parse_date(row.get("Connected On", ""))
        
        # Check for duplicate (same name + company)
        existing = session.exec(
            select(Connection).where(
                Connection.full_name == full_name,
                Connection.current_company == company
            )
        ).first()
        
        if existing:
            skipped += 1
            continue
        
        # Create connection
        conn = Connection(
            first_name=first_name,
            last_name=last_name,
            full_name=full_name,
            email=email,
            current_company=company,
            current_position=position,
            connected_on=connected_on,
            layer=1,
            source="csv"
        )
        session.add(conn)
        imported += 1
        
        # Track company
        if company:
            norm = normalize_company(company)
            existing_company = session.exec(
                select(Company).where(Company.normalized_name == norm)
            ).first()
            if not existing_company:
                session.add(Company(name=company, normalized_name=norm))
                companies_added += 1
    
    session.commit()
    
    return {
        "imported": imported,
        "skipped": skipped,
        "companies_found": companies_added,
    }
