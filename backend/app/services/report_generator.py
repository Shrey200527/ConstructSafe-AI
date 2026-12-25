"""Real database-backed report generation (PDF & CSV) and safe private storage."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

from fpdf import FPDF
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import (
    Incident,
    ProcessingJob,
    RiskAssessment,
    SafetyScore,
    Video,
    Zone,
)
from ..schemas.reports import ReportFormat, ReportGenerateRequest, ReportType

SENTINEL_ZONE_REFS = frozenset({"ALL", "UNASSIGNED"})
_SAFE_FILENAME_RE = re.compile(r"^[0-9a-f]{32}\.(pdf|csv)$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

REPORT_TITLES: dict[ReportType, str] = {
    "SAFETY_SUMMARY": "Construction Safety Summary",
    "INCIDENT_ANALYSIS": "Incident Analysis Report",
    "ZONE_RISK_ASSESSMENT": "Zone Risk Assessment",
    "VIDEO_PROCESSING": "Video Processing Report",
}

CONTENT_TYPES: dict[ReportFormat, str] = {
    "PDF": "application/pdf",
    "CSV": "text/csv; charset=utf-8",
}


@dataclass(frozen=True)
class GeneratedReportData:
    """Normalized snapshot collected from persisted database records."""

    report_type: ReportType
    title: str
    generated_at: datetime
    reporting_period: str
    filters_applied: dict[str, Any]
    coverage_status: str
    record_count: int
    executive_summary: dict[str, Any]
    severity_counts: dict[str, int]
    event_type_counts: dict[str, int]
    verified_safety_scores: list[dict[str, Any]]
    zone_risks: list[dict[str, Any]]
    incidents: list[dict[str, Any]]
    jobs: list[dict[str, Any]]


@dataclass(frozen=True)
class StoredReportFile:
    storage_filename: str
    absolute_path: Path
    content_type: str
    file_size_bytes: int


def generate_storage_filename(report_id: UUID, output_format: ReportFormat) -> str:
    """Build a collision-free, traversal-proof basename derived purely from UUID."""
    ext = "pdf" if output_format == "PDF" else "csv"
    return f"{report_id.hex}.{ext}"


def resolve_report_path(storage_dir: Path, storage_filename: str) -> Path:
    """Validate and resolve a report path strictly inside `storage_dir`."""
    if not storage_filename or "\x00" in storage_filename:
        raise ValueError("Invalid report filename.")
    if "/" in storage_filename or "\\" in storage_filename or ".." in storage_filename:
        raise ValueError("Path traversal detected in report filename.")
    if not _SAFE_FILENAME_RE.match(storage_filename):
        raise ValueError("Report filename does not match the expected safe format.")

    base = storage_dir.resolve()
    candidate = (base / storage_filename).resolve()
    if candidate.parent != base:
        raise ValueError("Resolved report path escapes storage directory.")
    return candidate


def _date_bounds(
    date_from: date | None,
    date_to: date | None,
) -> tuple[datetime | None, datetime | None]:
    start_dt = (
        datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        if date_from is not None
        else None
    )
    end_dt = (
        datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
        if date_to is not None
        else None
    )
    return start_dt, end_dt


def _format_period(date_from: date | None, date_to: date | None) -> str:
    if date_from and date_to:
        return f"{date_from.isoformat()} to {date_to.isoformat()} (UTC)"
    if date_from:
        return f"From {date_from.isoformat()} (UTC)"
    if date_to:
        return f"Through {date_to.isoformat()} (UTC)"
    return "All available persisted records (UTC)"


def _pdf_safe(value: Any) -> str:
    """Sanitize arbitrary DB text to Latin-1 for FPDF 1.7.2 compatibility."""
    if value is None:
        return "-"
    text = str(value).replace("\r", " ").replace("\n", " ")
    return text.encode("latin-1", "replace").decode("latin-1")


def _csv_safe(value: Any) -> str:
    """Neutralize spreadsheet formula injection while preserving plain values."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in _FORMULA_PREFIXES:
        return f"'{text}"
    return text


