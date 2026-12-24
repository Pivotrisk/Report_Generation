from django.contrib import admin

from .models import (
    Case,
    CaseCorrection,
    CaseDocument,
    ExtractedFact,
    ReportArtifact,
    ReusableRule,
    ReviewRecord,
    SurveyNote,
    ValidationIssue,
)


@admin.register(Case)
class CaseAdmin(admin.ModelAdmin):
    list_display = (
        "survey_report_number",
        "name_of_insured",
        "lob",
        "survey_date",
        "status",
        "created_at",
    )
    list_filter = ("lob", "status", "survey_date", "created_at")
    search_fields = (
        "survey_report_number",
        "name_of_insured",
        "name_of_insurer_company",
        "place_of_survey",
        "surveyed_by",
    )
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        (
            "Case Details",
            {
                "fields": (
                    "name_of_insurer_company",
                    "lob",
                    "name_of_insured",
                    "survey_date",
                    "place_of_survey",
                    "survey_report_number",
                    "type_of_policy",
                    "surveyed_by",
                    "surveyed_by_other",
                )
            },
        ),
        (
            "Workflow",
            {
                "fields": (
                    "status",
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )


@admin.register(CaseDocument)
class CaseDocumentAdmin(admin.ModelAdmin):
    list_display = ("id", "case", "file_type", "original_filename", "file_size", "uploaded_at")
    list_filter = ("file_type", "uploaded_at")
    search_fields = ("original_filename", "case__survey_report_number", "case__name_of_insured")
    readonly_fields = ("uploaded_at",)


@admin.register(SurveyNote)
class SurveyNoteAdmin(admin.ModelAdmin):
    list_display = ("id", "case", "author_name", "created_at")
    list_filter = ("created_at",)
    search_fields = (
        "author_name",
        "note",
        "case__survey_report_number",
        "case__name_of_insured",
    )
    readonly_fields = ("created_at", "updated_at")


@admin.register(ExtractedFact)
class ExtractedFactAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "case",
        "field_key",
        "label",
        "source_document",
        "source_note",
        "page_number",
        "confidence",
        "created_at",
    )
    list_filter = ("created_at", "page_number")
    search_fields = (
        "field_key",
        "label",
        "value",
        "evidence_text",
        "case__survey_report_number",
        "case__name_of_insured",
    )
    readonly_fields = ("created_at", "updated_at")


@admin.register(ReportArtifact)
class ReportArtifactAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "case",
        "format",
        "version",
        "is_current",
        "file_name",
        "file_size",
        "generated_by",
        "created_at",
    )
    list_filter = ("format", "is_current", "version", "created_at")
    search_fields = (
        "file_name",
        "case__survey_report_number",
        "case__name_of_insured",
    )
    readonly_fields = ("created_at", "updated_at")


@admin.register(ReviewRecord)
class ReviewRecordAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "case",
        "report_artifact",
        "reviewer_name",
        "reviewed_by",
        "decision",
        "reviewed_at",
        "created_at",
    )
    list_filter = ("decision", "reviewed_at", "created_at")
    search_fields = (
        "reviewer_name",
        "comments",
        "case__survey_report_number",
        "case__name_of_insured",
    )
    readonly_fields = ("created_at", "updated_at", "reviewed_at")


@admin.register(CaseCorrection)
class CaseCorrectionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "case",
        "field_key",
        "extracted_fact",
        "review_record",
        "corrected_by_name",
        "corrected_by",
        "created_at",
    )
    list_filter = ("created_at",)
    search_fields = (
        "field_key",
        "original_value",
        "corrected_value",
        "reason",
        "corrected_by_name",
        "case__survey_report_number",
        "case__name_of_insured",
    )
    readonly_fields = ("created_at", "updated_at")


@admin.register(ReusableRule)
class ReusableRuleAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "rule_type",
        "version",
        "scope",
        "policy_line",
        "policy_type",
        "is_active",
        "approved_by_name",
        "created_at",
    )
    list_filter = ("rule_type", "version", "scope", "is_active", "policy_line", "created_at")
    search_fields = ("name", "policy_line", "policy_type", "approved_by_name")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ValidationIssue)
class ValidationIssueAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "case",
        "field_key",
        "severity",
        "status",
        "related_fact",
        "resolved_by",
        "resolved_at",
        "created_at",
    )
    list_filter = ("severity", "status", "created_at")
    search_fields = (
        "field_key",
        "message",
        "resolution_note",
        "case__survey_report_number",
        "case__name_of_insured",
    )
    readonly_fields = ("created_at", "updated_at")
