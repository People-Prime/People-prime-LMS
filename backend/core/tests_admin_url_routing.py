"""
Regression tests for Django Admin vs. React LMS Admin URL separation.
Verifies:
- Django built-in Admin is registered at /django-admin/ (not /admin/).
- /admin/ is not claimed by Django so Nginx/SPA fallback serves React LMS Admin.
- /api/* endpoints continue responding normally.
"""
from django.test import TestCase
from django.urls import Resolver404, resolve, reverse


class AdminURLRoutingRegressionTests(TestCase):
    def test_django_admin_resolves_at_django_admin_prefix(self):
        self.assertEqual(reverse("admin:index"), "/django-admin/")
        self.assertEqual(reverse("admin:login"), "/django-admin/login/")

        match = resolve("/django-admin/")
        self.assertEqual(match.app_name, "admin")
        self.assertEqual(match.url_name, "index")

        login_match = resolve("/django-admin/login/")
        self.assertEqual(login_match.app_name, "admin")
        self.assertEqual(login_match.url_name, "login")

        res = self.client.get("/django-admin/")
        self.assertEqual(res.status_code, 302)
        self.assertIn("/django-admin/login/", res["Location"])

    def test_old_admin_route_is_not_registered_in_django(self):
        with self.assertRaises(Resolver404):
            resolve("/admin/")

        with self.assertRaises(Resolver404):
            resolve("/admin/login/")

    def test_api_endpoints_remain_intact(self):
        health_res = self.client.get("/api/health/")
        self.assertEqual(health_res.status_code, 200)