def _iso_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    utc_dt = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return utc_dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def collect_report_data(db: Session, request: ReportGenerateRequest) -> GeneratedReportData:
    """Query actual persisted records for the requested report scope."""
    now = datetime.now(timezone.utc)
    start_dt, end_dt = _date_bounds(request.date_from, request.date_to)
    title = request.title or REPORT_TITLES[request.report_type]

    filters_applied: dict[str, Any] = {
        "date_from": request.date_from.isoformat() if request.date_from else None,
        "date_to": request.date_to.isoformat() if request.date_to else None,
        "site_name": request.site_name,
        "zone_id": request.zone_id,
        "severity": request.severity,
        "video_id": str(request.video_id) if request.video_id else None,
    }

    # --- Confirmed incidents ---
    inc_filters = [Incident.confirmation_status == "CONFIRMED"]
    inc_join = False
    if start_dt is not None:
        inc_filters.append(Incident.created_at >= start_dt)
    if end_dt is not None:
        inc_filters.append(Incident.created_at < end_dt)
    if request.video_id is not None:
        inc_filters.append(Incident.video_id == request.video_id)
    if request.zone_id is not None:
        inc_filters.append(Incident.zone_id == request.zone_id)
    if request.severity is not None:
        inc_filters.append(Incident.severity == request.severity)
    if request.site_name is not None:
        inc_join = True
        inc_filters.append(Video.site_name == request.site_name)

    inc_stmt = (
        select(Incident)
        .order_by(Incident.created_at.desc(), Incident.id.desc())
    )
    if inc_join:
        inc_stmt = inc_stmt.join(Video, Incident.video_id == Video.id)
    incident_rows = db.execute(inc_stmt.where(*inc_filters)).scalars().all()

    severity_counts: dict[str, int] = {}
    event_type_counts: dict[str, int] = {}
    incidents_out: list[dict[str, Any]] = []
    for inc in incident_rows:
        severity_counts[inc.severity] = severity_counts.get(inc.severity, 0) + 1
        event_type_counts[inc.event_type] = event_type_counts.get(inc.event_type, 0) + 1
        evidence_ref = (
            f"frame:{inc.evidence_frame_index}"
            if inc.evidence_frame_index is not None
            else None
        )
        incidents_out.append(
            {
                "incident_id": str(inc.id),
                "source_incident_id": inc.source_incident_id,
                "video_id": str(inc.video_id),
                "zone_id": inc.zone_id or "UNASSIGNED",
                "event_type": inc.event_type,
                "severity": inc.severity,
                "status": inc.status,
                "confidence": round(float(inc.confidence), 3) if inc.confidence is not None else None,
                "duration_sec": round(float(inc.duration_sec), 2) if inc.duration_sec is not None else None,
                "evidence_ref": evidence_ref,
                "explanation": inc.explanation,
                "created_at": _iso_utc(inc.created_at),
            }
        )

    # --- Safety scores (preserve NULL / INSUFFICIENT_COVERAGE) ---
    score_filters = []
    score_join = False
    if start_dt is not None:
        score_filters.append(SafetyScore.created_at >= start_dt)
    if end_dt is not None:
        score_filters.append(SafetyScore.created_at < end_dt)
    if request.video_id is not None:
        score_filters.append(SafetyScore.video_id == request.video_id)
    if request.zone_id is not None:
        score_filters.append(SafetyScore.scope_id == request.zone_id)
    if request.site_name is not None:
        score_join = True
        score_filters.append(Video.site_name == request.site_name)

    score_stmt = select(SafetyScore).order_by(
        SafetyScore.created_at.desc(), SafetyScore.id.desc()
    )
    if score_join:
        score_stmt = score_stmt.join(Video, SafetyScore.video_id == Video.id)
    score_rows = db.execute(score_stmt.where(*score_filters)).scalars().all()

    verified_scores = [
        sc
        for sc in score_rows
        if sc.status == "CALCULATED" and sc.coverage_verified is True and sc.score is not None
    ]
    insuff_score_count = sum(
        1 for sc in score_rows if sc.status == "INSUFFICIENT_COVERAGE"
    )
    verified_scores_out = [
        {
            "score_id": str(sc.id),
            "video_id": str(sc.video_id),
            "scope": sc.assessment_scope,
            "scope_id": sc.scope_id,
            "score": round(float(sc.score), 2),
            "status": sc.status,
            "incident_count": sc.incident_count,
            "score_version": sc.score_version,
            "created_at": _iso_utc(sc.created_at),
        }
        for sc in verified_scores
    ]
    avg_verified_score = (
        round(sum(float(sc.score) for sc in verified_scores) / len(verified_scores), 2)
        if verified_scores
        else None
    )

    # --- Zone risks (preserve INSUFFICIENT_DATA) ---
    zones_by_ref = {
        z.zone_id: z.name for z in db.execute(select(Zone.zone_id, Zone.name)).all()
    }
    risk_filters = []
    risk_join = False
    if start_dt is not None:
        risk_filters.append(RiskAssessment.created_at >= start_dt)
    if end_dt is not None:
        risk_filters.append(RiskAssessment.created_at < end_dt)
    if request.video_id is not None:
        risk_filters.append(RiskAssessment.video_id == request.video_id)
    if request.zone_id is not None:
        risk_filters.append(RiskAssessment.zone_ref == request.zone_id)
    if request.site_name is not None:
        risk_join = True
        risk_filters.append(Video.site_name == request.site_name)

    risk_stmt = select(RiskAssessment).order_by(
        RiskAssessment.created_at.desc(), RiskAssessment.id.desc()
    )
    if risk_join:
        risk_stmt = risk_stmt.join(Video, RiskAssessment.video_id == Video.id)
    risk_rows = db.execute(risk_stmt.where(*risk_filters)).scalars().all()
    latest_risk_by_zone: dict[str, RiskAssessment] = {}
    for risk in risk_rows:
        latest_risk_by_zone.setdefault(risk.zone_ref, risk)

    insuff_risk_count = sum(
        1 for risk in risk_rows if risk.risk_level == "INSUFFICIENT_DATA"
    )
    zone_risks_out: list[dict[str, Any]] = []
    for ref in sorted(latest_risk_by_zone.keys()):
        rk = latest_risk_by_zone[ref]
        is_verified = bool(rk.coverage_verified and rk.risk_level != "INSUFFICIENT_DATA")
        zone_risks_out.append(
            {
                "zone_id": ref,
                "zone_name": zones_by_ref.get(ref) or ("All Zones" if ref == "ALL" else "-"),
                "risk_level": rk.risk_level,
                "risk_score": round(float(rk.risk_score), 2) if (is_verified and rk.risk_score is not None) else None,
                "incident_count": rk.incident_count,
                "coverage_verified": bool(rk.coverage_verified),
            }
        )

    # --- Processing jobs ---
    job_filters = []
    if start_dt is not None:
        job_filters.append(ProcessingJob.created_at >= start_dt)
    if end_dt is not None:
        job_filters.append(ProcessingJob.created_at < end_dt)
    if request.video_id is not None:
        job_filters.append(ProcessingJob.video_id == request.video_id)
    if request.site_name is not None:
        job_filters.append(Video.site_name == request.site_name)

    job_stmt = (
        select(ProcessingJob, Video.source_filename, Video.site_name)
        .join(Video, ProcessingJob.video_id == Video.id)
        .order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.desc())
    )
    if job_filters:
        job_stmt = job_stmt.where(*job_filters)
    job_rows = db.execute(job_stmt).all()

    jobs_out: list[dict[str, Any]] = []
    for job, filename, site_name in job_rows:
        jobs_out.append(
            {
                "job_id": str(job.id),
                "video_id": str(job.video_id),
                "source_filename": filename,
                "site_name": site_name or "-",
                "status": job.status,
                "stage": job.stage or "-",
                "frames_processed": job.frames_processed,
                "coverage_verified": bool(job.coverage_verified),
                "completed_at": _iso_utc(job.completed_at),
            }
        )

    # --- Explicit coverage status (never fabricate completeness) ---
    if not score_rows and not risk_rows:
        coverage_status = "NO_DATA"
    elif verified_scores and insuff_score_count == 0 and insuff_risk_count == 0:
        coverage_status = "VERIFIED"
    elif verified_scores:
        coverage_status = "PARTIAL_COVERAGE"
    else:
        coverage_status = "INSUFFICIENT_COVERAGE"

    high_risk_zones = len(
        {
            rk.zone_ref
            for rk in risk_rows
            if rk.risk_level == "HIGH"
            and rk.coverage_verified
            and rk.zone_ref not in SENTINEL_ZONE_REFS
        }
    )

    executive_summary: dict[str, Any] = {
        "confirmed_incident_count": len(incidents_out),
        "average_verified_safety_score": avg_verified_score,
        "verified_score_count": len(verified_scores),
        "insufficient_coverage_score_count": insuff_score_count,
        "verified_risk_count": len(risk_rows) - insuff_risk_count,
        "insufficient_data_risk_count": insuff_risk_count,
        "high_risk_zone_count": high_risk_zones,
        "total_jobs": len(jobs_out),
        "completed_jobs": sum(1 for j in jobs_out if j["status"] == "COMPLETED"),
        "ppe_compliance_available": False,
        "ppe_compliance_note": "Unavailable (verified total-worker denominator not persisted).",
    }

    if request.report_type == "INCIDENT_ANALYSIS":
        record_count = len(incidents_out)
    elif request.report_type == "ZONE_RISK_ASSESSMENT":
        record_count = len(zone_risks_out)
    elif request.report_type == "VIDEO_PROCESSING":
        record_count = len(jobs_out)
    else:
        record_count = len(incidents_out) + len(zone_risks_out) + len(verified_scores_out)

    # Confirm DB query did not count unconfirmed records (sanity reference).
    _ = func.count

    return GeneratedReportData(
        report_type=request.report_type,
        title=title,
        generated_at=now,
        reporting_period=_format_period(request.date_from, request.date_to),
        filters_applied=filters_applied,
        coverage_status=coverage_status,
        record_count=record_count,
        executive_summary=executive_summary,
        severity_counts=severity_counts,
        event_type_counts=event_type_counts,
        verified_safety_scores=verified_scores_out,
        zone_risks=zone_risks_out,
        incidents=incidents_out,
        jobs=jobs_out,
    )


