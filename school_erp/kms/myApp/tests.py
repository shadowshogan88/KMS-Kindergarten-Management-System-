from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db.models.query import QuerySet
from rest_framework.test import APITestCase

from .models import (
    AcademicAttendanceRecord,
    FeeHead,
    FeeInvoice,
    FeePayment,
    FinanceTransaction,
    SchoolClass,
    Student,
)


class AcademicAttendanceBulkTests(APITestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="attendance-test-admin",
            password="test-password",
            role=user_model.ROLE_ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_authenticate(self.user)
        self.school_class = SchoolClass.objects.create(name="Attendance Test Class")
        self.student = Student.objects.create(
            first_name="Test",
            school_class=self.school_class,
        )
        self.date = "2026-12-28"
        self.url = "/api/v1/academic-attendance/bulk/"

    @patch("myApp.api_views._get_holiday_for_date", return_value=None)
    def test_bulk_creates_then_updates_and_reads_attendance(self, _holiday_lookup):
        payload = {
            "class": self.school_class.id,
            "section": "",
            "date": self.date,
            "items": [{"student": self.student.id, "status": "PRESENT", "note": ""}],
        }
        created = self.client.post(self.url, payload, format="json")
        self.assertEqual(created.status_code, 200)
        record_id = created.data[0]["id"]
        self.assertTrue(
            AcademicAttendanceRecord.objects.filter(
                id=record_id,
                school_class=self.school_class,
                student=self.student,
                date=self.date,
                status=AcademicAttendanceRecord.STATUS_PRESENT,
            ).exists()
        )

        sheet = self.client.get(
            "/api/v1/academic-attendance/sheet/",
            {"class": self.school_class.id, "date": self.date},
        )
        self.assertEqual(sheet.status_code, 200)
        self.assertEqual(sheet.data["students"][0]["status"], "PRESENT")

        updated = self.client.post(
            self.url,
            {
                **payload,
                "items": [{"student": self.student.id, "status": "ABSENT", "note": ""}],
            },
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data[0]["id"], record_id)
        self.assertEqual(AcademicAttendanceRecord.objects.count(), 1)
        self.assertEqual(updated.data[0]["status"], "ABSENT")

        calendar = self.client.get(
            "/api/v1/academic-attendance/calendar/",
            {"class": self.school_class.id, "start": self.date, "end": self.date},
        )
        self.assertEqual(calendar.status_code, 200)
        self.assertEqual(calendar.data[0]["absent"], 1)

    @patch("myApp.api_views._get_holiday_for_date", return_value=None)
    def test_invalid_student_rejects_batch_without_partial_write(self, _holiday_lookup):
        response = self.client.post(
            self.url,
            {
                "class": self.school_class.id,
                "section": "",
                "date": self.date,
                "items": [
                    {"student": self.student.id, "status": "PRESENT", "note": ""},
                    {"student": 999999, "status": "ABSENT", "note": ""},
                ],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(AcademicAttendanceRecord.objects.count(), 0)

    @patch("myApp.api_views._get_holiday_for_date", return_value=None)
    def test_database_error_rolls_back_the_entire_batch(self, _holiday_lookup):
        second_student = Student.objects.create(
            first_name="Second",
            school_class=self.school_class,
        )
        original_update_or_create = QuerySet.update_or_create
        call_count = 0

        def fail_on_second_write(queryset, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise RuntimeError("Simulated database write failure.")
            return original_update_or_create(queryset, *args, **kwargs)

        self.client.raise_request_exception = False
        with patch.object(QuerySet, "update_or_create", new=fail_on_second_write):
            response = self.client.post(
                self.url,
                {
                    "class": self.school_class.id,
                    "section": "",
                    "date": self.date,
                    "items": [
                        {"student": self.student.id, "status": "PRESENT", "note": ""},
                        {"student": second_student.id, "status": "ABSENT", "note": ""},
                    ],
                },
                format="json",
            )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(AcademicAttendanceRecord.objects.count(), 0)


class StudentFeeManagementTests(APITestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="fee-test-admin",
            password="test-password",
            role=user_model.ROLE_ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_authenticate(self.user)
        self.classroom = SchoolClass.objects.create(name="Fee Test Classroom")
        self.student = Student.objects.create(
            first_name="Fee",
            last_name="Student",
            school_class=self.classroom,
        )
        inactive_user = get_user_model().objects.create_user(
            username="inactive-fee-student",
            password="test-password",
            role=get_user_model().ROLE_STUDENT,
            is_active=False,
        )
        inactive_student = Student.objects.create(
            first_name="Inactive",
            user=inactive_user,
            school_class=self.classroom,
        )
        self.fee_head = FeeHead.objects.create(
            name="Monthly Tuition",
            default_amount="100.00",
            classroom=self.classroom,
        )

    def test_bulk_generate_skips_existing_invoice_and_filters_results(self):
        fee_heads = self.client.get(
            "/api/v1/fee-heads/",
            {"frequency": FeeHead.FREQUENCY_MONTHLY, "classroom": self.classroom.id},
        )
        self.assertEqual(fee_heads.status_code, 200)
        self.assertEqual(fee_heads.data["results"][0]["classroom_name"], "Fee Test Classroom")
        self.assertEqual(fee_heads.data["results"][0]["frequency"], FeeHead.FREQUENCY_MONTHLY)

        url = "/api/v1/fee-invoices/bulk-generate/"
        payload = {
            "classroom": self.classroom.id,
            "fee_head": self.fee_head.id,
            "title": "January Tuition",
            "due_date": "2027-01-10",
            "amount": "100.00",
        }

        first = self.client.post(url, payload, format="json")
        second = self.client.post(url, payload, format="json")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data, {"created": 1, "skipped": 0})
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.data, {"created": 0, "skipped": 1})

        invoice = FeeInvoice.objects.get()
        self.assertRegex(invoice.invoice_no, r"^INV-\d{4}-\d{4,}$")
        listing = self.client.get(
            "/api/v1/fee-invoices/",
            {
                "student": self.student.id,
                "classroom": self.classroom.id,
                "status": FeeInvoice.STATUS_UNPAID,
                "q": "January",
            },
        )
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 1)
        self.assertEqual(listing.data["results"][0]["student_name"], "Fee Student")
        self.assertEqual(listing.data["results"][0]["fee_head_name"], "Monthly Tuition")
        self.assertEqual(listing.data["results"][0]["due_amount"], "100.00")

    def test_invoice_discount_requires_reason_on_create_and_update(self):
        url = "/api/v1/fee-invoices/"
        payload = {
            "student": self.student.id,
            "fee_head": self.fee_head.id,
            "title": "Discount Reason Test",
            "due_date": "2027-01-10",
            "amount": "100.00",
            "discount": "10.00",
        }
        rejected_create = self.client.post(url, payload, format="json")
        self.assertEqual(rejected_create.status_code, 400)
        self.assertIn("discount_reason", rejected_create.data)

        created = self.client.post(url, {key: value for key, value in payload.items() if key != "discount"}, format="json")
        self.assertEqual(created.status_code, 201)
        rejected_update = self.client.patch(
            f"{url}{created.data['id']}/",
            {"discount": "10.00"},
            format="json",
        )
        self.assertEqual(rejected_update.status_code, 400)
        self.assertIn("discount_reason", rejected_update.data)

    def test_apply_discount_updates_reason_approval_and_paid_status_for_full_waiver(self):
        invoice = FeeInvoice.objects.create(
            student=self.student,
            fee_head=self.fee_head,
            title="Full Waiver",
            due_date="2027-01-10",
            amount="100.00",
        )

        response = self.client.post(
            f"/api/v1/fee-invoices/{invoice.id}/apply-discount/",
            {
                "discount": "100.00",
                "discount_reason": "  Full scholarship  ",
                "discount_approved_by": "  Principal Sir  ",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        invoice.refresh_from_db()
        self.assertEqual(invoice.discount, Decimal("100.00"))
        self.assertEqual(invoice.discount_reason, "Full scholarship")
        self.assertEqual(invoice.discount_approved_by, "Principal Sir")
        self.assertEqual(invoice.status, FeeInvoice.STATUS_PAID)
        self.assertEqual(response.data["status"], FeeInvoice.STATUS_PAID)

    def test_multi_head_bulk_generate_uses_head_amounts_and_skips_duplicates(self):
        second_classroom = SchoolClass.objects.create(name="Second Fee Classroom")
        second_student = Student.objects.create(
            first_name="Second",
            last_name="Student",
            school_class=second_classroom,
        )
        all_class_head = FeeHead.objects.create(
            name="Library Fee",
            default_amount="25.00",
            frequency=FeeHead.FREQUENCY_YEARLY,
            classroom=None,
        )
        url = "/api/v1/fee-invoices/bulk-generate/"
        payload = {
            "fee_heads": [self.fee_head.id, all_class_head.id],
            "title": "2027 Session",
            "due_date": "2027-01-10",
            "academic_session": "2027",
        }

        first = self.client.post(url, payload, format="json")
        second = self.client.post(url, payload, format="json")

        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data, {"created": 3, "skipped": 0})
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.data, {"created": 0, "skipped": 3})
        self.assertEqual(
            FeeInvoice.objects.filter(fee_head=self.fee_head).values_list("amount", flat=True).get(),
            Decimal("100.00"),
        )
        library_invoices = FeeInvoice.objects.filter(fee_head=all_class_head)
        self.assertEqual(library_invoices.count(), 2)
        self.assertEqual(set(library_invoices.values_list("amount", flat=True)), {Decimal("25.00")})
        self.assertEqual(set(library_invoices.values_list("academic_session", flat=True)), {"2027"})
        self.assertEqual(
            set(library_invoices.values_list("title", flat=True)),
            {"2027 Session - Library Fee"},
        )

    def test_bulk_collect_creates_payments_for_multiple_invoices_with_shared_receipt(self):
        first_invoice = FeeInvoice.objects.create(
            student=self.student,
            fee_head=self.fee_head,
            title="January Tuition",
            due_date="2027-01-10",
            amount="100.00",
        )
        second_invoice = FeeInvoice.objects.create(
            student=self.student,
            fee_head=self.fee_head,
            title="Library Fee",
            due_date="2027-01-10",
            amount="50.00",
        )

        response = self.client.post(
            "/api/v1/fee-payments/bulk-collect/",
            {
                "student": self.student.id,
                "payment_method": FeePayment.METHOD_CASH,
                "payment_date": "2026-12-30",
                "items": [
                    {
                        "invoice_id": first_invoice.id,
                        "pay_amount": "30.00",
                        "discount": "20.00",
                        "discount_reason": "Principal Sir reference",
                        "discount_approved_by": "Principal Sir",
                    },
                    {
                        "invoice_id": second_invoice.id,
                        "pay_amount": "50.00",
                    },
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertRegex(response.data["receipt_no"], r"^RCP-20261230-[A-F0-9]{6}$")
        self.assertEqual(response.data["student_name"], "Fee Student")
        self.assertEqual(response.data["total_discount"], "20.00")
        self.assertEqual(response.data["total_paid"], "80.00")
        self.assertEqual(len(response.data["payments"]), 2)
        self.assertEqual(
            set(FeePayment.objects.values_list("reference_no", flat=True)),
            {response.data["receipt_no"]},
        )
        first_invoice.refresh_from_db()
        second_invoice.refresh_from_db()
        self.assertEqual(first_invoice.discount, Decimal("20.00"))
        self.assertEqual(first_invoice.discount_reason, "Principal Sir reference")
        self.assertEqual(first_invoice.paid_amount, Decimal("30.00"))
        self.assertEqual(first_invoice.status, FeeInvoice.STATUS_PARTIAL)
        self.assertEqual(second_invoice.paid_amount, Decimal("50.00"))
        self.assertEqual(second_invoice.status, FeeInvoice.STATUS_PAID)

    def test_bulk_collect_requires_discount_reason(self):
        invoice = FeeInvoice.objects.create(
            student=self.student,
            fee_head=self.fee_head,
            title="Discounted Collection",
            due_date="2027-01-10",
            amount="100.00",
        )

        response = self.client.post(
            "/api/v1/fee-payments/bulk-collect/",
            {
                "student": self.student.id,
                "payment_method": FeePayment.METHOD_CASH,
                "payment_date": "2026-12-30",
                "items": [
                    {
                        "invoice_id": invoice.id,
                        "pay_amount": "50.00",
                        "discount": "10.00",
                    },
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(FeePayment.objects.count(), 0)
        invoice.refresh_from_db()
        self.assertEqual(invoice.discount, Decimal("0.00"))
        self.assertEqual(invoice.paid_amount, Decimal("0.00"))

    def test_bulk_collect_rolls_back_all_items_when_later_item_is_invalid(self):
        first_invoice = FeeInvoice.objects.create(
            student=self.student,
            fee_head=self.fee_head,
            title="Valid Collection",
            due_date="2027-01-10",
            amount="100.00",
        )
        second_invoice = FeeInvoice.objects.create(
            student=self.student,
            fee_head=self.fee_head,
            title="Overpaid Collection",
            due_date="2027-01-10",
            amount="50.00",
        )

        response = self.client.post(
            "/api/v1/fee-payments/bulk-collect/",
            {
                "student": self.student.id,
                "payment_method": FeePayment.METHOD_CASH,
                "payment_date": "2026-12-30",
                "items": [
                    {"invoice_id": first_invoice.id, "pay_amount": "25.00"},
                    {"invoice_id": second_invoice.id, "pay_amount": "100.00"},
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(FeePayment.objects.count(), 0)
        first_invoice.refresh_from_db()
        second_invoice.refresh_from_db()
        self.assertEqual(first_invoice.paid_amount, Decimal("0.00"))
        self.assertEqual(second_invoice.paid_amount, Decimal("0.00"))

    def test_payment_create_update_and_delete_recalculate_invoice(self):
        invoice = FeeInvoice.objects.create(
            student=self.student,
            fee_head=self.fee_head,
            title="Payment Test",
            due_date="2027-01-10",
            amount="100.00",
            discount="10.00",
            discount_reason="Scholarship",
        )
        url = "/api/v1/fee-payments/"
        created = self.client.post(
            url,
            {
                "invoice": invoice.id,
                "amount": "50.00",
                "payment_method": FeePayment.METHOD_CASH,
                "payment_date": "2026-12-29",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, 50)
        self.assertEqual(invoice.status, FeeInvoice.STATUS_PARTIAL)

        payment_id = created.data["id"]
        updated = self.client.patch(
            f"{url}{payment_id}/",
            {"amount": "90.00"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, 90)
        self.assertEqual(invoice.status, FeeInvoice.STATUS_PAID)

        deleted = self.client.delete(f"{url}{payment_id}/")
        self.assertEqual(deleted.status_code, 204)
        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, 0)
        self.assertEqual(invoice.status, FeeInvoice.STATUS_UNPAID)

    def test_finance_report_summary_combines_income_expense_and_cashbook(self):
        invoice = FeeInvoice.objects.create(
            student=self.student,
            fee_head=self.fee_head,
            title="Report Test",
            due_date="2027-01-10",
            amount="100.00",
        )
        FeePayment.objects.create(
            invoice=invoice,
            amount="45.00",
            payment_method=FeePayment.METHOD_BKASH,
            payment_date="2026-12-29",
        )
        FinanceTransaction.objects.create(
            code="REPORT-PAY-1",
            tx_type=FinanceTransaction.TYPE_PAYMENT,
            tx_date="2026-12-29",
            amount="20.00",
            party_name="Other income",
        )
        FinanceTransaction.objects.create(
            code="REPORT-EXP-1",
            tx_type=FinanceTransaction.TYPE_EXPENSE,
            tx_date="2026-12-29",
            amount="8.00",
            party_name="Supplies",
        )
        FinanceTransaction.objects.create(
            code="REPORT-OLD-1",
            tx_type=FinanceTransaction.TYPE_PAYMENT,
            tx_date="2026-12-28",
            amount="100.00",
        )

        response = self.client.get(
            "/api/v1/finance-reports/summary/",
            {"start_date": "2026-12-29", "end_date": "2026-12-29"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(str(response.data["total_fee_income"])), Decimal("45.00"))
        self.assertEqual(Decimal(str(response.data["total_other_income"])), Decimal("20.00"))
        self.assertEqual(Decimal(str(response.data["total_expenses"])), Decimal("8.00"))
        self.assertEqual(Decimal(str(response.data["total_income"])), Decimal("65.00"))
        self.assertEqual(Decimal(str(response.data["net_balance"])), Decimal("57.00"))
        self.assertEqual(Decimal(str(response.data["by_payment_method"]["BKASH"])), Decimal("45.00"))
        self.assertEqual(Decimal(str(response.data["by_payment_method"]["CASH"])), Decimal("0.00"))
        self.assertEqual(len(response.data["cashbook"]), 3)
        self.assertEqual(
            [row["direction"] for row in response.data["cashbook"]],
            ["IN", "IN", "OUT"],
        )
        self.assertEqual(response.data["cashbook"][-1]["category"], "Expense")

    def test_finance_report_summary_validates_dates_and_requires_authentication(self):
        invalid = self.client.get(
            "/api/v1/finance-reports/summary/",
            {"start_date": "2026-12-30", "end_date": "2026-12-29"},
        )
        self.assertEqual(invalid.status_code, 400)

        self.client.force_authenticate(user=None)
        unauthenticated = self.client.get("/api/v1/finance-reports/summary/")
        self.assertEqual(unauthenticated.status_code, 401)
