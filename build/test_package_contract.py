import copy
import unittest

from package_contract import ID, URL, validate_metadata, validate_release


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {"schemaVersion": 1, "packages": {ID: {"visibility": "public-product", "role": "primary"}}}
        self.projects = [{"IsPackable": "true", "PackageId": ID, "RepositoryUrl": URL, "PackageProjectUrl": URL,
                          "TargetFramework": "net8.0", "PackageTags": "keelmatrix-public-product;keelmatrix-primary;dotnet"}]

    def test_valid(self):
        for tags in (self.projects[0]["PackageTags"], "keelmatrix-public-product keelmatrix-primary; dotnet"):
            with self.subTest(tags=tags):
                validate_metadata(self.manifest, [{**self.projects[0], "PackageTags": tags}])

    def test_rejects_missing_or_orphan_entry(self):
        for packages in ({}, {**self.manifest["packages"], "Orphan": {"visibility": "public-product", "role": "component"}}):
            with self.subTest(packages=packages), self.assertRaises(ValueError):
                validate_metadata({"schemaVersion": 1, "packages": packages}, self.projects)

    def test_rejects_invalid_urls_and_sentinels(self):
        for key, value in (("PackageProjectUrl", URL + "/wrong"), ("RepositoryUrl", URL + "/wrong"),
                           ("PackageTags", "keelmatrix-public-product"), ("PackageTags", "keelmatrix-primary"),
                           ("PackageTags", "keelmatrix-public-product;keelmatrix-primary;keelmatrix-primary"),
                           ("PackageTags", "keelmatrix-public-product;keelmatrix-public-product;keelmatrix-primary"),
                           ("PackageTags", "keelmatrix-public-product;keelmatrix-component"),
                           ("PackageTags", "keelmatrix-internal-package;keelmatrix-primary"),
                           ("PackageTags", self.projects[0]["PackageTags"] + ";keelmatrix-internal-package"),
                           ("PackageTags", self.projects[0]["PackageTags"] + ";keelmatrix-component"),
                           ("PackageTags", self.projects[0]["PackageTags"] + ";keelmatrix-component;keelmatrix-component"),
                           ("PackageTags", self.projects[0]["PackageTags"] + ";keelmatrix-secondary"),
                           ("PackageTags", self.projects[0]["PackageTags"] + ";KeelMatrix-Component")):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_metadata(self.manifest, [{**self.projects[0], key: value}])

    def test_rejects_conflicting_classification_or_primary_count(self):
        for key, value in (("visibility", "internal-package"), ("visibility", "public"),
                           ("role", "component"), ("role", "secondary")):
            manifest = copy.deepcopy(self.manifest)
            manifest["packages"][ID][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_metadata(manifest, self.projects)
        manifest = copy.deepcopy(self.manifest)
        manifest["packages"]["Other"] = manifest["packages"][ID]
        with self.assertRaises(ValueError):
            validate_metadata(manifest, self.projects + [{**self.projects[0], "PackageId": "Other"}])


class ReleaseTests(unittest.TestCase):
    project = {"PackageId": ID, "Version": "0.1.0", "PackageVersion": "0.1.0"}
    heading = "## [0.1.0] - 2026-12-14"
    entry = f"{heading}\n\n### Added\n\n- Export matrices.\n"
    unreleased = "## [Unreleased]\n\n"
    changelog = unreleased + entry
    command = f"dotnet add package {ID} --version 0.1.0"
    install = f"## Install\n\n```sh\n{command}\n```\n"

    def test_valid_with_separate_unreleased_section(self):
        for upcoming in ("", "- TBD for the next release.\n\n"):
            for order in ("add package", "package add"):
                with self.subTest(upcoming=upcoming, order=order):
                    readme = self.install.replace("add package", order)
                    validate_release("v0.1.0", self.project, self.unreleased + upcoming + self.entry, readme, readme)

    def test_valid_with_standalone_comments_and_fenced_examples(self):
        changelog = self.changelog + f"\n<!--\n{self.entry}-->\n\n~~~~markdown\n{self.entry}~~~~~\n"
        readme = "<!--\n## Install\nThe package is not yet released.\n-->\n" + self.install
        validate_release("v0.1.0", self.project, changelog, readme, readme)

    def test_hidden_or_example_bullets_do_not_satisfy_the_release_entry(self):
        for opening, closing in (("<!--", "-->"), ("```markdown", "```"), ("~~~~", "~~~~~")):
            changelog = f"{self.unreleased}{self.heading}\n\n### Added\n\n{opening}\n- Export matrices.\n{closing}\n"
            with self.subTest(opening=opening), self.assertRaisesRegex(ValueError, "CHANGELOG.md:.*Added"):
                validate_release("v0.1.0", self.project, changelog, self.install, self.install)

    def test_rejects_stale_install_alongside_the_correct_one(self):
        for marker in ("```", "~~~~"):
            for language in ("", "sh", "bash", "zsh", "fish", "shell", "console", "shell-session",
                             "powershell", "pwsh", "cmd", "bat"):
                valid = f"## Install\n\n{marker}{language}\n{self.command}\n{marker}\n"
                validate_release("v0.1.0", self.project, self.changelog, valid, valid)
                for order in ("add package", "package add"):
                    stale = f"dotnet {order} {ID} --version 0.0.9"
                    with self.subTest(marker=marker, language=language, order=order):
                        self.assert_rejects_readme(valid + f"\n{marker}{language}\n{stale}\n{marker}\n")
                        self.assert_rejects_readme(valid.replace(self.command, f"{self.command}\n{stale}"))

    def test_uses_evaluated_project_identity_and_version(self):
        project = {"PackageId": "Example.Library", "Version": "2.0.1", "PackageVersion": "2.0.1"}
        changelog = self.changelog.replace("0.1.0", "2.0.1")
        readme = self.install.replace(ID, "Example.Library").replace("0.1.0", "2.0.1")
        validate_release("v2.0.1", project, changelog, readme, readme)
        with self.assertRaisesRegex(ValueError, "PackageVersion and Version disagree"):
            validate_release("v2.0.1", {**project, "PackageVersion": "2.0.2"}, changelog, readme, readme)

    def test_rejects_wrong_tag_or_release_entry(self):
        for tag in ("0.1.0", "v0.1.1", "v0.1.0-rc"):
            with self.subTest(tag=tag), self.assertRaisesRegex(ValueError, "Release tag and package version disagree"):
                validate_release(tag, self.project, self.changelog, self.install, self.install)
        with self.assertRaisesRegex(ValueError, "CHANGELOG.md:.*Unreleased"):
            validate_release("v0.1.0", self.project, self.entry, self.install, self.install)
        for entry in (
            self.entry.replace("0.1.0", "0.1.1"),
            self.entry.replace("2026-12-14", "2026-02-30"),
            self.entry.replace("2026-12-14", "Planned"),
            self.entry + "\n" + self.entry,
            self.entry + "\n## [0.1.0] - Planned\n",
            self.entry + "\n## [Unreleased]\n",
            self.heading,
            self.heading + "\n\n### Added\n\n",
            self.entry.replace("Added", "Fixed"),
            self.entry + "\n### Fixed\n\n- Fix a bug.\n",
            self.entry + "\n### Added\n\n- Export again.\n",
            self.entry + "\nThe release is planned for next week.\n",
            self.entry + "\n- This version has not yet\n  been published.\n",
            self.entry + "\n- Planned\n",
            self.entry + "\n- Export is now available.\n",
            self.entry + "\n> Pending.\n",
            self.entry + "\n> [!NOTE]\n> TBD\n",
            self.entry.replace("## [0.1.0]", "### [0.1.0]"),
            self.entry.replace("Export matrices.", "!!!"),
            self.entry.replace("Export matrices.", "<span hidden>Export matrices.</span>"),
            self.entry.replace("Export matrices.", "<!-- comment only -->"),
            self.entry + "\n[0.1.0] - Planned\n------------------\n",
            self.entry + "\n```markdown\n",
            self.entry + "\n<!--\n",
        ):
            with self.subTest(entry=entry), self.assertRaisesRegex(ValueError, "CHANGELOG.md:"):
                validate_release("v0.1.0", self.project, self.unreleased + entry, self.install, self.install)

    def assert_rejects_readme(self, readme):
        for path, root, packed in (("README.md", readme, self.install),
                                   (f"src/{ID}/README.md", self.install, readme)):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "^" + path.replace(".", r"\.") + ":"):
                validate_release("v0.1.0", self.project, self.changelog, root, packed)

    def test_rejects_independently_invalid_root_and_packed_readmes(self):
        for readme in (
            "![Status: Unreleased](https://img.shields.io/badge/Status-Unreleased-yellow)\n" + self.install,
            "## Installation (Coming Soon)\n" + self.install,
            "> [!IMPORTANT]\n> This project has not yet\n> been released.\n" + self.install,
            "This project has not yet\nbeen released.\n" + self.install,
            "The package is not\nyet available on NuGet.org.\n" + self.install,
            "> The package is **not yet**\n> **available** on NuGet.org.\n" + self.install,
            self.install.replace("## Install", "## Usage"),
            self.install.replace("0.1.0", "0.1.1"),
            self.install.replace(self.command, "dotnet add package Wrong") + f"\n## Usage\n\n```sh\n{self.command}\n```\n",
            self.install.replace(self.command, "dotnet add package Wrong") + f"\n> `{self.command}`\n",
            f"## Install\n\n`{self.command}`\n",
            self.install.replace("```sh", "```text"),
            f"## Example\n\n````markdown\n{self.install}````\n",
            self.install + "\n```sh\ndotnet add package Wrong\n```\n",
            self.install + "\n## Usage\n\n```text\ndotnet package add Wrong\n```\n",
            self.install + f"\n> `{self.command}`\n",
            self.install.replace("```sh", "  ```sh"),
            self.install.replace("```sh", "```sh extra"),
        ):
            with self.subTest(readme=readme):
                self.assert_rejects_readme(readme)


if __name__ == "__main__":
    unittest.main()
