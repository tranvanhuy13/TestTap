import unittest

from app.core.navigation import login_return_to


class LoginNavigationTests(unittest.TestCase):
    def test_admin_and_account_destinations_survive_login(self):
        for path in ("/", "/history", "/progress", "/admin/crawl", "/admin/members", "/admin/results", "/admin/activity"):
            with self.subTest(path=path):
                self.assertEqual(login_return_to(path), path)

    def test_external_and_unrecognised_destinations_fall_back_to_library(self):
        for path in ("https://example.com", "//example.com", "/admin", "/admin/users", "/history?next=//example.com", "/admin/members/../crawl", "", "/%2fexample.com"):
            with self.subTest(path=path):
                self.assertEqual(login_return_to(path), "/")
