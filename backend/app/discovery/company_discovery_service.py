"""Orchestrates company-name -> verified official domain -> careers page
-> discovered jobs (Phase 6B). Deliberately NOT a route handler and NOT
part of JobProcessor - see the Phase 6B spec's explicit architectural
requirement that discovery logic live in its own service.

Discovery is read-only: it only ever navigates (BrowserService.open_url/
navigate), evaluates JS to read the DOM, and closes sessions it opens -
it never fills a form field and never clicks anything, let alone a final
submission button. It uses BrowserService (not a second Playwright
driver) so CAPTCHA/authentication detection is the exact same logic
already relied on elsewhere in this project - if a candidate page turns
out to require either, discovery treats it as unreadable and skips it
(or routes to human review), it never attempts to solve/bypass it.

Priority order (never AI first): heuristic domain candidates ->
deterministic page-signal verification -> deterministic careers/ATS
detection -> deterministic job-listing extraction -> human review only
when identity or the careers page genuinely can't be established. No
ChatGPT or Ollama call happens anywhere in this module.

A CompanySearchResult's `domain` is the identity claim scored for
confidence (compute_confidence); its `url` is what is actually
navigated to. In production (HeuristicDomainSearchProvider) these agree
exactly (url == "https://" + domain). Keeping them as two fields (rather
than always reconstructing the URL from the domain) is what lets a real
search-API-backed provider - or a test double - propose a candidate
whose content lives somewhere other than "https://{domain}/" while the
identity being verified is still the claimed domain.
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy.ext.asyncio import AsyncSession

from app.browser.browser_service import BrowserService
from app.browser.models import SessionStatus
from app.core.config import Settings
from app.db.repositories import company_repository
from app.discovery.careers_discovery import (
    FALLBACK_CAREERS_PATHS,
    classify_career_source,
    rank_careers_links,
)
from app.discovery.domain_matcher import compute_confidence
from app.discovery.http_probe import HttpProbe
from app.discovery.job_discovery import discover_jobs_on_listing_page
from app.discovery.page_signals import extract_page_signals
from app.discovery.results import CompanyDiscoveryResult, DomainCandidate
from app.discovery.search_provider import CompanySearchProvider, CompanySearchResult
from app.models.company import CareerSourceType, Company, VerificationStatus

logger = logging.getLogger(__name__)

_PAUSED_STATUSES = frozenset({SessionStatus.WAITING_FOR_CAPTCHA, SessionStatus.WAITING_FOR_AUTH})


class CompanyDiscoveryService:
    def __init__(
        self,
        browser_service: BrowserService,
        search_provider: CompanySearchProvider,
        settings: Settings,
        http_probe: HttpProbe | None = None,
    ):
        self._browser = browser_service
        self._search = search_provider
        self._settings = settings
        self._http_probe = http_probe or HttpProbe()

    async def discover(
        self,
        db: AsyncSession,
        company_name: str,
        chosen_domain: str | None = None,
        force_refresh: bool = False,
    ) -> CompanyDiscoveryResult:
        company_name = company_name.strip()
        normalized_name = company_name.lower()

        cached = await company_repository.get_by_normalized_name(db, normalized_name)
        if (
            cached is not None
            and not force_refresh
            and chosen_domain is None
            and cached.verification_status == VerificationStatus.VERIFIED
            and self._is_fresh(cached)
        ):
            # The verified identity/careers-page/ATS-type is cached and
            # trusted, but the job LIST is always re-read live - job
            # postings change far more often than a company's careers
            # page location, so caching them would go stale almost
            # immediately.
            jobs = await self._refresh_jobs_only(cached)
            return self._result_from_cached(cached, jobs, from_cache=True)

        if chosen_domain:
            candidate_url = self._lookup_cached_candidate_url(cached, chosen_domain)
            search_result = CompanySearchResult(
                title=company_name, url=candidate_url, snippet="", domain=chosen_domain
            )
            verified = await self._verify_domain(company_name, search_result)
            if verified is None:
                result = CompanyDiscoveryResult(
                    company_name=company_name,
                    requires_human_review=True,
                    review_reason=f"Could not reach or read {chosen_domain!r} to confirm it.",
                )
                await self._persist(db, normalized_name, company_name, result, VerificationStatus.UNVERIFIED)
                return result
            confidence, home_url = verified
            # A human explicitly picked this candidate from a shown list -
            # trust that identification (it is no longer a guess), but
            # still only ever proceed with what was actually verifiable
            # about it (careers page / jobs), never fabricate further.
            result = await self._build_verified_result(company_name, chosen_domain, home_url, confidence)
            await self._persist(db, normalized_name, company_name, result, VerificationStatus.VERIFIED)
            return result

        search_results = await self._search.search(company_name)
        search_results = search_results[: self._settings.company_discovery_max_domain_candidates]

        verified_candidates: list[tuple[CompanySearchResult, float, str]] = []
        for search_result in search_results:
            verified = await self._verify_domain(company_name, search_result)
            if verified is not None:
                confidence, home_url = verified
                verified_candidates.append((search_result, confidence, home_url))
            await asyncio.sleep(self._settings.company_discovery_navigation_delay_seconds)

        verified_candidates.sort(key=lambda c: c[1], reverse=True)

        if not verified_candidates:
            result = CompanyDiscoveryResult(
                company_name=company_name,
                requires_human_review=True,
                review_reason=f"NightOwl could not find or verify an official website for {company_name!r}.",
            )
            await self._persist(db, normalized_name, company_name, result, VerificationStatus.UNVERIFIED)
            return result

        top_result, top_confidence, top_home_url = verified_candidates[0]
        second_confidence = verified_candidates[1][1] if len(verified_candidates) > 1 else 0.0
        is_clear_winner = (top_confidence - second_confidence) >= self._settings.company_discovery_ambiguous_margin

        if top_confidence >= self._settings.company_discovery_min_confidence and is_clear_winner:
            result = await self._build_verified_result(
                company_name, top_result.domain, top_home_url, top_confidence
            )
            await self._persist(db, normalized_name, company_name, result, VerificationStatus.VERIFIED)
            return result

        candidates = [
            DomainCandidate(title=search_result.title, url=search_result.url, domain=search_result.domain, confidence=confidence)
            for search_result, confidence, _home_url in verified_candidates
        ]
        result = CompanyDiscoveryResult(
            company_name=company_name,
            requires_human_review=True,
            review_reason=(
                "NightOwl found multiple possible websites for this company and could not confidently "
                "identify the official one. Please choose the correct one below."
            ),
            candidates=candidates,
        )
        await self._persist(db, normalized_name, company_name, result, VerificationStatus.AMBIGUOUS_REVIEW_REQUIRED)
        return result

    def _lookup_cached_candidate_url(self, cached: Company | None, chosen_domain: str) -> str:
        if cached is not None and cached.candidates_json:
            for candidate in json.loads(cached.candidates_json):
                if candidate.get("domain") == chosen_domain:
                    return candidate["url"]
        return f"https://{chosen_domain}"

    async def _build_verified_result(
        self, company_name: str, official_domain: str, home_url: str, confidence: float
    ) -> CompanyDiscoveryResult:
        careers_url, career_source_type, jobs, requires_review, review_reason = await self._discover_careers(
            official_domain, home_url
        )
        return CompanyDiscoveryResult(
            company_name=company_name,
            official_domain=official_domain,
            careers_url=careers_url,
            career_source_type=career_source_type.value if career_source_type else None,
            confidence=confidence,
            discovered_jobs=jobs,
            requires_human_review=requires_review,
            review_reason=review_reason,
        )

    async def _verify_domain(
        self, company_name: str, search_result: CompanySearchResult
    ) -> tuple[float, str] | None:
        """Returns (confidence, resolved_home_url) - or None if the
        candidate couldn't be read at all (unreachable, or paused behind
        CAPTCHA/auth, which discovery never bypasses)."""
        try:
            session = await self._browser.open_url(search_result.url)
        except Exception as exc:  # unreachable/DNS/timeout - not a match, not an error to raise
            logger.info("discovery.domain_unreachable", extra={"domain": search_result.domain, "error": str(exc)})
            return None

        try:
            if session.status in _PAUSED_STATUSES:
                logger.info(
                    "discovery.domain_blocked",
                    extra={"domain": search_result.domain, "status": session.status.value},
                )
                return None
            page = self._browser.get_page(session.session_id)
            signals, _links, resolved_url = await extract_page_signals(page)
            confidence = compute_confidence(company_name, search_result.domain, signals)
            return confidence, resolved_url
        finally:
            await self._browser.close(session.session_id)

    async def _discover_careers(
        self, official_domain: str, home_url: str
    ) -> tuple[str | None, CareerSourceType | None, list, bool, str | None]:
        try:
            session = await self._browser.open_url(home_url)
        except Exception as exc:
            return None, None, [], True, f"Could not re-open the official site to look for a careers page: {exc}"

        try:
            if session.status in _PAUSED_STATUSES:
                return None, None, [], True, "The official site requires human verification (CAPTCHA/login)."
            page = self._browser.get_page(session.session_id)
            _signals, links, resolved_home_url = await extract_page_signals(page)
        finally:
            await self._browser.close(session.session_id)

        # The ACTUAL host we just fetched (after any redirect) - not the
        # claimed/display domain - is what "same domain" is judged
        # against below, so e.g. an https redirect from "microsoft.com"
        # to "www.microsoft.com" is still correctly recognized as the
        # same site.
        resolved_home_host = urlsplit(resolved_home_url).netloc.lower()
        resolved_home_host = resolved_home_host.removeprefix("www.")

        careers_href = None
        ranked = rank_careers_links(links)
        if ranked:
            careers_href = ranked[0].href
        else:
            careers_href = await self._probe_fallback_paths(home_url)

        if careers_href is None:
            return None, None, [], True, f"Could not find a careers/jobs page on {official_domain}."

        await asyncio.sleep(self._settings.company_discovery_navigation_delay_seconds)
        try:
            careers_session = await self._browser.open_url(careers_href)
        except Exception as exc:
            return careers_href, None, [], True, f"Found a careers link but could not open it: {exc}"

        try:
            if careers_session.status in _PAUSED_STATUSES:
                return careers_href, None, [], True, "The careers page requires human verification (CAPTCHA/login)."

            resolved_careers_url = careers_session.current_url or careers_href
            career_source_type = classify_career_source(resolved_careers_url, resolved_home_host)
            if career_source_type is None:
                return (
                    resolved_careers_url,
                    None,
                    [],
                    True,
                    "The careers link leads to a domain NightOwl does not recognize as either the official "
                    "site or a known careers system (Greenhouse/Lever/Workday/Ashby/SmartRecruiters/...). "
                    "Please verify manually.",
                )

            careers_page = self._browser.get_page(careers_session.session_id)
            jobs = await discover_jobs_on_listing_page(
                careers_page,
                career_source_type.value,
                self._settings.company_discovery_max_jobs,
                resolved_careers_url,
            )
            return resolved_careers_url, career_source_type, jobs, False, None
        finally:
            await self._browser.close(careers_session.session_id)

    async def _probe_fallback_paths(self, home_url: str) -> str | None:
        parts = urlsplit(home_url)
        origin = f"{parts.scheme}://{parts.netloc}"
        disallowed = await self._http_probe.fetch_robots_disallowed_paths(origin)
        for path in FALLBACK_CAREERS_PATHS:
            if any(path.startswith(d) for d in disallowed):
                continue
            candidate_url = f"{origin}{path}"
            if await self._http_probe.path_exists(candidate_url):
                return candidate_url
        return None

    def _is_fresh(self, cached: Company) -> bool:
        if cached.verified_at is None:
            return False
        ttl = timedelta(hours=self._settings.company_discovery_cache_ttl_hours)
        return datetime.utcnow() - cached.verified_at.replace(tzinfo=None) < ttl

    async def _refresh_jobs_only(self, cached: Company) -> list:
        if not cached.careers_url:
            return []
        try:
            session = await self._browser.open_url(cached.careers_url)
        except Exception as exc:
            logger.info("discovery.cached_careers_unreachable", extra={"error": str(exc)})
            return []
        try:
            if session.status in _PAUSED_STATUSES:
                return []
            page = self._browser.get_page(session.session_id)
            source = cached.career_source_type.value if cached.career_source_type else "other_verified"
            return await discover_jobs_on_listing_page(
                page, source, self._settings.company_discovery_max_jobs, session.current_url
            )
        finally:
            await self._browser.close(session.session_id)

    def _result_from_cached(self, cached: Company, jobs: list, from_cache: bool) -> CompanyDiscoveryResult:
        return CompanyDiscoveryResult(
            company_name=cached.company_name,
            official_domain=cached.official_domain,
            careers_url=cached.careers_url,
            career_source_type=cached.career_source_type.value if cached.career_source_type else None,
            confidence=cached.confidence or 0.0,
            discovered_jobs=jobs,
            requires_human_review=cached.verification_status != VerificationStatus.VERIFIED,
            review_reason=cached.review_reason,
            from_cache=from_cache,
        )

    async def _persist(
        self,
        db: AsyncSession,
        normalized_name: str,
        company_name: str,
        result: CompanyDiscoveryResult,
        status: VerificationStatus,
    ) -> None:
        candidates_json = (
            json.dumps([c.__dict__ for c in result.candidates]) if result.candidates else None
        )
        career_source_type = CareerSourceType(result.career_source_type) if result.career_source_type else None
        existing = await company_repository.get_by_normalized_name(db, normalized_name)
        fields = dict(
            company_name=company_name,
            official_domain=result.official_domain,
            careers_url=result.careers_url,
            career_source_type=career_source_type,
            verification_status=status,
            confidence=result.confidence,
            review_reason=result.review_reason,
            candidates_json=candidates_json,
            verified_at=datetime.utcnow() if status == VerificationStatus.VERIFIED else None,
        )
        if existing is None:
            await company_repository.create(db, normalized_name=normalized_name, **fields)
        else:
            await company_repository.save(db, existing, **fields)
