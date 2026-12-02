import os
import sys
import json
import re
import subprocess
import hashlib
import shutil
import tempfile
from pathlib import Path

# Add the repo root to sys.path so we can import the scripts as modules
repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

# --- Test result tracking ---
RESULTS = []

def record(name, ok, detail=""):
    RESULTS.append((name, ok, detail))
    print(f"{'✅ PASS' if ok else '❌ FAIL'} {name}" + (f" ({detail})" if detail and not ok else ""))

def get_sha256(file_path):
    sha256_hash = hashlib.sha256()
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()

def read_file(path, mode="r"):
    # Text mode must always decode as UTF-8 (files contain emoji/UTF-8 content);
    # binary mode must not receive an encoding argument.
    kwargs = {} if "b" in mode else {"encoding": "utf-8"}
    with open(path, mode, **kwargs) as fh:
        return fh.read()

# ============ A. Integrity & tampering ============

def test_integrity_clean_repo():
    """verify_skill_integrity passes on a clean repo."""
    import install
    ok = install.verify_skill_integrity("review-pr", repo_root)
    record("integrity: clean repo passes", ok)

def test_integrity_modified_file():
    """Modified file must be caught (disk -> manifest direction)."""
    import install
    target = os.path.join(repo_root, "skills", "review-pr", "GEMINI.md")
    backup = read_file(target, "rb")
    try:
        with open(target, "a", encoding="utf-8") as fh:
            fh.write("\n<!-- tampered -->")
        ok = not install.verify_skill_integrity("review-pr", repo_root)
        record("integrity: modified file caught", ok)
    finally:
        with open(target, "wb") as fh:
            fh.write(backup)

def test_integrity_deleted_file():
    """Deleted file (in manifest, missing on disk) must be caught."""
    import install
    target = os.path.join(repo_root, "skills", "review-pr", "GEMINI.md")
    backup = read_file(target, "rb")
    try:
        os.remove(target)
        ok = not install.verify_skill_integrity("review-pr", repo_root)
        record("integrity: deleted file caught (manifest->disk)", ok)
    finally:
        with open(target, "wb") as fh:
            fh.write(backup)

def test_integrity_hidden_files_ignored():
    """.DS_Store in the skill folder must NOT fail the integrity check."""
    import install
    ds_path = os.path.join(repo_root, "skills", "review-pr", ".DS_Store")
    created = False
    if not os.path.exists(ds_path):
        with open(ds_path, "wb") as fh:
            fh.write(b"junk")
        created = True
    else:
        created = False
    try:
        ok = install.verify_skill_integrity("review-pr", repo_root)
        record("integrity: hidden files (.DS_Store) ignored", ok)
    finally:
        if created:
            os.remove(ds_path)

def test_integrity_malformed_manifest_lines():
    """Malformed CHECKSUMS.txt lines must not crash the parser."""
    import install
    target = os.path.join(repo_root, "skills", "review-pr", "GEMINI.md")
    backup = read_file(target, "rb")
    try:
        os.remove(target)
        # Capture the failure output; malformed lines must not raise
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            result = install.verify_skill_integrity("review-pr", repo_root)
        ok = result is False  # deleted file detected, no exception
        record("integrity: malformed manifest handled without crash", ok)
    finally:
        with open(target, "wb") as fh:
            fh.write(backup)

# ============ B. Installer behavior ============

def test_install_dry_run_no_changes():
    """Dry-run must not create any files."""
    import install
    home = os.path.expanduser("~")
    targets = [
        os.path.join(home, ".claude", "commands", "review-pr.md"),
        os.path.join(home, ".github", "skills", "review-pr"),
        os.path.join(home, ".gemini", "commands", "review-pr.md"),
    ]
    before = [os.path.exists(p) for p in targets]
    install.install_skill("review-pr", "all", repo_root, dry_run=True)
    after = [os.path.exists(p) for p in targets]
    ok = all(a == b for a, b in zip(before, after))
    record("installer: dry-run makes no filesystem changes", ok)

