"""
Automated tests for:
- Requirement 1: Edit Active Learner Groups (name, candidate_type, learners, trainers, atomicity, permissions).
- Requirement 2: Optional Candidate Type when creating/editing Learner Groups.
- Requirements 3 & 4: Universal Training Repository attach (without submodule/category) and private file preview permissions.
"""
import tempfile
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import (
    CandidateType,
    CourseLevel,
    GroupMembership,
    LearnerGroup,
    Module,
    PublicationStatus,
    TrainerGroupAssignment,
    TrainingFile,
)

User = get_user_model()
TEMP_MEDIA_ROOT = tempfile.mkdtemp(prefix="lms_group_edit_test_")


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class GroupEditAndOptionalCandidateTypeTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin_ge",
            email="admin_ge@people-prime.com",
            password="Password123!",
            role=User.Role.ADMIN,
        )
        self.trainer_1 = User.objects.create_user(
            username="trainer_ge_1",
            email="trainer_ge_1@people-prime.com",
            password="Password123!",
            role=User.Role.TRAINER,
            first_name="Trainer",
            last_name="One",
        )
        self.trainer_2 = User.objects.create_user(
            username="trainer_ge_2",
            email="trainer_ge_2@people-prime.com",
            password="Password123!",
            role=User.Role.TRAINER,
            first_name="Trainer",
            last_name="Two",
        )
        self.learner_1 = User.objects.create_user(
            username="learner_ge_1",
            email="learner_ge_1@people-prime.com",
            password="Password123!",
            role=User.Role.LEARNER,
        )
        self.learner_2 = User.objects.create_user(
            username="learner_ge_2",
            email="learner_ge_2@people-prime.com",
            password="Password123!",
            role=User.Role.LEARNER,
        )
        self.inactive_learner = User.objects.create_user(
            username="learner_ge_inactive",
            email="learner_ge_inactive@people-prime.com",
            password="Password123!",
            role=User.Role.LEARNER,
            is_active=False,
        )

        self.ct_a = CandidateType.objects.create(name="Campus Fresher", code="CT_CF")
        self.ct_b = CandidateType.objects.create(name="Lateral Hire", code="CT_LH")

        self.group = LearnerGroup.objects.create(
            name="Initial Cohort",
            code="INIT_COHORT",
            candidate_type=self.ct_a,
        )
        GroupMembership.objects.create(group=self.group, learner=self.learner_1, is_active=True)
        TrainerGroupAssignment.objects.create(group=self.group, trainer=self.trainer_1, is_active=True)

    # ---- Requirement 2: Optional Candidate Type ----

    def test_create_group_without_candidate_type_succeeds(self):
        self.client.force_authenticate(user=self.admin)

        res_omitted = self.client.post(
            "/api/learner-groups/",
            {"name": "No Type Group A"},
            format="json",
        )
        self.assertEqual(res_omitted.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(res_omitted.data["candidate_type"])
        self.assertIsNone(res_omitted.data["candidate_type_name"])

        res_null = self.client.post(
            "/api/learner-groups/",
            {"name": "No Type Group B", "candidate_type": None},
            format="json",
        )
        self.assertEqual(res_null.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(res_null.data["candidate_type"])

        # Existing group with candidate_type remains unchanged
        self.group.refresh_from_db()
        self.assertEqual(self.group.candidate_type_id, self.ct_a.id)

    def test_create_group_with_valid_and_invalid_candidate_type(self):
        self.client.force_authenticate(user=self.admin)

        res_ok = self.client.post(
            "/api/learner-groups/",
            {"name": "Typed Group", "candidate_type": self.ct_b.id},
            format="json",
        )
        self.assertEqual(res_ok.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_ok.data["candidate_type"], self.ct_b.id)
        self.assertEqual(res_ok.data["candidate_type_name"], "Lateral Hire")

        res_bad = self.client.post(
            "/api/learner-groups/",
            {"name": "Bad Type Group", "candidate_type": 999999},
            format="json",
        )
        self.assertEqual(res_bad.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("candidate_type", res_bad.data)

    # ---- Requirement 1: Edit Active Learner Group ----

    def test_admin_can_edit_group_name_candidate_type_learners_and_trainers(self):
        self.client.force_authenticate(user=self.admin)

        # Update name, change candidate_type, swap learners (add learner_2, keep learner_1), add trainer_2
        res = self.client.patch(
            f"/api/learner-groups/{self.group.id}/",
            {
                "name": "Updated Cohort Name",
                "candidate_type": self.ct_b.id,
                "learner_ids": [self.learner_1.id, self.learner_2.id, self.learner_2.id],  # dup deduplicated
                "trainer_ids": [self.trainer_1.id, self.trainer_2.id],
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["name"], "Updated Cohort Name")
        self.assertEqual(res.data["candidate_type"], self.ct_b.id)
        self.assertEqual(res.data["learners_count"], 2)
        self.assertEqual(res.data["trainers_count"], 2)

        # Clear candidate_type to null, remove learner_1 and trainer_1
        res_clear = self.client.patch(
            f"/api/learner-groups/{self.group.id}/",
            {
                "candidate_type": None,
                "learner_ids": [self.learner_2.id],
                "trainer_ids": [self.trainer_2.id],
            },
            format="json",
        )
        self.assertEqual(res_clear.status_code, status.HTTP_200_OK)
        self.assertIsNone(res_clear.data["candidate_type"])
        self.assertIsNone(res_clear.data["candidate_type_name"])
        self.assertEqual(
            set(GroupMembership.objects.filter(group=self.group).values_list("learner_id", flat=True)),
            {self.learner_2.id},
        )
        self.assertEqual(
            set(TrainerGroupAssignment.objects.filter(group=self.group).values_list("trainer_id", flat=True)),
            {self.trainer_2.id},
        )

    def test_edit_group_rejects_invalid_assignments_atomically(self):
        self.client.force_authenticate(user=self.admin)

        # Trainer in learner_ids -> 400 and group name is NOT updated
        res_bad_learner = self.client.patch(
            f"/api/learner-groups/{self.group.id}/",
            {"name": "Should Rollback", "learner_ids": [self.trainer_1.id]},
            format="json",
        )
        self.assertEqual(res_bad_learner.status_code, status.HTTP_400_BAD_REQUEST)
        self.group.refresh_from_db()
        self.assertEqual(self.group.name, "Initial Cohort")

        # Inactive learner in learner_ids -> 400
        res_inactive = self.client.patch(
            f"/api/learner-groups/{self.group.id}/",
            {"learner_ids": [self.inactive_learner.id]},
            format="json",
        )
        self.assertEqual(res_inactive.status_code, status.HTTP_400_BAD_REQUEST)

        # Learner in trainer_ids -> 400
        res_bad_trainer = self.client.patch(
            f"/api/learner-groups/{self.group.id}/",
            {"trainer_ids": [self.learner_1.id]},
            format="json",
        )
        self.assertEqual(res_bad_trainer.status_code, status.HTTP_400_BAD_REQUEST)

    def test_partial_patch_preserves_omitted_candidate_type_and_assignments(self):
        self.client.force_authenticate(user=self.admin)

        res = self.client.patch(
            f"/api/learner-groups/{self.group.id}/",
            {"name": "Renamed Cohort Only"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["name"], "Renamed Cohort Only")
        self.assertEqual(res.data["candidate_type"], self.ct_a.id)
        self.assertEqual(res.data["candidate_type_name"], "Campus Fresher")
        self.assertEqual(res.data["learners_count"], 1)
        self.assertEqual(res.data["trainers_count"], 1)

        self.group.refresh_from_db()
        self.assertEqual(self.group.name, "Renamed Cohort Only")
        self.assertEqual(self.group.candidate_type_id, self.ct_a.id)
        self.assertEqual(
            set(GroupMembership.objects.filter(group=self.group).values_list("learner_id", flat=True)),
            {self.learner_1.id},
        )
        self.assertEqual(
            set(TrainerGroupAssignment.objects.filter(group=self.group).values_list("trainer_id", flat=True)),
            {self.trainer_1.id},
        )

    def test_explicit_empty_assignment_lists_clear_learners_and_trainers(self):
        self.client.force_authenticate(user=self.admin)

        res = self.client.patch(
            f"/api/learner-groups/{self.group.id}/",
            {"learner_ids": [], "trainer_ids": []},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["learners_count"], 0)
        self.assertEqual(res.data["trainers_count"], 0)

        self.group.refresh_from_db()
        self.assertEqual(self.group.name, "Initial Cohort")
        self.assertEqual(self.group.candidate_type_id, self.ct_a.id)
        self.assertFalse(GroupMembership.objects.filter(group=self.group).exists())
        self.assertFalse(TrainerGroupAssignment.objects.filter(group=self.group).exists())

    def test_inactive_trainer_is_rejected_and_existing_assignments_preserved(self):
        inactive_trainer = User.objects.create_user(
            username="trainer_ge_inactive",
            email="trainer_ge_inactive@people-prime.com",
            password="Password123!",
            role=User.Role.TRAINER,
            is_active=False,
        )
        self.client.force_authenticate(user=self.admin)

        res = self.client.patch(
            f"/api/learner-groups/{self.group.id}/",
            {"name": "Should Not Persist", "trainer_ids": [inactive_trainer.id]},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("trainer_ids", res.data)

        self.group.refresh_from_db()
        self.assertEqual(self.group.name, "Initial Cohort")
        self.assertEqual(
            set(GroupMembership.objects.filter(group=self.group).values_list("learner_id", flat=True)),
            {self.learner_1.id},
        )
        self.assertEqual(
            set(TrainerGroupAssignment.objects.filter(group=self.group).values_list("trainer_id", flat=True)),
            {self.trainer_1.id},
        )

    def test_unauthorized_users_cannot_edit_group_and_delete_still_works(self):
        # Trainer -> 403
        self.client.force_authenticate(user=self.trainer_1)
        res_t = self.client.patch(f"/api/learner-groups/{self.group.id}/", {"name": "Hacked"}, format="json")
        self.assertEqual(res_t.status_code, status.HTTP_403_FORBIDDEN)

        # Learner -> 403
        self.client.force_authenticate(user=self.learner_1)
        res_l = self.client.patch(f"/api/learner-groups/{self.group.id}/", {"name": "Hacked"}, format="json")
        self.assertEqual(res_l.status_code, status.HTTP_403_FORBIDDEN)

        # Unauthenticated -> 401/403
        self.client.logout()
        res_anon = self.client.patch(f"/api/learner-groups/{self.group.id}/", {"name": "Hacked"}, format="json")
        self.assertIn(res_anon.status_code, [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN])

        # Admin delete still works
        self.client.force_authenticate(user=self.admin)
        res_del = self.client.delete(f"/api/learner-groups/{self.group.id}/")
        self.assertEqual(res_del.status_code, status.HTTP_204_NO_CONTENT)

    # ---- Requirements 3 & 4: Repository Attach & Private Preview Permissions ----

    def test_repository_attach_without_submodule_or_category_and_preview_permissions(self):
        pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"
        tfile = TrainingFile.objects.create(
            file=SimpleUploadedFile("repo_doc.pdf", pdf_bytes, content_type="application/pdf"),
            filename="repo_doc.pdf",
            file_type="PDF",
            file_size=len(pdf_bytes),
            uploaded_by=self.admin,
        )
        cat = CourseLevel.objects.create(course=None, name="Repo Track", order=50)
        mod = Module.objects.create(course=None, level=cat, name="Repo Module", order=1, status=PublicationStatus.PUBLISHED)

        # Admin attaches file with only training_file + module (no submodule, default category)
        self.client.force_authenticate(user=self.admin)
        attach_res = self.client.post(
            "/api/admin/training-file-mappings/",
            {"file_id": tfile.id, "module": mod.id, "notes": "Attached without submodule/category"},
            format="json",
        )
        self.assertEqual(attach_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(attach_res.data["module"], mod.id)
        self.assertIsNone(attach_res.data["submodule"])

        # Admin can preview private training file inline
        preview_url = f"/api/admin/training-files/{tfile.id}/download/"
        admin_prev = self.client.get(preview_url)
        self.assertEqual(admin_prev.status_code, status.HTTP_200_OK)

        # Non-admin users are denied access to admin repository file endpoint
        for non_admin in (self.trainer_1, self.learner_1):
            self.client.force_authenticate(user=non_admin)
            self.assertEqual(self.client.get(preview_url).status_code, status.HTTP_403_FORBIDDEN)

        self.client.logout()
        self.assertIn(self.client.get(preview_url).status_code, [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN])
