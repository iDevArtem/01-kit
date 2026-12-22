"""Publish disposable releases from an allow-list. Never edit the actual source."""

import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = "backend/src/zeroone_delivery/core/errors.py"
PRODUCT = "apps/web/app/account/page.tsx"
VERSIONS = (
    "backend/pyproject.toml",
    "backend/uv.lock",
    "packages/design-tokens/package.json",
    "packages/api-client/package.json",
    "packages/ui/package.json",
)


def invoke(root, *args, ok=True):
    r = subprocess.run([root / "kit", *args], check=False, cwd=root, text=True, capture_output=True)
    if ok != (r.returncode == 0):
        raise AssertionError((r.returncode, r.stdout, r.stderr))
    return r.stdout + r.stderr


class ProductTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "publisher"
        config = tomllib.loads((ROOT / "template.toml").read_text())
        self.version = config["version"]
        for name in ["template.toml", *config["files"]]:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, path)
        (self.source / "kit").chmod(0o755)
        (self.source / ".env").write_text("NOT-FOR-EXPORT")
        (self.source / "private.md").write_text("NOT-FOR-EXPORT")
        self.app = self.root / "app"

    def release(self):
        path, sha = invoke(self.source, "release").strip().rsplit(" ", 1)
        self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(), sha)
        return Path(path), sha

    def change(self, name):
        file = self.source / name
        file.write_bytes(file.read_bytes() + b"\n")

    def next(self):
        cfg = self.source / "template.toml"
        next_version = self.version.rsplit(".", 1)[0] + "." + str(int(self.version.split(".")[-1]) + 1)
        cfg.write_text(cfg.read_text().replace(self.version, next_version, 1))
        for name in VERSIONS:
            path = self.source / name
            value = path.read_text()
            prefix = 'name = "zeroone-delivery"\nversion = ' if name == "backend/uv.lock" else ""
            path.write_text(value.replace(prefix + f'"{self.version}"', prefix + f'"{next_version}"', 1))
        path, sha = self.release()
        return ("--to", next_version, "--archive", path, "--sha256", sha)

    def finish_versions(self, app, args, release):
        lock = json.loads((app / "kit.lock.json").read_bytes())
        self.assertEqual(set(lock["pending"]["review"]), set(VERSIONS))
        with zipfile.ZipFile(release) as archive:
            for name in VERSIONS:
                (app / name).write_bytes(archive.read(name))
        invoke(app, "upgrade", "--finish", "--to", args[1])

    def test_new_requires_a_separate_digest_before_writing(self):
        archive, sha = self.release()
        args = ("new", "test-app", "--output", self.app)
        for flags in (
            ("--archive", archive),
            ("--archive", archive, "--sha256", "0" * 64),
            ("--sha256", sha),
        ):
            self.assertIn("sha", invoke(self.source, *args, *flags, ok=False).lower())
            self.assertFalse(self.app.exists())
        invoke(self.source, *args, "--archive", archive, "--sha256", sha)
        meta = json.loads((self.app / "kit.lock.json").read_bytes())
        self.assertEqual(set(meta["packages"].values()), {self.version})

    def test_version_drift_blocks_publication(self):
        manifest = self.source / "packages/ui/package.json"
        original = manifest.read_text()
        manifest.write_text(original.replace(self.version, "9.9.9"))
        self.assertIn("Package versions", invoke(self.source, "release", ok=False))
        manifest.write_text(original)
        lock = self.source / "backend/uv.lock"
        lock.write_text(lock.read_text().replace(self.version, "9.9.9"))
        self.assertIn("uv.lock", invoke(self.source, "release", ok=False))

    def test_clean_defaults_do_not_inherit_runtime(self):
        (self.source / "kit.toml").write_text(
            '# dev only\nprofile = "team"\n[modules]\ngoogle = true\n[storage]\ndriver = "s3"\n'
        )
        release, sha = self.release()
        with zipfile.ZipFile(release) as z:
            self.assertNotIn(b"dev only", z.read("kit.toml"))
        invoke(
            self.source,
            "new",
            "safe-app",
            "--output",
            self.app,
            "--profile",
            "minimal",
            "--archive",
            release,
            "--sha256",
            sha,
        )
        cfg = tomllib.loads((self.app / "kit.toml").read_text())
        self.assertEqual(cfg["profile"], "minimal")
        self.assertFalse(cfg.get("modules"))
        self.assertEqual(cfg["storage"]["driver"], "local")
        self.assertFalse((self.app / "apps/web/app/dev/ui").exists())
        for file in (
            "app/fusion.css",
            "app/cabinet.css",
            "components/cover.tsx",
            "components/cover.module.css",
            "components/project-editor.tsx",
            "components/confirm-action.tsx",
        ):
            self.assertTrue((self.app / "apps/web" / file).is_file(), file)
        self.assertNotIn("/dev/ui", (self.app / "CODEMAP.md").read_text())
        self.assertNotIn("/dev/ui", (self.app / "README.md").read_text())

    def test_product_artwork_is_independent_of_catalog(self):
        for enabled in (False, True):
            slug = "studio-kit" if enabled else "studio-web"
            invoke(self.source, "new", slug, *(["--with-ui-catalog"] if enabled else []))
            web = self.source / slug / "apps/web"
            self.assertFalse(list((web / "app").glob("*.webp")))
            self.assertFalse((web / "app/icon.svg").exists())
            self.assertFalse((web / "components/product-scenes.tsx").exists())
            scenes = (web / "components/scenes.tsx").read_text()
            self.assertIn("export const scenes", scenes)
            self.assertNotIn("couriers-", scenes)
            self.assertNotIn("garage-", scenes)
            self.assertEqual((web / "app/dev/ui").exists(), enabled)
            for name in ["one-time", "view-switcher", "project-editor"]:
                self.assertTrue((web / f"components/{name}.tsx").is_file())
        self.assertTrue((self.source / "apps/web/app/couriers-1.webp").is_file())

    def test_explicit_api_client_and_core(self):
        args = ("new", "test-app", "--api-only", "--profile", "extended", "--output", self.app)
        invoke(self.source, *args, ok=False)
        invoke(self.source, *args, "--external-web")
        self.assertTrue(json.loads((self.app / "product.json").read_bytes())["externalWeb"])
        invoke(self.source, "new", "core-app", "--profile", "core", ok=False)
        invoke(self.source, "new", "core-app", "--profile", "core", "--api-only")
        invoke(self.source, "new", "ui-app", "--with-ui-catalog")
        catalog = Path("apps/web/app/dev/ui")
        self.assertEqual(
            {p.name for p in (self.source / "ui-app" / catalog).iterdir()},
            {p.name for p in (ROOT / catalog).iterdir() if p.is_file()},
        )

    def test_clean_export_and_profile(self):
        release, sha = self.release()
        self.assertEqual(self.release(), (release, sha))
        invoke(
            self.source,
            "new",
            "safe-app",
            "--output",
            self.app,
            "--profile",
            "minimal",
            "--locale",
            "uk",
            "--archive",
            release,
            "--sha256",
            sha,
        )
        self.assertFalse(any(x.is_symlink() for x in self.app.rglob("*")))
        for name in (
            "deploy/mongo/compose.yaml",
            "deploy/mongo/prepare.sh",
            "backend/Dockerfile",
            "apps/web/Dockerfile",
        ):
            self.assertTrue((self.app / name).is_file(), name)
        self.assertFalse((self.app / "compose.backend.yaml").exists())
        for name in (
            ".local",
            ".env",
            "private.md",
            ".git",
            "node_modules",
            "backend/.venv",
            "template.toml",
        ):
            self.assertFalse((self.app / name).exists())
        self.assertEqual(json.loads((self.app / "product.json").read_bytes())["locale"], "uk")
        self.assertEqual(tomllib.loads((self.app / "kit.toml").read_text())["profile"], "minimal")
        invoke(self.source, "new", "safe-app", "--output", self.app, ok=False)
        invoke(self.source, "new", "../../bad", ok=False)
        with zipfile.ZipFile(release, "a") as z:
            z.writestr("../escape", "bad")
        changed = hashlib.sha256(release.read_bytes()).hexdigest()
        self.assertIn(
            "Unsafe",
            invoke(self.source, "new", "bad-app", "--archive", release, "--sha256", changed, ok=False),
        )
        self.assertFalse((self.source / "bad-app").exists())

    def test_three_products_upgrade_independently(self):
        archive, sha = self.release()
        ports = set()
        products = {}
        for slug, locale, profile, flags in [
            ("desk", "en", "minimal", "accountEmail = false"),
            ("studio", "ru", "team", "storage = false"),
            ("vault", "uk", "team", "apiKeys = true"),
        ]:
            app = self.root / slug
            invoke(
                self.source,
                "new",
                slug,
                "--output",
                app,
                "--name",
                slug.title(),
                "--locale",
                locale,
                "--profile",
                profile,
                "--archive",
                archive,
                "--sha256",
                sha,
            )
            meta = json.loads((app / "product.json").read_bytes())
            self.assertEqual((meta["slug"], meta["locale"]), (slug, locale))
            for name in ("webPort", "apiPort", "mongoPort"):
                self.assertNotIn(meta[name], ports)
                ports.add(meta[name])
            config = app / "kit.toml"
            self.assertEqual(tomllib.loads(config.read_text())["profile"], profile)
            config.write_text(config.read_text() + "\n[modules]\n" + flags + "\n")
            css = app / "apps/web/app/globals.css"
            css.write_text(css.read_text() + f"\n/* {slug} */\n")
            (app / ".local").mkdir()
            private = app / ".local/session.key"
            private.write_bytes(os.urandom(32))
            products[app] = {p: p.read_bytes() for p in (config, css, private, app / "product.json")}

        self.change(SHARED)
        args = self.next()
        self.source.rename(self.root / "offline")
        release = self.root / "standalone.zip"
        shutil.copyfile(self.root / "offline" / Path(args[3]).relative_to(self.source), release)
        for app, files in products.items():
            invoke(app, "upgrade", "--to", args[1], "--archive", release, "--sha256", args[-1])
            self.finish_versions(app, args, release)
            self.assertEqual(json.loads((app / "kit.lock.json").read_bytes())["version"], args[1])
            self.assertEqual((app / SHARED).read_bytes(), (self.root / "offline" / SHARED).read_bytes())
            for path, before in files.items():
                self.assertEqual(path.read_bytes(), before)

    def test_plan_pin_and_apply_preserve_product(self):
        invoke(self.source, "new", "test-app", "--output", self.app)
        (self.app / PRODUCT).write_text("owned by product")
        self.change(SHARED)
        self.change(PRODUCT)
        args = self.next()
        original = (self.app / SHARED).read_bytes()
        result = invoke(self.app, "upgrade", "--plan", *args)
        self.assertIn("review " + PRODUCT, result)
        self.assertIn("shared " + SHARED, result)
        self.assertEqual((self.app / SHARED).read_bytes(), original)
        invoke(self.app, "upgrade", *args[:-1], "incorrect", ok=False)
        invoke(self.app, "upgrade", *args)
        self.assertEqual((self.app / SHARED).read_bytes(), original + b"\n")
        self.assertEqual((self.app / PRODUCT).read_text(), "owned by product")
        lock = self.app / "kit.lock.json"
        pending = json.loads(lock.read_bytes())
        self.assertEqual(pending["version"], self.version)
        self.assertEqual(pending["pending"]["version"], args[1])
        self.assertIn("review " + PRODUCT, invoke(self.app, "outdated"))
        invoke(self.app, "upgrade", *args, ok=False)
        invoke(self.app, "upgrade", "--finish", "--to", self.version, ok=False)
        invoke(self.app, "upgrade", "--finish", "--to", args[1])
        final = json.loads(lock.read_bytes())
        self.assertEqual(final["version"], args[1])
        self.assertNotIn("pending", final)
        self.assertEqual((self.app / PRODUCT).read_text(), "owned by product")
        invoke(self.app, "outdated", *args)

    def add_shared(self):
        name = "backend/src/zeroone_delivery/extras/extra.py"
        path = self.source / name
        path.parent.mkdir()
        path.write_text("new = True\n")
        template = self.source / "template.toml"
        template.write_text(template.read_text().replace("files = [", f'files = [\n  "{name}",'))
        return self.app / name

    def test_paths_checked_before_any_changes(self):
        invoke(self.source, "new", "app", "--output", self.app)
        original = (self.app / SHARED).read_bytes()
        self.change(SHARED)
        blocked = self.add_shared().parent
        blocked.write_text("local data")
        args = self.next()
        self.assertIn("conflict", invoke(self.app, "upgrade", "--plan", *args, ok=False))
        invoke(self.app, "upgrade", *args, ok=False)
        self.assertEqual((self.app / SHARED).read_bytes(), original)
        self.assertEqual(blocked.read_text(), "local data")

    def test_update_excludes_concurrent_writers(self):
        invoke(self.source, "new", "app", "--output", self.app)
        self.change(SHARED)
        args = self.next()
        fd = os.open(self.app, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertIn("busy", invoke(self.app, "upgrade", *args, ok=False))
        finally:
            os.close(fd)
        invoke(self.app, "upgrade", *args)
        self.finish_versions(self.app, args, args[3])
        self.assertEqual(json.loads((self.app / "kit.lock.json").read_bytes())["version"], args[1])

    def test_rollback_restores_replaced_and_new_files_without_clobbering_edits(self):
        invoke(self.source, "new", "app", "--output", self.app)
        shared = self.app / SHARED
        lock = self.app / "kit.lock.json"
        original = (shared.read_bytes(), lock.read_bytes())
        self.change(SHARED)
        self.change(PRODUCT)
        extra = self.add_shared()
        args = self.next()
        invoke(self.app, "upgrade", *args)
        self.assertTrue(extra.exists())
        shared.write_text("my edit")
        invoke(self.app, "upgrade", "--rollback", ok=False)
        self.assertTrue(extra.exists())
        self.assertEqual(shared.read_text(), "my edit")
        shared.write_bytes((self.source / SHARED).read_bytes())
        invoke(self.app, "upgrade", "--rollback")
        self.assertFalse(extra.parent.exists())
        self.assertEqual((shared.read_bytes(), lock.read_bytes()), original)

    def test_replace_failure_and_process_death(self):
        invoke(self.source, "new", "app", "--output", self.app)
        shared = self.app / SHARED
        lock = self.app / "kit.lock.json"
        original = (shared.read_bytes(), lock.read_bytes())
        self.change(SHARED)
        args = self.next()
        # Fail at the filesystem boundary just before committing the lock.
        script = """
import os, runpy, sys
from pathlib import Path
mode = sys.argv.pop(1)
replace = os.replace
def fail(src, dst, **kw):
    if Path(dst).name == 'kit.lock.json' and Path(dst).parent == Path.cwd():
        if mode == 'kill':
            os._exit(77)
        raise OSError('simulated I/O failure')
    return replace(src, dst, **kw)
os.replace = fail
runpy.run_path('kit', run_name='__main__')
"""
        for mode in ("error", "kill"):
            r = subprocess.run(
                [sys.executable, "-c", script, mode, "upgrade", *args],
                check=False,
                cwd=self.app,
                text=True,
                capture_output=True,
            )
            if mode == "kill":
                self.assertEqual(r.returncode, 77, r.stderr)
                self.assertIn("rollback", invoke(self.app, "upgrade", *args, ok=False))
                invoke(self.app, "upgrade", "--rollback")
            else:
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("simulated I/O failure", r.stderr)
            self.assertEqual((shared.read_bytes(), lock.read_bytes()), original)
        invoke(self.app, "upgrade", *args)

    def test_shared_conflict_stops_all_writes(self):
        invoke(self.source, "new", "server-app", "--output", self.app, "--api-only")
        self.assertFalse((self.app / "apps").exists())
        self.assertFalse((self.app / "packages").exists())
        before = (self.app / SHARED).read_bytes()
        self.change(SHARED)
        other = "backend/src/zeroone_delivery/identity/mail.py"
        self.change(other)
        (self.app / other).write_bytes(b"custom")
        args = self.next()
        self.assertIn("conflict " + other, invoke(self.app, "upgrade", *args, ok=False))
        self.assertEqual((self.app / SHARED).read_bytes(), before)
        self.assertEqual((self.app / other).read_bytes(), b"custom")

    def test_api_only_start_points_to_the_active_server(self):
        invoke(self.source, "new", "core-app", "--output", self.app, "--api-only", "--profile", "core")
        product = json.loads((self.app / "product.json").read_bytes())
        readme = (self.app / "README.md").read_text()
        self.assertFalse("pnpm-lock.yaml" in readme)
        self.assertFalse(f"127.0.0.1:{product['webPort']}" in readme)
        self.assertFalse("make test-ui" in readme or "make build-web" in readme)
        self.assertIn(f"http://127.0.0.1:{product['apiPort']}/openapi.json", readme)
        self.assertIn("product/openapi.py", (self.app / "CODEMAP.md").read_text())

    def test_finish_rechecks_previous_migrations_during_manual_review(self):
        invoke(self.source, "new", "test-app", "--output", self.app)
        args = self.next()
        invoke(self.app, "upgrade", *args)
        migration = self.app / "backend/migrations/v001_identity.py"
        original = migration.read_bytes()
        migration.write_bytes(original + b"\n")
        result = invoke(self.app, "upgrade", "--finish", "--to", args[1], ok=False)
        self.assertIn(migration.name, result)
        self.assertIn("pending", json.loads((self.app / "kit.lock.json").read_bytes()))
        migration.write_bytes(original)
        self.finish_versions(self.app, args, args[3])

    def test_immutable_migration_and_symlink(self):
        invoke(self.source, "new", "test-app", "--output", self.app)
        self.change("backend/migrations/v001_identity.py")
        self.change(SHARED)
        args = self.next()
        self.assertIn(
            "conflict backend/migrations/v001",
            invoke(self.app, "upgrade", *args, ok=False),
        )
        target = self.app / SHARED
        target.rename(self.root / "outside")
        target.symlink_to(self.root / "outside")
        self.assertIn("Unsafe link", invoke(self.app, "upgrade", *args, ok=False))
        self.assertNotEqual((self.root / "outside").read_bytes(), (self.source / SHARED).read_bytes())


if __name__ == "__main__":
    unittest.main()
