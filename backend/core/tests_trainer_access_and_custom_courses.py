"""
Automated test suite for:
- CHANGE 1: Custom configurable Course names (CourseLevel) and category/module assignment flows.
- CHANGE 2: Strict backend-enforced trainer-specific training content access.
"""
import tempfile
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import (
    CandidateType,
    Course,
    CourseLevel,
    GroupMembership,
    LearnerGroup,
    Module,
    ModuleQuestion,
    ModuleQuestionResponse,
    PublicationStatus,
    QuestionType,
    Submodule,
    TrainerGroupAssignment,
    TrainingAssignment,
    TrainingCluster,
    TrainingFile,
    TrainingFileMapping,
)

User = get_user_model()
PUB = PublicationStatus.PUBLISHED
DRAFT = PublicationStatus.DRAFT
TEMP_MEDIA_ROOT = tempfile.mkdtemp(prefix="lms_trainer_scope_test_")


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class CustomCoursesAndTrainerAccessTests(APITestCase):
    """End-to-end API security and functional tests for Change 1 and Change 2."""

    def setUp(self):
        # Users
        self.admin = User.objects.create_user(
            username="admin_tc",
            email="admin_tc@people-prime.com",
            password="Password123!",
            role=User.Role.ADMIN,
        )
        self.trainer_a = User.objects.create_user(
            username="trainer_sales",
            email="trainer_sales@people-prime.com",
            password="Password123!",
            role=User.Role.TRAINER,
        )
        self.trainer_b = User.objects.create_user(
            username="trainer_recruitment",
            email="trainer_recruitment@people-prime.com",
            password="Password123!",
            role=User.Role.TRAINER,
        )
        self.trainer_none = User.objects.create_user(
            username="trainer_unassigned",
            email="trainer_unassigned@people-prime.com",
            password="Password123!",
            role=User.Role.TRAINER,
        )
        self.learner_sales = User.objects.create_user(
            username="learner_sales",
            email="learner_sales@people-prime.com",
            password="Password123!",
            role=User.Role.LEARNER,
        )
        self.learner_rec = User.objects.create_user(
            username="learner_rec",
            email="learner_rec@people-prime.com",
            password="Password123!",
            role=User.Role.LEARNER,
        )
        self.learner_shared = User.objects.create_user(
            username="learner_shared",
            email="learner_shared@people-prime.com",
            password="Password123!",
            role=User.Role.LEARNER,
        )

        # Candidate types & Learner groups
        self.ct_sales = CandidateType.objects.create(name="Sales Track", code="CT_SALES")
        self.ct_rec = CandidateType.objects.create(name="Recruitment Track", code="CT_REC")
        self.ct_sw = CandidateType.objects.create(name="Software Track", code="CT_SW")

        self.grp_sales = LearnerGroup.objects.create(
            name="Sales Cohort", code="GRP_SALES", candidate_type=self.ct_sales
        )
        self.grp_rec = LearnerGroup.objects.create(
            name="Recruitment Cohort", code="GRP_REC", candidate_type=self.ct_rec
        )
        self.grp_sw = LearnerGroup.objects.create(
            name="Software Cohort", code="GRP_SW", candidate_type=self.ct_sw
        )

        # Trainer-to-group assignments
        TrainerGroupAssignment.objects.create(group=self.grp_sales, trainer=self.trainer_a, is_active=True)
        TrainerGroupAssignment.objects.create(group=self.grp_rec, trainer=self.trainer_b, is_active=True)

        # Learner memberships
        GroupMembership.objects.create(group=self.grp_sales, learner=self.learner_sales, is_active=True)
        GroupMembership.objects.create(group=self.grp_rec, learner=self.learner_rec, is_active=True)
        GroupMembership.objects.create(group=self.grp_sales, learner=self.learner_shared, is_active=True)
        GroupMembership.objects.create(group=self.grp_rec, learner=self.learner_shared, is_active=True)

        # Custom configurable Courses (CourseLevel records with business names)
        self.cat_sales = CourseLevel.objects.create(course=None, name="Sales", order=1)
        self.cat_rec = CourseLevel.objects.create(course=None, name="Recruitment", order=2)
        self.cat_sw = CourseLevel.objects.create(course=None, name="Software", order=3)

        # Modules under each custom Course
        self.mod_sales_1 = Module.objects.create(
            course=None, level=self.cat_sales, name="Sales Pitch Fundamentals", order=1, status=PUB
        )
        self.mod_sales_2 = Module.objects.create(
            course=None, level=self.cat_sales, name="Enterprise Negotiation", order=2, status=PUB
        )
        self.mod_sales_draft = Module.objects.create(
            course=None, level=self.cat_sales, name="Sales Draft Playbook", order=3, status=DRAFT
        )
        self.mod_rec_1 = Module.objects.create(
            course=None, level=self.cat_rec, name="Candidate Sourcing", order=1, status=PUB
        )
        self.mod_rec_2 = Module.objects.create(
            course=None, level=self.cat_rec, name="Interview Calibration", order=2, status=PUB
        )
        self.mod_sw_1 = Module.objects.create(
            course=None, level=self.cat_sw, name="Python Engineering", order=1, status=PUB
        )
        self.mod_sw_2 = Module.objects.create(
            course=None, level=self.cat_sw, name="System Architecture", order=2, status=PUB
        )

        # Submodules
        self.sub_sales = Submodule.objects.create(
            module=self.mod_sales_1, name="Cold Outreach Script", order=1, status=PUB
        )
        self.sub_rec = Submodule.objects.create(
            module=self.mod_rec_1, name="Boolean Search Strings", order=1, status=PUB
        )
        self.sub_sw = Submodule.objects.create(
            module=self.mod_sw_1, name="Django ORM Deep Dive", order=1, status=PUB
        )

        # Assessment Questions
        self.q_sales = ModuleQuestion.objects.create(
            module=self.mod_sales_1,
            question_text="What is the primary goal of a discovery call?",
            question_type=QuestionType.MULTIPLE_CHOICE,
            order=1,
            options=[
                {"id": "a", "text": "Understand client pain points", "is_correct": True},
                {"id": "b", "text": "Read slides verbatim", "is_correct": False},
            ],
            is_required=True,
            is_active=True,
        )
        self.q_rec = ModuleQuestion.objects.create(
            module=self.mod_rec_1,
            question_text="Which operator narrows a Boolean search?",
            question_type=QuestionType.MULTIPLE_CHOICE,
            order=1,
            options=[
                {"id": "a", "text": "AND", "is_correct": True},
                {"id": "b", "text": "OR", "is_correct": False},
            ],
            is_required=True,
            is_active=True,
        )
        self.q_sw = ModuleQuestion.objects.create(
            module=self.mod_sw_1,
            question_text="Which method prevents N+1 queries on ForeignKey?",
            question_type=QuestionType.MULTIPLE_CHOICE,
            order=1,
            options=[
                {"id": "a", "text": "select_related", "is_correct": True},
                {"id": "b", "text": "count", "is_correct": False},
            ],
            is_required=True,
            is_active=True,
        )

        # Training files & mappings (minimal PDF payloads)
        pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"
        self.file_sales = TrainingFile.objects.create(
            file=SimpleUploadedFile("sales_guide.pdf", pdf_bytes, content_type="application/pdf"),
            filename="sales_guide.pdf",
            file_type="PDF",
            file_size=len(pdf_bytes),
            uploaded_by=self.admin,
        )
        self.file_rec = TrainingFile.objects.create(
            file=SimpleUploadedFile("rec_guide.pdf", pdf_bytes, content_type="application/pdf"),
            filename="rec_guide.pdf",
            file_type="PDF",
            file_size=len(pdf_bytes),
            uploaded_by=self.admin,
        )

        self.cluster_sales = TrainingCluster.objects.create(name="Sales Cluster", code="CL_SALES")
        self.cluster_rec = TrainingCluster.objects.create(name="Rec Cluster", code="CL_REC")

        TrainingFileMapping.objects.create(
            training_file=self.file_sales,
            cluster=self.cluster_sales,
            module=self.mod_sales_1,
            submodule=self.sub_sales,
            category="PRIMARY_INSTRUCTIONAL",
        )
        TrainingFileMapping.objects.create(
            training_file=self.file_rec,
            cluster=self.cluster_rec,
            module=self.mod_rec_1,
            submodule=self.sub_rec,
            category="PRIMARY_INSTRUCTIONAL",
        )

        # Active Training Assignments:
        # Sales -> Sales Cohort (Trainer A)
        # Recruitment -> Recruitment Cohort (Trainer B)
        # Software -> Software Cohort (No trainer assigned)
        self.assign_sales = TrainingAssignment.objects.create(
            level=self.cat_sales, learner_group=self.grp_sales, assigned_by=self.admin, is_active=True
        )
        self.assign_rec = TrainingAssignment.objects.create(
            level=self.cat_rec, learner_group=self.grp_rec, assigned_by=self.admin, is_active=True
        )
        self.assign_sw = TrainingAssignment.objects.create(
            level=self.cat_sw, learner_group=self.grp_sw, assigned_by=self.admin, is_active=True
        )

        # Responses for shared learner across both Sales and Recruitment modules
        self.resp_shared_sales = ModuleQuestionResponse.objects.create(
            learner=self.learner_shared,
            question=self.q_sales,
            response_value=True,
            response_payload={"selected_option_id": "a", "is_correct": True},
        )
        self.resp_shared_rec = ModuleQuestionResponse.objects.create(
            learner=self.learner_shared,
            question=self.q_rec,
            response_value=True,
            response_payload={"selected_option_id": "a", "is_correct": True},
        )

    def _ids(self, response):
        data = response.data.get("results", response.data) if isinstance(response.data, dict) else response.data
        return {item["id"] for item in data}

    # =========================================================================
    # CHANGE 1: Dynamic Custom Course Names & Category/Module Assignment Flows
    # =========================================================================

    def test_custom_course_names_dynamic_crud_and_module_filtering(self):
        """Admin creates dynamic custom courses (Freshers, Seniors, etc.) and filters modules cleanly by course."""
        self.client.force_authenticate(user=self.admin)

        for order, name in [(10, "Freshers"), (11, "Seniors"), (12, "Experienced"), (13, "Managers")]:
            res = self.client.post(
                "/api/course-levels/",
                {"name": name, "order": order, "description": f"{name} training track"},
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            self.assertEqual(res.data["name"], name)

        # Listing returns configured custom names from DB
        list_res = self.client.get("/api/course-levels/")
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        names = {item["name"] for item in list_res.data}
        self.assertTrue({"Sales", "Recruitment", "Software", "Freshers", "Seniors", "Experienced", "Managers"} <= names)

        # Filtering modules by selected course returns only modules in that category
        sales_mods = self.client.get(f"/api/modules/?level={self.cat_sales.id}")
        self.assertEqual(sales_mods.status_code, status.HTTP_200_OK)
        self.assertEqual(
            self._ids(sales_mods),
            {self.mod_sales_1.id, self.mod_sales_2.id, self.mod_sales_draft.id},
        )

        # Switching to Recruitment returns only Recruitment modules
        rec_mods = self.client.get(f"/api/modules/?level={self.cat_rec.id}")
        self.assertEqual(rec_mods.status_code, status.HTTP_200_OK)
        self.assertEqual(self._ids(rec_mods), {self.mod_rec_1.id, self.mod_rec_2.id})

    def test_admin_can_assign_full_course_category_or_individual_module_and_legacy_courses_work(self):
        """Admin can assign full custom course (level) or single module, while legacy Course assignments remain valid."""
        self.client.force_authenticate(user=self.admin)

        # 1. Assign full custom course category (Software) to Sales Cohort
        res_cat = self.client.post(
            "/api/training-assignments/",
            {"course": None, "level": self.cat_sw.id, "module": None, "learner_group": self.grp_sales.id},
            format="json",
        )
        self.assertEqual(res_cat.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_cat.data["level"], self.cat_sw.id)
        self.assertEqual(res_cat.data["level_name"], "Software")

        # 2. Assign individual module (mod_rec_2) to Software Cohort
        res_mod = self.client.post(
            "/api/training-assignments/",
            {"course": None, "level": None, "module": self.mod_rec_2.id, "learner_group": self.grp_sw.id},
            format="json",
        )
        self.assertEqual(res_mod.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_mod.data["module"], self.mod_rec_2.id)

        # 3. Existing legacy Course-based TrainingAssignment continues working
        legacy_course = Course.objects.create(name="Legacy Leadership", code="LEG_LEAD", status=PUB)
        legacy_lvl = CourseLevel.objects.create(course=legacy_course, name="Legacy Core", order=1)
        legacy_mod = Module.objects.create(
            course=legacy_course, level=legacy_lvl, name="Legacy Mod 1", order=1, status=PUB
        )
        TrainingAssignment.objects.create(
            course=legacy_course, learner_group=self.grp_rec, assigned_by=self.admin, is_active=True
        )

        self.client.force_authenticate(user=self.trainer_b)
        self.assertEqual(self.client.get(f"/api/courses/{legacy_course.id}/").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(f"/api/modules/{legacy_mod.id}/").status_code, status.HTTP_200_OK)

    # =========================================================================
    # CHANGE 2: Strict Role-Based Trainer Access Scenarios (1 through 12)
    # =========================================================================

    def test_01_admin_sees_all_courses_modules_submodules_questions_and_assignments(self):
        """Scenario 1: Admin sees Sales, Recruitment, and Software across all endpoints."""
        self.client.force_authenticate(user=self.admin)

        self.assertTrue({self.cat_sales.id, self.cat_rec.id, self.cat_sw.id} <= self._ids(self.client.get("/api/course-levels/")))
        self.assertTrue(
            {
                self.mod_sales_1.id,
                self.mod_sales_2.id,
                self.mod_sales_draft.id,
                self.mod_rec_1.id,
                self.mod_rec_2.id,
                self.mod_sw_1.id,
                self.mod_sw_2.id,
            }
            <= self._ids(self.client.get("/api/modules/"))
        )
        self.assertTrue({self.sub_sales.id, self.sub_rec.id, self.sub_sw.id} <= self._ids(self.client.get("/api/submodules/")))
        self.assertTrue({self.q_sales.id, self.q_rec.id, self.q_sw.id} <= self._ids(self.client.get("/api/module-questions/")))
        self.assertTrue(
            {self.assign_sales.id, self.assign_rec.id, self.assign_sw.id}
            <= self._ids(self.client.get("/api/training-assignments/"))
        )
        total_res = self.client.get("/api/modules/total-count/")
        self.assertEqual(total_res.status_code, status.HTTP_200_OK)
        self.assertEqual(total_res.data["total_modules"], Module.objects.count())

    def test_02_03_04_trainer_a_sees_only_sales_and_not_recruitment_or_software(self):
        """Scenarios 2, 3, 4: Trainer A assigned Sales sees Sales only; cannot see Recruitment or Software."""
        self.client.force_authenticate(user=self.trainer_a)

        # Course levels
        lvl_ids = self._ids(self.client.get("/api/course-levels/"))
        self.assertEqual(lvl_ids, {self.cat_sales.id})
        self.assertNotIn(self.cat_rec.id, lvl_ids)
        self.assertNotIn(self.cat_sw.id, lvl_ids)

        # Modules (published Sales modules only; draft Sales module and other courses excluded)
        mod_ids = self._ids(self.client.get("/api/modules/"))
        self.assertEqual(mod_ids, {self.mod_sales_1.id, self.mod_sales_2.id})
        self.assertNotIn(self.mod_sales_draft.id, mod_ids)
        self.assertNotIn(self.mod_rec_1.id, mod_ids)
        self.assertNotIn(self.mod_sw_1.id, mod_ids)

        # Total count is scoped to Trainer A's assigned published modules
        total_res = self.client.get("/api/modules/total-count/")
        self.assertEqual(total_res.status_code, status.HTTP_200_OK)
        self.assertEqual(total_res.data["total_modules"], 2)

        # Submodules
        self.assertEqual(self._ids(self.client.get("/api/submodules/")), {self.sub_sales.id})

        # Questions
        self.assertEqual(self._ids(self.client.get("/api/module-questions/")), {self.q_sales.id})

        # Materials & inline preview for assigned Sales module/submodule
        mat_res = self.client.get(f"/api/modules/{self.mod_sales_1.id}/materials/")
        self.assertEqual(mat_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mat_res.data), 1)
        dl_res = self.client.get(f"/api/modules/{self.mod_sales_1.id}/download-material/{self.file_sales.id}/")
        self.assertEqual(dl_res.status_code, status.HTTP_200_OK)

        # Training assignments scoped to Trainer A's group only
        self.assertEqual(self._ids(self.client.get("/api/training-assignments/")), {self.assign_sales.id})

    def test_05_06_trainer_b_sees_only_recruitment_and_trainers_are_isolated(self):
        """Scenarios 5 & 6: Trainer B assigned Recruitment sees Recruitment only; Trainers A & B are strictly isolated."""
        self.client.force_authenticate(user=self.trainer_b)

        self.assertEqual(self._ids(self.client.get("/api/course-levels/")), {self.cat_rec.id})
        self.assertEqual(self._ids(self.client.get("/api/modules/")), {self.mod_rec_1.id, self.mod_rec_2.id})
        self.assertEqual(self._ids(self.client.get("/api/submodules/")), {self.sub_rec.id})
        self.assertEqual(self._ids(self.client.get("/api/module-questions/")), {self.q_rec.id})
        self.assertEqual(self._ids(self.client.get("/api/training-assignments/")), {self.assign_rec.id})

        # Trainer B cannot retrieve Trainer A's assignment or Sales content
        self.assertEqual(self.client.get(f"/api/training-assignments/{self.assign_sales.id}/").status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f"/api/course-levels/{self.cat_sales.id}/").status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f"/api/modules/{self.mod_sales_1.id}/").status_code, status.HTTP_404_NOT_FOUND)

    def test_07_trainer_cannot_access_unauthorized_content_by_manipulating_ids(self):
        """Scenario 7: Direct ID manipulation across all curriculum, material, assessment, and assignment endpoints fails."""
        self.client.force_authenticate(user=self.trainer_a)

        blocked_urls = [
            f"/api/course-levels/{self.cat_rec.id}/",
            f"/api/course-levels/{self.cat_sw.id}/",
            f"/api/modules/{self.mod_rec_1.id}/",
            f"/api/modules/{self.mod_sw_1.id}/",
            f"/api/modules/{self.mod_sales_draft.id}/",
            f"/api/submodules/{self.sub_rec.id}/",
            f"/api/submodules/{self.sub_sw.id}/",
            f"/api/modules/{self.mod_rec_1.id}/materials/",
            f"/api/modules/{self.mod_rec_1.id}/download-material/{self.file_rec.id}/",
            f"/api/submodules/{self.sub_rec.id}/materials/",
            f"/api/submodules/{self.sub_rec.id}/download-material/{self.file_rec.id}/",
            f"/api/module-questions/{self.q_rec.id}/",
            f"/api/module-questions/{self.q_sw.id}/",
            f"/api/training-assignments/{self.assign_rec.id}/",
            f"/api/training-assignments/{self.assign_sw.id}/",
            f"/api/question-responses/module-completion-status/?module={self.mod_rec_1.id}&learner={self.learner_shared.id}",
            f"/api/question-responses/retake-eligibility/?module={self.mod_rec_1.id}&learner={self.learner_shared.id}",
        ]
        for url in blocked_urls:
            res = self.client.get(url)
            self.assertEqual(
                res.status_code,
                status.HTTP_404_NOT_FOUND,
                f"Expected 404 for Trainer A accessing {url}, got {res.status_code}",
            )

        # Retake eligibility for a learner outside Trainer A's groups must return 403
        res_other_learner = self.client.get(
            f"/api/question-responses/retake-eligibility/?module={self.mod_sales_1.id}&learner={self.learner_rec.id}"
        )
        self.assertEqual(res_other_learner.status_code, status.HTTP_403_FORBIDDEN)

    def test_08_trainer_cannot_bypass_scoping_with_query_params(self):
        """Scenario 8: Query parameters (?level=, ?module=, ?learner_group=, ?learner=) cannot bypass trainer scoping."""
        self.client.force_authenticate(user=self.trainer_a)

        self.assertEqual(self._ids(self.client.get(f"/api/modules/?level={self.cat_rec.id}")), set())
        self.assertEqual(self._ids(self.client.get(f"/api/modules/?level={self.cat_sw.id}")), set())
        self.assertEqual(self._ids(self.client.get(f"/api/submodules/?module={self.mod_rec_1.id}")), set())
        self.assertEqual(self._ids(self.client.get(f"/api/module-questions/?module={self.mod_rec_1.id}")), set())
        self.assertEqual(self._ids(self.client.get(f"/api/training-assignments/?level={self.cat_rec.id}")), set())
        self.assertEqual(self._ids(self.client.get(f"/api/training-assignments/?learner_group={self.grp_rec.id}")), set())

    def test_09_shared_learner_responses_and_progress_scoped_to_trainer_modules(self):
        """Shared learner's Recruitment responses/modules do not leak to Trainer A (Sales)."""
        self.client.force_authenticate(user=self.trainer_a)

        # Question responses for shared learner only include Sales response
        resp_res = self.client.get(f"/api/question-responses/?learner={self.learner_shared.id}")
        self.assertEqual(resp_res.status_code, status.HTTP_200_OK)
        self.assertEqual(self._ids(resp_res), {self.resp_shared_sales.id})

        # Trainer learner progress detail only includes Sales modules, not Recruitment modules
        prog_res = self.client.get(f"/api/trainer/learners/{self.learner_shared.id}/progress/")
        self.assertEqual(prog_res.status_code, status.HTTP_200_OK)
        prog_mod_ids = {m["module_id"] for m in prog_res.data["modules"]}
        self.assertEqual(prog_mod_ids, {self.mod_sales_1.id, self.mod_sales_2.id})
        self.assertNotIn(self.mod_rec_1.id, prog_mod_ids)

    def test_10_learner_access_unchanged(self):
        """Scenario 9: Learner access continues following existing learner assignment rules unchanged."""
        self.client.force_authenticate(user=self.learner_sales)

        self.assertEqual(self._ids(self.client.get("/api/course-levels/")), {self.cat_sales.id})
        self.assertEqual(self._ids(self.client.get("/api/modules/")), {self.mod_sales_1.id, self.mod_sales_2.id})
        self.assertEqual(self.client.get(f"/api/modules/{self.mod_rec_1.id}/").status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f"/api/modules/{self.mod_sales_draft.id}/").status_code, status.HTTP_404_NOT_FOUND)

    def test_11_edge_cases_empty_multiple_module_only_inactive_and_write_denial(self):
        """Edge cases: unassigned trainer, multiple assignments, module-only assignment, inactive, unauthenticated, writes."""
        # 1. Unassigned trainer gets empty lists & 0 total_modules
        self.client.force_authenticate(user=self.trainer_none)
        self.assertEqual(self._ids(self.client.get("/api/course-levels/")), set())
        self.assertEqual(self._ids(self.client.get("/api/modules/")), set())
        self.assertEqual(self._ids(self.client.get("/api/submodules/")), set())
        self.assertEqual(self._ids(self.client.get("/api/module-questions/")), set())
        self.assertEqual(self._ids(self.client.get("/api/training-assignments/")), set())
        self.assertEqual(self.client.get("/api/modules/total-count/").data["total_modules"], 0)

        # 2. Module-only assignment: trainer sees ONLY the assigned module and its category, NOT sibling modules
        mod_only_grp = LearnerGroup.objects.create(
            name="SW Single Mod Cohort", code="GRP_SW_MOD1", candidate_type=self.ct_sw
        )
        TrainerGroupAssignment.objects.create(group=mod_only_grp, trainer=self.trainer_none, is_active=True)
        TrainingAssignment.objects.create(
            module=self.mod_sw_1, learner_group=mod_only_grp, assigned_by=self.admin, is_active=True
        )
        self.assertEqual(self._ids(self.client.get("/api/course-levels/")), {self.cat_sw.id})
        self.assertEqual(self._ids(self.client.get("/api/modules/")), {self.mod_sw_1.id})
        self.assertEqual(self.client.get(f"/api/modules/{self.mod_sw_2.id}/").status_code, status.HTTP_404_NOT_FOUND)

        # 3. Multiple assignments: assigning Sales to trainer_none grants union of Sales + mod_sw_1
        TrainingAssignment.objects.create(
            level=self.cat_sales, learner_group=mod_only_grp, assigned_by=self.admin, is_active=True
        )
        self.assertEqual(self._ids(self.client.get("/api/course-levels/")), {self.cat_sw.id, self.cat_sales.id})
        self.assertEqual(
            self._ids(self.client.get("/api/modules/")),
            {self.mod_sw_1.id, self.mod_sales_1.id, self.mod_sales_2.id},
        )
        self.assertNotIn(self.mod_rec_1.id, self._ids(self.client.get("/api/modules/")))

        # 4. Deactivating TrainerGroupAssignment immediately revokes access
        TrainerGroupAssignment.objects.filter(trainer=self.trainer_none).update(is_active=False)
        self.assertEqual(self._ids(self.client.get("/api/course-levels/")), set())
        self.assertEqual(self._ids(self.client.get("/api/modules/")), set())

        # 5. Trainer write attempts are strictly rejected (403)
        self.client.force_authenticate(user=self.trainer_a)
        self.assertEqual(
            self.client.post("/api/course-levels/", {"name": "Unauthorized", "order": 99}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(f"/api/modules/{self.mod_sales_1.id}/", {"name": "Hacked"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                "/api/training-assignments/",
                {"level": self.cat_rec.id, "learner_group": self.grp_sales.id},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # 6. Unauthenticated requests rejected
        self.client.logout()
        for url in ("/api/course-levels/", "/api/modules/", "/api/submodules/", "/api/training-assignments/"):
            res = self.client.get(url)
            self.assertIn(res.status_code, [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN])

    def test_12_learner_sees_configured_custom_course_names_and_progress(self):
        """Learners see configured CourseLevel names (single & multiple assignments) with intact module/progress APIs."""
        # Create custom configured categories (Freshers, Seniors, Experienced)
        cat_freshers = CourseLevel.objects.create(course=None, name="Freshers", order=20)
        cat_seniors = CourseLevel.objects.create(course=None, name="Seniors", order=21)
        cat_exp = CourseLevel.objects.create(course=None, name="Experienced", order=22)

        mod_fresh_1 = Module.objects.create(
            course=None, level=cat_freshers, name="Onboarding Basics", order=1, status=PUB
        )
        mod_senior_1 = Module.objects.create(
            course=None, level=cat_seniors, name="Client Strategy", order=1, status=PUB
        )
        mod_exp_1 = Module.objects.create(
            course=None, level=cat_exp, name="Executive Leadership", order=1, status=PUB
        )

        # 1. Single assigned category -> learner sees "Freshers" only
        learner_single = User.objects.create_user(
            username="learner_freshers",
            email="learner_freshers@people-prime.com",
            password="Password123!",
            role=User.Role.LEARNER,
        )
        TrainingAssignment.objects.create(
            level=cat_freshers, learner=learner_single, assigned_by=self.admin, is_active=True
        )
        self.client.force_authenticate(user=learner_single)

        levels_res = self.client.get("/api/course-levels/")
        self.assertEqual(levels_res.status_code, status.HTTP_200_OK)
        self.assertEqual([lvl["name"] for lvl in levels_res.data], ["Freshers"])

        mods_res = self.client.get("/api/modules/")
        self.assertEqual(mods_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mods_res.data), 1)
        self.assertEqual(mods_res.data[0]["id"], mod_fresh_1.id)
        self.assertEqual(mods_res.data[0]["level_name"], "Freshers")

        # Direct module navigation and progress endpoints work
        self.assertEqual(self.client.get(f"/api/modules/{mod_fresh_1.id}/").status_code, status.HTTP_200_OK)
        comp_res = self.client.get(f"/api/question-responses/module-completion-status/?module={mod_fresh_1.id}")
        self.assertEqual(comp_res.status_code, status.HTTP_200_OK)
        overview_res = self.client.get("/api/reports/overview/")
        self.assertEqual(overview_res.status_code, status.HTTP_200_OK)

        # Unassigned categories remain blocked
        self.assertEqual(self.client.get(f"/api/modules/{mod_senior_1.id}/").status_code, status.HTTP_404_NOT_FOUND)

        # 2. Multiple assigned categories -> learner sees Freshers, Seniors, Experienced with respective names
        learner_multi = User.objects.create_user(
            username="learner_multi_cat",
            email="learner_multi_cat@people-prime.com",
            password="Password123!",
            role=User.Role.LEARNER,
        )
        for cat in (cat_freshers, cat_seniors, cat_exp):
            TrainingAssignment.objects.create(
                level=cat, learner=learner_multi, assigned_by=self.admin, is_active=True
            )
        self.client.force_authenticate(user=learner_multi)

        multi_levels = self.client.get("/api/course-levels/")
        self.assertEqual(multi_levels.status_code, status.HTTP_200_OK)
        self.assertEqual(
            {lvl["name"] for lvl in multi_levels.data},
            {"Freshers", "Seniors", "Experienced"},
        )

        multi_mods = self.client.get("/api/modules/")
        self.assertEqual(multi_mods.status_code, status.HTTP_200_OK)
        self.assertEqual(
            {(m["id"], m["level_name"]) for m in multi_mods.data},
            {
                (mod_fresh_1.id, "Freshers"),
                (mod_senior_1.id, "Seniors"),
                (mod_exp_1.id, "Experienced"),
            },
        )

        multi_overview = self.client.get("/api/reports/overview/")
        self.assertEqual(multi_overview.status_code, status.HTTP_200_OK)
        overview_names = {
            (row.get("level_name") or row.get("course_name"))
            for row in multi_overview.data.get("learners_progress", [])
        }
        self.assertTrue({"Freshers", "Seniors", "Experienced"} <= overview_names)

    def test_13_training_assignment_explicit_trainer_field_and_validation(self):
        """Change 4 & 5C: TrainingAssignment stores/returns exact trainer, validates eligibility, and preserves duplicates."""
        self.trainer_a.first_name = "Alice"
        self.trainer_a.last_name = "Sales"
        self.trainer_a.save(update_fields=["first_name", "last_name"])

        self.client.force_authenticate(user=self.admin)

        # 1. Assign with explicit trainer to CandidateType
        res_ct = self.client.post(
            "/api/training-assignments/",
            {
                "level": self.cat_sw.id,
                "candidate_type": self.ct_sales.id,
                "trainer": self.trainer_a.id,
            },
            format="json",
        )
        self.assertEqual(res_ct.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_ct.data["trainer"], self.trainer_a.id)
        self.assertEqual(res_ct.data["trainer_username"], self.trainer_a.username)
        self.assertEqual(res_ct.data["trainer_name"], "Alice Sales")

        # 2. Assign without trainer -> trainer fields are None (UI renders '—')
        res_none = self.client.post(
            "/api/training-assignments/",
            {
                "level": self.cat_sw.id,
                "learner": self.learner_sales.id,
                "trainer": None,
            },
            format="json",
        )
        self.assertEqual(res_none.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(res_none.data["trainer"])
        self.assertIsNone(res_none.data["trainer_username"])
        self.assertIsNone(res_none.data["trainer_name"])

        # 3. Non-trainer (LEARNER) rejected as trainer
        res_bad_role = self.client.post(
            "/api/training-assignments/",
            {
                "level": self.cat_rec.id,
                "learner": self.learner_sales.id,
                "trainer": self.learner_rec.id,
            },
            format="json",
        )
        self.assertEqual(res_bad_role.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("trainer", res_bad_role.data)

        # 4. Inactive trainer rejected
        inactive_trainer = User.objects.create_user(
            username="trainer_inactive_test",
            email="trainer_inactive@people-prime.com",
            password="Password123!",
            role=User.Role.TRAINER,
            is_active=False,
        )
        res_inactive = self.client.post(
            "/api/training-assignments/",
            {
                "level": self.cat_rec.id,
                "learner": self.learner_sales.id,
                "trainer": inactive_trainer.id,
            },
            format="json",
        )
        self.assertEqual(res_inactive.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("trainer", res_inactive.data)

        # 5. Duplicate TrainingAssignment still rejected
        res_dup_assign = self.client.post(
            "/api/training-assignments/",
            {
                "level": self.cat_sw.id,
                "candidate_type": self.ct_sales.id,
                "trainer": self.trainer_b.id,
            },
            format="json",
        )
        self.assertEqual(res_dup_assign.status_code, status.HTTP_400_BAD_REQUEST)

        # 6. Duplicate TrainerGroupAssignment still rejected with expected backend validation message
        res_dup_tga = self.client.post(
            "/api/trainer-assignments/",
            {"group": self.grp_sales.id, "trainer": self.trainer_a.id},
            format="json",
        )
        self.assertEqual(res_dup_tga.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("This trainer is already assigned to the selected group.", str(res_dup_tga.data))

    def test_14_explicit_trainer_assignment_isolates_trainers_within_same_group(self):
        """Per-assignment trainer isolates Trainer A and Trainer B even when both manage the same LearnerGroup."""
        shared_ct = CandidateType.objects.create(name="Shared Track", code="CT_SHARED")
        shared_grp = LearnerGroup.objects.create(name="Shared Cohort", code="GRP_SHARED", candidate_type=shared_ct)
        TrainerGroupAssignment.objects.create(group=shared_grp, trainer=self.trainer_a, is_active=True)
        TrainerGroupAssignment.objects.create(group=shared_grp, trainer=self.trainer_b, is_active=True)

        cat_x = CourseLevel.objects.create(course=None, name="Course X", order=30)
        cat_y = CourseLevel.objects.create(course=None, name="Course Y", order=31)
        mod_x = Module.objects.create(course=None, level=cat_x, name="Mod X", order=1, status=PUB)
        mod_y = Module.objects.create(course=None, level=cat_y, name="Mod Y", order=1, status=PUB)

        assign_x = TrainingAssignment.objects.create(
            level=cat_x, learner_group=shared_grp, trainer=self.trainer_a, assigned_by=self.admin, is_active=True
        )
        assign_y = TrainingAssignment.objects.create(
            level=cat_y, learner_group=shared_grp, trainer=self.trainer_b, assigned_by=self.admin, is_active=True
        )

        # Admin sees exact trainer on each row
        self.client.force_authenticate(user=self.admin)
        admin_rows = {row["id"]: row for row in self.client.get("/api/training-assignments/").data}
        self.assertEqual(admin_rows[assign_x.id]["trainer"], self.trainer_a.id)
        self.assertEqual(admin_rows[assign_y.id]["trainer"], self.trainer_b.id)
        self.assertIsNone(admin_rows[self.assign_sales.id]["trainer"])

        # Trainer A sees Course X / Mod X / assign_x, NOT Course Y / Mod Y / assign_y
        self.client.force_authenticate(user=self.trainer_a)
        self.assertIn(cat_x.id, self._ids(self.client.get("/api/course-levels/")))
        self.assertNotIn(cat_y.id, self._ids(self.client.get("/api/course-levels/")))
        self.assertIn(mod_x.id, self._ids(self.client.get("/api/modules/")))
        self.assertEqual(self.client.get(f"/api/modules/{mod_y.id}/").status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f"/api/training-assignments/{assign_y.id}/").status_code, status.HTTP_404_NOT_FOUND)

        # Trainer B sees Course Y / Mod Y / assign_y, NOT Course X / Mod X / assign_x
        self.client.force_authenticate(user=self.trainer_b)
        self.assertIn(cat_y.id, self._ids(self.client.get("/api/course-levels/")))
        self.assertNotIn(cat_x.id, self._ids(self.client.get("/api/course-levels/")))
        self.assertIn(mod_y.id, self._ids(self.client.get("/api/modules/")))
        self.assertEqual(self.client.get(f"/api/modules/{mod_x.id}/").status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f"/api/training-assignments/{assign_x.id}/").status_code, status.HTTP_404_NOT_FOUND)

    def test_15_module_creation_automatically_appends_to_end_and_preserves_explicit_validation(self):
        """Change 6E: Backend authoritatively appends new modules at max_order + 1 when order is omitted."""
        self.client.force_authenticate(user=self.admin)
        fresh_cat = CourseLevel.objects.create(course=None, name="AutoOrder Track", order=40)

        # 1. First module in empty course -> order 1
        r1 = self.client.post(
            "/api/modules/",
            {"level": fresh_cat.id, "name": "First Module", "status": PUB},
            format="json",
        )
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r1.data["order"], 1)
        self.assertEqual(r1.data["status"], PUB)

        # 2. Second module with order omitted -> order 2
        r2 = self.client.post(
            "/api/modules/",
            {"level": fresh_cat.id, "name": "Second Module", "status": PUB},
            format="json",
        )
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r2.data["order"], 2)

        # 3. Create module with explicit gap order=5, then omit order -> appends at order 6
        Module.objects.create(course=None, level=fresh_cat, name="Gap Module", order=5, status=DRAFT)
        r3 = self.client.post(
            "/api/modules/",
            {"level": fresh_cat.id, "name": "Appended After Gap", "status": PUB},
            format="json",
        )
        self.assertEqual(r3.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r3.data["order"], 6)

        # 4. Null/empty order also appends cleanly -> order 7
        r4 = self.client.post(
            "/api/modules/",
            {"level": fresh_cat.id, "name": "Null Order Module", "order": None, "status": PUB},
            format="json",
        )
        self.assertEqual(r4.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r4.data["order"], 7)

        # 5. Explicit duplicate order is still rejected with 400
        r_dup = self.client.post(
            "/api/modules/",
            {"level": fresh_cat.id, "name": "Duplicate Order Module", "order": 1, "status": PUB},
            format="json",
        )
        self.assertEqual(r_dup.status_code, status.HTTP_400_BAD_REQUEST)

        # 6. Existing module orders remain intact and in expected sequence
        orders = list(Module.objects.filter(level=fresh_cat).order_by("order").values_list("order", flat=True))
        self.assertEqual(orders, [1, 2, 5, 6, 7])

    def test_16_candidate_type_and_learner_group_auto_generate_unique_code(self):
        """Change 10: Creating/editing CandidateType and LearnerGroup works without manual code while preserving uniqueness."""
        self.client.force_authenticate(user=self.admin)

        # 1. Create CandidateType without code
        ct_res = self.client.post(
            "/api/candidate-types/",
            {"name": "November Track", "description": "Auto-coded candidate type"},
            format="json",
        )
        self.assertEqual(ct_res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(ct_res.data["code"])
        ct_id = ct_res.data["id"]
        original_ct_code = ct_res.data["code"]

        # 2. Edit CandidateType without sending code -> preserves original code
        ct_patch = self.client.patch(
            f"/api/candidate-types/{ct_id}/",
            {"description": "Updated description"},
            format="json",
        )
        self.assertEqual(ct_patch.status_code, status.HTTP_200_OK)
        self.assertEqual(ct_patch.data["code"], original_ct_code)

        # 3. Create LearnerGroup without code
        grp_res1 = self.client.post(
            "/api/learner-groups/",
            {"name": "November Batch", "candidate_type": ct_id, "description": "Cohort 1"},
            format="json",
        )
        self.assertEqual(grp_res1.status_code, status.HTTP_201_CREATED)
        self.assertTrue(grp_res1.data["code"])
        grp1_code = grp_res1.data["code"]

        # 4. Create another LearnerGroup with same base name -> unique auto-generated code
        grp_res2 = self.client.post(
            "/api/learner-groups/",
            {"name": "November Batch!", "candidate_type": ct_id, "description": "Cohort 2"},
            format="json",
        )
        self.assertEqual(grp_res2.status_code, status.HTTP_201_CREATED)
        self.assertTrue(grp_res2.data["code"])
        self.assertNotEqual(grp_res2.data["code"], grp1_code)

        # 5. Explicit duplicate code is still rejected with 400
        dup_code_res = self.client.post(
            "/api/learner-groups/",
            {"name": "Another Batch", "code": grp1_code, "candidate_type": ct_id},
            format="json",
        )
        self.assertEqual(dup_code_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("code", dup_code_res.data)

    def test_17_assigned_trainers_fallback_and_precedence(self):
        """Assigned Trainer resolves explicit trainer first, then active group allocations, with deduplication & isolation."""
        self.client.force_authenticate(user=self.admin)

        ct = CandidateType.objects.create(name="Fallback CT", code="FB_CT")
        grp_one = LearnerGroup.objects.create(name="Single Trainer Group", code="FB_G1", candidate_type=ct)
        grp_multi = LearnerGroup.objects.create(name="Multi Trainer Group", code="FB_G2", candidate_type=ct)
        grp_empty = LearnerGroup.objects.create(name="No Trainer Group", code="FB_G3", candidate_type=ct)
        grp_other = LearnerGroup.objects.create(name="Unrelated Group", code="FB_G4", candidate_type=ct)

        t1 = User.objects.create_user(
            username="fb_t1", email="fb_t1@people-prime.com", password="Password123!",
            role=User.Role.TRAINER, first_name="Priya", last_name="Nair", is_active=True,
        )
        t2 = User.objects.create_user(
            username="fb_t2", email="fb_t2@people-prime.com", password="Password123!",
            role=User.Role.TRAINER, first_name="Rohan", last_name="Mehta", is_active=True,
        )
        t_dup_name = User.objects.create_user(
            username="fb_t2_dup", email="fb_t2_dup@people-prime.com", password="Password123!",
            role=User.Role.TRAINER, first_name="Rohan", last_name="Mehta", is_active=True,
        )
        t_inactive_alloc = User.objects.create_user(
            username="fb_t3", email="fb_t3@people-prime.com", password="Password123!",
            role=User.Role.TRAINER, first_name="Inactive", last_name="Alloc", is_active=True,
        )
        t_inactive_user = User.objects.create_user(
            username="fb_t4", email="fb_t4@people-prime.com", password="Password123!",
            role=User.Role.TRAINER, first_name="Disabled", last_name="Account", is_active=False,
        )
        t_unrelated = User.objects.create_user(
            username="fb_t5", email="fb_t5@people-prime.com", password="Password123!",
            role=User.Role.TRAINER, first_name="Other", last_name="GroupTrainer", is_active=True,
        )

        # Group allocations
        TrainerGroupAssignment.objects.create(group=grp_one, trainer=t1, is_active=True)
        TrainerGroupAssignment.objects.create(group=grp_multi, trainer=t1, is_active=True)
        TrainerGroupAssignment.objects.create(group=grp_multi, trainer=t2, is_active=True)
        TrainerGroupAssignment.objects.create(group=grp_multi, trainer=t_dup_name, is_active=True)
        TrainerGroupAssignment.objects.create(group=grp_multi, trainer=t_inactive_alloc, is_active=False)
        TrainerGroupAssignment.objects.create(group=grp_multi, trainer=t_inactive_user, is_active=True)
        TrainerGroupAssignment.objects.create(group=grp_other, trainer=t_unrelated, is_active=True)

        # 1. Explicit trainer takes precedence over group allocations (grp_multi has t1 & t2, explicit is t_unrelated)
        a_explicit = TrainingAssignment.objects.create(
            level=self.cat_sales, learner_group=grp_multi, trainer=t_unrelated, assigned_by=self.admin, is_active=True
        )
        # 2. NULL explicit trainer with one active group trainer
        a_one = TrainingAssignment.objects.create(
            level=self.cat_sales, learner_group=grp_one, trainer=None, assigned_by=self.admin, is_active=True
        )
        # 3. NULL explicit trainer with multiple active group trainers + inactive + duplicate display name
        a_multi = TrainingAssignment.objects.create(
            level=self.cat_rec, learner_group=grp_multi, trainer=None, assigned_by=self.admin, is_active=True
        )
        # 4. NULL explicit trainer with no active group trainers
        a_empty = TrainingAssignment.objects.create(
            level=self.cat_sw, learner_group=grp_empty, trainer=None, assigned_by=self.admin, is_active=True
        )

        res = self.client.get("/api/training-assignments/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        by_id = {row["id"]: row for row in res.data}

        # Precedence: explicit trainer only
        self.assertEqual([t["name"] for t in by_id[a_explicit.id]["assigned_trainers"]], ["Other GroupTrainer"])

        # Single active group trainer
        self.assertEqual([t["name"] for t in by_id[a_one.id]["assigned_trainers"]], ["Priya Nair"])

        # Multiple active group trainers: deduplicated, excludes inactive alloc, inactive user, and unrelated group
        multi_names = [t["name"] for t in by_id[a_multi.id]["assigned_trainers"]]
        self.assertEqual(multi_names, ["Priya Nair", "Rohan Mehta"])
        self.assertNotIn("Inactive Alloc", multi_names)
        self.assertNotIn("Disabled Account", multi_names)
        self.assertNotIn("Other GroupTrainer", multi_names)

        # Empty group -> [] (UI renders '—')
        self.assertEqual(by_id[a_empty.id]["assigned_trainers"], [])

        # Confirm DB field was NOT mutated
        a_one.refresh_from_db()
        a_multi.refresh_from_db()
        self.assertIsNone(a_one.trainer_id)
        self.assertIsNone(a_multi.trainer_id)

        # Regression: trainer with identical first_name and last_name (e.g. "trainer2", "trainer2")
        # must display "trainer2" once, not "trainer2 trainer2"
        t_same_parts = User.objects.create_user(
            username="fb_same_parts", email="fb_same_parts@people-prime.com", password="Password123!",
            role=User.Role.TRAINER, first_name="trainer2", last_name="trainer2", is_active=True,
        )
        grp_same = LearnerGroup.objects.create(name="Same Parts Group", code="FB_G5", candidate_type=ct)
        TrainerGroupAssignment.objects.create(group=grp_same, trainer=t_same_parts, is_active=True)
        a_same = TrainingAssignment.objects.create(
            level=self.cat_sales, learner_group=grp_same, trainer=None, assigned_by=self.admin, is_active=True
        )
        res_same = self.client.get(f"/api/training-assignments/{a_same.id}/")
        self.assertEqual(res_same.status_code, status.HTTP_200_OK)
        self.assertEqual([t["name"] for t in res_same.data["assigned_trainers"]], ["trainer2"])
        self.assertEqual(len({t["id"] for t in res_same.data["assigned_trainers"]}), 1)