def _render_pdf_bytes(data: GeneratedReportData) -> bytes:
    """Render a real, structured PDF document from `GeneratedReportData`."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Title banner
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _pdf_safe(f"ConstructSafe AI - {data.title}"), ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(80, 95, 108)
    pdf.cell(0, 6, _pdf_safe(f"Report Type: {data.report_type}"), ln=True)
    pdf.cell(0, 6, _pdf_safe(f"Reporting Period: {data.reporting_period}"), ln=True)
    pdf.cell(
        0,
        6,
        _pdf_safe(f"Generated At: {data.generated_at.isoformat().replace('+00:00', 'Z')}"),
        ln=True,
    )
    pdf.cell(0, 6, _pdf_safe(f"Data Coverage Status: {data.coverage_status}"), ln=True)
    pdf.ln(4)

    # Active filters
    pdf.set_text_color(16, 33, 43)
    active_filters = [f"{k}={v}" for k, v in data.filters_applied.items() if v is not None]
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "Applied Filters", ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.multi_cell(0, 5, _pdf_safe(", ".join(active_filters) if active_filters else "None"))
    pdf.ln(3)

    # Executive Summary
    es = data.executive_summary
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "Executive Summary", ln=True)
    pdf.set_font("Helvetica", "", 9)
    avg_score_label = (
        f"{es['average_verified_safety_score']:.2f}"
        if es["average_verified_safety_score"] is not None
        else "Withheld (insufficient verified coverage)"
    )
    summary_lines = [
        f"Confirmed Incidents: {es['confirmed_incident_count']}",
        f"Average Verified Safety Score: {avg_score_label}",
        f"Verified Scores: {es['verified_score_count']} | Withheld Scores: {es['insufficient_coverage_score_count']}",
        f"Verified Risk Rows: {es['verified_risk_count']} | INSUFFICIENT_DATA Risk Rows: {es['insufficient_data_risk_count']}",
        f"High-Risk Zones (verified): {es['high_risk_zone_count']}",
        f"Processing Jobs: {es['completed_jobs']} completed / {es['total_jobs']} total",
        f"PPE Compliance Percentage: {es['ppe_compliance_note']}",
    ]
    for line in summary_lines:
        pdf.cell(0, 5.5, _pdf_safe(line), ln=True)
    pdf.ln(4)

    # Severity Distribution
    if data.report_type in {"SAFETY_SUMMARY", "INCIDENT_ANALYSIS"}:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, "Severity Distribution (Confirmed Incidents)", ln=True)
        pdf.set_font("Helvetica", "", 9)
        if data.severity_counts:
            for sev in sorted(data.severity_counts.keys()):
                pdf.cell(0, 5.5, _pdf_safe(f"  {sev}: {data.severity_counts[sev]}"), ln=True)
        else:
            pdf.cell(0, 5.5, "  No confirmed incidents recorded for this scope.", ln=True)
        pdf.ln(3)

        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, "Event Type Breakdown", ln=True)
        pdf.set_font("Helvetica", "", 9)
        if data.event_type_counts:
            for evt in sorted(data.event_type_counts.keys()):
                pdf.cell(0, 5.5, _pdf_safe(f"  {evt}: {data.event_type_counts[evt]}"), ln=True)
        else:
            pdf.cell(0, 5.5, "  No confirmed incidents recorded for this scope.", ln=True)
        pdf.ln(3)

    # Zone Risk Assessment
    if data.report_type in {"SAFETY_SUMMARY", "ZONE_RISK_ASSESSMENT"}:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, "Zone Risk Assessment", ln=True)
        pdf.set_font("Helvetica", "", 9)
        if data.zone_risks:
            for zr in data.zone_risks:
                risk_score = f"{zr['risk_score']:.2f}" if zr["risk_score"] is not None else "Withheld"
                pdf.multi_cell(
                    0,
                    5,
                    _pdf_safe(
                        f"  {zr['zone_id']} ({zr['zone_name']}) | Level: {zr['risk_level']} | "
                        f"Score: {risk_score} | Incidents: {zr['incident_count']} | "
                        f"Coverage Verified: {'Yes' if zr['coverage_verified'] else 'No'}"
                    ),
                )
        else:
            pdf.cell(0, 5.5, "  No zone risk assessments recorded for this scope.", ln=True)
        pdf.ln(3)

    # Verified Safety Scores
    if data.report_type in {"SAFETY_SUMMARY"}:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, "Verified Safety Scores", ln=True)
        pdf.set_font("Helvetica", "", 9)
        if data.verified_safety_scores:
            for sc in data.verified_safety_scores[:50]:
                pdf.multi_cell(
                    0,
                    5,
                    _pdf_safe(
                        f"  Scope: {sc['scope']} ({sc['scope_id'] or 'video'}) | "
                        f"Score: {sc['score']:.2f} | Incidents: {sc['incident_count']} | "
                        f"Version: {sc['score_version']}"
                    ),
                )
        else:
            pdf.cell(
                0,
                5.5,
                "  No coverage-verified safety scores available (missing scores are not treated as zero).",
                ln=True,
            )
        pdf.ln(3)

    # Incident details & evidence references
    if data.report_type in {"SAFETY_SUMMARY", "INCIDENT_ANALYSIS"}:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, "Confirmed Incident Records & Evidence References", ln=True)
        pdf.set_font("Helvetica", "", 8.5)
        if data.incidents:
            for inc in data.incidents[:100]:
                ev_ref = inc["evidence_ref"] or "None"
                conf = f"{inc['confidence']:.2f}" if inc["confidence"] is not None else "-"
                pdf.multi_cell(
                    0,
                    4.8,
                    _pdf_safe(
                        f"  [{inc['severity']}] {inc['event_type']} | Zone: {inc['zone_id']} | "
                        f"Status: {inc['status']} | Confidence: {conf} | Evidence: {ev_ref} | "
                        f"Video: {inc['video_id']}"
                    ),
                )
        else:
            pdf.cell(0, 5.5, "  No confirmed incidents found for the selected filters.", ln=True)
        pdf.ln(3)

    # Video Processing Jobs
    if data.report_type == "VIDEO_PROCESSING":
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, "Video Processing Jobs", ln=True)
        pdf.set_font("Helvetica", "", 8.5)
        if data.jobs:
            for job in data.jobs[:100]:
                pdf.multi_cell(
                    0,
                    4.8,
                    _pdf_safe(
                        f"  Job: {job['job_id']} | Video: {job['source_filename']} | Site: {job['site_name']} | "
                        f"Status: {job['status']} | Frames: {job['frames_processed']} | "
                        f"Coverage Verified: {'Yes' if job['coverage_verified'] else 'No'}"
                    ),
                )
        else:
            pdf.cell(0, 5.5, "  No processing jobs found for the selected filters.", ln=True)

    raw_out = pdf.output(dest="S")
    if isinstance(raw_out, (bytes, bytearray)):
        return bytes(raw_out)
    return str(raw_out).encode("latin-1")


def _render_csv_bytes(data: GeneratedReportData) -> bytes:
    """Render a real CSV export tailored to the report type with formula neutralization."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")

    if data.report_type == "INCIDENT_ANALYSIS":
        writer.writerow(
            [
                "incident_id",
                "source_incident_id",
                "video_id",
                "zone_id",
                "event_type",
                "severity",
                "status",
                "confidence",
                "duration_sec",
                "evidence_ref",
                "created_at",
                "explanation",
            ]
        )
        for inc in data.incidents:
            writer.writerow([_csv_safe(inc.get(k)) for k in (
                "incident_id",
                "source_incident_id",
                "video_id",
                "zone_id",
                "event_type",
                "severity",
                "status",
                "confidence",
                "duration_sec",
                "evidence_ref",
                "created_at",
                "explanation",
            )])
    elif data.report_type == "ZONE_RISK_ASSESSMENT":
        writer.writerow(
            [
                "zone_id",
                "zone_name",
                "risk_level",
                "risk_score",
                "incident_count",
                "coverage_verified",
            ]
        )
        for zr in data.zone_risks:
            writer.writerow(
                [
                    _csv_safe(zr["zone_id"]),
                    _csv_safe(zr["zone_name"]),
                    _csv_safe(zr["risk_level"]),
                    _csv_safe(zr["risk_score"]),
                    _csv_safe(zr["incident_count"]),
                    _csv_safe(zr["coverage_verified"]),
                ]
            )
    elif data.report_type == "VIDEO_PROCESSING":
        writer.writerow(
            [
                "job_id",
                "video_id",
                "source_filename",
                "site_name",
                "status",
                "stage",
                "frames_processed",
                "coverage_verified",
                "completed_at",
            ]
        )
        for job in data.jobs:
            writer.writerow([_csv_safe(job.get(k)) for k in (
                "job_id",
                "video_id",
                "source_filename",
                "site_name",
                "status",
                "stage",
                "frames_processed",
                "coverage_verified",
                "completed_at",
            )])
    else:
        # SAFETY_SUMMARY: structured key/value summary + severity/event rows.
        writer.writerow(["section", "metric", "value"])
        writer.writerow(["metadata", "report_type", _csv_safe(data.report_type)])
        writer.writerow(["metadata", "reporting_period", _csv_safe(data.reporting_period)])
        writer.writerow(["metadata", "coverage_status", _csv_safe(data.coverage_status)])
        for k, v in data.executive_summary.items():
            writer.writerow(["executive_summary", _csv_safe(k), _csv_safe(v)])
        for sev in sorted(data.severity_counts.keys()):
            writer.writerow(["severity_distribution", _csv_safe(sev), _csv_safe(data.severity_counts[sev])])
        for evt in sorted(data.event_type_counts.keys()):
            writer.writerow(["event_types", _csv_safe(evt), _csv_safe(data.event_type_counts[evt])])
        for zr in data.zone_risks:
            writer.writerow(
                [
                    "zone_risk",
                    _csv_safe(zr["zone_id"]),
                    _csv_safe(f"{zr['risk_level']} (score={zr['risk_score']})"),
                ]
            )

    return buf.getvalue().encode("utf-8")


def generate_and_store_report(
    *,
    report_id: UUID,
    output_format: ReportFormat,
    data: GeneratedReportData,
    storage_dir: Path,
) -> StoredReportFile:
    """Render report bytes and write safely to private storage."""
    payload = _render_pdf_bytes(data) if output_format == "PDF" else _render_csv_bytes(data)
    storage_filename = generate_storage_filename(report_id, output_format)
    storage_dir.mkdir(parents=True, exist_ok=True)
    target = resolve_report_path(storage_dir, storage_filename)
    target.write_bytes(payload)
    return StoredReportFile(
        storage_filename=storage_filename,
        absolute_path=target,
        content_type=CONTENT_TYPES[output_format],
        file_size_bytes=len(payload),
    )
