import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("public_audit", Path(__file__).resolve().parents[1] / "scripts/audit-public.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class CommitIdentityAuditTests(unittest.TestCase):
    def findings(self, address):
        result = set()
        audit.scan("metadata", b"Contributor <" + address + b">", result)
        return result

    def test_github_generated_merge_identity_is_public(self):
        self.assertEqual(self.findings(b"noreply@github.com"), set())
        self.assertEqual(self.findings(b"NOREPLY@GITHUB.COM"), set())

    def test_other_github_addresses_are_still_flagged(self):
        for mailbox in (b"contributor", b"not-noreply", b"noreply+other"):
            with self.subTest(mailbox=mailbox):
                self.assertEqual(self.findings(mailbox + b"@" + b"github.com"), {("metadata", "non-example-email")})

    def test_user_privacy_addresses_do_not_allow_personal_mail(self):
        self.assertEqual(self.findings(b"123+contributor@users.noreply.github.com"), set())
        self.assertEqual(self.findings(b"person" + b"@" + b"mail.com"), {("metadata", "non-example-email")})
