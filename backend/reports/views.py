import json

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .models import Case, CaseDocument, SurveyNote

MAX_DOCUMENT_SIZE = 10 * 1024 * 1024  # 10 MB per PDF
MAX_PHOTO_SIZE = 10 * 1024 * 1024  # 10 MB per photo
MAX_FILES_PER_REQUEST = 20

ALLOWED_DOCUMENT_CONTENT_TYPES = {"application/pdf"}
ALLOWED_PHOTO_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/webp",
    "image/bmp",
    "image/tiff",
}


@require_POST
def register_case(request):
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {"error": "Request body must contain valid JSON."},
            status=400,
        )

    if not isinstance(data, dict):
        return JsonResponse(
            {"error": "JSON body must be an object."},
            status=400,
        )

    allowed_fields = {
        "name_of_insurer_company",
        "lob",
        "name_of_insured",
        "survey_date",
        "place_of_survey",
        "survey_report_number",
        "type_of_policy",
        "surveyed_by",
        "surveyed_by_other",
    }

    case_data = {
        key: value
        for key, value in data.items()
        if key in allowed_fields
    }

    required_fields = allowed_fields - {"surveyed_by_other"}

    missing = [
        field for field in required_fields
        if not case_data.get(field)
    ]

    if missing:
        return JsonResponse(
            {"error": "Required fields are missing.", "fields": missing},
            status=400,
        )

    if case_data.get("surveyed_by") == "Others":
        if not case_data.get("surveyed_by_other"):
            return JsonResponse(
                {"error": "Please provide the other surveyor's name."},
                status=400,
            )
    else:
        case_data["surveyed_by_other"] = ""

    case = Case(**case_data)

    try:
        case.full_clean()

        with transaction.atomic():
            case.save()

    except ValidationError as exc:
        return JsonResponse(
            {"error": "Case details are invalid.", "details": exc.message_dict},
            status=400,
        )
    except IntegrityError:
        return JsonResponse(
            {"error": "Survey report number already exists."},
            status=409,
        )

    return JsonResponse(
        {
            "message": "Case registered successfully.",
            "case_id": case.id,
            "survey_report_number": case.survey_report_number,
            "status": case.status,
        },
        status=201,
    )


def _document_payload(document, request):
    return {
        "id": document.id,
        "case_id": document.case_id,
        "file_type": document.file_type,
        "original_filename": document.original_filename,
        "content_type": document.content_type,
        "file_size": document.file_size,
        "uploaded_at": document.uploaded_at.isoformat(),
        "url": request.build_absolute_uri(document.file.url),
    }


def _validate_upload(upload, file_type):
    if not upload.name:
        return "Uploaded file must have a filename."

    content_type = (upload.content_type or "").lower().strip()
    name = upload.name.lower()

    if file_type == CaseDocument.FileType.DOCUMENT:
        if upload.size > MAX_DOCUMENT_SIZE:
            return f"'{upload.name}' exceeds the 10 MB PDF limit."
        is_pdf = content_type in ALLOWED_DOCUMENT_CONTENT_TYPES or name.endswith(".pdf")
        if not is_pdf:
            return f"'{upload.name}' is not a valid PDF document."
        header = upload.read(5)
        upload.seek(0)
        if header and header != b"%PDF-":
            return f"'{upload.name}' does not appear to be a valid PDF file."
    else:
        if upload.size > MAX_PHOTO_SIZE:
            return f"'{upload.name}' exceeds the 10 MB photo limit."
        is_image = content_type.startswith("image/") or content_type in ALLOWED_PHOTO_CONTENT_TYPES
        if not is_image:
            return f"'{upload.name}' is not a valid image file."

    if upload.size == 0:
        return f"'{upload.name}' is empty."

    return None


