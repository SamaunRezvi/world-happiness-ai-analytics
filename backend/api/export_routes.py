"""Export routes (Task C4): AI Assistant response -> PDF / Word download.

The dataset metadata block (row count, year range) is computed here from
the live database rather than trusted from the client, since it describes
the dataset itself, not anything session/UI-specific. The narrative,
chart image, caption, and applied filters, by contrast, only exist on the
client at export time (they're the current AI Assistant response and
filter-panel state), so those come from the request body.
"""

from __future__ import annotations

from flask import Blueprint, Response, current_app, request

from api.export import ExportPayload, build_docx, build_pdf
from data.loader import DEFAULT_TABLE_NAME, inspect_schema

bp = Blueprint("export", __name__, url_prefix="/api/export")


def _dataset_meta() -> dict:
    """Row count and year range for the export's "Dataset & Filters" section."""
    connection = current_app.config["DB_CONNECTION"].cursor()
    schema = inspect_schema(connection)
    year_min, year_max = connection.execute(f'SELECT MIN("Year"), MAX("Year") FROM {DEFAULT_TABLE_NAME}').fetchone()
    return {"row_count": schema.row_count, "year_min": int(year_min), "year_max": int(year_max)}


def _payload_from_request() -> ExportPayload:
    body = request.get_json(silent=True) or {}
    return ExportPayload(
        question=body.get("question", ""),
        narrative_markdown=body.get("narrative_markdown", ""),
        chart_image_base64=body.get("chart_image_base64"),
        chart_caption=body.get("chart_caption"),
        dataset_meta=_dataset_meta(),
        applied_filters=body.get("filters", {}),
    )


@bp.route("/pdf", methods=["POST"])
def export_pdf():
    """Export the current AI Assistant response as a PDF download."""
    payload = _payload_from_request()
    pdf_bytes = build_pdf(payload)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="happiness-report-analysis.pdf"'},
    )


@bp.route("/docx", methods=["POST"])
def export_docx():
    """Export the current AI Assistant response as a Word (.docx) download."""
    payload = _payload_from_request()
    docx_bytes = build_docx(payload)
    return Response(
        docx_bytes,
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": 'attachment; filename="happiness-report-analysis.docx"'},
    )
