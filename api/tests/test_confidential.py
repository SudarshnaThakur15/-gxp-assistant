"""PQP's real documents (corpus/pqp/internal) never reach git, and ingestion leaves them out by default."""

import copy
import subprocess
from pathlib import Path

from app.corpus import INTERNAL, REPO_ROOT, Source, check_source, without_restricted

FOLDER = INTERNAL.relative_to(REPO_ROOT)


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)


def test_nothing_in_the_internal_folder_is_tracked_by_git():
    tracked = set(git("ls-files", str(FOLDER)).stdout.split())
    assert tracked <= {f"{FOLDER}/README.md"}, f"remove from git: {tracked}"


def test_new_files_in_the_internal_folder_are_ignored():
    for name in ("SOP-QP-001 QP and QA.docx", "SOP-QP-001 QP and QA.meta.yaml", "notes.pdf", "x.md"):
        assert git("check-ignore", "-q", f"{FOLDER}/{name}").returncode == 0, name


def _internal(confidentiality: str = "restricted", confidence: str = "internal_approved") -> Source:
    meta = {"code": "SOP-QP-001", "title": "t", "version": "1.0", "status": "effective", "doc_type": "sop",
            "owner": "QP", "tenant": "pqp", "client": None, "effective_date": None,
            "confidentiality": confidentiality, "confidence": confidence}
    return Source(INTERNAL / "SOP-QP-001.docx", "docx", meta)


def test_internal_documents_must_be_marked_restricted():
    source = _internal(confidentiality="internal")
    check_source(source)
    assert any("must be confidentiality: restricted" in p for p in source.problems)


def test_restricted_documents_may_not_live_outside_the_internal_folder():
    source = _internal()
    source.path = Path(INTERNAL.parent / "shared" / "SOP-QP-001.docx")
    check_source(source)
    assert any("only be kept in pqp/internal" in p for p in source.problems)


def test_pdf_and_word_files_anywhere_in_the_pqp_corpus_are_ignored():
    for path in ("corpus/pqp/company/x.pdf", "corpus/pqp/halcyra/y.docx", "corpus/pqp/shared/z.xlsx"):
        assert git("check-ignore", "-q", path).returncode == 0, path


def test_stray_pdf_outside_the_internal_folder_fails_the_corpus_check(tmp_path, monkeypatch):
    import app.corpus as corpus
    (tmp_path / "pqp" / "company").mkdir(parents=True)
    (tmp_path / "pqp" / "internal").mkdir()
    (tmp_path / "pqp" / "company" / "stray.pdf").write_bytes(b"%PDF")
    (tmp_path / "pqp" / "internal" / "fine.pdf").write_bytes(b"%PDF")
    monkeypatch.setattr(corpus, "CORPUS", tmp_path)
    monkeypatch.setattr(corpus, "INTERNAL", tmp_path / "pqp" / "internal")
    monkeypatch.setattr(corpus, "REPO_ROOT", tmp_path)
    assert corpus.stray_files() == ["pqp/company/stray.pdf: PDF/Office file outside pqp/internal; move it there"]


def test_parser_refuses_restricted_documents_unless_ingestion_allows_it(monkeypatch):
    from app.parse import RESTRICTED_SWITCH, parse
    monkeypatch.delenv(RESTRICTED_SWITCH, raising=False)
    for source in (_internal(), Source(INTERNAL / "anything.pdf", "pdf", {})):  # checked before any file is opened
        try:
            parse(source)
        except PermissionError as e:
            assert "restricted" in str(e)
        else:
            raise AssertionError(f"{source.path.name} was parsed")


def test_ingestion_leaves_restricted_documents_out_unless_asked():
    public = copy.deepcopy(_internal(confidentiality="internal"))
    restricted = _internal()
    assert without_restricted([public, restricted]) == ([public], 1)
    assert without_restricted([public, restricted], include_restricted=True) == ([public, restricted], 0)
