from django.contrib import admin

from .models import Case, CaseDocument, SurveyNote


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