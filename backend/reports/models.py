import os
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.text import get_valid_filename


class ValidatedSaveMixin:
    """Run model validation on normal save() so cross-case rules cannot be bypassed."""

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class Case(models.Model):
    """A survey case submitted from the frontend case-details form."""

    class LOB(models.TextChoices):
        PROPERTY = "Property", "Property"
        MARINE = "Marine", "Marine"
        MOTOR = "Motor", "Motor"
        ENGINEERING = "Engineering", "Engineering"

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    name_of_insurer_company = models.CharField(max_length=255)
    lob = models.CharField(max_length=32, choices=LOB.choices)
    name_of_insured = models.CharField(max_length=255)
    survey_date = models.DateField()
    place_of_survey = models.CharField(max_length=255)
    survey_report_number = models.CharField(max_length=100, unique=True)
    type_of_policy = models.CharField(max_length=100)
    surveyed_by = models.CharField(max_length=255)
    surveyed_by_other = models.CharField(max_length=255, blank=True, default="")

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SUBMITTED,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Survey Case"
        verbose_name_plural = "Survey Cases"

    def __str__(self):
        return f"{self.survey_report_number} - {self.name_of_insured}"

    @property
    def surveyor_name(self):
        if self.surveyed_by == "Others" and self.surveyed_by_other:
            return self.surveyed_by_other
        return self.surveyed_by


def case_document_upload_to(instance, filename):
    """Store uploads in a case-specific directory."""
    safe_name = get_valid_filename(os.path.basename(filename))
    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    return f"cases/{instance.case_id}/{instance.file_type}/{unique_name}"


def case_report_artifact_upload_to(instance, filename):
    """Store generated report artifacts in a case-specific directory."""
    safe_name = get_valid_filename(os.path.basename(filename))
    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    return f"cases/{instance.case_id}/reports/{unique_name}"


class CaseDocument(models.Model):
    """A file attached to a survey case (PDF document or damage photo)."""

    class FileType(models.TextChoices):
        DOCUMENT = "document", "Document (PDF)"
        PHOTO = "photo", "Photo"

    case = models.ForeignKey(
        Case,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    file = models.FileField(upload_to=case_document_upload_to)
    file_type = models.CharField(max_length=20, choices=FileType.choices)
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100, blank=True, default="")
    file_size = models.PositiveBigIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at", "id"]
        verbose_name = "Case Document"
        verbose_name_plural = "Case Documents"

    def __str__(self):
        return f"{self.case.survey_report_number} - {self.original_filename}"


class SurveyNote(models.Model):
    """Surveyor observation or additional note attached to a case."""

    case = models.ForeignKey(
        Case,
        on_delete=models.CASCADE,
        related_name="survey_notes",
    )
    note = models.TextField()
    author_name = models.CharField(max_length=255)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="survey_notes",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = "Survey Note"
        verbose_name_plural = "Survey Notes"

    def __str__(self):
        return f"{self.case.survey_report_number} - note by {self.author_name}"


class ExtractedFact(ValidatedSaveMixin, models.Model):
    """Structured fact extracted from a case document or survey note, with inline evidence."""

    case = models.ForeignKey(
        Case,
        on_delete=models.CASCADE,
        related_name="extracted_facts",
    )
    source_document = models.ForeignKey(
        CaseDocument,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="extracted_facts",
    )
    source_note = models.ForeignKey(
        SurveyNote,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="extracted_facts",
    )
    field_key = models.CharField(max_length=100)
    label = models.CharField(max_length=255, blank=True, default="")
    value = models.TextField()
    evidence_text = models.TextField(blank=True, default="")
    page_number = models.PositiveIntegerField(null=True, blank=True)
    confidence = models.DecimalField(
        max_digits=4,
        decimal_places=3,
        null=True,
        blank=True,
        help_text="Confidence score between 0 and 1.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["case", "field_key", "id"]
        verbose_name = "Extracted Fact"
        verbose_name_plural = "Extracted Facts"
        constraints = [
            # SET_NULL on source deletes can temporarily leave both sources null,
            # so the DB enforces at most one source; clean() enforces exactly one.
            models.CheckConstraint(
                condition=~models.Q(source_document__isnull=False, source_note__isnull=False),
                name="extracted_fact_has_at_most_one_primary_source",
            )
        ]

    def clean(self):
        super().clean()
        errors = {}

        has_document = self.source_document_id is not None
        has_note = self.source_note_id is not None
        if has_document == has_note:
            errors["__all__"] = "Exactly one primary source must be set: source_document or source_note."

        if self.source_document_id and self.case_id and self.source_document.case_id != self.case_id:
            errors["source_document"] = "Source document must belong to the same case."

        if self.source_note_id and self.case_id and self.source_note.case_id != self.case_id:
            errors["source_note"] = "Source note must belong to the same case."

        if self.confidence is not None and not (0 <= self.confidence <= 1):
            errors["confidence"] = "Confidence must be between 0 and 1."

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.case.survey_report_number} - {self.field_key}"


