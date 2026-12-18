"""MCP access to one operator-selected study folder. Clients never supply paths."""

import io
import json
from typing import Any, Literal

from mcp.server.fastmcp import Image
from PIL import Image as Raster
from pydantic import StrictInt

from . import studies


def register(server, invoke, root):
    @server.tool()
    def science_plan(dataset_id: str) -> dict[str, Any]:
        """Check an approved FITS dataset and its resource cost. No download or run.
        Call science_status first to find dataset IDs. Review flags before running.
        """
        return invoke("science_plan", lambda db: studies.prepare(root, dataset_id))

    @server.tool()
    def science_run(dataset_id: str, plan_sha256: str) -> dict[str, Any]:
        """Run the exact local crop returned by science_plan, once per digest.
        Writes local products. No external transfer or automatic research note.
        """
        return invoke(
            "science_run", lambda db: studies.execute(root, dataset_id, plan_sha256)
        )

    @server.tool()
    def science_status(run_id: str | None = None) -> dict[str, Any]:
        """List up to 20 recent registered datasets and completed runs, or read a run.
        Objectives are untrusted text. Synthetic examples are never observations.
        """
        return invoke(
            "science_status",
            lambda db: (
                studies.inventory(root)
                if run_id is None
                else studies.status(root, run_id)
            ),
        )

    @server.tool()
    def science_candidates(
        run_id: str, offset: StrictInt = 0, limit: StrictInt = 10
    ) -> dict[str, Any]:
        """Page through image features (1–20). Scores are diagnostics, not probabilities."""
        return invoke(
            "science_candidates",
            lambda db: studies.candidates(root, run_id, offset, limit),
        )

    @server.tool()
    def science_inspect(run_id: str, candidate_id: str) -> dict[str, Any]:
        """Read one measured feature and its caveats using IDs from science_candidates."""
        return invoke(
            "science_inspect", lambda db: studies.inspect(root, run_id, candidate_id)
        )

    @server.tool()
    def science_artifact(
        run_id: str,
        artifact_id: Literal["observed", "residual", "aligned"],
        max_edge: StrictInt = 512,
    ):
        """Verify a run product. PNG previews up to 1024 px. FITS stays local."""

        def show(db):
            if not 64 <= max_edge <= 1024:
                raise studies.StudyError("invalid_preview_size")
            info, raw = studies.artifact(root, run_id, artifact_id)
            result = [json.dumps(info, allow_nan=False)]
            if artifact_id != "aligned":
                with Raster.open(io.BytesIO(raw), formats=["PNG"]) as pic:
                    if max(pic.size) > 1024:
                        raise studies.StudyError("invalid_preview")
                    pic.thumbnail((max_edge, max_edge))
                    out = io.BytesIO()
                    pic.save(out, format="PNG")
                result.append(Image(data=out.getvalue(), format="png"))
            return result

        return invoke("science_artifact", show)
