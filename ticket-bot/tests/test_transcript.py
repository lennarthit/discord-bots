from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from services.transcript_service import TranscriptService


@pytest.mark.asyncio
async def test_transcript_escapes_content_and_includes_attachments(tmp_path):
    author = SimpleNamespace(display_name="<Staff>", name="staff")
    message = SimpleNamespace(
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        clean_content="<script>alert(1)</script>",
        author=author,
        embeds=[],
        attachments=[SimpleNamespace(url="https://example.test/a.png", filename="a.png")],
    )

    class Channel:
        def history(self, *, limit, oldest_first):
            async def messages():
                yield message

            return messages()

    service = TranscriptService(SimpleNamespace(transcript_directory=str(tmp_path)))
    output = await service.generate(
        Channel(),
        {
            "ticket_id": 7,
            "category_name": "General",
            "creator_id": 12,
            "claimed_by": None,
            "created_at": "2026-01-01T00:00:00+00:00",
            "closed_at": "2026-01-01T01:00:00+00:00",
        },
    )
    transcript = output.read_text(encoding="utf-8")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in transcript
    assert "&lt;Staff&gt;" in transcript
    assert "https://example.test/a.png" in transcript
    assert "<script>alert(1)</script>" not in transcript
