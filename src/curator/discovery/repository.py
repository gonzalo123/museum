"""Transactional storage and exhaustive verification for discovery proposals."""

import os
import shutil
import tempfile
from pathlib import Path

from pydantic import BaseModel, ValidationError

from catalog.models import Catalog
from curator.discovery.models import (
    DiscoveryReport,
    ExhibitionProposal,
    ProposalArtifact,
)
from curator.llm.errors import CurationError, curation_error
from curator.llm.models import ZERO_SHA256
from curator.llm.repository import path_exists, proposal_lock
from planning.revisions.serialization import canonical_json_bytes, sha256_bytes
from planning.validation import PlanValidator

PROPOSAL_JSON = "exhibition-proposal.json"
PROPOSAL_MARKDOWN = "proposal.md"
REPORT_JSON = "discovery-report.json"
PROPOSAL_FILES = {PROPOSAL_JSON, PROPOSAL_MARKDOWN, REPORT_JSON}


class LoadedDiscoveryProposal(BaseModel, frozen=True):
    root: Path
    proposal: ExhibitionProposal
    report: DiscoveryReport
    catalog: Catalog
    catalog_bytes: bytes
    proposal_bytes: bytes


def render_proposal_markdown(proposal: ExhibitionProposal, catalog: Catalog) -> str:
    """Render the stable human review for one proposal."""
    by_id = {artwork.id: artwork for artwork in catalog.artworks}
    lines = [
        f"# {proposal.plan.title}",
        "",
        proposal.summary,
        "",
        "## Solicitud de esta iteración",
        "",
        proposal.instruction,
        "",
        "## Enfoque curatorial",
        "",
        proposal.curatorial_rationale,
        "",
        "## Recorrido",
        "",
    ]
    for index, room in enumerate(proposal.plan.rooms, start=1):
        lines.extend((f"### {index}. {room.title}", ""))
        for placement in room.artworks:
            artwork = by_id[placement.artwork_id]
            author = artwork.author or "Autor desconocido"
            lines.append(f"- {artwork.title} — {author} (`{artwork.id}`)")
        lines.append("")
    lines.extend(
        (
            "## Datos de la propuesta",
            "",
            f"- Slug: `{proposal.slug}`",
            f"- Iteración: {proposal.iteration}",
            f"- Salas: {len(proposal.plan.rooms)}",
            f"- Obras: {len(proposal.plan.route)}",
            "",
        )
    )
    return "\n".join(lines)


def describe_artifact(path: str, content: bytes) -> ProposalArtifact:
    return ProposalArtifact(path=path, size=len(content), sha256=sha256_bytes(content))


def report_payload_bytes(report: DiscoveryReport) -> bytes:
    payload = report.model_copy(update={"report_sha256": ZERO_SHA256})
    return canonical_json_bytes(payload)


def finalize_report(report: DiscoveryReport) -> DiscoveryReport:
    return report.model_copy(update={"report_sha256": sha256_bytes(report_payload_bytes(report))})


def publish_proposal(
    output_path: Path,
    *,
    proposal: ExhibitionProposal,
    report: DiscoveryReport,
    catalog: Catalog,
    catalog_path: Path,
) -> None:
    """Stage, verify and atomically publish the three proposal artifacts."""
    proposal_bytes = canonical_json_bytes(proposal)
    markdown_bytes = render_proposal_markdown(proposal, catalog).encode("utf-8")
    if report.proposal != describe_artifact(PROPOSAL_JSON, proposal_bytes) or report.markdown != (
        describe_artifact(PROPOSAL_MARKDOWN, markdown_bytes)
    ):
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal artifact digests differ")

    with proposal_lock(output_path):
        if path_exists(output_path):
            raise curation_error("CURATION_OUTPUT_EXISTS", "proposal destination already exists")
        staging: Path | None = None
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            staging = Path(
                tempfile.mkdtemp(prefix=f".{output_path.name}.staging-", dir=output_path.parent)
            )
            _write(staging / PROPOSAL_JSON, proposal_bytes)
            _write(staging / PROPOSAL_MARKDOWN, markdown_bytes)
            _write(staging / REPORT_JSON, canonical_json_bytes(report))
            verify_proposal(staging, catalog_path=catalog_path)
            if path_exists(output_path):
                raise curation_error(
                    "CURATION_OUTPUT_EXISTS", "proposal destination already exists"
                )
            os.replace(staging, output_path)
            staging = None
        except CurationError:
            raise
        except OSError as error:
            raise curation_error(
                "CURATION_TRANSACTION_ERROR", "proposal publication failed"
            ) from error
        finally:
            if staging is not None and staging.exists() and not staging.is_symlink():
                shutil.rmtree(staging)


