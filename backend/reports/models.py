from django.db import models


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
