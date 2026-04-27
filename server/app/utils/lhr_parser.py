from typing import Dict, Any, Optional, List
import logging

logger = logging.getLogger(__name__)

METRIC_AUDIT_IDS = {
    "first-contentful-paint",
    "largest-contentful-paint",
    "cumulative-layout-shift",
    "server-response-time",
    "total-blocking-time",
    "speed-index",
    "interactive",
    "interaction-to-next-paint",
}


class LHRParser:

    @staticmethod
    def parse(raw_report: Dict[str, Any]) -> Dict[str, Any]:
        categories = raw_report.get("categories", {})
        audits = raw_report.get("audits", {})

        return {
            "performance_score": LHRParser._extract_score(categories),
            "fcp": LHRParser._extract_metric(audits, "first-contentful-paint"),
            "lcp": LHRParser._extract_metric(audits, "largest-contentful-paint"),
            "cls": LHRParser._extract_metric(audits, "cumulative-layout-shift"),
            "ttfb": LHRParser._extract_metric(audits, "server-response-time"),
            "tbt": LHRParser._extract_metric(audits, "total-blocking-time"),
            "si": LHRParser._extract_metric(audits, "speed-index"),
            "tti": LHRParser._extract_metric(audits, "interactive"),
            "inp": LHRParser._extract_inp(audits),
        }

    @staticmethod
    def parse_cwv_metrics(raw_report: Dict[str, Any]) -> Dict[str, Any]:
        categories = raw_report.get("categories", {})
        audits = raw_report.get("audits", {})

        return {
            "performance_score": LHRParser._extract_score(categories),
            "fcp": LHRParser._extract_metric(audits, "first-contentful-paint"),
            "lcp": LHRParser._extract_metric(audits, "largest-contentful-paint"),
            "cls": LHRParser._extract_metric(audits, "cumulative-layout-shift"),
            "ttfb": LHRParser._extract_metric(audits, "server-response-time"),
            "tbt": LHRParser._extract_metric(audits, "total-blocking-time"),
            "si": LHRParser._extract_metric(audits, "speed-index"),
            "tti": LHRParser._extract_metric(audits, "interactive"),
            "inp": LHRParser._extract_inp(audits),
        }

    @staticmethod
    def parse_categories(raw_report: Dict[str, Any]) -> List[Dict[str, Any]]:
        categories = raw_report.get("categories", {})
        result = []
        for cat_id, cat_data in categories.items():
            score = cat_data.get("score")
            result.append({
                "category": cat_id,
                "score": score,
                "score_int": int(score * 100) if score is not None else None,
            })
        return result

    @staticmethod
    def parse_audits(raw_report: Dict[str, Any]) -> List[Dict[str, Any]]:
        categories = raw_report.get("categories", {})
        audits = raw_report.get("audits", {})
        result = []

        for cat_id, cat_data in categories.items():
            audit_refs = cat_data.get("auditRefs", [])
            for ref in audit_refs:
                audit_id = ref.get("id")
                audit = audits.get(audit_id, {})
                if not audit:
                    continue

                details = audit.get("details") or {}
                details_type = details.get("type")

                if audit_id in METRIC_AUDIT_IDS:
                    audit_type = "metric"
                elif details_type == "opportunity":
                    audit_type = "opportunity"
                elif details_type in ("table", "debugdata"):
                    audit_type = "diagnostic"
                else:
                    audit_type = "informational"

                result.append({
                    "category": cat_id,
                    "audit_id": audit_id,
                    "title": audit.get("title"),
                    "score": audit.get("score"),
                    "numeric_value": audit.get("numericValue"),
                    "numeric_unit": audit.get("numericUnit"),
                    "audit_type": audit_type,
                })

        return result

    @staticmethod
    def parse_opportunities(raw_report: Dict[str, Any]) -> List[Dict[str, Any]]:
        categories = raw_report.get("categories", {})
        audits = raw_report.get("audits", {})
        result = []

        for cat_id, cat_data in categories.items():
            audit_refs = cat_data.get("auditRefs", [])
            for ref in audit_refs:
                audit_id = ref.get("id")
                audit = audits.get(audit_id, {})
                if not audit:
                    continue
                details = audit.get("details") or {}
                if details.get("type") != "opportunity":
                    continue
                savings_ms = details.get("overallSavingsMs", 0)
                savings_bytes = details.get("overallSavingsBytes")
                if savings_ms and savings_ms > 0:
                    result.append({
                        "audit_id": audit_id,
                        "title": audit.get("title"),
                        "savings_ms": savings_ms,
                        "savings_bytes": savings_bytes,
                    })

        return result

    @staticmethod
    def _extract_score(categories: Dict[str, Any]) -> Optional[int]:
        perf = categories.get("performance", {})
        score = perf.get("score")
        if score is not None:
            return int(score * 100)
        return None

    @staticmethod
    def _extract_metric(audits: Dict[str, Any], audit_id: str) -> Optional[float]:
        audit = audits.get(audit_id, {})
        numeric_value = audit.get("numericValue")
        if numeric_value is not None:
            return round(numeric_value, 2)
        return None

    @staticmethod
    def _extract_inp(audits: Dict[str, Any]) -> Optional[float]:
        audit = audits.get("interaction-to-next-paint", {})
        numeric_value = audit.get("numericValue")
        if numeric_value is not None:
            return round(numeric_value, 2)
        return None
