
from django.urls import path

from . import views

urlpatterns = [
    path("cases/", views.register_case, name="register_case"),
    path("cases/<int:case_id>/documents/", views.case_documents, name="case_documents"),
    path("cases/<int:case_id>/notes/", views.case_notes, name="case_notes"),
    path("cases/<int:case_id>/", views.case_detail, name="case_detail"),
]
