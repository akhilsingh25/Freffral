"""Quick test of CSV import logic — run from project root with venv python."""
import sys
import os

# Add backend to path so imports work
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from sqlmodel import Session, SQLModel, create_engine
# Import models so they register with SQLModel.metadata
from models import Connection, Company

# Use an in-memory database for testing
engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
SQLModel.metadata.create_all(engine)

csv_content = """Notes:
You can find more information about...

First Name,Last Name,Email Address,Company,Position,Connected On
John,Doe,john@example.com,Acme,Engineer,28 Sep 2023
Jane,Smith,jane@example.com,Google,PM,15 Jan 2024
""".encode('utf-8-sig')

from importers.csv_importer import import_csv

with Session(engine) as session:
    res = import_csv(csv_content, session)
    print(f"Import result: {res}")
    assert res["imported"] == 2, f"Expected 2 imported, got {res['imported']}"
    assert res["skipped"] == 0, f"Expected 0 skipped, got {res['skipped']}"
    assert res["companies_found"] == 2, f"Expected 2 companies, got {res['companies_found']}"
    print("All assertions passed!")
