from typing import Dict, Any, Optional, Tuple
import logging

logger = logging.getLogger(__name__)


class LHRParser:
    """Lighthouse Report 解析器"""

    @staticmethod
    def parse(raw_report: Dict[str, Any]) -> Dict[str, Any]:
        """解析完整的 LHR，提取核心指标"""
        categories = raw_report.get("categories", {})
        audits = raw_report.get("audits", {})

        return {
            "performance_score": LHRParser._extract_score(categories),
            "fcp": LHRParser._extract_metric(audits, "first-contentful-paint"),
            "lcp": LHRParser._extract_metric(audits, "largest-contentful-paint"),
            "cls": LHRParser._extract_metric(audits, "cumulative-layout-shift"),
            "ttfb": LHRParser._extract_metric(audits, "server-response-time"),
            "fid": LHRParser._extract_metric(audits, "max-potential-fid"),
            "tbt": LHRParser._extract_metric(audits, "total-blocking-time"),
            "si": LHRParser._extract_metric(audits, "speed-index"),
            "fci": LHRParser._extract_metric(audits, "first-cpu-idle"),
            "tti": LHRParser._extract_metric(audits, "interactive"),
            "categories": categories,
            "audits": audits,
        }

    @staticmethod
    def _extract_score(categories: Dict[str, Any]) -> Optional[int]:
        """提取性能分数"""
        perf = categories.get("performance", {})
        score = perf.get("score")
        if score is not None:
            return int(score * 100)
        return None

    @staticmethod
    def _extract_metric(audits: Dict[str, Any], audit_id: str) -> Optional[float]:
        """提取单个指标"""
        audit = audits.get(audit_id, {})
        numeric_value = audit.get("numericValue")
        if numeric_value is not None:
            return round(numeric_value, 2)
        return None

    @staticmethod
    def extract_opportunities(audits: Dict[str, Any]) -> list:
        """提取优化建议"""
        opportunities = audits.get("opportunities", {})
        return [
            {
                "id": opp_id,
                "title": opp.get("title"),
                "description": opp.get("description"),
                "savings": opp.get("details", {}).get("overallSavingsMs", 0),
            }
            for opp_id, opp in opportunities.items()
            if opp.get("details", {}).get("overallSavingsMs", 0) > 0
        ][:10]

    @staticmethod
    def extractDiagnostics(audits: Dict[str, Any]) -> list:
        """提取诊断信息"""
        diagnostics = audits.get("diagnostics", {})
        return [
            {
                "id": diag_id,
                "title": diag.get("title"),
                "description": diag.get("description"),
                "score": diag.get("score"),
            }
            for diag_id, diag in diagnostics.items()
        ][:10]