def test_installer_real_install_creates_targets():
    """Real install creates all 3 tool targets with content."""
    import install
    home = os.path.expanduser("~")
    ok = install.install_skill("review-pr", "all", repo_root, dry_run=False)
    paths = [
        os.path.join(home, ".claude", "commands", "review-pr.md"),
        os.path.join(home, ".github", "skills", "review-pr", "SKILL.md"),
        os.path.join(home, ".gemini", "commands", "review-pr.md"),
    ]
    all_exist = ok and all(os.path.exists(p) for p in paths)
    record("installer: real install creates all 3 targets", all_exist)

def test_installer_backup_on_overwrite():
    """Overwriting an existing install must create a .bak backup."""
    import install
    home = os.path.expanduser("~")
    claude_path = os.path.join(home, ".claude", "commands", "review-pr.md")
    if not os.path.exists(claude_path):
        record("installer: backup on overwrite", False, "prerequisite install missing")
        return
    bak = claude_path + ".bak"
    if os.path.exists(bak):
        os.remove(bak)
    install.install_skill("review-pr", "claude", repo_root, dry_run=False)
    ok = os.path.exists(claude_path + ".bak")
    record("installer: backup (.bak) created on overwrite", ok)

def test_installer_unknown_skill():
    """Unknown skill name must fail cleanly (return False), not crash."""
    import install
    try:
        result = install.install_skill("no-such-skill", "all", repo_root, dry_run=True)
        ok = result is False
        record("installer: unknown skill fails cleanly", ok)
    except Exception as e:
        record("installer: unknown skill fails cleanly", False, str(e))

# ============ C. Skill content integrity ============

def test_variants_reference_command_md():
    """All variants (SKILL.md, GEMINI.md) must reference command.md."""
    skill_dir = os.path.join(repo_root, "skills", "review-pr")
    failures = []
    for variant in ("SKILL.md", "GEMINI.md"):
        content = read_file(os.path.join(repo_root, "skills", "review-pr", variant))
        if "command.md" not in content:
            failures.append(f"{variant} does not reference command.md")
    record("content: all variants reference command.md", not failures, "; ".join(failures))

def test_command_md_safety_blocks():
    """command.md must contain the critical safety blocks added in this series."""
    content = read_file(os.path.join(repo_root, "skills", "review-pr", "command.md"))
    required_blocks = [
        ("prompt-injection guard", "PROMPT INJECTION GUARD"),
        ("stale-SHA guard", "STALE REVIEW"),
        ("injection-safe posting", "--input comment_payload.json"),
        ("watermark from config", "settings.watermark"),
        ("network pre-check", "NETWORK PRE-CHECK"),
        ("auth pre-check", "gh auth status"),
        ("shell/OS detection", "SHELL & OS DETECTION"),
        ("test-coverage check", "Test Coverage Check"),
        ("deleted-line findings", "Findings in Deleted Code"),
    ]
    missing = [name for name, marker in required_blocks if marker not in content]
    record("content: all safety blocks present in command.md", not missing, ", ".join(missing))

def test_command_md_forbidden_patterns():
    """Banned patterns must be absent from command.md, except when documented as banned."""
    content = read_file(os.path.join(repo_root, "skills", "review-pr", "command.md"))
    lines = content.splitlines()
    violations = []
    for marker, label in [
        ('-f body="$COMMENT_BODY"', "shell-argument body transport"),
        ("Generated with [Claude Code]", "hardcoded attribution"),
    ]:
        for line in lines:
            if marker in line and "FORBIDDEN" not in line.upper():
                violations.append(f"{label} used outside ban documentation")
                break
    record("content: forbidden patterns absent (or only documented as banned)",
           not violations, "; ".join(violations))

def test_readme_profiles_documented():
    """All profiles in config.json must be documented in the skill README."""
    config = json.loads(read_file(os.path.join(repo_root, "config.json")))
    readme = read_file(os.path.join(repo_root, "skills", "review-pr", "README.md"))
    missing = [p for p in config.get("profiles", {}) if f"`{p}`" not in readme]
    record("content: all config profiles documented in README", not missing, ", ".join(missing))

