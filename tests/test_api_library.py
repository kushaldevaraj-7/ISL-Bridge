"""Speech-to-sign phrase-library behaviour, including honest unavailability."""

from __future__ import annotations

FAKE_MP4 = b"\x00\x00\x00\x18ftypmp42" + b"unit-test-clip" * 8

EXPECTED_PHRASE_IDS = {
    "hello",
    "good_morning",
    "how_are_you",
    "thank_you",
    "help",
    "what_is_your_name",
    "my_name_is",
    "where_are_you_going",
    "goodbye",
}

REMOVED_HELP_IDS = {"please_help_me", "i_need_help"}


def test_library_lists_metadata_only_phrases(client):
    data = client.get("/api/library").json()
    assert data["count"] >= 9
    # Honesty invariant: a phrase is only advertised when the team has marked
    # it verified AND a clip (local or YouTube) exists. The library may contain
    # team-verified entries, but nothing unverified may be advertised.
    for p in data["phrases"]:
        if p["available"]:
            assert p["verified"] is True
            assert p["video_exists"] or p.get("youtube_id")
    assert "verified ISL clip" in data["note"]


def test_exact_match_returns_phrase_but_not_supported(client):
    # Arrange a clip-less thank_you so the honest-unsupported behaviour is
    # tested regardless of which phrases the team has verified in the live
    # metadata (the test copy is restored from it each run).
    client.delete("/api/library/thank_you/video")
    data = client.post("/api/library/match", json={"text": "Thank you"}).json()
    assert data["matched"] is True
    assert data["score"] == 1.0
    assert data["phrase"]["id"] == "thank_you"
    assert data["supported"] is False
    assert "no verified ISL clip" in data["reason"]


def test_exactly_one_standalone_help_phrase(client):
    data = client.get("/api/library").json()
    help_phrases = [
        p for p in data["phrases"] if p["id"] == "help" or p["text"].upper() == "HELP"
    ]
    # Exactly one HELP entry exists, under the unique id `help`.
    assert len(help_phrases) == 1
    help_phrase = help_phrases[0]
    assert help_phrase["id"] == "help"
    assert help_phrase["text"] == "HELP"
    # Recognition gloss is exactly HELP; no clip, unverified, unavailable.
    assert help_phrase["isl_gloss"] == "HELP"
    assert help_phrase["video"] is None
    assert help_phrase["video_exists"] is False
    assert help_phrase.get("youtube_id") is None
    assert help_phrase["verified"] is False
    assert help_phrase["available"] is False
    # Both previous HELP entries are gone; every other phrase remains.
    remaining_ids = {p["id"] for p in data["phrases"]}
    assert not (REMOVED_HELP_IDS & remaining_ids)
    assert remaining_ids == EXPECTED_PHRASE_IDS


def test_help_recognition_gloss_matches_new_standalone_phrase(client):
    match = client.post("/api/library/match", json={"text": "help"}).json()
    assert match["matched"] is True
    assert match["score"] == 1.0
    assert match["phrase"]["id"] == "help"
    assert match["phrase"]["isl_gloss"] == "HELP"
    # Unverified and clip-less: honestly reported as unsupported.
    assert match["supported"] is False
    assert "no verified ISL clip" in match["reason"]
    # Exact uppercase text also resolves (matching logic itself is unchanged;
    # the aliases of the removed entries were deliberately not carried over).
    upper = client.post("/api/library/match", json={"text": "HELP"}).json()
    assert upper["matched"] is True and upper["phrase"]["id"] == "help"


def test_template_phrase_matches_as_partial(client):
    data = client.post(
        "/api/library/match", json={"text": "My name is Ravi"}
    ).json()
    assert data["matched"] is True
    assert data["partial"] is True
    assert data["phrase"]["id"] == "my_name_is"


def test_unrelated_text_is_reported_as_unmatched(client):
    data = client.post("/api/library/match", json={"text": "quantum banana"}).json()
    assert data["matched"] is False
    assert data["suggestions"]
    assert data["score"] < data["threshold"]


def test_match_validation(client):
    assert client.post("/api/library/match", json={"text": ""}).status_code == 422
    assert (
        client.post("/api/library/match", json={"text": "x" * 501}).status_code == 422
    )


