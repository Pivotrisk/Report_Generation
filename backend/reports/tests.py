import shutil
import tempfile
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Case, CaseCorrection, CaseDocument, ExtractedFact, ReportArtifact, ReusableRule, ReviewRecord, SurveyNote, ValidationIssue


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


class ExtractedFactModelTests(TestCase):
    def create_case(self, report_number="EF-001", insured="Insured A"):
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

    def create_document(self, case, name="doc.pdf"):
        return CaseDocument.objects.create(
            case=case,
            file=SimpleUploadedFile(name, b"%PDF-1.4 test", content_type="application/pdf"),
            file_type=CaseDocument.FileType.DOCUMENT,
            original_filename=name,
            content_type="application/pdf",
            file_size=13,
        )

    def create_note(self, case, text="Site note"):
        return SurveyNote.objects.create(case=case, note=text, author_name="Surveyor")

    def test_create_fact_from_document_source(self):
        case = self.create_case()
        doc = self.create_document(case)
        fact = ExtractedFact(
            case=case,
            source_document=doc,
            field_key="insured_name",
            label="Insured Name",
            value="ABC Pvt. Ltd.",
            evidence_text="Name of Insured: ABC Pvt. Ltd.",
            page_number=1,
            confidence=Decimal("0.950"),
        )
        fact.full_clean()
        fact.save()

        self.assertEqual(fact.case_id, case.id)
        self.assertEqual(fact.source_document_id, doc.id)
        self.assertIsNone(fact.source_note_id)
        self.assertEqual(fact.value, "ABC Pvt. Ltd.")
        self.assertEqual(fact.page_number, 1)
        self.assertEqual(fact.confidence, Decimal("0.950"))

    def test_create_fact_from_note_source(self):
        case = self.create_case(report_number="EF-002")
        note = self.create_note(case)
        fact = ExtractedFact(
            case=case,
            source_note=note,
            field_key="damage_observation",
            label="Damage Observation",
            value="Water damage observed in storage area.",
            evidence_text="Observed water damage in the storage area.",
        )
        fact.full_clean()
        fact.save()

        self.assertEqual(fact.source_note_id, note.id)
        self.assertIsNone(fact.source_document_id)

    def test_fact_requires_exactly_one_source(self):
        case = self.create_case(report_number="EF-003")
        doc = self.create_document(case)
        note = self.create_note(case)

        with_both = ExtractedFact(
            case=case,
            source_document=doc,
            source_note=note,
            field_key="x",
            value="y",
        )
        with self.assertRaises(ValidationError):
            with_both.full_clean()

        with_none = ExtractedFact(case=case, field_key="x", value="y")
        with self.assertRaises(ValidationError):
            with_none.full_clean()

    def test_db_constraint_rejects_both_sources(self):
        case = self.create_case(report_number="EF-004")
        doc = self.create_document(case)
        note = self.create_note(case)

        with self.assertRaises(ValidationError):
            ExtractedFact.objects.create(
                case=case,
                source_document=doc,
                source_note=note,
                field_key="x",
                value="y",
            )
        # bulk_create bypasses save()/full_clean(), so the DB constraint still protects data.
        with self.assertRaises(IntegrityError):
            ExtractedFact.objects.bulk_create([
                ExtractedFact(
                    case=case,
                    source_document=doc,
                    source_note=note,
                    field_key="x",
                    value="y",
                )
            ])

    def test_source_must_belong_to_same_case(self):
        case_a = self.create_case(report_number="EF-A")
        case_b = self.create_case(report_number="EF-B")
        doc_b = self.create_document(case_b, name="b.pdf")
        note_b = self.create_note(case_b, text="note b")

        with self.assertRaises(ValidationError):
            ExtractedFact.objects.create(
                case=case_a, source_document=doc_b, field_key="k", value="v",
            )

        with self.assertRaises(ValidationError):
            ExtractedFact.objects.create(
                case=case_a, source_note=note_b, field_key="k", value="v",
            )

    def test_confidence_must_be_between_zero_and_one(self):
        case = self.create_case(report_number="EF-005")
        doc = self.create_document(case)

        fact = ExtractedFact(
            case=case,
            source_document=doc,
            field_key="k",
            value="v",
            confidence=Decimal("1.500"),
        )
        with self.assertRaises(ValidationError):
            fact.full_clean()

    def test_facts_are_isolated_by_case(self):
        case_a = self.create_case(report_number="EF-ISO-A")
        case_b = self.create_case(report_number="EF-ISO-B")
        doc_a = self.create_document(case_a, name="a.pdf")
        doc_b = self.create_document(case_b, name="b.pdf")

        fact_a = ExtractedFact.objects.create(case=case_a, source_document=doc_a, field_key="name", value="A")
        fact_b = ExtractedFact.objects.create(case=case_b, source_document=doc_b, field_key="name", value="B")

        self.assertEqual(list(ExtractedFact.objects.filter(case=case_a)), [fact_a])
        self.assertEqual(list(ExtractedFact.objects.filter(case=case_b)), [fact_b])
        self.assertNotIn(fact_b, case_a.extracted_facts.all())

    def test_facts_deleted_with_case(self):
        case = self.create_case(report_number="EF-DEL")
        doc = self.create_document(case)
        ExtractedFact.objects.create(case=case, source_document=doc, field_key="k", value="v")
        self.assertEqual(ExtractedFact.objects.count(), 1)
        case.delete()
        self.assertEqual(ExtractedFact.objects.count(), 0)


