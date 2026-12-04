"""
Automated tests for automatic module order assignment when moving modules between levels
via PATCH /api/modules/{id}/ (ModuleViewSet.update / partial_update).

Covers:
1. Moving a module from a non-empty source level to a non-empty destination level with a colliding old order.
2. Moving a module to an empty destination level (order becomes 1).
3. Moving a module where its old order does not collide with destination order (receives max + 1).
4. Updating a module name without changing its level (existing order unchanged).
5. Explicitly assigning a duplicate order (still rejected with 400 validation error).
6. Moving a course-linked module within the same course (respects both level/order and DB course/order constraints).
7. Moving a module across incompatible courses (preserves course consistency validation).
8. Preserving related records (submodules, questions, training file mappings, assignments).
9. Existing reorder endpoint continues working in both source and destination levels after reassignment.
10. Unauthorized users (Trainer, Learner, anonymous) receive 403/401.
"""

import hashlib
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import (
    AuditLog,
    Course,
    CourseLevel,
    DocumentCategory,
    Module,
    ModuleQuestion,
    PublicationStatus,
    Submodule,
    TrainingAssignment,
    TrainingFile,
    TrainingFileMapping,
)

User = get_user_model()


class ModuleLevelReassignmentTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="admin_mod_move",
            email="admin.modmove@people-prime.com",
            password="AdminPassword123!",
            role=User.Role.ADMIN,
        )
        self.trainer = User.objects.create_user(
            username="trainer_mod_move",
            email="trainer.modmove@people-prime.com",
            password="TrainerPassword123!",
            role=User.Role.TRAINER,
        )
        self.learner = User.objects.create_user(
            username="learner_mod_move",
            email="learner.modmove@people-prime.com",
            password="LearnerPassword123!",
            role=User.Role.LEARNER,
        )

        # Independent levels (course=None), matching production Level-First architecture
        self.level_1 = CourseLevel.objects.create(course=None, name="Level 1", order=1)
        self.level_11 = CourseLevel.objects.create(course=None, name="Level 11", order=11)
        self.empty_level = CourseLevel.objects.create(course=None, name="Level 12", order=12)

        # Source level modules (Level 1)
        self.mod_a = Module.objects.create(
            course=None,
            level=self.level_1,
            name="Level 1 - Module A",
            order=1,
            status=PublicationStatus.PUBLISHED,
        )
        self.mod_b = Module.objects.create(
            course=None,
            level=self.level_1,
            name="Level 1 - Module B",
            order=2,
            status=PublicationStatus.PUBLISHED,
        )

        # Destination level modules (Level 11) - order 1 and 2 already occupied
        self.mod_x = Module.objects.create(
            course=None,
            level=self.level_11,
            name="Level 11 - Module X",
            order=1,
            status=PublicationStatus.PUBLISHED,
        )
        self.mod_y = Module.objects.create(
            course=None,
            level=self.level_11,
            name="Level 11 - Module Y",
            order=2,
            status=PublicationStatus.PUBLISHED,
        )

    def test_01_move_module_to_non_empty_level_with_colliding_order(self):
        """
        Moving a module with order=1 from Level 1 to Level 11 (which already has orders 1 and 2)
        succeeds and assigns order = max(destination) + 1 = 3 without modifying existing modules.
        """
        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(
            f"/api/modules/{self.mod_a.id}/",
            {"level": self.level_11.id},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["level"], self.level_11.id)
        self.assertEqual(res.data["order"], 3)

        self.mod_a.refresh_from_db()
        self.mod_b.refresh_from_db()
        self.mod_x.refresh_from_db()
        self.mod_y.refresh_from_db()

        self.assertEqual(self.mod_a.level_id, self.level_11.id)
        self.assertEqual(self.mod_a.order, 3)
        # Source and destination existing modules keep their original orders
        self.assertEqual(self.mod_b.level_id, self.level_1.id)
        self.assertEqual(self.mod_b.order, 2)
        self.assertEqual(self.mod_x.order, 1)
        self.assertEqual(self.mod_y.order, 2)

        # Audit log recorded the level and order transition
        audit = AuditLog.objects.filter(
            entity_type="Module",
            entity_id=self.mod_a.pk,
        ).order_by("-timestamp").first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.details.get("previous_level"), self.level_1.id)
        self.assertEqual(audit.details.get("level"), self.level_11.id)
        self.assertEqual(audit.details.get("previous_order"), 1)
        self.assertEqual(audit.details.get("order"), 3)

    def test_02_move_module_to_empty_destination_level_assigns_order_1(self):
        """Moving a module (order=2) to an empty destination level assigns order=1."""
        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(
            f"/api/modules/{self.mod_b.id}/",
            {"level": self.empty_level.id},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["level"], self.empty_level.id)
        self.assertEqual(res.data["order"], 1)

        self.mod_b.refresh_from_db()
        self.assertEqual(self.mod_b.level_id, self.empty_level.id)
        self.assertEqual(self.mod_b.order, 1)

    def test_03_move_module_when_old_order_does_not_collide_assigns_max_plus_1(self):
        """
        Even when the source module's old order (e.g., order=5) does not collide with destination
        modules (orders 1, 2), automatic assignment places it at destination max + 1 (3).
        """
        mod_high = Module.objects.create(
            course=None,
            level=self.level_1,
            name="Level 1 - High Order",
            order=5,
            status=PublicationStatus.DRAFT,
        )
        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(
            f"/api/modules/{mod_high.id}/",
            {"level": self.level_11.id},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["level"], self.level_11.id)
        self.assertEqual(res.data["order"], 3)

        mod_high.refresh_from_db()
        self.assertEqual(mod_high.order, 3)

    def test_04_update_module_name_without_changing_level_preserves_order(self):
        """Updating non-level fields (or passing same level) does not alter existing order."""
        self.client.force_authenticate(user=self.admin)

        # Case A: level omitted
        res = self.client.patch(
            f"/api/modules/{self.mod_b.id}/",
            {"name": "Renamed Module B"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["name"], "Renamed Module B")
        self.assertEqual(res.data["order"], 2)

        # Case B: same level passed explicitly without order
        res_same = self.client.patch(
            f"/api/modules/{self.mod_b.id}/",
            {"level": self.level_1.id, "description": "Updated desc"},
            format="json",
        )
        self.assertEqual(res_same.status_code, status.HTTP_200_OK)
        self.assertEqual(res_same.data["order"], 2)

    def test_05_explicitly_assigning_duplicate_order_still_rejected(self):
        """When an admin explicitly supplies a colliding order, validation rejects with 400."""
        self.client.force_authenticate(user=self.admin)

        # Cross-level with explicit duplicate order=1 (occupied by mod_x in Level 11)
        res_cross = self.client.patch(
            f"/api/modules/{self.mod_a.id}/",
            {"level": self.level_11.id, "order": 1},
            format="json",
        )
        self.assertEqual(res_cross.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("order number already exists", str(res_cross.data))

        # Same-level with explicit duplicate order=2 (occupied by mod_b in Level 1)
        res_same = self.client.patch(
            f"/api/modules/{self.mod_a.id}/",
            {"order": 2},
            format="json",
        )
        self.assertEqual(res_same.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("order number already exists", str(res_same.data))

        # Verify mod_a was untouched
        self.mod_a.refresh_from_db()
        self.assertEqual(self.mod_a.level_id, self.level_1.id)
        self.assertEqual(self.mod_a.order, 1)

    def test_06_move_course_linked_module_within_same_course(self):
        """
        Moving a legacy course-linked module between levels of the same course respects
        both UniqueTogetherValidator(level, order) and DB constraint unique_module_order_per_course.
        """
        course = Course.objects.create(name="Legacy Course", code="LEG-101")
        lvl_a = CourseLevel.objects.create(course=course, name="Course Level 1", order=1)
        lvl_b = CourseLevel.objects.create(course=course, name="Course Level 2", order=2)
        lvl_c = CourseLevel.objects.create(course=course, name="Course Level 3 (Empty)", order=3)

        c_mod_1 = Module.objects.create(course=course, level=lvl_a, name="C Mod 1", order=1)
        c_mod_2 = Module.objects.create(course=course, level=lvl_a, name="C Mod 2", order=2)
        c_mod_3 = Module.objects.create(course=course, level=lvl_b, name="C Mod 3", order=3)

        self.client.force_authenticate(user=self.admin)

        # Move c_mod_1 (order=1) from lvl_a to lvl_b (max=3) -> order=4
        res1 = self.client.patch(
            f"/api/modules/{c_mod_1.id}/",
            {"level": lvl_b.id},
            format="json",
        )
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertEqual(res1.data["level"], lvl_b.id)
        self.assertEqual(res1.data["order"], 4)

        # Move c_mod_3 (order=3) from lvl_b to empty lvl_c.
        # Empty lvl_c would propose candidate order=1, which is free now (c_mod_1 moved to 4), so order=1 succeeds!
        res2 = self.client.patch(
            f"/api/modules/{c_mod_3.id}/",
            {"level": lvl_c.id},
            format="json",
        )
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res2.data["level"], lvl_c.id)
        self.assertEqual(res2.data["order"], 1)

        # Now move c_mod_2 (order=2) from lvl_a to empty lvl_a? Create lvl_d (empty) while order=1 is occupied by c_mod_3!
        lvl_d = CourseLevel.objects.create(course=course, name="Course Level 4 (Empty)", order=4)
        res3 = self.client.patch(
            f"/api/modules/{c_mod_2.id}/",
            {"level": lvl_d.id},
            format="json",
        )
        # Candidate order=1 collides with c_mod_3 in same course -> must avoid IntegrityError and assign max_course+1 = 5
        self.assertEqual(res3.status_code, status.HTTP_200_OK)
        self.assertEqual(res3.data["level"], lvl_d.id)
        self.assertEqual(res3.data["order"], 5)

    def test_07_move_module_across_incompatible_courses_rejected(self):
        """Moving a course-linked module to a level belonging to a different course fails validation."""
        course_1 = Course.objects.create(name="Course One", code="CRS-001")
        course_2 = Course.objects.create(name="Course Two", code="CRS-002")
        lvl_c1 = CourseLevel.objects.create(course=course_1, name="C1 Level 1", order=1)
        lvl_c2 = CourseLevel.objects.create(course=course_2, name="C2 Level 1", order=1)

        mod_c1 = Module.objects.create(course=course_1, level=lvl_c1, name="C1 Mod 1", order=1)

        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(
            f"/api/modules/{mod_c1.id}/",
            {"level": lvl_c2.id},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("level", res.data)

        mod_c1.refresh_from_db()
        self.assertEqual(mod_c1.level_id, lvl_c1.id)
        self.assertEqual(mod_c1.order, 1)

    def test_08_related_records_preserved_after_reassignment(self):
        """Submodules, questions, file mappings, and training assignments remain intact on moved module."""
        sub = Submodule.objects.create(module=self.mod_a, name="Lesson 1", order=1)
        question = ModuleQuestion.objects.create(
            module=self.mod_a,
            question_text="Did you complete this lesson?",
            order=1,
        )
        raw_content = b"Sample PDF content for level reassignment test."
        tf = TrainingFile.objects.create(
            file=SimpleUploadedFile("sample_reassign.pdf", raw_content, content_type="application/pdf"),
            filename="sample_reassign.pdf",
            file_type="PDF",
            file_size=len(raw_content),
            checksum=hashlib.sha256(raw_content).hexdigest(),
            uploaded_by=self.admin,
        )
        mapping = TrainingFileMapping.objects.create(
            training_file=tf,
            module=self.mod_a,
            submodule=sub,
            category=DocumentCategory.PRIMARY_INSTRUCTIONAL,
        )
        assignment = TrainingAssignment.objects.create(
            module=self.mod_a,
            learner=self.learner,
        )

        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(
            f"/api/modules/{self.mod_a.id}/",
            {"level": self.level_11.id},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # Verify all related records remain attached to the exact same module ID
        self.assertTrue(Submodule.objects.filter(pk=sub.pk, module_id=self.mod_a.id).exists())
        self.assertTrue(ModuleQuestion.objects.filter(pk=question.pk, module_id=self.mod_a.id).exists())
        self.assertTrue(TrainingFileMapping.objects.filter(pk=mapping.pk, module_id=self.mod_a.id).exists())
        self.assertTrue(TrainingAssignment.objects.filter(pk=assignment.pk, module_id=self.mod_a.id).exists())

    def test_09_reorder_endpoint_works_after_reassignment(self):
        """POST /api/modules/reorder/ continues working cleanly in destination and source levels after move."""
        # Add a third module to Level 1 so source level still has 2 modules after moving mod_a
        mod_c = Module.objects.create(
            course=None,
            level=self.level_1,
            name="Level 1 - Module C",
            order=3,
            status=PublicationStatus.PUBLISHED,
        )

        self.client.force_authenticate(user=self.admin)

        # Move mod_a (order=1) from Level 1 to Level 11 -> becomes order=3
        move_res = self.client.patch(
            f"/api/modules/{self.mod_a.id}/",
            {"level": self.level_11.id},
            format="json",
        )
        self.assertEqual(move_res.status_code, status.HTTP_200_OK)
        self.assertEqual(move_res.data["order"], 3)

        # Reorder destination Level 11: [mod_a, mod_y, mod_x] -> should occupy slots [1, 2, 3]
        dest_reorder = self.client.post(
            "/api/modules/reorder/",
            {"level_id": self.level_11.id, "module_ids": [self.mod_a.id, self.mod_y.id, self.mod_x.id]},
            format="json",
        )
        self.assertEqual(dest_reorder.status_code, status.HTTP_200_OK)
        self.mod_a.refresh_from_db()
        self.mod_y.refresh_from_db()
        self.mod_x.refresh_from_db()
        self.assertEqual([self.mod_a.order, self.mod_y.order, self.mod_x.order], [1, 2, 3])

        # Reorder source Level 1 (has non-contiguous slots 2, 3): [mod_c, mod_b] -> slots [2, 3]
        src_reorder = self.client.post(
            "/api/modules/reorder/",
            {"level_id": self.level_1.id, "module_ids": [mod_c.id, self.mod_b.id]},
            format="json",
        )
        self.assertEqual(src_reorder.status_code, status.HTTP_200_OK)
        mod_c.refresh_from_db()
        self.mod_b.refresh_from_db()
        self.assertEqual([mod_c.order, self.mod_b.order], [2, 3])

    def test_10_unauthorized_users_receive_403_or_401(self):
        """Trainers and Learners receive 403 Forbidden; unauthenticated receives 403/401."""
        url = f"/api/modules/{self.mod_a.id}/"
        payload = {"level": self.level_11.id}

        # Trainer -> 403
        self.client.force_authenticate(user=self.trainer)
        res_tr = self.client.patch(url, payload, format="json")
        self.assertEqual(res_tr.status_code, status.HTTP_403_FORBIDDEN)

        # Learner -> 403
        self.client.force_authenticate(user=self.learner)
        res_lr = self.client.patch(url, payload, format="json")
        self.assertEqual(res_lr.status_code, status.HTTP_403_FORBIDDEN)

        # Unauthenticated -> 403 (SessionAuthentication) or 401
        self.client.force_authenticate(user=None)
        res_anon = self.client.patch(url, payload, format="json")
        self.assertIn(res_anon.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

        # Verify module unchanged
        self.mod_a.refresh_from_db()
        self.assertEqual(self.mod_a.level_id, self.level_1.id)
        self.assertEqual(self.mod_a.order, 1)
