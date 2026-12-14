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
    version = "0.1.0"
    tag = "v0.1.0"
    heading = "## [0.1.0] - 2026-12-14"
    entry = f"{heading}\n\n### Added\n\n- Export matrices.\n"
    command = f"dotnet add package {ID} --version 0.1.0"
    install = f"## Install\n\n```sh\n{command}\n```\n"

    def test_valid_with_separate_unreleased_section(self):
        for unreleased in ("", "## [Unreleased]\n\n", "## [Unreleased]\n\n- TBD for the next release.\n\n"):
            with self.subTest(unreleased=unreleased):
                validate_release(self.tag, self.version, unreleased + self.entry, self.install, self.install)

    def test_rejects_wrong_tag_or_release_entry(self):
        for tag in ("0.1.0", "v0.1.1", "v0.1.0-rc"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                validate_release(tag, self.version, self.entry, self.install, self.install)
        for changelog in (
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
            self.entry + "\n> Pending.\n",
            self.entry + "\n> [!NOTE]\n> TBD\n",
            "## [Unreleased]\n\n### [0.1.0] - 2026-12-14\n\n- Export matrices.\n",
        ):
            with self.subTest(changelog=changelog), self.assertRaises(ValueError):
                validate_release(self.tag, self.version, changelog, self.install, self.install)

    def test_rejects_independently_invalid_root_and_packed_readmes(self):
        for readme in (
            "![Status: Unreleased](https://img.shields.io/badge/Status-Unreleased-yellow)\n" + self.install,
            "## Installation (Coming Soon)\n" + self.install,
            "> [!IMPORTANT]\n> This project has not yet\n> been released.\n" + self.install,
            "This project has not yet\nbeen released.\n" + self.install,
            self.install.replace("## Install", "## Usage"),
            self.install.replace("0.1.0", "0.1.1"),
            self.install.replace(self.command, "dotnet add package Wrong") + f"\n## Usage\n\n```sh\n{self.command}\n```\n",
            self.install.replace(self.command, "dotnet add package Wrong") + f"\n> `{self.command}`\n",
            f"## Install\n\n`{self.command}`\n",
            self.install.replace("```sh", "```text"),
            f"## Example\n\n````markdown\n{self.install}````\n",
            self.install + "\n```sh\ndotnet add package Wrong\n```\n",
        ):
            for root, packed in ((readme, self.install), (self.install, readme)):
                with self.subTest(root=root, packed=packed), self.assertRaises(ValueError):
                    validate_release(self.tag, self.version, self.entry, root, packed)


if __name__ == "__main__":
    unittest.main()