@csrf_exempt
@require_http_methods(["GET", "POST"])
def case_documents(request, case_id):
    case = get_object_or_404(Case, pk=case_id)

    if request.method == "GET":
        documents = case.documents.all()
        return JsonResponse(
            {
                "case_id": case.id,
                "survey_report_number": case.survey_report_number,
                "documents": [_document_payload(doc, request) for doc in documents],
            },
            status=200,
        )

    document_files = request.FILES.getlist("documents")
    photo_files = request.FILES.getlist("photos")

    if not document_files and not photo_files:
        return JsonResponse(
            {
                "error": "No files were provided. Use 'documents' for PDFs and/or 'photos' for images."
            },
            status=400,
        )

    total_files = len(document_files) + len(photo_files)
    if total_files > MAX_FILES_PER_REQUEST:
        return JsonResponse(
            {
                "error": f"Too many files. A maximum of {MAX_FILES_PER_REQUEST} files can be uploaded per request."
            },
            status=400,
        )

    uploads = [(upload, CaseDocument.FileType.DOCUMENT) for upload in document_files]
    uploads += [(upload, CaseDocument.FileType.PHOTO) for upload in photo_files]

    errors = []
    for upload, file_type in uploads:
        error = _validate_upload(upload, file_type)
        if error:
            errors.append(error)

    if errors:
        return JsonResponse(
            {"error": "File validation failed.", "details": errors},
            status=400,
        )

    created = []
    try:
        with transaction.atomic():
            for upload, file_type in uploads:
                document = CaseDocument(
                    case=case,
                    file=upload,
                    file_type=file_type,
                    original_filename=upload.name,
                    content_type=(upload.content_type or "").lower().strip(),
                    file_size=upload.size,
                )
                document.full_clean()
                document.save()
                created.append(document)
    except ValidationError as exc:
        return JsonResponse(
            {"error": "File metadata is invalid.", "details": exc.message_dict},
            status=400,
        )

    return JsonResponse(
        {
            "message": "Files uploaded successfully.",
            "case_id": case.id,
            "survey_report_number": case.survey_report_number,
            "uploaded_count": len(created),
            "documents": [_document_payload(doc, request) for doc in created],
        },
        status=201,
    )


@require_POST
def case_notes(request, case_id):
    case = Case.objects.filter(pk=case_id).first()
    if case is None:
        return JsonResponse(
            {"error": f"Case with id {case_id} does not exist."},
            status=404,
        )

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {"error": "Request body must contain valid JSON."},
            status=400,
        )

    if not isinstance(data, dict):
        return JsonResponse(
            {"error": "JSON body must be an object."},
            status=400,
        )

    note = data.get("note")
    author_name = data.get("author_name")

    missing = [
        field for field, value in (("note", note), ("author_name", author_name))
        if not isinstance(value, str) or not value.strip()
    ]

    if missing:
        return JsonResponse(
            {"error": "Required fields are missing or empty.", "fields": missing},
            status=400,
        )

    survey_note = SurveyNote(
        case=case,
        note=note.strip(),
        author_name=author_name.strip(),
    )

    try:
        survey_note.full_clean()
        survey_note.save()
    except ValidationError as exc:
        return JsonResponse(
            {"error": "Survey note is invalid.", "details": exc.message_dict},
            status=400,
        )

    return JsonResponse(
        {
            "message": "Survey note saved successfully.",
            "note_id": survey_note.id,
            "case_id": case.id,
            "note": survey_note.note,
            "author_name": survey_note.author_name,
        },
        status=201,
    )


@require_GET
def case_detail(request, case_id):
    case = Case.objects.filter(pk=case_id).first()
    if case is None:
        return JsonResponse(
            {"error": f"Case with id {case_id} does not exist."},
            status=404,
        )

    return JsonResponse(
        {
            "case": {
                "id": case.id,
                "name_of_insurer_company": case.name_of_insurer_company,
                "lob": case.lob,
                "name_of_insured": case.name_of_insured,
                "survey_date": case.survey_date.isoformat(),
                "place_of_survey": case.place_of_survey,
                "survey_report_number": case.survey_report_number,
                "type_of_policy": case.type_of_policy,
                "surveyed_by": case.surveyed_by,
                "surveyed_by_other": case.surveyed_by_other,
                "surveyor_name": case.surveyor_name,
                "status": case.status,
                "created_at": case.created_at.isoformat(),
                "updated_at": case.updated_at.isoformat(),
            },
            "documents": [
                _document_payload(document, request)
                for document in case.documents.all()
            ],
            "survey_notes": [
                {
                    "id": note.id,
                    "note": note.note,
                    "author_name": note.author_name,
                    "created_at": note.created_at.isoformat(),
                    "updated_at": note.updated_at.isoformat(),
                }
                for note in case.survey_notes.all()
            ],
        },
        status=200,
    )
