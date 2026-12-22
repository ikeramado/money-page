"""The image, the two workflows and the README, read as text (stdlib only)."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(*parts):
    return ROOT.joinpath(*parts).read_text()


def readme_section(text, heading):
    parts = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
    found = {parts[i].strip(): parts[i + 1] for i in range(1, len(parts), 2)}
    return found[heading]


def secrets_in(text):
    return set(re.findall(r"secrets\.([A-Za-z0-9_]+)", text))


class DockerfileTest(unittest.TestCase):
    def setUp(self):
        text = read("Dockerfile")
        self.lines = [
            l.strip() for l in text.splitlines()
            if l.strip() and not l.strip().startswith("#")
        ]

    def test_dockerfile_base_user_copy_entrypoint(self):
        froms = [l for l in self.lines if l.startswith("FROM ")]
        self.assertEqual(froms, ["FROM python:3.12-slim"])

        users = [l.split()[1] for l in self.lines if l.startswith("USER ")]
        self.assertTrue(users)
        self.assertNotIn(users[-1].split(":")[0], ("root", "0"))

        copies = [l for l in self.lines if l.startswith("COPY ")]
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].split()[1], "moneypage/")

        self.assertIn('ENTRYPOINT ["python", "-m", "moneypage"]', self.lines)
        self.assertIn('CMD ["run", "--out", "/out"]', self.lines)


    def test_dockerfile_source_label_and_comment(self):
        labels = [l for l in self.lines if l.startswith("LABEL ")]
        self.assertEqual(
            labels,
            ['LABEL org.opencontainers.image.source='
             '"https://github.com/ikeramado/money-page"'],
        )
        comments = [
            l for l in read("Dockerfile").splitlines() if l.startswith("#")
        ]
        self.assertTrue(comments)
        for c in comments:
            self.assertNotIn("GITHUB_TOKEN", c)


class BuildWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.text = read(".github", "workflows", "build.yml")

    def test_build_workflow(self):
        text = self.text
        self.assertRegex(text, r"(?m)^on:\n  push:\n    branches: \[main\]")

        test_at = text.index("unittest")
        push_at = text.index("docker push")
        self.assertLess(test_at, push_at)

        test_line = [l for l in text.splitlines() if "unittest" in l][0]
        for src, dst in [
            ("tests", "/app/tests"),
            ("docs", "/app/docs"),
            ("Dockerfile", "/app/Dockerfile"),
            (".github/workflows", "/app/.github/workflows"),
            ("README.md", "/app/README.md"),
        ]:
            self.assertIn("/%s:%s:ro" % (src, dst), test_line)

        pushes = [l for l in text.splitlines() if "docker push" in l]
        self.assertEqual(len(pushes), 2)
        self.assertTrue(any("github.sha" in l for l in pushes))
        self.assertTrue(any(":latest" in l for l in pushes))

        self.assertEqual(secrets_in(text), {"GITHUB_TOKEN"})


class DailyWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.text = read(".github", "workflows", "daily.yml")

    def test_daily_workflow(self):
        text = self.text
        self.assertIn("schedule:", text)
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("timeout-minutes: 30", text)

        run_line = [l for l in text.splitlines() if "docker run" in l]
        self.assertEqual(len(run_line), 1)
        run_line = run_line[0]
        self.assertIn('--user "$(id -u):$(id -g)"', run_line)
        self.assertRegex(run_line, r'-v "\$PWD/site:/out"')

        mkdir_at = text.index("mkdir -p site")
        run_at = text.index("docker run")
        deploy_at = text.index("actions/deploy-pages")
        upload_at = text.index("actions/upload-pages-artifact")
        self.assertLess(mkdir_at, run_at)
        self.assertLess(run_at, upload_at)
        self.assertLess(run_at, deploy_at)

        self.assertRegex(
            text, r"(?m)^    environment:\n      name: github-pages\n"
        )

        after = text[run_at:]
        self.assertNotIn("always()", after)
        self.assertNotIn("continue-on-error", after)
        self.assertEqual(secrets_in(text), {"GITHUB_TOKEN"})

    def test_publishes_only_after_a_successful_build_on_main(self):
        self.assertRegex(
            self.text,
            r"(?m)^  workflow_run:\n    workflows: \[build\]\n"
            r"    types: \[completed\]\n    branches: \[main\]\n",
        )
        job = self.text[self.text.index("  publish:"):]
        self.assertRegex(
            job,
            r"(?m)^    if: github\.event_name != 'workflow_run' \|\| "
            r"github\.event\.workflow_run\.conclusion == 'success'\n",
        )


    def test_build_trigger_runs_the_image_of_the_built_commit(self):
        self.assertRegex(
            self.text,
            r"(?m)^          TAG: \$\{\{ github\.event_name == 'workflow_run' "
            r"&& github\.event\.workflow_run\.head_sha \|\| 'latest' \}\}\n",
        )
        run_line = [l for l in self.text.splitlines() if "docker run" in l]
        self.assertEqual(len(run_line), 1)
        self.assertTrue(run_line[0].rstrip().endswith('"$IMAGE:$TAG"'))
        self.assertNotIn(":latest", run_line[0])


class ReadmeTest(unittest.TestCase):
    def setUp(self):
        self.text = read("README.md")

    def test_sample_figures_add_up(self):
        sec = " ".join(readme_section(self.text, "How a stopped contribution is classified").split())
        m = re.search(r"sample of (\d+) cancelled.*?(\d+) had stopped.*?(\d+) had been cancelled.*?and (\d+) had only", sec)
        self.assertIsNotNone(m)
        total, failed, chosen, unknown = map(int, m.groups())
        p = re.search(r"(None|\d+) was paused", sec)
        self.assertIsNotNone(p)
        paused = 0 if p.group(1) == "None" else int(p.group(1))
        self.assertEqual(failed + chosen + paused + unknown, total)

    def test_image_secret_claim(self):
        sec = " ".join(readme_section(self.text, "How it runs").split())
        self.assertIn("no long-lived secret or stored credential", sec)
        self.assertIn("short-lived `GITHUB_TOKEN`", sec)

        # The claim is backed by the files: no credential is baked into
        # the image, and the image never runs as root.
        docker = read("Dockerfile")
        for line in docker.splitlines():
            line = line.strip()
            self.assertFalse(
                re.match(r"(?i)(ENV|ARG)\s+\S*(SECRET|TOKEN|PASSWORD|KEY|CREDENTIAL)", line),
                line,
            )
        stripped = [l.strip() for l in docker.splitlines()]
        users = [l.split()[1] for l in stripped if re.match(r"(?i)USER\s", l)]
        self.assertTrue(users)
        self.assertNotIn(users[-1].split(":")[0], ("root", "0"))
        for name in ("build.yml", "daily.yml"):
            wf = read(".github", "workflows", name)
            self.assertEqual(secrets_in(wf), {"GITHUB_TOKEN"})
            run = [l for l in wf.splitlines() if "docker run" in l]
            self.assertTrue(run, name)
            for l in run:
                self.assertNotRegex(l, r"(--env|-e)\b")

    def test_run_the_image_section(self):
        sec = readme_section(self.text, "Run the image")
        mkdir_at = sec.index("mkdir -p site")
        run = re.search(r"docker run .*-v \"?\$PWD/site:/out\"? ", sec)
        self.assertIsNotNone(run)
        self.assertLess(mkdir_at, run.start())
        self.assertIn("python -m http.server -d site", sec)

    def test_one_time_setup_section(self):
        sec = readme_section(self.text, "One-time setup").lower()
        self.assertIn("make the repo public", sec)
        self.assertIn("github actions", sec)
        self.assertRegex(sec, r"ghcr\.io. package public")


if __name__ == "__main__":
    unittest.main()