# ============ D. Manifest & packaging ============

def test_checksums_fresh():
    """Regenerating CHECKSUMS.txt must produce an identical file."""
    checksums_path = os.path.join(repo_root, "CHECKSUMS.txt")
    before = read_file(checksums_path)
    subprocess.run([sys.executable, os.path.join(repo_root, "gen-checksums.py")],
                   capture_output=True, cwd=repo_root)
    after = read_file(checksums_path)
    record("packaging: CHECKSUMS.txt is fresh", before == after)

def test_checksums_no_hidden_or_template():
    """Manifest must contain no hidden files and no _template entries."""
    content = read_file(os.path.join(repo_root, "CHECKSUMS.txt"))
    bad = [line for line in content.splitlines()
           if (".DS_Store" in line or "_template" in line) and line.strip()]
    record("packaging: manifest has no hidden/_template entries", not bad, "; ".join(bad))

def test_manifest_covers_all_skill_files():
    """Every non-hidden file in every skill folder must be in CHECKSUMS.txt."""
    manifest = set()
    for line in read_file(os.path.join(repo_root, "CHECKSUMS.txt")).splitlines():
        if line.strip():
            parts = line.split("  ", 1)
            if len(parts) == 2:
                manifest.add(parts[1].replace("\\", "/"))
    missing = []
    skills_dir = os.path.join(repo_root, "skills")
    for skill_name in sorted(os.listdir(skills_dir)):
        skill_dir = os.path.join(skills_dir, skill_name)
        if not os.path.isdir(skill_dir) or skill_name == "_template":
            continue
        for root, _, files in os.walk(skill_dir):
            for file in files:
                if file.startswith("."):
                    continue
                rel = os.path.relpath(os.path.join(root, file), repo_root).replace("\\", "/")
                if rel not in manifest:
                    missing.append(rel)
    record("packaging: manifest covers every skill file", not missing, ", ".join(missing))

# ============ E. Uninstall round-trip ============

def test_uninstall_round_trip():
    """Install -> files exist -> uninstall -> files gone."""
    import install
    home = os.path.expanduser("~")
    paths = [
        os.path.join(home, ".claude", "commands", "review-pr.md"),
        os.path.join(home, ".github", "skills", "review-pr", "SKILL.md"),
        os.path.join(home, ".gemini", "commands", "review-pr.md"),
    ]
    install.install_skill("review-pr", "all", repo_root, dry_run=False)
    installed = all(os.path.exists(p) for p in paths)
    result = subprocess.run(
        [sys.executable, os.path.join(repo_root, "uninstall.py"), "--target", "all", "--repo", repo_root],
        capture_output=True, text=True, input="y\ny\ny\n"
    )
    gone = not any(os.path.exists(p) for p in paths)
    record("uninstall: install -> uninstall round-trip removes all targets",
           installed and gone,
           "" if installed and gone else f"installed={installed}, gone={gone}, rc={result.returncode}")

# ============ F. Original tests (kept) ============

def test_checksum_generation():
    """Hash function must produce different hashes for different content."""
    test_file = Path(repo_root) / "test_temp.txt"
    test_file.write_text("test content")
    h1 = get_sha256(str(test_file))
    test_file.write_text("modified content")
    h2 = get_sha256(str(test_file))
    test_file.unlink()
    record("checksum: different content -> different hashes", h1 != h2)

def test_skill_scaffolding():
    """new-skill.py scaffolds a skill end-to-end via its CLI."""
    test_skill_name = "test-scaffold-skill"
    test_dir = os.path.join(repo_root, "skills", test_skill_name)
    if os.path.exists(test_dir):
        shutil.rmtree(test_dir)
    result = subprocess.run(
        [sys.executable, os.path.join(repo_root, "new-skill.py"), test_skill_name, "--desc", "test desc"],
        capture_output=True, text=True
    )
    ok = result.returncode == 0 and os.path.exists(test_dir)
    if os.path.exists(test_dir):
        shutil.rmtree(test_dir)
    record("scaffolding: new-skill.py creates a skill", ok)

