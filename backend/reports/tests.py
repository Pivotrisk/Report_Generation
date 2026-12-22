from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Case, SurveyNote


class SurveyNoteModelTests(TestCase):
    def create_case(self, report_number="SR-001", insured="Insured A"):
        return Case.objects.create(
            name_of_insurer_company="Nepal Insurance Company Limited",
            lob=Case.LOB.PROPERTY,
            name_of_insured=insured,
            survey_date=date(2026, 12, 1),
            place_of_survey="Kathmandu",
            survey_report_number=report_number,
            type_of_policy="Assets",
            surveyed_by="Udaya Raj Adhikari",
        )

    def test_create_survey_note_for_case(self):
        case = self.create_case()
        note = SurveyNote.objects.create(
            case=case,
            note="Observed water damage in the storage area.",
            author_name="Udaya Raj Adhikari",
        )

        self.assertEqual(note.case_id, case.id)
        self.assertEqual(note.author_name, "Udaya Raj Adhikari")
        self.assertEqual(note.note, "Observed water damage in the storage area.")
        self.assertIsNotNone(note.created_at)
        self.assertIsNotNone(note.updated_at)
        self.assertIsNone(note.created_by)

    def test_note_can_record_authenticated_user(self):
        user = get_user_model().objects.create_user(
            username="surveyor1",
            password="testpass123",
        )
        case = self.create_case(report_number="SR-002")

        note = SurveyNote.objects.create(
            case=case,
            note="Meter reading verified.",
            author_name="Surveyor One",
            created_by=user,
        )

        self.assertEqual(note.created_by, user)
        self.assertEqual(note.author_name, "Surveyor One")

    def test_notes_are_retrieved_by_case(self):
        case_a = self.create_case(report_number="SR-A", insured="Case A")
        case_b = self.create_case(report_number="SR-B", insured="Case B")

        note_a1 = SurveyNote.objects.create(case=case_a, note="A note 1", author_name="Author A")
        note_a2 = SurveyNote.objects.create(case=case_a, note="A note 2", author_name="Author A")
        note_b1 = SurveyNote.objects.create(case=case_b, note="B note 1", author_name="Author B")

        case_a_notes = SurveyNote.objects.filter(case=case_a)
        case_b_notes = SurveyNote.objects.filter(case=case_b)

        self.assertEqual(list(case_a_notes), [note_a1, note_a2])
        self.assertEqual(list(case_b_notes), [note_b1])
        self.assertNotIn(note_b1, case_a_notes)
        self.assertNotIn(note_a1, case_b_notes)

    def test_notes_deleted_with_case(self):
        case = self.create_case(report_number="SR-DEL")
        SurveyNote.objects.create(case=case, note="Temporary note", author_name="Author")

        self.assertEqual(SurveyNote.objects.count(), 1)
        case.delete()
        self.assertEqual(SurveyNote.objects.count(), 0)

    def test_case_survey_notes_relation(self):
        case = self.create_case(report_number="SR-REL")
        note = SurveyNote.objects.create(case=case, note="Related note", author_name="Author")

        self.assertEqual(case.survey_notes.count(), 1)
        self.assertEqual(case.survey_notes.first(), note)
