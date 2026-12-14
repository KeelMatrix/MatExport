import copy
import unittest

from package_contract import ID, URL, validate_metadata, validate_release


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {"schemaVersion": 1, "packages": {ID: {"visibility": "public-product", "role": "primary"}}}
        self.projects = [{"IsPackable": "true", "PackageId": ID, "RepositoryUrl": URL, "PackageProjectUrl": URL,
                          "TargetFramework": "net8.0", "PackageTags": "keelmatrix-public-product;keelmatrix-primary;dotnet"}]

    def test_valid(self):
        validate_metadata(self.manifest, self.projects)

    def test_rejects_missing_or_orphan_entry(self):
        for packages in ({}, {**self.manifest["packages"], "Orphan": {"visibility": "public-product", "role": "secondary"}}):
            with self.subTest(packages=packages), self.assertRaises(ValueError):
                validate_metadata({"schemaVersion": 1, "packages": packages}, self.projects)

    def test_rejects_invalid_urls_and_sentinels(self):
        for key, value in (("PackageProjectUrl", URL + "/wrong"), ("RepositoryUrl", URL + "/wrong"),
                           ("PackageTags", "keelmatrix-public-product"), ("PackageTags", "keelmatrix-primary"),
                           ("PackageTags", "keelmatrix-public-product;keelmatrix-primary;keelmatrix-primary"),
                           ("PackageTags", "keelmatrix-public-product;keelmatrix-public-product;keelmatrix-primary"),
                           ("PackageTags", self.projects[0]["PackageTags"] + ";keelmatrix-internal-package")):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_metadata(self.manifest, [{**self.projects[0], key: value}])

    def test_rejects_conflicting_classification_or_primary_count(self):
        for key, value in (("visibility", "internal-package"), ("role", "secondary")):
            manifest = copy.deepcopy(self.manifest)
            manifest["packages"][ID][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_metadata(manifest, self.projects)
        manifest = copy.deepcopy(self.manifest)
        manifest["packages"]["Other"] = manifest["packages"][ID]
        with self.assertRaises(ValueError):
            validate_metadata(manifest, self.projects + [{**self.projects[0], "PackageId": "Other"}])


class ReleaseTests(unittest.TestCase):
    def test_valid(self):
        install = f"## Install\n\ndotnet add package {ID} --version 0.1.0"
        validate_release("v0.1.0", "0.1.0", "## [0.1.0] — 2026-12-14\n\n- Export matrices.", install, install)

    def test_rejects_wrong_versions_markers_and_release_dates(self):
        install = f"## Install\n\ndotnet add package {ID} --version 0.1.0"
        changelog = "## [0.1.0] — 2026-12-14\n\n- Export matrices."
        for tag, log, root, packed in (
            ("0.1.0", changelog, install, install),
            ("v0.1.1", changelog, install, install),
            ("v0.1.0-rc", changelog, install, install),
            ("v0.1.0", changelog.replace("0.1.0", "0.1.1"), install, install),
            ("v0.1.0", changelog.replace("2026-12-14", "2026-02-30"), install, install),
            ("v0.1.0", changelog.replace("2026-12-14", "Planned"), install, install),
            ("v0.1.0", "## [Unreleased]\n" + changelog, install, install),
            ("v0.1.0", changelog, "Status: Unreleased\n" + install, install),
            ("v0.1.0", changelog, install, "## Installation (Coming Soon)\n" + install),
            ("v0.1.0", changelog, install, install.replace("0.1.0", "0.1.1")),
        ):
            with self.subTest(tag=tag, log=log, root=root, packed=packed), self.assertRaises(ValueError):
                validate_release(tag, "0.1.0", log, root, packed)


if __name__ == "__main__":
    unittest.main()