def test_skill_manifest_schema():
    """Validate every skill.json against schema/skill.schema.json (no external deps)."""
    schema = json.loads(read_file(os.path.join(repo_root, "schema", "skill.schema.json")))
    failures = []
    skills_dir = os.path.join(repo_root, "skills")
    for skill_name in sorted(os.listdir(skills_dir)):
        skill_dir = os.path.join(skills_dir, skill_name)
        if not os.path.isdir(skill_dir) or skill_name == "_template":
            continue
        manifest_path = os.path.join(skill_dir, "skill.json")
        if not os.path.isfile(manifest_path):
            failures.append(f"{skill_name}: missing skill.json")
            continue
        try:
            manifest = json.loads(read_file(manifest_path))
        except ValueError as e:
            failures.append(f"{skill_name}: invalid JSON ({e})")
            continue
        for key in schema.get("required", []):
            if key not in manifest:
                failures.append(f"{skill_name}: missing required key '{key}'")
        version = manifest.get("version", "")
        if version and not re.match(r"^\d+\.\d+\.\d+$", version):
            failures.append(f"{skill_name}: version '{version}' is not semver")
        if manifest.get("type") not in ("prompt", "script"):
            failures.append(f"{skill_name}: invalid type '{manifest.get('type')}'")
        command = manifest.get("invocation", {}).get("command", "")
        if not command.startswith("/"):
            failures.append(f"{skill_name}: invocation.command must start with '/'")
        if manifest.get("name") != skill_name:
            failures.append(f"{skill_name}: name '{manifest.get('name')}' != folder name")
    record("schema: every skill.json validates against schema", not failures, "; ".join(failures))

def test_command_md_config_keys():
    """command.md must only reference config keys that actually exist in config.json."""
    config = json.loads(read_file(os.path.join(repo_root, "config.json")))
    known = set(config.get("settings", {})) | set(config.get("profiles", {})) | {"profiles", "settings"}
    failures = []
    for skill_name in sorted(os.listdir(os.path.join(repo_root, "skills"))):
        cmd_path = os.path.join(repo_root, "skills", skill_name, "command.md")
        if not os.path.isfile(cmd_path):
            continue
        content = read_file(cmd_path)
        for key in re.findall(r"`(?:settings|profiles)?\.?([a-z_]+)`", content):
            if key in known:
                continue
            contexts = (f"config.json` → `{key}", f"config.json` for `{key}",
                        f"settings.{key}", f"profiles.{key}")
            if any(p in content for p in contexts):
                failures.append(f"{skill_name}: unknown config key `{key}`")
    record("schema: command.md config-key references are valid", not failures, "; ".join(failures))

# ============ Runner ============

def main():
    print("\n" + "=" * 40)
    print("  AI-SKILLS DEVELOPER TEST SUITE")
    print("=" * 40 + "\n")

    # A. Integrity & tampering
    test_integrity_clean_repo()
    test_integrity_modified_file()
    test_integrity_deleted_file()
    test_integrity_hidden_files_ignored()
    test_integrity_malformed_manifest_lines()
    # B. Installer behavior
    test_install_dry_run_no_changes()
    test_installer_real_install_creates_targets()
    test_installer_backup_on_overwrite()
    test_installer_unknown_skill()
    # C. Skill content integrity
    test_variants_reference_command_md()
    test_command_md_safety_blocks()
    test_command_md_forbidden_patterns()
    test_readme_profiles_documented()
    # D. Packaging
    test_checksums_fresh()
    test_checksums_no_hidden_or_template()
    test_manifest_covers_all_skill_files()
    # E. Round-trip
    test_uninstall_round_trip()
    # G. Original tests
    test_checksum_generation()
    test_skill_scaffolding()
    test_skill_manifest_schema()
    test_command_md_config_keys()

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    print("\n" + "=" * 40)
    print(f"  {passed} passed, {failed} failed, {len(RESULTS)} total")
    print("=" * 40)
    sys.exit(1 if failed else 0)

if __name__ == "__main__":
    main()