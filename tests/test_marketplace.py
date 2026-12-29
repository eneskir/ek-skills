"""The list, the page and the folders name the same skills, and "everything" holds all of them."""

import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def manifest(folder):
    return json.loads(read(f"{folder}/.claude-plugin/plugin.json"))


class MarketplaceTest(unittest.TestCase):
    def setUp(self):
        self.market = json.loads(read(".claude-plugin/marketplace.json"))
        entries = {entry["name"]: entry["source"] for entry in self.market["plugins"]}
        self.assertEqual(len(entries), len(self.market["plugins"]), "a name is listed twice")
        self.own = {name: source for name, source in entries.items() if isinstance(source, str) and name != "everything"}
        self.assertEqual(len(self.own) + 1, len(entries), "every skill is in this repository")
        self.assertEqual(entries["everything"], "./everything")

    def test_the_folders_and_the_list_agree(self):
        folders = {path.name for path in (ROOT / "skills").iterdir() if path.is_dir()}
        self.assertEqual(self.own, {name: f"./skills/{name}" for name in folders})

    def test_the_page_and_the_list_agree(self):
        page = read("README.md")
        self.assertEqual(set(re.findall(r"(?m)^\| \[([^\]]+)\]\(skills/\1\)", page)), set(self.own))
        self.assertIn(f"@{self.market['name']}\n", page)

    def test_everything_is_everything(self):
        self.assertEqual(sorted(manifest("everything")["dependencies"]), sorted(self.own))


class SkillTest(unittest.TestCase):
    @unittest.skipUnless((ROOT / ".git").exists(), "needs git")
    def test_no_file_is_a_link(self):
        listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-s"], capture_output=True, text=True, encoding="utf-8", check=True).stdout
        self.assertTrue(listed)
        self.assertEqual([line for line in listed.splitlines() if line.startswith("120000")], [])

    def test_every_skill(self):
        for folder in sorted(path for path in (ROOT / "skills").iterdir() if path.is_dir()):
            with self.subTest(folder.name):
                text = read(f"skills/{folder.name}/SKILL.md")
                head = re.match(r"---\nname: (\S+)\ndescription: (.+)\n---\n", text)
                self.assertTrue(head, "the head holds a name and one line of description, nothing else")
                self.assertEqual(head[1], folder.name)
                # A plain value with ": " in it breaks the whole head, and the skill is silently left out.
                if head[2].startswith('"'):
                    json.loads(head[2])
                else:
                    self.assertNotIn(": ", head[2])
                self.assertLessEqual(len(head[2]), 1026)
                plugin = manifest(f"skills/{folder.name}")
                self.assertEqual(plugin["name"], folder.name)
                self.assertRegex(plugin["version"], r"^\d+\.\d+\.\d+$")
                self.assertIn(f"/plugin install {folder.name}@ek-skills\n", read(f"skills/{folder.name}/README.md"))

    def test_links(self):
        pages = [ROOT / "README.md", *(ROOT / "skills").rglob("*.md")]
        self.assertGreater(len(pages), 2)
        for page in pages:
            text = page.read_text(encoding="utf-8")
            self.assertNotIn(chr(0x2014), text, page)
            for link in re.findall(r"\]\((?!https?://)([^)]+)\)", text):
                with self.subTest(page=page.relative_to(ROOT).as_posix(), link=link):
                    path, _, anchor = link.partition("#")
                    target = page.parent / path if path else page
                    self.assertTrue(target.exists())
                    if anchor:
                        headings = re.findall(r"(?m)^#+ (.+)$", read(target))
                        self.assertIn(anchor, [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings])

    def test_scripts_named_in_a_skill_exist(self):
        for page in (ROOT / "skills").glob("*/SKILL.md"):
            for script in set(re.findall(r"\b[\w.-]+\.py\b", read(page))):
                with self.subTest(skill=page.parent.name, script=script):
                    folder = ROOT / "skills/ask-the-crew" if page.parent.name == "hill-climb" and script == "council.py" else page.parent
                    self.assertTrue((folder / script).is_file())


if __name__ == "__main__":
    unittest.main()