class ReportArtifact(models.Model):
    """Generated report output file for a case."""

    class Format(models.TextChoices):
        DOCX = "docx", "Word (DOCX)"
        MARKDOWN = "markdown", "Markdown"

    case = models.ForeignKey(
        Case,
        on_delete=models.CASCADE,
        related_name="report_artifacts",
    )
    file = models.FileField(upload_to=case_report_artifact_upload_to)
    format = models.CharField(max_length=20, choices=Format.choices)
    version = models.PositiveIntegerField(default=1)
    file_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100, blank=True, default="")
    file_size = models.PositiveBigIntegerField(null=True, blank=True)
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="generated_report_artifacts",
    )
    is_current = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["case", "-version", "-created_at"]
        verbose_name = "Report Artifact"
        verbose_name_plural = "Report Artifacts"
        constraints = [
            models.UniqueConstraint(
                fields=["case", "format"],
                condition=models.Q(is_current=True),
                name="unique_current_report_artifact_per_case_format",
            )
        ]

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.is_current and self.case_id and self.format:
                ReportArtifact.objects.filter(
                    case_id=self.case_id,
                    format=self.format,
                    is_current=True,
                ).exclude(pk=self.pk).update(is_current=False)
            self.full_clean()
            super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.case.survey_report_number} - {self.format} v{self.version}"


class ReviewRecord(ValidatedSaveMixin, models.Model):
    """Human review decision for a generated report artifact."""

    class Decision(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        CHANGES_REQUESTED = "changes_requested", "Changes Requested"
        REJECTED = "rejected", "Rejected"

    case = models.ForeignKey(
        Case,
        on_delete=models.CASCADE,
        related_name="review_records",
    )
    report_artifact = models.ForeignKey(
        ReportArtifact,
        on_delete=models.CASCADE,
        related_name="review_records",
    )
    reviewer_name = models.CharField(max_length=255)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="review_records",
    )
    decision = models.CharField(
        max_length=30,
        choices=Decision.choices,
        default=Decision.PENDING,
    )
    comments = models.TextField(blank=True, default="")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Review Record"
        verbose_name_plural = "Review Records"

    def clean(self):
        super().clean()
        if self.report_artifact_id and self.case_id and self.report_artifact.case_id != self.case_id:
            raise ValidationError({"report_artifact": "Report artifact must belong to the same case."})

    def save(self, *args, **kwargs):
        previous_reviewed_at = self.reviewed_at
        if self.decision == self.Decision.PENDING:
            self.reviewed_at = None
        elif self.reviewed_at is None:
            self.reviewed_at = timezone.now()

        if self.reviewed_at != previous_reviewed_at:
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"reviewed_at"}

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.case.survey_report_number} - {self.decision} by {self.reviewer_name}"