class ReportArtifactModelTests(TestCase):
    def create_case(self, report_number="RA-001", insured="Insured A"):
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

    def test_create_report_artifact(self):
        case = self.create_case()
        artifact = ReportArtifact.objects.create(
            case=case,
            file=SimpleUploadedFile("report.docx", b"docx-content", content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
            format=ReportArtifact.Format.DOCX,
            version=1,
            file_name="report.docx",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            file_size=12,
        )

        self.assertEqual(artifact.case_id, case.id)
        self.assertEqual(artifact.format, ReportArtifact.Format.DOCX)
        self.assertEqual(artifact.version, 1)
        self.assertEqual(artifact.file_name, "report.docx")
        self.assertIsNotNone(artifact.created_at)
        self.assertTrue(artifact.file.name.startswith(f"cases/{case.id}/reports/"))

    def test_artifacts_are_isolated_by_case(self):
        case_a = self.create_case(report_number="RA-A")
        case_b = self.create_case(report_number="RA-B")
        a = ReportArtifact.objects.create(
            case=case_a,
            file=SimpleUploadedFile("a.md", b"# A", content_type="text/markdown"),
            format=ReportArtifact.Format.MARKDOWN,
            version=1,
            file_name="a.md",
        )
        b = ReportArtifact.objects.create(
            case=case_b,
            file=SimpleUploadedFile("b.md", b"# B", content_type="text/markdown"),
            format=ReportArtifact.Format.MARKDOWN,
            version=1,
            file_name="b.md",
        )

        self.assertEqual(list(ReportArtifact.objects.filter(case=case_a)), [a])
        self.assertNotIn(b, case_a.report_artifacts.all())

    def test_artifacts_deleted_with_case(self):
        case = self.create_case(report_number="RA-DEL")
        ReportArtifact.objects.create(
            case=case,
            file=SimpleUploadedFile("r.md", b"hi", content_type="text/markdown"),
            format=ReportArtifact.Format.MARKDOWN,
            version=1,
            file_name="r.md",
        )
        self.assertEqual(ReportArtifact.objects.count(), 1)
        case.delete()
        self.assertEqual(ReportArtifact.objects.count(), 0)

    def test_can_store_multiple_versions_and_formats(self):
        case = self.create_case(report_number="RA-VER")
        ReportArtifact.objects.create(
            case=case,
            file=SimpleUploadedFile("r1.md", b"v1", content_type="text/markdown"),
            format=ReportArtifact.Format.MARKDOWN,
            version=1,
            file_name="r1.md",
        )
        ReportArtifact.objects.create(
            case=case,
            file=SimpleUploadedFile("r2.docx", b"v2", content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
            format=ReportArtifact.Format.DOCX,
            version=2,
            file_name="r2.docx",
        )
        self.assertEqual(case.report_artifacts.count(), 2)

    def test_is_current_enforced_per_case_and_format(self):
        case = self.create_case(report_number="RA-CUR")
        v1 = ReportArtifact.objects.create(
            case=case,
            file=SimpleUploadedFile("r1.docx", b"v1", content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
            format=ReportArtifact.Format.DOCX,
            version=1,
            file_name="r1.docx",
        )
        self.assertTrue(v1.is_current)

        md = ReportArtifact.objects.create(
            case=case,
            file=SimpleUploadedFile("r1.md", b"v1", content_type="text/markdown"),
            format=ReportArtifact.Format.MARKDOWN,
            version=1,
            file_name="r1.md",
        )
        self.assertTrue(md.is_current)

        v2 = ReportArtifact.objects.create(
            case=case,
            file=SimpleUploadedFile("r2.docx", b"v2", content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
            format=ReportArtifact.Format.DOCX,
            version=2,
            file_name="r2.docx",
        )
        v1.refresh_from_db()
        md.refresh_from_db()
        self.assertFalse(v1.is_current)
        self.assertTrue(md.is_current)
        self.assertTrue(v2.is_current)

        with self.assertRaises(IntegrityError):
            ReportArtifact.objects.filter(pk=v1.pk).update(is_current=True)


class ReviewRecordModelTests(TestCase):
    def create_case(self, report_number="RR-001", insured="Insured A"):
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

    def create_artifact(self, case, name="report.md"):
        return ReportArtifact.objects.create(
            case=case,
            file=SimpleUploadedFile(name, b"content", content_type="text/markdown"),
            format=ReportArtifact.Format.MARKDOWN,
            version=1,
            file_name=name,
        )

    def test_create_review_record(self):
        case = self.create_case()
        artifact = self.create_artifact(case)
        review = ReviewRecord.objects.create(
            case=case,
            report_artifact=artifact,
            reviewer_name="Reviewer One",
            decision=ReviewRecord.Decision.APPROVED,
            comments="Looks good.",
        )

        self.assertEqual(review.case_id, case.id)
        self.assertEqual(review.report_artifact_id, artifact.id)
        self.assertEqual(review.decision, ReviewRecord.Decision.APPROVED)
        self.assertEqual(review.reviewer_name, "Reviewer One")
        self.assertIsNotNone(review.created_at)
        self.assertIsNotNone(review.reviewed_at)

    def test_reviewed_at_is_set_on_completed_decisions_and_clear_for_pending(self):
        case = self.create_case(report_number="RR-TIME")
        artifact = self.create_artifact(case)

        pending = ReviewRecord.objects.create(
            case=case, report_artifact=artifact, reviewer_name="R",
            decision=ReviewRecord.Decision.PENDING,
        )
        self.assertIsNone(pending.reviewed_at)

        completed_at = timezone.now()
        pending.decision = ReviewRecord.Decision.CHANGES_REQUESTED
        pending.reviewed_at = completed_at
        pending.save()
        pending.refresh_from_db()
        self.assertEqual(pending.reviewed_at, completed_at)

        pending.comments = "Follow up."
        pending.save()
        pending.refresh_from_db()
        self.assertEqual(pending.reviewed_at, completed_at)

        pending.decision = ReviewRecord.Decision.PENDING
        pending.save()
        pending.refresh_from_db()
        self.assertIsNone(pending.reviewed_at)

        approved = ReviewRecord.objects.create(
            case=case, report_artifact=self.create_artifact(case, name="r2.md"),
            reviewer_name="R", decision=ReviewRecord.Decision.APPROVED,
        )
        self.assertIsNotNone(approved.reviewed_at)

    def test_reviewed_at_persisted_when_update_fields_omits_it(self):
        case = self.create_case(report_number="RR-UF")
        artifact = self.create_artifact(case)
        review = ReviewRecord.objects.create(
            case=case, report_artifact=artifact, reviewer_name="R",
            decision=ReviewRecord.Decision.PENDING,
        )
        self.assertIsNone(review.reviewed_at)

        review.decision = ReviewRecord.Decision.APPROVED
        review.save(update_fields=["decision"])
        review.refresh_from_db()
        self.assertEqual(review.decision, ReviewRecord.Decision.APPROVED)
        self.assertIsNotNone(review.reviewed_at)

        review.decision = ReviewRecord.Decision.PENDING
        review.save(update_fields=["decision"])
        review.refresh_from_db()
        self.assertEqual(review.decision, ReviewRecord.Decision.PENDING)
        self.assertIsNone(review.reviewed_at)

    def test_review_artifact_must_belong_to_same_case(self):
        case_a = self.create_case(report_number="RR-A")
        case_b = self.create_case(report_number="RR-B")
        artifact_b = self.create_artifact(case_b, name="b.md")

        with self.assertRaises(ValidationError):
            ReviewRecord.objects.create(
                case=case_a, report_artifact=artifact_b, reviewer_name="R",
                decision=ReviewRecord.Decision.PENDING,
            )

    def test_reviews_are_isolated_by_case(self):
        case_a = self.create_case(report_number="RR-ISO-A")
        case_b = self.create_case(report_number="RR-ISO-B")
        art_a = self.create_artifact(case_a, name="a.md")
        art_b = self.create_artifact(case_b, name="b.md")
        r_a = ReviewRecord.objects.create(case=case_a, report_artifact=art_a, reviewer_name="RA", decision=ReviewRecord.Decision.APPROVED)
        r_b = ReviewRecord.objects.create(case=case_b, report_artifact=art_b, reviewer_name="RB", decision=ReviewRecord.Decision.REJECTED)

        self.assertEqual(list(ReviewRecord.objects.filter(case=case_a)), [r_a])
        self.assertNotIn(r_b, case_a.review_records.all())

    def test_reviews_deleted_with_case(self):
        case = self.create_case(report_number="RR-DEL")
        artifact = self.create_artifact(case)
        ReviewRecord.objects.create(case=case, report_artifact=artifact, reviewer_name="R", decision=ReviewRecord.Decision.PENDING)
        self.assertEqual(ReviewRecord.objects.count(), 1)
        case.delete()
        self.assertEqual(ReviewRecord.objects.count(), 0)


class CaseCorrectionModelTests(TestCase):
    def create_case(self, report_number="CC-001", insured="Insured A"):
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

    def test_create_case_correction(self):
        case = self.create_case()
        correction = CaseCorrection.objects.create(
            case=case,
            field_key="loss_amount",
            original_value="100000",
            corrected_value="125000",
            reason="Corrected after reviewing the invoice.",
            corrected_by_name="Reviewer One",
        )

        self.assertEqual(correction.case_id, case.id)
        self.assertEqual(correction.field_key, "loss_amount")
        self.assertEqual(correction.original_value, "100000")
        self.assertEqual(correction.corrected_value, "125000")
        self.assertEqual(correction.reason, "Corrected after reviewing the invoice.")
        self.assertEqual(correction.corrected_by_name, "Reviewer One")
        self.assertIsNone(correction.corrected_by)
        self.assertIsNotNone(correction.created_at)

    def test_correction_can_record_authenticated_user(self):
        user = get_user_model().objects.create_user(username="corrector", password="testpass123")
        case = self.create_case(report_number="CC-002")

        correction = CaseCorrection.objects.create(
            case=case,
            field_key="damage_description",
            original_value="Minor damage",
            corrected_value="Major water damage",
            reason="Photo evidence shows extensive damage.",
            corrected_by_name="Corrector",
            corrected_by=user,
        )
        self.assertEqual(correction.corrected_by, user)

    def test_corrections_are_isolated_by_case(self):
        case_a = self.create_case(report_number="CC-A")
        case_b = self.create_case(report_number="CC-B")
        c_a = CaseCorrection.objects.create(
            case=case_a, field_key="x", original_value="a", corrected_value="b",
            reason="Case A reason", corrected_by_name="A",
        )
        c_b = CaseCorrection.objects.create(
            case=case_b, field_key="x", original_value="c", corrected_value="d",
            reason="Case B reason", corrected_by_name="B",
        )

        self.assertEqual(list(CaseCorrection.objects.filter(case=case_a)), [c_a])
        self.assertNotIn(c_b, case_a.corrections.all())

    def test_corrections_deleted_with_case(self):
        case = self.create_case(report_number="CC-DEL")
        CaseCorrection.objects.create(
            case=case, field_key="x", original_value="a", corrected_value="b",
            reason="Reason", corrected_by_name="A",
        )
        self.assertEqual(CaseCorrection.objects.count(), 1)
        case.delete()
        self.assertEqual(CaseCorrection.objects.count(), 0)

    def test_correction_can_link_to_extracted_fact_and_review_record(self):
        case = self.create_case(report_number="CC-LINK")
        fact = ExtractedFact.objects.create(
            case=case, field_key="loss_amount", value="100000",
            source_note=SurveyNote.objects.create(case=case, note="Loss 100000", author_name="Surveyor"),
        )
        artifact = ReportArtifact.objects.create(
            case=case,
            file=SimpleUploadedFile("r.md", b"content", content_type="text/markdown"),
            format=ReportArtifact.Format.MARKDOWN,
            version=1,
            file_name="r.md",
        )
        review = ReviewRecord.objects.create(
            case=case, report_artifact=artifact, reviewer_name="Reviewer",
            decision=ReviewRecord.Decision.CHANGES_REQUESTED,
        )
        correction = CaseCorrection.objects.create(
            case=case,
            extracted_fact=fact,
            review_record=review,
            field_key="loss_amount",
            original_value="100000",
            corrected_value="125000",
            reason="Invoice total was higher.",
            corrected_by_name="Reviewer",
        )

        self.assertEqual(correction.extracted_fact_id, fact.id)
        self.assertEqual(correction.review_record_id, review.id)
        self.assertEqual(list(fact.corrections.all()), [correction])
        self.assertEqual(list(review.corrections.all()), [correction])

    def test_linked_fact_and_review_must_belong_to_same_case(self):
        case_a = self.create_case(report_number="CC-LINK-A")
        case_b = self.create_case(report_number="CC-LINK-B")
        fact_b = ExtractedFact.objects.create(
            case=case_b, field_key="loss_amount", value="100000",
            source_note=SurveyNote.objects.create(case=case_b, note="Loss 100000", author_name="Surveyor"),
        )
        artifact_b = ReportArtifact.objects.create(
            case=case_b,
            file=SimpleUploadedFile("b.md", b"content", content_type="text/markdown"),
            format=ReportArtifact.Format.MARKDOWN,
            version=1,
            file_name="b.md",
        )
        review_b = ReviewRecord.objects.create(
            case=case_b, report_artifact=artifact_b, reviewer_name="Reviewer",
            decision=ReviewRecord.Decision.APPROVED,
        )

        with self.assertRaises(ValidationError) as ctx:
            CaseCorrection.objects.create(
                case=case_a,
                extracted_fact=fact_b,
                review_record=review_b,
                field_key="loss_amount",
                original_value="a",
                corrected_value="b",
                reason="Reason",
                corrected_by_name="Reviewer",
            )
        self.assertIn("extracted_fact", ctx.exception.message_dict)
        self.assertIn("review_record", ctx.exception.message_dict)
        self.assertEqual(CaseCorrection.objects.count(), 0)


class ReusableRuleModelTests(TestCase):
    def test_create_global_rule(self):
        rule = ReusableRule.objects.create(
            name="Always cite the policy schedule",
            rule_definition={"text": "Every loss amount must cite the policy schedule page."},
            rule_type=ReusableRule.RuleType.VALIDATION,
            version=1,
            scope=ReusableRule.Scope.GLOBAL,
            approved_by_name="Chief Surveyor",
        )

        self.assertEqual(rule.scope, ReusableRule.Scope.GLOBAL)
        self.assertEqual(rule.rule_type, ReusableRule.RuleType.VALIDATION)
        self.assertEqual(rule.version, 1)
        self.assertEqual(
            rule.rule_definition,
            {"text": "Every loss amount must cite the policy schedule page."},
        )
        self.assertEqual(rule.policy_line, "")
        self.assertEqual(rule.policy_type, "")
        self.assertTrue(rule.is_active)
        self.assertEqual(rule.approved_by_name, "Chief Surveyor")
        self.assertIsNotNone(rule.created_at)

    def test_create_policy_specific_rule(self):
        rule = ReusableRule.objects.create(
            name="Property stock valuation",
            rule_definition={"text": "State valuation method for stock losses.", "required_fields": ["valuation_method"]},
            rule_type=ReusableRule.RuleType.EXTRACTION,
            scope=ReusableRule.Scope.POLICY_TYPE,
            policy_line="Property",
            policy_type="Stock",
        )

        self.assertEqual(rule.scope, ReusableRule.Scope.POLICY_TYPE)
        self.assertEqual(rule.rule_type, ReusableRule.RuleType.EXTRACTION)
        self.assertEqual(rule.version, 1)
        self.assertEqual(rule.policy_line, "Property")
        self.assertEqual(rule.policy_type, "Stock")

    def test_rule_definition_must_be_structured_object(self):
        rule = ReusableRule(name="Bad definition", rule_definition="plain text")
        with self.assertRaises(ValidationError):
            rule.full_clean()

    def test_global_rule_cannot_have_policy_scope(self):
        rule = ReusableRule(
            name="Bad global rule",
            rule_definition={"text": "Text"},
            scope=ReusableRule.Scope.GLOBAL,
            policy_line="Property",
        )
        with self.assertRaises(ValidationError):
            rule.full_clean()

    def test_policy_rule_requires_policy_line_or_type(self):
        rule = ReusableRule(
            name="Bad policy rule",
            rule_definition={"text": "Text"},
            scope=ReusableRule.Scope.POLICY_TYPE,
        )
        with self.assertRaises(ValidationError):
            rule.full_clean()

    def test_rules_can_be_scoped_and_filtered(self):
        global_rule = ReusableRule.objects.create(
            name="G", rule_definition={"text": "G"}, scope=ReusableRule.Scope.GLOBAL,
        )
        prop_rule = ReusableRule.objects.create(
            name="P", rule_definition={"text": "P"}, scope=ReusableRule.Scope.POLICY_TYPE,
            policy_line="Property", policy_type="Stock",
        )
        marine_rule = ReusableRule.objects.create(
            name="M", rule_definition={"text": "M"}, scope=ReusableRule.Scope.POLICY_TYPE,
            policy_line="Marine", policy_type="Open Marine",
        )

        self.assertEqual(
            list(ReusableRule.objects.filter(scope=ReusableRule.Scope.GLOBAL)),
            [global_rule],
        )
        self.assertEqual(
            list(ReusableRule.objects.filter(policy_line="Property")),
            [prop_rule],
        )
        self.assertNotIn(marine_rule, ReusableRule.objects.filter(policy_line="Property"))

    def test_rule_uniqueness_is_scoped(self):
        ReusableRule.objects.create(
            name="Versioned", rule_definition={"text": "global"}, version=1,
            scope=ReusableRule.Scope.GLOBAL,
        )
        ReusableRule.objects.create(
            name="Versioned", rule_definition={"text": "property"}, version=1,
            rule_type=ReusableRule.RuleType.EXTRACTION,
            scope=ReusableRule.Scope.POLICY_TYPE,
            policy_line="Property", policy_type="Stock",
        )
        ReusableRule.objects.create(
            name="Versioned", rule_definition={"text": "v2"}, version=2,
            scope=ReusableRule.Scope.GLOBAL,
        )

        with self.assertRaises(ValidationError):
            ReusableRule.objects.create(
                name="Versioned", rule_definition={"text": "dup global"}, version=1,
                scope=ReusableRule.Scope.GLOBAL,
            )
        with self.assertRaises(ValidationError):
            ReusableRule.objects.create(
                name="Versioned", rule_definition={"text": "dup property"}, version=1,
                scope=ReusableRule.Scope.POLICY_TYPE,
                policy_line="Property", policy_type="Stock",
            )

        # bulk_create bypasses save()/full_clean(), so the DB constraint still protects data.
        with self.assertRaises(IntegrityError):
            ReusableRule.objects.bulk_create([
                ReusableRule(
                    name="Versioned", rule_definition={"text": "dup global"}, version=1,
                    scope=ReusableRule.Scope.GLOBAL,
                )
            ])


class ValidationIssueModelTests(TestCase):
    def create_case(self, report_number="VI-001", insured="Insured A"):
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

    def create_fact(self, case):
        note = SurveyNote.objects.create(case=case, note="Loss: 100000", author_name="Surveyor")
        return ExtractedFact.objects.create(
            case=case,
            source_note=note,
            field_key="loss_amount",
            value="100000",
            evidence_text="Loss: 100000",
        )

    def test_create_validation_issue(self):
        case = self.create_case()
        issue = ValidationIssue.objects.create(
            case=case,
            field_key="loss_amount",
            severity=ValidationIssue.Severity.ERROR,
            status=ValidationIssue.Status.OPEN,
            message="Loss amount conflicts with the invoice.",
        )

        self.assertEqual(issue.case_id, case.id)
        self.assertEqual(issue.field_key, "loss_amount")
        self.assertEqual(issue.severity, ValidationIssue.Severity.ERROR)
        self.assertEqual(issue.status, ValidationIssue.Status.OPEN)
        self.assertIsNone(issue.related_fact)
        self.assertIsNotNone(issue.created_at)

    def test_validation_issue_can_link_to_related_fact(self):
        case = self.create_case(report_number="VI-002")
        fact = self.create_fact(case)
        issue = ValidationIssue.objects.create(
            case=case,
            field_key="loss_amount",
            severity=ValidationIssue.Severity.WARNING,
            message="Verify the loss amount.",
            related_fact=fact,
        )
        self.assertEqual(issue.related_fact_id, fact.id)

    def test_related_fact_must_belong_to_same_case(self):
        case_a = self.create_case(report_number="VI-A")
        case_b = self.create_case(report_number="VI-B")
        fact_b = self.create_fact(case_b)

        with self.assertRaises(ValidationError):
            ValidationIssue.objects.create(
                case=case_a, message="Cross-case fact", related_fact=fact_b,
            )
        self.assertEqual(ValidationIssue.objects.count(), 0)

    def test_issues_are_isolated_by_case(self):
        case_a = self.create_case(report_number="VI-ISO-A")
        case_b = self.create_case(report_number="VI-ISO-B")
        a = ValidationIssue.objects.create(case=case_a, severity=ValidationIssue.Severity.INFO, message="A info")
        b = ValidationIssue.objects.create(case=case_b, severity=ValidationIssue.Severity.ERROR, message="B error")

        self.assertEqual(list(ValidationIssue.objects.filter(case=case_a)), [a])
        self.assertNotIn(b, case_a.validation_issues.all())

    def test_issues_deleted_with_case(self):
        case = self.create_case(report_number="VI-DEL")
        ValidationIssue.objects.create(case=case, message="To be deleted")
        self.assertEqual(ValidationIssue.objects.count(), 1)
        case.delete()
        self.assertEqual(ValidationIssue.objects.count(), 0)

    def test_resolution_details_can_be_recorded(self):
        user = get_user_model().objects.create_user(username="resolver", password="testpass123")
        case = self.create_case(report_number="VI-RES")
        issue = ValidationIssue.objects.create(
            case=case,
            severity=ValidationIssue.Severity.ERROR,
            status=ValidationIssue.Status.RESOLVED,
            message="Loss amount missing.",
            resolution_note="Confirmed from invoice page 2.",
            resolved_by=user,
            resolved_at=timezone.now(),
        )

        self.assertEqual(issue.resolution_note, "Confirmed from invoice page 2.")
        self.assertEqual(issue.resolved_by, user)
        self.assertIsNotNone(issue.resolved_at)

    def test_open_issue_cannot_have_resolution_details(self):
        case = self.create_case(report_number="VI-OPEN")
        with self.assertRaises(ValidationError):
            ValidationIssue.objects.create(
                case=case,
                status=ValidationIssue.Status.OPEN,
                message="Missing invoice.",
                resolution_note="Premature resolution",
            )
        self.assertEqual(ValidationIssue.objects.count(), 0)


class CaseDetailAPITests(TestCase):
    def setUp(self):
        self.client = Client()
        self.media_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media_dir, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=self.media_dir)
        override.enable()
        self.addCleanup(override.disable)

    def create_case(self, report_number="SR-001", surveyed_by="Others", surveyed_by_other="Krishna Aryal"):
        return Case.objects.create(
            name_of_insurer_company="Nepal Insurance Company Limited",
            lob=Case.LOB.PROPERTY,
            name_of_insured="ABC Manufacturing Pvt. Ltd.",
            survey_date=date(2026, 12, 20),
            place_of_survey="Kathmandu",
            survey_report_number=report_number,
            type_of_policy="Assets",
            surveyed_by=surveyed_by,
            surveyed_by_other=surveyed_by_other,
        )

    def create_document(self, case, name, file_type, content, content_type):
        return CaseDocument.objects.create(
            case=case,
            file=SimpleUploadedFile(name, content, content_type=content_type),
            file_type=file_type,
            original_filename=name,
            content_type=content_type,
            file_size=len(content),
        )

    def test_existing_case_without_documents_or_notes(self):
        case = self.create_case()
        case_count = Case.objects.count()
        document_count = CaseDocument.objects.count()
        note_count = SurveyNote.objects.count()

        response = self.client.get(f"/api/cases/{case.id}/")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(
            data["case"],
            {
                "id": case.id,
                "name_of_insurer_company": case.name_of_insurer_company,
                "lob": case.lob,
                "name_of_insured": case.name_of_insured,
                "survey_date": "2026-12-20",
                "place_of_survey": case.place_of_survey,
                "survey_report_number": case.survey_report_number,
                "type_of_policy": case.type_of_policy,
                "surveyed_by": "Others",
                "surveyed_by_other": "Krishna Aryal",
                "surveyor_name": "Krishna Aryal",
                "status": case.status,
                "created_at": case.created_at.isoformat(),
                "updated_at": case.updated_at.isoformat(),
            },
        )
        self.assertEqual(data["documents"], [])
        self.assertEqual(data["survey_notes"], [])
        self.assertEqual(Case.objects.count(), case_count)
        self.assertEqual(CaseDocument.objects.count(), document_count)
        self.assertEqual(SurveyNote.objects.count(), note_count)

    def test_case_documents_and_photos_returned(self):
        case = self.create_case(report_number="SR-DOC")
        pdf = self.create_document(
            case, "policy.pdf", CaseDocument.FileType.DOCUMENT,
            b"%PDF-1.4 test", "application/pdf",
        )
        photo = self.create_document(
            case, "damage.png", CaseDocument.FileType.PHOTO,
            b"image-bytes", "image/png",
        )

        response = self.client.get(f"/api/cases/{case.id}/")

        self.assertEqual(response.status_code, 200)
        documents = response.json()["documents"]
        self.assertEqual(len(documents), 2)

        self.assertEqual(documents[0]["id"], pdf.id)
        self.assertEqual(documents[0]["case_id"], case.id)
        self.assertEqual(documents[0]["file_type"], "document")
        self.assertEqual(documents[0]["original_filename"], "policy.pdf")
        self.assertEqual(documents[0]["content_type"], "application/pdf")
        self.assertEqual(documents[0]["file_size"], len(b"%PDF-1.4 test"))
        self.assertEqual(documents[0]["uploaded_at"], pdf.uploaded_at.isoformat())
        self.assertIn("/media/cases/", documents[0]["url"])
        self.assertTrue(documents[0]["url"].endswith("policy.pdf"))

        self.assertEqual(documents[1]["id"], photo.id)
        self.assertEqual(documents[1]["case_id"], case.id)
        self.assertEqual(documents[1]["file_type"], "photo")
        self.assertEqual(documents[1]["original_filename"], "damage.png")
        self.assertEqual(documents[1]["content_type"], "image/png")
        self.assertEqual(documents[1]["file_size"], len(b"image-bytes"))
        self.assertEqual(documents[1]["uploaded_at"], photo.uploaded_at.isoformat())
        self.assertTrue(documents[1]["url"].endswith("damage.png"))

    def test_multiple_survey_notes_returned(self):
        case = self.create_case(report_number="SR-NOTES")
        first = SurveyNote.objects.create(
            case=case, note="Water damage in the storage area.", author_name="Krishna Aryal",
        )
        second = SurveyNote.objects.create(
            case=case, note="Stock valuation confirmed.", author_name="Udaya Raj Adhikari",
        )

        response = self.client.get(f"/api/cases/{case.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["survey_notes"],
            [
                {
                    "id": first.id,
                    "note": first.note,
                    "author_name": first.author_name,
                    "created_at": first.created_at.isoformat(),
                    "updated_at": first.updated_at.isoformat(),
                },
                {
                    "id": second.id,
                    "note": second.note,
                    "author_name": second.author_name,
                    "created_at": second.created_at.isoformat(),
                    "updated_at": second.updated_at.isoformat(),
                },
            ],
        )

    def test_excludes_records_belonging_to_another_case(self):
        case = self.create_case(report_number="SR-OWN")
        other = self.create_case(report_number="SR-OTHER")
        own_doc = self.create_document(
            case, "own.pdf", CaseDocument.FileType.DOCUMENT,
            b"%PDF-own", "application/pdf",
        )
        other_doc = self.create_document(
            other, "other.pdf", CaseDocument.FileType.DOCUMENT,
            b"%PDF-other", "application/pdf",
        )
        own_note = SurveyNote.objects.create(case=case, note="Own note", author_name="A")
        other_note = SurveyNote.objects.create(case=other, note="Other note", author_name="B")

        response = self.client.get(f"/api/cases/{case.id}/")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual([d["id"] for d in data["documents"]], [own_doc.id])
        self.assertNotIn(other_doc.id, [d["id"] for d in data["documents"]])
        self.assertEqual([n["id"] for n in data["survey_notes"]], [own_note.id])
        self.assertNotIn(other_note.id, [n["id"] for n in data["survey_notes"]])

    def test_non_existent_case_returns_404(self):
        response = self.client.get("/api/cases/99999/")

        self.assertEqual(response.status_code, 404)
        self.assertIn("error", response.json())

    def test_post_request_rejected_with_405(self):
        case = self.create_case(report_number="SR-405")

        response = self.client.post(f"/api/cases/{case.id}/", data={})

        self.assertEqual(response.status_code, 405)