def verify_proposal(root: Path, *, catalog_path: Path) -> LoadedDiscoveryProposal:
    """Verify exact files, hashes, identities, catalog pin and MuseumPlan policy."""
    if root.is_symlink() or not root.is_dir():
        raise curation_error("CURATION_CONTEXT_ERROR", "proposal directory is invalid")
    entries = list(root.iterdir())
    if {entry.name for entry in entries} != PROPOSAL_FILES or any(
        entry.is_symlink() or not entry.is_file() for entry in entries
    ):
        raise curation_error("CURATION_CONTEXT_ERROR", "proposal contains unexpected entries")

    report_bytes = _read(root / REPORT_JSON)
    proposal_bytes = _read(root / PROPOSAL_JSON)
    markdown_bytes = _read(root / PROPOSAL_MARKDOWN)
    try:
        report = DiscoveryReport.model_validate_json(report_bytes, strict=True)
        proposal = ExhibitionProposal.model_validate_json(proposal_bytes, strict=True)
        catalog_bytes = catalog_path.read_bytes()
        catalog = Catalog.model_validate_json(catalog_bytes, strict=True)
    except (OSError, ValidationError) as error:
        raise curation_error(
            "CURATION_CONTEXT_ERROR", "proposal or catalog cannot be read strictly"
        ) from error

    if (
        canonical_json_bytes(report) != report_bytes
        or canonical_json_bytes(proposal) != proposal_bytes
    ):
        raise curation_error("CURATION_CONTEXT_ERROR", "proposal JSON is not canonical")
    if report.report_sha256 != sha256_bytes(report_payload_bytes(report)):
        raise curation_error("CURATION_CONTEXT_ERROR", "proposal report self-hash differs")
    if report.proposal != describe_artifact(PROPOSAL_JSON, proposal_bytes):
        raise curation_error("CURATION_CONTEXT_ERROR", "proposal JSON digest differs")
    if report.markdown != describe_artifact(PROPOSAL_MARKDOWN, markdown_bytes):
        raise curation_error("CURATION_CONTEXT_ERROR", "proposal Markdown digest differs")
    if markdown_bytes != render_proposal_markdown(proposal, catalog).encode("utf-8"):
        raise curation_error("CURATION_CONTEXT_ERROR", "proposal Markdown differs")
    if report.catalog.size != len(catalog_bytes) or report.catalog.sha256 != sha256_bytes(
        catalog_bytes
    ):
        raise curation_error("CURATION_CONTEXT_ERROR", "catalog bytes differ from proposal")
    _verify_identities(proposal, report, catalog)
    return LoadedDiscoveryProposal(
        root=root,
        proposal=proposal,
        report=report,
        catalog=catalog,
        catalog_bytes=catalog_bytes,
        proposal_bytes=proposal_bytes,
    )


def _verify_identities(
    proposal: ExhibitionProposal, report: DiscoveryReport, catalog: Catalog
) -> None:
    constraints = report.constraints
    plan = proposal.plan
    if (
        proposal.slug != report.slug
        or proposal.iteration != report.iteration
        or report.theme_sha256 != sha256_bytes(proposal.theme.encode("utf-8"))
        or report.instruction_sha256 != sha256_bytes(proposal.instruction.encode("utf-8"))
        or plan.plan_version != 1
        or plan.request.prompt != proposal.theme
        or plan.request.century != constraints.century
        or plan.request.artwork_count != constraints.artwork_count
        or plan.request.room_count != constraints.room_count
        or len(proposal.research.candidate_artwork_ids) != constraints.candidate_count
    ):
        raise curation_error("CURATION_POLICY_ERROR", "proposal identities or constraints differ")

    route_ids = [stop.artwork_id for stop in plan.route]
    if plan.request.required_artwork_ids != route_ids:
        raise curation_error(
            "CURATION_POLICY_ERROR", "required artwork IDs must equal the visitor route"
        )
    candidates = set(proposal.research.candidate_artwork_ids)
    if not set(route_ids).issubset(candidates):
        raise curation_error(
            "CURATION_POLICY_ERROR", "plan uses an artwork outside the research set"
        )

    by_id = {artwork.id: artwork for artwork in catalog.artworks}
    for artwork_id in candidates:
        artwork = by_id.get(artwork_id)
        if (
            artwork is None
            or artwork.century != constraints.century
            or artwork.author is None
            or not artwork.author.strip()
            or artwork.review_markdown is None
            or not artwork.review_markdown.strip()
            or not artwork.images
        ):
            raise curation_error(
                "CURATION_POLICY_ERROR", "research contains an ineligible catalog artwork"
            )
    validation = PlanValidator().validate(plan, catalog)
    if not validation.valid:
        raise curation_error("CURATION_POLICY_ERROR", "proposal plan validation failed")


def _write(path: Path, content: bytes) -> None:
    with path.open("xb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


def _read(path: Path) -> bytes:
    try:
        if path.is_symlink() or not path.is_file():
            raise OSError("not a regular file")
        return path.read_bytes()
    except OSError as error:
        raise curation_error("CURATION_CONTEXT_ERROR", f"cannot read {path.name}") from error