def test_upload_requires_allowed_extension(client):
    response = client.post(
        "/api/library/thank_you/video",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 415


def test_upload_mark_verified_and_delete_clip(client):
    upload = client.post(
        "/api/library/thank_you/video",
        files={"file": ("clip.mp4", FAKE_MP4, "video/mp4")},
        data={"verified": "true", "source": "unit test clip"},
    )
    assert upload.status_code == 200
    phrase = upload.json()["phrase"]
    assert phrase["verified"] is True
    assert phrase["video_exists"] is True
    assert phrase["available"] is True

    media = client.get("/api/library/thank_you/video")
    assert media.status_code == 200
    assert media.content == FAKE_MP4

    match = client.post("/api/library/match", json={"text": "thanks"}).json()
    assert match["supported"] is True

    deleted = client.delete("/api/library/thank_you/video")
    assert deleted.status_code == 200
    assert deleted.json()["phrase"]["available"] is False
    assert client.get("/api/library/thank_you/video").status_code == 404


def test_unverified_upload_is_not_advertised_as_supported(client):
    response = client.post(
        "/api/library/hello/video",
        files={"file": ("hello.webm", FAKE_MP4, "video/webm")},
        data={"verified": "false"},
    )
    phrase = response.json()["phrase"]
    assert phrase["video_exists"] is True
    assert phrase["verified"] is False
    assert phrase["available"] is False
    assert phrase["video_url"] is not None


def test_patch_metadata_validation(client):
    # Start from a clip-less phrase so "verified but no clip" stays unavailable
    # regardless of what the live metadata has configured.
    client.delete("/api/library/hello/video")
    response = client.patch("/api/library/hello", json={"verified": True})
    assert response.status_code == 200
    phrase = response.json()["phrase"]
    assert phrase["verified"] is True
    # No clip yet, so it must still be unavailable.
    assert phrase["available"] is False

    assert client.patch("/api/library/hello", json={}).status_code == 422
    assert client.patch("/api/library/missing", json={"verified": True}).status_code == 404


# --------------------------------------------------------------- YouTube embed


def test_parse_accepts_recognised_youtube_url_forms(client):
    from backend.core.errors import ValidationError
    from backend.library.service import parse_youtube_video_id

    assert parse_youtube_video_id("https://youtu.be/yBQA3coUjH0") == "yBQA3coUjH0"
    assert (
        parse_youtube_video_id("https://www.youtube.com/watch?v=yBQA3coUjH0")
        == "yBQA3coUjH0"
    )
    assert (
        parse_youtube_video_id("https://m.youtube.com/watch?v=yBQA3coUjH0&t=42s")
        == "yBQA3coUjH0"
    )
    assert (
        parse_youtube_video_id("https://www.youtube.com/shorts/yBQA3coUjH0")
        == "yBQA3coUjH0"
    )
    assert (
        parse_youtube_video_id("https://www.youtube.com/embed/yBQA3coUjH0")
        == "yBQA3coUjH0"
    )
    assert (
        parse_youtube_video_id("https://music.youtube.com/watch?v=yBQA3coUjH0")
        == "yBQA3coUjH0"
    )
    try:
        parse_youtube_video_id("https://youtu.be/tooshort")
    except ValidationError:
        pass
    else:
        raise AssertionError("malformed youtu.be ID accepted")


def test_parse_rejects_arbitrary_urls_and_ids(client):
    from backend.core.errors import ValidationError
    from backend.library.service import parse_youtube_video_id

    bad = [
        "",  # empty
        "yBQA3coUjH0",  # bare ID, not a URL
        "https://vimeo.com/123456789",
        "https://example.com/watch?v=yBQA3coUjH0",
        "https://evil.host/embed/yBQA3coUjH0",
        "javascript:alert(1)",
        "ftp://youtu.be/yBQA3coUjH0",
        "https://youtube.com/watch?v=invalid_id!",  # 12th char invalid
        "https://youtube.com/watch?v=yBQA3coUjH0x",  # 12 characters
        "https://youtu.be/yBQA3coUjH0/extra",
        "https://youtube.com/shorts/short",
    ]
    for url in bad:
        try:
            parse_youtube_video_id(url)
        except ValidationError:
            continue
        raise AssertionError(f"should have rejected: {url!r}")


def test_youtube_save_is_unverified_and_unavailable(client):
    # Arrange a clip-less, unverified hello so the save-never-verifies rule is
    # tested regardless of the team's live metadata.
    client.delete("/api/library/hello/video")
    saved = client.post(
        "/api/library/hello/youtube",
        json={
            "url": "https://youtu.be/yBQA3coUjH0",
            "source": "External YouTube clip (pending ISL verification): "
            "https://youtu.be/yBQA3coUjH0",
        },
    )
    assert saved.status_code == 200
    phrase = saved.json()["phrase"]
    assert phrase["youtube_id"] == "yBQA3coUjH0"
    assert phrase["embed_url"] == "https://www.youtube-nocookie.com/embed/yBQA3coUjH0"
    assert phrase["video_kind"] == "youtube"
    # Not verified yet — must remain unavailable, never advertised as ISL.
    assert phrase["verified"] is False
    assert phrase["available"] is False
    match = client.post("/api/library/match", json={"text": "hello"}).json()
    assert match["supported"] is False


def test_verified_youtube_clip_becomes_available(client):
    # Arrange a fresh attach (delete also resets verified to False).
    client.delete("/api/library/hello/video")
    client.post(
        "/api/library/hello/youtube", json={"url": "https://youtu.be/yBQA3coUjH0"}
    )
    patched = client.patch("/api/library/hello", json={"verified": True})
    phrase = patched.json()["phrase"]
    assert phrase["verified"] is True and phrase["available"] is True
    assert phrase["embed_url"] == "https://www.youtube-nocookie.com/embed/yBQA3coUjH0"
    match = client.post("/api/library/match", json={"text": "hello"}).json()
    assert match["supported"] is True
    # Local file route must not serve the YouTube embed.
    assert client.get("/api/library/hello/video").status_code == 404


def test_youtube_url_validation_and_rejection(client):
    # Snapshot good_morning's live state; failed saves must change nothing.
    before = next(
        p for p in client.get("/api/library").json()["phrases"]
        if p["id"] == "good_morning"
    )
    failed_saves = [
        client.post("/api/library/hello/youtube", json={"url": ""}),
        client.post("/api/library/good_morning/youtube", json={"url": "https://vimeo.com/12345"}),
        client.post("/api/library/good_morning/youtube", json={"url": "not a url"}),
    ]
    for saved in failed_saves:
        assert saved.status_code == 422
    assert (
        client.post(
            "/api/library/missing/youtube", json={"url": "https://youtu.be/yBQA3coUjH0"}
        ).status_code
        == 404
    )
    # A rejected save must not write any metadata.
    after = client.get("/api/library").json()
    good_morning = next(p for p in after["phrases"] if p["id"] == "good_morning")
    for key in ("youtube_id", "verified", "available", "embed_url", "source", "video"):
        assert good_morning[key] == before[key], key


def test_youtube_save_does_not_change_verified_flag(client):
    # Arrange deterministic starting points (delete also resets verified).
    client.delete("/api/library/hello/video")
    client.patch("/api/library/hello", json={"verified": True})
    client.delete("/api/library/thank_you/video")
    phrase = client.post(
        "/api/library/hello/youtube", json={"url": "https://youtu.be/yBQA3coUjH0"}
    ).json()["phrase"]
    # Saving the URL left the team's verification decision intact.
    assert phrase["verified"] is True
    assert phrase["available"] is True

    other = client.post(
        "/api/library/thank_you/youtube",
        json={"url": "https://www.youtube.com/watch?v=abcd1234_-x"},
    ).json()["phrase"]
    assert other["verified"] is False


def test_delete_video_clears_youtube_clip(client):
    client.post(
        "/api/library/hello/youtube", json={"url": "https://youtu.be/yBQA3coUjH0"}
    )
    client.patch("/api/library/hello", json={"verified": True})
    deleted = client.delete("/api/library/hello/video").json()["phrase"]
    assert deleted["youtube_id"] is None
    assert deleted["verified"] is False
    assert deleted["available"] is False


# ------------------------------------------- YouTube verification (PATCH flow)


def test_verifying_attached_youtube_clip_persists_and_shows_available(client):
    """Explicit verification of an attached YouTube clip: PATCH verified=true.

    Mirrors the UI action: save URL (unverified) → PATCH verified → library
    refresh must still report verified + available.
    """
    # Arrange a fresh attach (delete also resets verified to False).
    client.delete("/api/library/hello/video")
    client.post(
        "/api/library/hello/youtube", json={"url": "https://youtu.be/yBQA3coUjH0"}
    )
    before = client.get("/api/library").json()
    hello_before = next(p for p in before["phrases"] if p["id"] == "hello")
    assert hello_before["verified"] is False and hello_before["available"] is False

    verified = client.patch("/api/library/hello", json={"verified": True})
    assert verified.status_code == 200
    assert verified.json()["phrase"]["available"] is True

    # Simulates the frontend `loadLibrary()` refresh after success.
    refreshed = client.get("/api/library").json()
    hello = next(p for p in refreshed["phrases"] if p["id"] == "hello")
    assert hello["verified"] is True
    assert hello["available"] is True
    # URL and provenance untouched by verification.
    assert hello["youtube_id"] == "yBQA3coUjH0"
    assert hello["embed_url"] == "https://www.youtube-nocookie.com/embed/yBQA3coUjH0"
    assert hello["source"].startswith("External YouTube embed, https://youtu.be/")


def test_verification_failure_paths(client):
    # No clip attached at all: verification alone must not make it available.
    client.delete("/api/library/how_are_you/video")
    no_clip = client.patch("/api/library/how_are_you", json={"verified": True})
    assert no_clip.status_code == 200
    assert no_clip.json()["phrase"]["verified"] is True
    assert no_clip.json()["phrase"]["available"] is False

    # Unknown phrase: 404, nothing created or changed.
    assert (
        client.patch("/api/library/does-not-exist", json={"verified": True}).status_code
        == 404
    )
    refreshed = client.get("/api/library").json()
    assert all(p["id"] != "does-not-exist" for p in refreshed["phrases"])

    # Empty patch (nothing to change) is rejected.
    assert client.patch("/api/library/hello", json={}).status_code == 422
