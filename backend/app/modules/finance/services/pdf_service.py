"""
Finance Module — PDF Service
================================
On-demand PDF generation with R2 caching.

Strategy (handoff Section 6.2):
  - PDFs are generated ON DEMAND for the first download request.
  - After generation, the PDF is uploaded to R2 at the canonical key.
  - Subsequent requests: check R2 key exists → return pre-signed URL directly.
  - Cache invalidation: if the invoice is modified (late fee added, discount
    changed, payment recorded), invoice.invalidate_pdf_cache() deletes the R2
    object so the next request regenerates.

PDF generation pipeline:
  1. Fetch invoice with all items, student, class, school data
  2. Resolve Jinja2 HTML template (from InvoicePdfTemplate table or default)
  3. Render HTML with WeasyPrint → bytes
  4. Upload to R2
  5. Generate pre-signed URL (expires 1 hour)
  6. Return pre-signed URL

Template resolution priority:
  1. InvoicePdfTemplate where component_id = primary_component_id of invoice
  2. InvoicePdfTemplate where component_id IS NULL (school default)
  3. System fallback template (hardcoded minimal HTML in this module)

Jinja2 context variables available in templates:
  {{ school.name }}, {{ school.address }}, {{ school.logo_url }}
  {{ student.name }}, {{ student.roll_number }}, {{ student.class_name }}
  {{ invoice.invoice_number }}, {{ invoice.due_date }}, {{ invoice.total_amount }}
  {{ invoice.balance_due }}, {{ invoice.status }}
  {{ items }} — list of line items (component_name, base_amount, gst_amount, net_amount)
  {{ discounts }} — applied discounts
  {{ payment_history }} — list of payments

Three document types:
  - invoice  : invoice_number.pdf (pre-issuance)
  - receipt  : RCP/2025-26/000042.pdf (after payment)
  - voucher  : EXP/2025-26/000001.pdf (expense voucher)
"""

from __future__ import annotations

import io
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from jinja2 import Environment, BaseLoader, select_autoescape

