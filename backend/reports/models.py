import os
import uuid

from django.conf import settings
from django.db import models
from django.utils.text import get_valid_filename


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
