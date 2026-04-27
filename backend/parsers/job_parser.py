"""Freffral — Job Posting URL Parser

Extracts company name and role from job posting URLs.
Supports LinkedIn, Lever, Greenhouse, Ashby, Workday.
"""

import re
import json
import logging
from typing import Optional
from urllib.parse import urlparse
import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

_client: Optional[httpx.AsyncClient] = None


async def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(follow_redirects=True, timeout=10)
    return _client


async def parse_job_url(url: str) -> dict:
    """
    Parse a job posting URL and extract company + role info.
    
    Returns: {"company": str, "role": str, "source": str}
    """
    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    
    # Try domain-specific parsing first
    if "linkedin.com" in domain:
        return await _parse_linkedin_job(url)
    elif "lever.co" in domain:
        return _parse_lever_url(url)
    elif "greenhouse.io" in domain or "boards.greenhouse.io" in domain:
        return _parse_greenhouse_url(url)
    elif "ashbyhq.com" in domain:
        return _parse_ashby_url(url)
    else:
        # Generic — scrape the page
        return await _parse_generic(url)


def _parse_lever_url(url: str) -> dict:
    """
    Lever URLs: https://jobs.lever.co/COMPANY/JOB_ID
    """
    parsed = urlparse(url)
    parts = parsed.path.strip("/").split("/")
    company = parts[0] if parts else "Unknown"
    return {"company": company.replace("-", " ").title(), "role": "", "source": "lever"}


def _parse_greenhouse_url(url: str) -> dict:
    """
    Greenhouse URLs: https://boards.greenhouse.io/COMPANY/jobs/JOB_ID
    """
    parsed = urlparse(url)
    parts = parsed.path.strip("/").split("/")
    company = parts[0] if parts else "Unknown"
    return {"company": company.replace("-", " ").title(), "role": "", "source": "greenhouse"}


def _parse_ashby_url(url: str) -> dict:
    """
    Ashby URLs: https://jobs.ashbyhq.com/COMPANY/JOB_ID
    """
    parsed = urlparse(url)
    parts = parsed.path.strip("/").split("/")
    company = parts[0] if parts else "Unknown"
    return {"company": company.replace("-", " ").title(), "role": "", "source": "ashby"}


async def _parse_linkedin_job(url: str) -> dict:
    """Parse LinkedIn job posting page."""
    try:
        client = await _get_client()
        resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
        soup = BeautifulSoup(resp.text, "html.parser")

        company = ""
        role = ""

        og_title = soup.find("meta", property="og:title")
        if og_title:
            role = og_title.get("content", "")

        company_el = soup.find("a", class_=re.compile("company"))
        if company_el:
            company = company_el.get_text(strip=True)

        title = soup.find("title")
        if title and not company:
            title_text = title.get_text()
            match = re.search(r"at\s+(.+?)(?:\s*\||\s*-)", title_text)
            if match:
                company = match.group(1).strip()

        return {"company": company, "role": role, "source": "linkedin"}

    except Exception as e:
        logger.error(f"LinkedIn job parse failed: {e}")
        return {"company": "", "role": "", "source": "linkedin", "error": str(e)}


async def _parse_generic(url: str) -> dict:
    """Generic job page parser — scrapes title and meta tags."""
    try:
        client = await _get_client()
        resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
        soup = BeautifulSoup(resp.text, "html.parser")

        company = ""
        role = ""

        og_site = soup.find("meta", property="og:site_name")
        if og_site:
            company = og_site.get("content", "")

        og_title = soup.find("meta", property="og:title")
        if og_title:
            role = og_title.get("content", "")
        elif soup.find("title"):
            role = soup.find("title").get_text(strip=True)

        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string)
                if isinstance(data, dict):
                    if data.get("@type") == "JobPosting":
                        role = data.get("title", role)
                        hiring_org = data.get("hiringOrganization", {})
                        if isinstance(hiring_org, dict):
                            company = hiring_org.get("name", company)
            except (json.JSONDecodeError, TypeError):
                continue

        return {"company": company, "role": role, "source": "generic"}

    except Exception as e:
        logger.error(f"Generic parse failed: {e}")
        return {"company": "", "role": "", "source": "generic", "error": str(e)}
