import copy
import itertools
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

    def test_non_markdown_line_separators_cannot_create_a_release_entry(self):
        for separator in ("\x00", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"):
            with self.subTest(separator=separator), self.assertRaisesRegex(ValueError, "CHANGELOG.md:.*line"):
                changelog = self.changelog.replace("\n", separator)
                validate_release("v0.1.0", self.project, changelog, self.install, self.install)
            self.assert_rejects_readme(self.install.replace("\n", separator), "line endings")

    def test_valid_markdown_line_boundaries_and_formatting(self):
        entry = self.changelog.replace(self.heading, self.heading + " ##")
        entry = entry.replace("Export matrices.", "**Export** [matrices](https://example.com)\n  in complete columns.")
        entry += "\n<!-- Separate comment -->\n\n* Write files.\n+ Choose a size.\n"
        readme = (self.install.replace("## Install", "## **Install** ##")
                  .replace(self.command, "\t" + self.command.replace(" ", " \t") + "  ")
                  .replace("\n```\n", "\n  ```` \n"))
        readme += ("\n## Usage\n\n[![Docs](https://example.com/badge)](https://example.com)\n\n"
                   "Run `dotnet new console`, or use the [guide][docs] for **setup**.\n\n"
                   "```sh\ndotnet build\n```\n\n[docs]: https://example.com/not-yet-released\n")
        for endings in (("\n",), ("\r\n",), ("\r",), ("\r\n", "\n", "\r")):
            def with_endings(text):
                return "".join(line + ending for line, ending in zip(text.split("\n"), itertools.cycle(endings)))

            with self.subTest(endings=endings):
                validate_release("v0.1.0", self.project, with_endings(entry), with_endings(readme), with_endings(readme))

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
            self.entry.replace("Export matrices.", "![Export matrices.](x)"),
            self.entry.replace("Export matrices.", "~~Export matrices.~~"),
            self.entry.replace("Export matrices.", "`Export`"),
            self.entry.replace("Export matrices.", "Release is **[planned](https://example.com)**."),
            self.entry.replace("Export matrices.", "Export matrices.\n  - Nested bullet."),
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

    def assert_rejects_readme(self, readme, diagnostic=""):
        for path, root, packed in (("README.md", readme, self.install),
                                   (f"src/{ID}/README.md", self.install, readme)):
            error = "^" + path.replace(".", r"\.") + ":.*" + diagnostic
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, error):
                validate_release("v0.1.0", self.project, self.changelog, root, packed)

    def test_competing_install_forms_in_each_readme(self):
        commands = (
            f"dotnet add MyProject.csproj package {ID} --version 0.0.9",
            rf'dotnet add "C:\Path With Spaces\App.csproj" package {ID} -v 0.0.9 --no-restore',
            rf"dotnet add './Path With Spaces/App.fsproj' package {ID} --version 0.0.9",
            rf"dotnet add Path\ With\ Spaces/App.vbproj package {ID} --version 0.0.9",
            f"dotnet package add {ID} --project App.csproj --source https://example.com/feed -v 0.0.9",
            f"Install-Package {ID} -Version 0.0.9",
            f"INSTALL-PACKAGE -Id '{ID}' -ProjectName App -Version:0.0.9",
        )
        for command in commands:
            for presentation in ("Use `{}`.", "```text\n{}\n```", "> `{}`"):
                with self.subTest(command=command, presentation=presentation):
                    self.assert_rejects_readme(self.install + "\n## Usage\n\n" + presentation.format(command) + "\n",
                                               "only the install command")
        self.assert_rejects_readme(self.install + f"\n> Use **dotnet add**\n> App.csproj package {ID} -v 0.0.9.\n",
                                   "only the install command")
        self.assert_rejects_readme(self.install + f"\n## Usage\n\n```sh\ndotnet add App.csproj \\\n  package {ID} -v 0.0.9\n```\n",
                                   "only the install command")

    def test_copy_ready_primary_command_requires_ascii_tokens_and_exact_arguments(self):
        for order in ("add package", "package add"):
            command = self.command.replace("add package", order)
            for replacement in (
                *(command.replace(" ", separator, 1) for separator in ("\u00a0", "\u2007", "\u2009", "\u202f", "\u3000")),
                command.replace("add", "аdd"),  # Cyrillic a
                command.replace("--version", "–version"),
                command.replace(ID, ID + "\u200b"),
                command.replace(ID, "Example.Library"),
                command.replace(" --version 0.1.0", ""),
                command + " --no-restore",
                "$ " + command,
                command.replace(" --version", "\n--version"),
            ):
                with self.subTest(order=order, replacement=replacement):
                    self.assert_rejects_readme(self.install.replace(self.command, replacement), "ASCII shell tokens")

    def test_availability_in_rendered_markdown_in_each_readme(self):
        for marker in (
            "> [!IMPORTANT]\n> This project has not yet been [released](https://example.com).\n"
            "> The NuGet package is not available [at this time](https://example.com).",
            "> The package will be\n> **[available](https://example.com)** after the release.",
            "> NuGet availability is [scheduled for December][date].\n\n[date]: https://example.com",
            "[![**Coming Soon**](https://example.com/badge)](https://example.com)",
            "![Status&#58; Unreleased](https://example.com/badge)",
            "## Installation ([Coming Soon][date])\n\n[date]: https://example.com",
            "## Usage\n\n```text\nPackage availability is pending.\n```",
        ):
            with self.subTest(marker=marker):
                self.assert_rejects_readme(self.install + "\n" + marker + "\n", "marks the package as unreleased")

    def test_ambiguous_readme_blocks_cannot_supply_or_hide_the_command(self):
        for readme in (
            self.install.replace("## Install", "## ~~Install~~"),
            self.install.replace("## Install", "Install\n-------"),
            self.install.replace("\n```\n", "\n"),
            self.install.replace("\n```\n", "\n~~~\n"),
            self.install.replace("\n```\n", "\n``` trailing text\n"),
            self.install + "\n<!-- Unclosed comment\n",
            "<!-- hidden --> ## Install\n" + self.install,
            self.install + "\n    dotnet build\n",
            self.install + "\n> ```sh\n> dotnet build\n> ```\n",
            "> " + self.install.replace("\n", "\n> "),
            self.install + "\n> ## Install\n",
        ):
            with self.subTest(readme=readme):
                self.assert_rejects_readme(readme)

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
