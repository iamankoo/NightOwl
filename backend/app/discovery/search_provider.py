"""Web-search abstraction for company discovery (see
CompanyDiscoveryService). Deliberately NOT tied to any specific search
engine's DOM or a paid search API - CompanySearchProvider is an interface
so the underlying source is fully replaceable (a real search-API-backed
implementation can be added later behind the same interface without
touching CompanyDiscoveryService).

The default implementation, HeuristicDomainSearchProvider, does not
search the web at all: it never fabricates a "this is the answer",
it only proposes the small set of most-likely official-domain
candidates for CompanyDiscoveryService to actually fetch and verify
(see domain_matcher.py) - nothing here is trusted on its own.
"""
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class CompanySearchResult:
    title: str
    url: str
    snippet: str
    domain: str


class CompanySearchProvider(ABC):
    @abstractmethod
    async def search(self, company_name: str) -> list[CompanySearchResult]:
        """Returns unverified CANDIDATE results for `company_name`, most
        likely first. Callers must independently verify identity before
        treating any result as official - see domain_matcher.py."""


def slugify_company_name(company_name: str) -> str:
    """Lowercase, alphanumeric-only slug - "Acme Robotics, Inc." ->
    "acmerobotics". Used both to build heuristic domain candidates and to
    score a candidate domain's label against the company name."""
    return re.sub(r"[^a-z0-9]", "", company_name.lower())


class HeuristicDomainSearchProvider(CompanySearchProvider):
    """Default CompanySearchProvider: guesses the handful of most common
    official-domain patterns for a company name (companyname.com,
    companyname.io, ...) without depending on any external search engine
    or API key. Each guess is only a candidate - CompanyDiscoveryService
    still fetches and verifies it (title/meta/structured-data signals)
    before ever treating it as official.

    This is a known, disclosed limitation: many real companies do not
    use their exact slug under a common TLD, so this provider alone will
    not find every company. A real search-API-backed CompanySearchProvider
    can be substituted later without any change to CompanyDiscoveryService,
    since it depends only on this interface.
    """

    _TLDS = (".com", ".io", ".co", ".org", ".net")

    async def search(self, company_name: str) -> list[CompanySearchResult]:
        slug = slugify_company_name(company_name)
        if not slug:
            return []
        results = []
        for tld in self._TLDS:
            domain = f"{slug}{tld}"
            results.append(
                CompanySearchResult(
                    title=company_name,
                    url=f"https://{domain}",
                    snippet="",
                    domain=domain,
                )
            )
        return results