class CaseCorrection(ValidatedSaveMixin, models.Model):
    """Correction made to a case value, preserving original and corrected values."""

    case = models.ForeignKey(
        Case,
        on_delete=models.CASCADE,
        related_name="corrections",
    )
    extracted_fact = models.ForeignKey(
        ExtractedFact,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="corrections",
    )
    review_record = models.ForeignKey(
        ReviewRecord,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="corrections",
    )
    field_key = models.CharField(max_length=100)
    original_value = models.TextField(blank=True, default="")
    corrected_value = models.TextField()
    reason = models.TextField()
    corrected_by_name = models.CharField(max_length=255)
    corrected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="case_corrections",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Case Correction"
        verbose_name_plural = "Case Corrections"

    def clean(self):
        super().clean()
        errors = {}
        if self.extracted_fact_id and self.case_id and self.extracted_fact.case_id != self.case_id:
            errors["extracted_fact"] = "Extracted fact must belong to the same case."
        if self.review_record_id and self.case_id and self.review_record.case_id != self.case_id:
            errors["review_record"] = "Review record must belong to the same case."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.case.survey_report_number} - {self.field_key}"


class ReusableRule(ValidatedSaveMixin, models.Model):
    """Approved reusable rule scoped globally or to a specific policy line/type."""

    class Scope(models.TextChoices):
        GLOBAL = "global", "Global"
        POLICY_TYPE = "policy_type", "Policy Type"

    class RuleType(models.TextChoices):
        INSTRUCTION = "instruction", "Instruction"
        EXTRACTION = "extraction", "Extraction"
        VALIDATION = "validation", "Validation"
        FORMATTING = "formatting", "Formatting"
        CORRECTION = "correction", "Correction"

    name = models.CharField(max_length=255)
    rule_definition = models.JSONField(default=dict)
    rule_type = models.CharField(
        max_length=30,
        choices=RuleType.choices,
        default=RuleType.INSTRUCTION,
    )
    version = models.PositiveIntegerField(default=1)
    scope = models.CharField(
        max_length=20,
        choices=Scope.choices,
        default=Scope.GLOBAL,
    )
    policy_line = models.CharField(max_length=100, blank=True, default="")
    policy_type = models.CharField(max_length=100, blank=True, default="")
    is_active = models.BooleanField(default=True)
    approved_by_name = models.CharField(max_length=255, blank=True, default="")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_reusable_rules",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scope", "policy_line", "policy_type", "name", "-version"]
        verbose_name = "Reusable Rule"
        verbose_name_plural = "Reusable Rules"
        constraints = [
            models.UniqueConstraint(
                fields=["name", "version", "scope", "policy_line", "policy_type"],
                name="unique_reusable_rule_scope_version",
            )
        ]

    def clean(self):
        super().clean()
        errors = {}

        if not isinstance(self.rule_definition, dict):
            errors["rule_definition"] = "Rule definition must be a structured JSON object."

        if self.scope == self.Scope.GLOBAL and (self.policy_line or self.policy_type):
            errors["__all__"] = "Global rules must not specify a policy line or policy type."

        if self.scope == self.Scope.POLICY_TYPE and not (self.policy_line or self.policy_type):
            errors["__all__"] = "Policy-specific rules must specify a policy line or policy type."

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"[{self.scope}] {self.name} v{self.version}"


class ValidationIssue(ValidatedSaveMixin, models.Model):
    """Missing, inconsistent or questionable information on a case needing attention."""

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        ERROR = "error", "Error"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        RESOLVED = "resolved", "Resolved"
        IGNORED = "ignored", "Ignored"

    case = models.ForeignKey(
        Case,
        on_delete=models.CASCADE,
        related_name="validation_issues",
    )
    field_key = models.CharField(max_length=100, blank=True, default="")
    severity = models.CharField(
        max_length=20,
        choices=Severity.choices,
        default=Severity.WARNING,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
    )
    message = models.TextField()
    related_fact = models.ForeignKey(
        ExtractedFact,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="validation_issues",
    )
    resolution_note = models.TextField(blank=True, default="")
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_validation_issues",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["case", "status", "-created_at", "-id"]
        verbose_name = "Validation Issue"
        verbose_name_plural = "Validation Issues"

    def clean(self):
        super().clean()
        errors = {}
        if self.related_fact_id and self.case_id and self.related_fact.case_id != self.case_id:
            errors["related_fact"] = "Related fact must belong to the same case."
        if self.status == self.Status.OPEN and (self.resolution_note or self.resolved_by_id or self.resolved_at):
            errors["status"] = "Open issues must not have resolution details."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.case.survey_report_number} - {self.severity}: {self.message[:60]}"
