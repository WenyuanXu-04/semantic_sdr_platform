"""@req REQ-33 @req REQ-34 @req REQ-35 @req REQ-36

Check documentary evidence boundaries without accepting a planned test as PASS.
"""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODULES = ("applications", "adapters", "link", "phy", "hardware", "metrics",
           "models", "configs", "tests", "logger")


class TraceabilityTests(unittest.TestCase):
    def test_every_requirement_has_an_acceptance_definition_and_matrix_row(self):
        identifiers = []
        for module in MODULES:
            directory = ROOT / module / "docs"
            for filename in ("readme.md", "L1-requirements.md", "L2-architecture.md"):
                self.assertTrue((directory / filename).is_file())
            text = (directory / "L1-requirements.md").read_text()
            declared = re.findall(r"^### @req (REQ-\d+) ", text, re.M)
            matrix = re.findall(r"^\| (REQ-\d+) \|", text, re.M)
            self.assertEqual(declared, matrix, module)
            identifiers.extend(declared)
            for section in re.split(r"^### @req ", text, flags=re.M)[1:]:
                for label in ("需求状态：", "功能描述：", "验收条件 / TC-", "错误语义：", "相关对外状态："):
                    self.assertIn(label, section)
        self.assertEqual(len(identifiers), len(set(identifiers)))

    def test_written_test_and_implementation_links_exist(self):
        for module in MODULES:
            path = ROOT / module / "docs/L1-requirements.md"
            for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", path.read_text()):
                if "://" not in target:
                    self.assertTrue((path.parent / target.split("#")[0]).exists(), target)

    def test_real_hardware_test_requires_explicit_opt_in(self):
        text = (ROOT / "tests/test_sessions.py").read_text()
        self.assertIn('os.environ.get("SEMANTIC_SDR_RUN_E310_TESTS") == "1"', text)
        self.assertIn('os.environ.get("SEMANTIC_SDR_RUN_LOOPBACK_TESTS") == "1"', text)


if __name__ == "__main__":
    unittest.main()