from app.core.logging import get_logger
from app.infrastructure.storage_client import StorageClient
from app.modules.finance.constants import (
    r2_invoice_pdf_key,
    r2_receipt_pdf_key,
    r2_voucher_pdf_key,
)
from app.modules.finance.repositories import (
    InvoicePdfTemplateRepository,
    InvoiceRepository,
    PaymentRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

# Pre-signed URL TTL — 1 hour
_PRESIGNED_URL_TTL_SECONDS = 3600

# ---------------------------------------------------------------------------
# Minimal fallback HTML templates (used when no DB template is found)
# ---------------------------------------------------------------------------

_FALLBACK_INVOICE_HTML = """
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    body { font-family: Arial, sans-serif; margin: 40px; font-size: 13px; }
    h1   { font-size: 20px; }
    .school-header { text-align: center; margin-bottom: 20px; border-bottom: 2px solid #333; padding-bottom: 10px; }
    .meta          { display: flex; justify-content: space-between; margin-bottom: 20px; }
    table          { width: 100%; border-collapse: collapse; }
    th, td         { border: 1px solid #ccc; padding: 8px 12px; text-align: left; }
    th             { background: #f0f0f0; }
    .total-row     { font-weight: bold; }
    .footer        { margin-top: 40px; font-size: 11px; color: #666; }
  </style>
</head>
<body>
  <div class="school-header">
    <h1>{{ school.name }}</h1>
    <p>{{ school.address }}</p>
  </div>

  <h2 style="text-align:center;">FEE INVOICE</h2>

  <div class="meta">
    <div>
      <strong>Student:</strong> {{ student.name }}<br>
      <strong>Class:</strong> {{ student.class_name }}<br>
      <strong>Roll No:</strong> {{ student.roll_number }}
    </div>
    <div style="text-align:right;">
      <strong>Invoice No:</strong> {{ invoice.invoice_number }}<br>
      <strong>Due Date:</strong> {{ invoice.due_date }}<br>
      <strong>Status:</strong> {{ invoice.status | upper }}
    </div>
  </div>

  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Particulars</th>
        <th>Base Amount (₹)</th>
        <th>GST (₹)</th>
        <th>Discount (₹)</th>
        <th>Net Amount (₹)</th>
      </tr>
    </thead>
    <tbody>
      {% for item in items %}
      <tr>
        <td>{{ loop.index }}</td>
        <td>{{ item.component_name }}</td>
        <td>{{ item.base_amount }}</td>
        <td>{{ item.gst_amount }}</td>
        <td>{{ item.discount_amount }}</td>
        <td>{{ item.net_amount }}</td>
      </tr>
      {% endfor %}
    </tbody>
    <tfoot>
      <tr class="total-row">
        <td colspan="5">Total Amount</td>
        <td>₹ {{ invoice.total_amount }}</td>
      </tr>
      <tr>
        <td colspan="5">Amount Paid</td>
        <td>₹ {{ invoice.amount_paid }}</td>
      </tr>
      <tr class="total-row">
        <td colspan="5">Balance Due</td>
        <td>₹ {{ invoice.balance_due }}</td>
      </tr>
    </tfoot>
  </table>

  {% if discounts %}
  <p style="margin-top:10px; font-size:11px; color:#555;">
    <em>Discounts applied: {% for d in discounts %}{{ d.discount_name }} (₹{{ d.amount_applied }}){% if not loop.last %}, {% endif %}{% endfor %}</em>
  </p>
  {% endif %}

  <div class="footer">
    <p>This is a computer-generated document. No signature required.</p>
    <p>Generated by AcadionAI School Management System.</p>
  </div>
</body>
</html>
"""

_FALLBACK_RECEIPT_HTML = """
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    body  { font-family: Arial, sans-serif; margin: 40px; font-size: 13px; }
    h1    { font-size: 20px; }
    .header { text-align: center; border-bottom: 2px solid #333; padding-bottom: 10px; margin-bottom: 20px; }
    .grid   { display: flex; justify-content: space-between; margin-bottom: 20px; }
    .stamp  { border: 3px solid green; color: green; font-weight: bold;
               padding: 10px 20px; display: inline-block; transform: rotate(-10deg);
               font-size: 20px; margin-top: 20px; }
  </style>
</head>
<body>
  <div class="header">
    <h1>{{ school.name }}</h1>
    <h2>FEE RECEIPT</h2>
  </div>

  <div class="grid">
    <div>
      <strong>Receipt No:</strong> {{ payment.receipt_number }}<br>
      <strong>Date:</strong> {{ payment.payment_date }}<br>
      <strong>Mode:</strong> {{ payment.channel | replace('_', ' ') | upper }}
      {% if payment.reference_number %}<br><strong>Ref:</strong> {{ payment.reference_number }}{% endif %}
    </div>
    <div style="text-align:right;">
      <strong>Student:</strong> {{ student.name }}<br>
      <strong>Class:</strong> {{ student.class_name }}<br>
      <strong>Invoice:</strong> {{ invoice.invoice_number }}
    </div>
  </div>

  <p style="font-size: 16px;">
    Received with thanks <strong>₹ {{ payment.amount }}</strong>
    from <strong>{{ student.name }}</strong>
    towards school fees.
  </p>

  <div style="text-align: center;">
    <span class="stamp">PAID</span>
  </div>

  <p style="margin-top: 40px; font-size: 11px; color: #666;">
    Computer-generated receipt. No signature required. AcadionAI.
  </p>
</body>
</html>
"""

_FALLBACK_VOUCHER_HTML = """
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    body  { font-family: Arial, sans-serif; margin: 40px; font-size: 13px; }
    .header { text-align: center; border-bottom: 2px solid #333; padding-bottom: 10px; margin-bottom: 20px; }
    table { width: 100%; border-collapse: collapse; margin: 20px 0; }
    td    { padding: 8px 12px; border-bottom: 1px solid #eee; }
    .label { font-weight: bold; width: 35%; }
    .sig-row { margin-top: 60px; display: flex; justify-content: space-between; }
    .sig-box  { text-align: center; border-top: 1px solid #333; padding-top: 8px; width: 200px; }
    .status-approved { color: green; font-weight: bold; }
    .status-pending  { color: orange; font-weight: bold; }
    .status-rejected { color: red; font-weight: bold; }
  </style>
</head>
<body>
  <div class="header">
    <h1>{{ school.name }}</h1>
    <h2>EXPENSE VOUCHER</h2>
  </div>

  <table>
    <tr><td class="label">Voucher No</td><td>{{ voucher.voucher_number }}</td></tr>
    <tr><td class="label">Date</td><td>{{ voucher.payment_date }}</td></tr>
    <tr><td class="label">Category</td><td>{{ voucher.category_name }}</td></tr>
    <tr><td class="label">Title</td><td>{{ voucher.title }}</td></tr>
    <tr><td class="label">Description</td><td>{{ voucher.description or '—' }}</td></tr>
    <tr><td class="label">Payee</td><td>{{ voucher.payee_name or '—' }}</td></tr>
    <tr><td class="label">Payment Mode</td><td>{{ voucher.payment_method | upper }}</td></tr>
    {% if voucher.reference_number %}
    <tr><td class="label">Reference No</td><td>{{ voucher.reference_number }}</td></tr>
    {% endif %}
    <tr><td class="label">Amount</td><td><strong>₹ {{ voucher.amount }}</strong></td></tr>
    <tr>
      <td class="label">Approval Status</td>
      <td class="status-{{ voucher.status }}">{{ voucher.status | upper }}</td>
    </tr>
    {% if voucher.approval_notes %}
    <tr><td class="label">Approval Notes</td><td>{{ voucher.approval_notes }}</td></tr>
    {% endif %}
  </table>

  <div class="sig-row">
    <div class="sig-box">Prepared By (Accountant)</div>
    <div class="sig-box">Approved By (Principal)</div>
  </div>

  <p style="margin-top: 30px; font-size: 11px; color: #666;">
    Computer-generated voucher. AcadionAI School Management System.
  </p>
</body>
</html>
"""


class PDFService:
    """
    Generates and caches PDF documents for invoices, receipts, and vouchers.

    All PDF generation uses WeasyPrint (Python, server-side) with Jinja2
    HTML templates. No browser dependency.

    R2 is used as a content-addressable cache — the canonical key for
    each document never changes. Cache invalidation deletes the key.
    """

    def __init__(
        self,
        session: "AsyncSession",
        storage: StorageClient,
    ) -> None:
        self.session = session
        self.storage = storage
        self.invoice_repo = InvoiceRepository(session)
        self.payment_repo = PaymentRepository(session)
        self.pdf_template_repo = InvoicePdfTemplateRepository(session)
        self._jinja_env = Environment(
            loader=BaseLoader(),
            autoescape=select_autoescape(["html"]),
        )

    # =========================================================================
    # Invoice PDF
    # =========================================================================

    async def get_invoice_pdf_url(
        self,
        invoice_id: int,
        school_id: int,
        academic_year_label: str,
    ) -> str:
        """
        Return a pre-signed R2 URL for an invoice PDF.
        Generates and uploads on first call; serves from R2 on subsequent calls.

        Args:
            invoice_id: The invoice.
            school_id: Tenant isolation.
            academic_year_label: e.g. '2025-26' — used in the R2 key path.

        Returns:
            Pre-signed URL valid for 1 hour.
        """
        invoice = await self.invoice_repo.get_with_items(invoice_id, school_id)
        if invoice is None:
            from app.core.exceptions import ResourceNotFoundError
            raise ResourceNotFoundError("Invoice", str(invoice_id))

        r2_key = r2_invoice_pdf_key(
            school_id=school_id,
            year_label=academic_year_label,
            term_id=invoice.fee_term_id,
            invoice_number=invoice.invoice_number.replace("/", "_"),
        )

        # Cache hit — return existing pre-signed URL
        if await self.storage.object_exists(r2_key):
            return await self.storage.generate_presigned_url(
                r2_key, expires_in=_PRESIGNED_URL_TTL_SECONDS
            )

        # Cache miss — generate and upload
        pdf_bytes = await self._generate_invoice_pdf(invoice, school_id)
        await self.storage.upload_file(
            key=r2_key,
            content=pdf_bytes,
            content_type="application/pdf",
            school_id=school_id,
        )

        # Store key on invoice record for future invalidation
        await self.invoice_repo.update_pdf_r2_key(
            invoice_id=invoice_id,
            school_id=school_id,
            r2_key=r2_key,
        )
        await self.session.commit()

        logger.info(
            "Generated and cached invoice PDF invoice_id=%s r2_key='%s'",
            invoice_id, r2_key,
        )
        return await self.storage.generate_presigned_url(
            r2_key, expires_in=_PRESIGNED_URL_TTL_SECONDS
        )

    # =========================================================================
    # Receipt PDF
    # =========================================================================

    async def get_receipt_pdf_url(
        self,
        payment_id: int,
        school_id: int,
        academic_year_label: str,
    ) -> str:
        """
        Return a pre-signed R2 URL for a payment receipt PDF.
        Only payments with a receipt_number (cash_at_school) produce receipts.
        """
        payment = await self.payment_repo.get_with_allocations(payment_id, school_id)
        if payment is None:
            from app.core.exceptions import ResourceNotFoundError
            raise ResourceNotFoundError("Payment", str(payment_id))

        if not payment.receipt_number:
            raise ValueError(
                f"Payment {payment_id} has no receipt_number. "
                f"Only cash_at_school payments generate printed receipts."
            )

        r2_key = r2_receipt_pdf_key(
            school_id=school_id,
            year_label=academic_year_label,
            receipt_number=payment.receipt_number.replace("/", "_"),
        )

        if await self.storage.object_exists(r2_key):
            return await self.storage.generate_presigned_url(
                r2_key, expires_in=_PRESIGNED_URL_TTL_SECONDS
            )

        pdf_bytes = await self._generate_receipt_pdf(payment, school_id)
        await self.storage.upload_file(
            key=r2_key,
            content=pdf_bytes,
            content_type="application/pdf",
            school_id=school_id,
        )

        logger.info(
            "Generated and cached receipt PDF payment_id=%s r2_key='%s'",
            payment_id, r2_key,
        )
        return await self.storage.generate_presigned_url(
            r2_key, expires_in=_PRESIGNED_URL_TTL_SECONDS
        )

    # =========================================================================
    # Voucher PDF
    # =========================================================================

    async def get_voucher_pdf_url(
        self,
        voucher_id: int,
        school_id: int,
        academic_year_label: str,
    ) -> str:
        """
        Return a pre-signed R2 URL for an expense voucher PDF.
        Voucher PDFs are ALWAYS regenerated (never cached) because the
        approval status changes post-creation and must be reflected.
        """
        from app.modules.finance.repositories import ExpenseVoucherRepository

        voucher_repo = ExpenseVoucherRepository(self.session)
        voucher = await voucher_repo.get_voucher(voucher_id, school_id)
        if voucher is None:
            from app.core.exceptions import ResourceNotFoundError
            raise ResourceNotFoundError("ExpenseVoucher", str(voucher_id))

        r2_key = r2_voucher_pdf_key(
            school_id=school_id,
            year_label=academic_year_label,
            voucher_number=voucher.voucher_number.replace("/", "_"),
        )

        # Vouchers regenerated on every request (approval status may change)
        # Delete old cached version if it exists
        if await self.storage.object_exists(r2_key):
            await self.storage.delete_file(r2_key, school_id=school_id)

        school_data = await self._fetch_school(school_id)
        pdf_bytes = await self._render_pdf(
            html_template=_FALLBACK_VOUCHER_HTML,
            context={
                "school": school_data,
                "voucher": {
                    "voucher_number": voucher.voucher_number,
                    "payment_date": str(voucher.payment_date),
                    "category_name": getattr(voucher.category, "name", "—"),
                    "title": voucher.title,
                    "description": voucher.description,
                    "payee_name": voucher.payee_name,
                    "payment_method": voucher.payment_method,
                    "reference_number": voucher.reference_number,
                    "amount": str(voucher.amount),
                    "status": voucher.status,
                    "approval_notes": voucher.approval_notes,
                },
            },
        )

        await self.storage.upload_file(
            key=r2_key,
            content=pdf_bytes,
            content_type="application/pdf",
            school_id=school_id,
        )

        return await self.storage.generate_presigned_url(
            r2_key, expires_in=_PRESIGNED_URL_TTL_SECONDS
        )

    # =========================================================================
    # Bulk Invoice PDF (ZIP download)
    # =========================================================================

    async def bulk_generate_invoice_pdfs(
        self,
        invoice_ids: list[int],
        school_id: int,
        academic_year_label: str,
    ) -> bytes:
        """
        Generate PDFs for multiple invoices and return a ZIP archive.
        Used by 'Print All Receipts for Class' feature.
        Each PDF is also uploaded to R2 for caching.

        Returns:
            ZIP bytes containing all PDFs.
        """
        import zipfile

        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for invoice_id in invoice_ids:
                try:
                    invoice = await self.invoice_repo.get_with_items(
                        invoice_id, school_id
                    )
                    if invoice is None:
                        continue

                    r2_key = r2_invoice_pdf_key(
                        school_id=school_id,
                        year_label=academic_year_label,
                        term_id=invoice.fee_term_id,
                        invoice_number=invoice.invoice_number.replace("/", "_"),
                    )

                    # Re-use cached version if available
                    if await self.storage.object_exists(r2_key):
                        pdf_bytes = await self.storage.download_file(
                            r2_key, school_id=school_id
                        )
                    else:
                        pdf_bytes = await self._generate_invoice_pdf(
                            invoice, school_id
                        )
                        await self.storage.upload_file(
                            key=r2_key,
                            content=pdf_bytes,
                            content_type="application/pdf",
                            school_id=school_id,
                        )

                    filename = f"{invoice.invoice_number.replace('/', '_')}.pdf"
                    zf.writestr(filename, pdf_bytes)

                except Exception as exc:
                    logger.error(
                        "Bulk PDF: failed for invoice_id=%s: %s", invoice_id, exc
                    )
                    continue

        return zip_buffer.getvalue()

    # =========================================================================
    # Private — generation helpers
    # =========================================================================

    async def _generate_invoice_pdf(
        self,
        invoice: Any,
        school_id: int,
    ) -> bytes:
        """Build context and render invoice PDF."""
        school_data = await self._fetch_school(school_id)
        student_data = await self._fetch_student(invoice.student_id)

        # Resolve HTML template
        html_template = await self._resolve_html_template(
            school_id=school_id,
            template_type="invoice",
        )

        # Applied discounts
        discounts = [
            {
                "discount_name": d.discount_name,
                "amount_applied": str(d.amount_applied),
            }
            for d in getattr(invoice, "applied_discounts", [])
        ]

        context = {
            "school": school_data,
            "student": student_data,
            "invoice": {
                "invoice_number": invoice.invoice_number,
                "due_date": str(invoice.due_date),
                "status": invoice.status,
                "total_amount": str(invoice.total_amount),
                "amount_paid": str(invoice.amount_paid),
                "balance_due": str(invoice.balance_due),
            },
            "items": [
                {
                    "component_name": item.component_name,
                    "base_amount": str(item.base_amount),
                    "gst_amount": str(item.gst_amount),
                    "discount_amount": str(item.discount_amount),
                    "net_amount": str(item.net_amount),
                }
                for item in sorted(
                    getattr(invoice, "invoice_items", []),
                    key=lambda x: x.display_order or 0,
                )
            ],
            "discounts": discounts,
        }

        return await self._render_pdf(html_template, context)

    async def _generate_receipt_pdf(
        self,
        payment: Any,
        school_id: int,
    ) -> bytes:
        """Build context and render receipt PDF."""
        school_data = await self._fetch_school(school_id)

        # Get invoice details via allocations
        invoice = None
        for alloc in getattr(payment, "allocations", []):
            invoice = await self.invoice_repo.get_invoice(
                alloc.invoice_id, school_id
            )
            break

        student_data = (
            await self._fetch_student(payment.student_id)
            if payment.student_id
            else {}
        )

        html_template = await self._resolve_html_template(
            school_id=school_id,
            template_type="receipt",
        )

        context = {
            "school": school_data,
            "student": student_data,
            "invoice": {
                "invoice_number": getattr(invoice, "invoice_number", "—"),
            },
            "payment": {
                "receipt_number": payment.receipt_number,
                "payment_date": str(payment.payment_date),
                "channel": payment.channel,
                "reference_number": payment.reference_number,
                "amount": str(payment.amount),
            },
        }

        return await self._render_pdf(html_template, context)

    async def _render_pdf(
        self,
        html_template: str,
        context: dict,
    ) -> bytes:
        """
        Render a Jinja2 HTML template with context and convert to PDF bytes.

        Uses WeasyPrint for PDF generation. WeasyPrint handles CSS,
        page breaks, fonts, and tables correctly for print layout.

        Raises:
            RuntimeError: If WeasyPrint is not installed or PDF generation fails.
        """
        try:
            from weasyprint import HTML as WeasyHTML
        except ImportError as e:
            raise RuntimeError(
                "WeasyPrint is not installed. Add it to requirements.txt: "
                "weasyprint>=60.0"
            ) from e

        template = self._jinja_env.from_string(html_template)
        rendered_html = template.render(**context)

        pdf_bytes = WeasyHTML(string=rendered_html).write_pdf()
        return pdf_bytes

    async def _resolve_html_template(
        self,
        school_id: int,
        template_type: str,
        component_id: int | None = None,
    ) -> str:
        """
        Template resolution priority:
          1. InvoicePdfTemplate with component_id = component_id (component-specific)
          2. InvoicePdfTemplate with component_id IS NULL (school default)
          3. System fallback (hardcoded _FALLBACK_* constants)
        """
        if component_id:
            specific = await self.pdf_template_repo.get_for_component(
                school_id=school_id,
                component_id=component_id,
                template_type=template_type,
            )
            if specific and specific.html_content:
                return specific.html_content

        school_default = await self.pdf_template_repo.get_school_default(
            school_id=school_id,
            template_type=template_type,
        )
        if school_default and school_default.html_content:
            return school_default.html_content

        # System fallback
        fallbacks = {
            "invoice": _FALLBACK_INVOICE_HTML,
            "receipt": _FALLBACK_RECEIPT_HTML,
            "voucher": _FALLBACK_VOUCHER_HTML,
        }
        return fallbacks.get(template_type, _FALLBACK_INVOICE_HTML)

    async def _fetch_school(self, school_id: int) -> dict:
        """Fetch minimal school data for PDF context."""
        from sqlalchemy import text as sa_text

        stmt = sa_text(
            "SELECT name, address, logo_r2_key FROM schools WHERE school_id = :sid"
        )
        result = await self.session.execute(stmt, {"sid": school_id})
        row = result.one_or_none()
        if row is None:
            return {"name": "—", "address": "—", "logo_url": None}
        return {
            "name": row.name,
            "address": row.address or "—",
            "logo_url": row.logo_r2_key,
        }

    async def _fetch_student(self, student_id: int) -> dict:
        """Fetch minimal student data for PDF context."""
        from sqlalchemy import text as sa_text

        stmt = sa_text(
            """
            SELECT
                CONCAT(p.first_name, ' ', p.last_name) AS name,
                s.roll_number,
                CONCAT('Grade ', c.grade_level, ' - ', c.section) AS class_name
            FROM students s
            JOIN profiles p ON p.user_id = s.user_id
            LEFT JOIN classes c ON c.class_id = s.current_class_id
            WHERE s.student_id = :sid
            """
        )
        result = await self.session.execute(stmt, {"sid": student_id})
        row = result.one_or_none()
        if row is None:
            return {"name": "—", "roll_number": "—", "class_name": "—"}
        return {
            "name": row.name,
            "roll_number": row.roll_number or "—",
            "class_name": row.class_name or "—",
        }