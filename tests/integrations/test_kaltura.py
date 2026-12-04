import httpx
import pytest

import canvas_mcp.integrations.kaltura as kaltura


@pytest.fixture(autouse=True)
def configured_kaltura(monkeypatch):
    monkeypatch.setenv("KALTURA_ENABLED", "true")
    monkeypatch.setenv("KALTURA_KAF_URL", "https://kaf.example.edu")
    monkeypatch.setenv("CANVAS_API_URL", "https://canvas.example.edu/api/v1")


def test_parse_gallery_extracts_media_entries_and_total():
    page = """
    <ul id="gallery">
      <li class="galleryItem" aria-setsize="2" aria-posinset="1">
        <div class="photo-group thumb_wrapper" title="Lecture 4">
          <a class="item_link" href="/media/t/1_abc123/678">Lecture 4</a>
        </div>
        <span class="duration">50:58</span>
      </li>
      <li class="galleryItem" aria-setsize="2" aria-posinset="2">
        <div class="photo-group thumb_wrapper" title="Lecture 3">
          <a class="item_link" href="/media/t/1_def456/678">Lecture 3</a>
        </div>
      </li>
    </ul>
    """

    entries, total = kaltura._parse_gallery(page)

    assert total == 2
    assert [(entry.entry_id, entry.gallery_id, entry.title) for entry in entries] == [
        ("1_abc123", "678", "Lecture 4"),
        ("1_def456", "678", "Lecture 3"),
    ]
    assert entries[0].duration == "50:58"


def test_parse_player_config_uses_player_script_not_other_ks_values():
    page = """
    <html><head>
      <script>var analytics = {"ks": "wrong-analytics-ks"};</script>
      <title>Lecture 4 - Example University</title>
    </head><body>
      <script id="playerScript">
        var config = {
          "provider": {
            "partnerId": 2323111,
            "env": {"serviceUrl": "https:\\/\\/www.kaltura.com\\/api_v3"},
            "ks": "right-player-ks"
          }
        };
      </script>
    </body></html>
    """

    ks, service_url, title = kaltura._parse_player_config(page)

    assert ks == "right-player-ks"
    assert service_url == "https://www.kaltura.com/api_v3"
    assert title == "Lecture 4 - Example University"


def test_vtt_to_text_removes_timing_and_deduplicates_adjacent_cues():
    vtt = """WEBVTT

00:00:01.000 --> 00:00:02.000
Hello <c>class</c>.

00:00:02.000 --> 00:00:03.000
Hello <c>class</c>.

00:00:03.000 --> 00:00:04.000
Today we discuss DFS &amp; graphs.
"""

    assert kaltura.vtt_to_text(vtt) == "Hello class.\nToday we discuss DFS & graphs."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "gallery_redirect",
    [
        "normal",
        "escaped_js",
        "alternate",
        "login",
        "wrong_gallery",
        "foreign_oidc",
        "foreign_launch",
    ],
)
async def test_open_media_gallery_completes_canvas_lti_flow(
    monkeypatch, gallery_redirect
):
    async def fake_canvas_request(method, endpoint, params=None):
        assert method == "GET"
        assert endpoint == "/courses/123/external_tools/sessionless_launch"
        assert params == {"id": "45", "launch_type": "course_navigation"}
        return {
            "id": 45,
            "url": "https://canvas.example.edu/courses/123/external_tools/45?session_token=secret",
        }

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        assert "authorization" not in request.headers
        assert "secret" not in request.headers.get("referer", "")
        if request.method == "GET" and url.startswith(
            "https://canvas.example.edu/courses/123/external_tools/45"
        ):
            oidc_action = (
                "https://foreign.example.edu/hosted/index/oidc-init"
                if gallery_redirect == "foreign_oidc"
                else "https://kaf.example.edu/hosted/index/oidc-init"
            )
            return httpx.Response(
                200,
                text=f"""
                <form method="post" action="{oidc_action}">
                  <input name="iss" value="https://canvas.instructure.com">
                  <input name="login_hint" value="secret-login-hint">
                  <input name="client_id" value="client">
                  <input name="lti_deployment_id" value="deployment">
                  <input name="target_link_uri" value="https://kaf.example.edu/course-gallery">
                  <input name="lti_message_hint" value="secret-message-hint">
                </form>
                """,
                request=request,
            )
        if (
            request.method == "POST"
            and url == "https://kaf.example.edu/hosted/index/oidc-init"
        ):
            return httpx.Response(
                302,
                headers={"Location": "https://canvas.example.edu/api/lti/authorize"},
                request=request,
            )
        if (
            request.method == "GET"
            and url == "https://canvas.example.edu/api/lti/authorize"
        ):
            return httpx.Response(
                200,
                text="""
                <form method="post" action="https://kaf.example.edu/hosted/index/oauth2-launch">
                  <input name="id_token" value="secret-id-token">
                  <input name="state" value="secret-state">
                </form>
                """,
                request=request,
            )
        if (
            request.method == "POST"
            and url == "https://kaf.example.edu/hosted/index/oauth2-launch"
        ):
            script_url = (
                r"\/channel\/123\/678"
                if gallery_redirect == "escaped_js"
                else "/channel/123/678"
            )
            if gallery_redirect == "foreign_launch":
                return httpx.Response(
                    307, headers={"location": "https://foreign.example.edu/leak"}
                )
            return httpx.Response(
                200,
                text=f"<script>window.location.href = '{script_url}';</script>",
                request=request,
            )
        if request.method == "GET" and url == "https://kaf.example.edu/channel/123/678":
            if gallery_redirect not in {"normal", "escaped_js"}:
                redirect_paths = {
                    "alternate": "/alternate-gallery",
                    "login": "/login",
                    "wrong_gallery": "/channel/other/999999999",
                }
                return httpx.Response(
                    302,
                    headers={"Location": redirect_paths[gallery_redirect]},
                    request=request,
                )
        if request.method == "GET" and url in {
            "https://kaf.example.edu/channel/123/678",
            "https://kaf.example.edu/alternate-gallery",
            "https://kaf.example.edu/channel/other/999999999",
        }:
            return httpx.Response(
                200,
                text="""
                <li class="galleryItem" aria-setsize="1">
                  <div class="photo-group thumb_wrapper" title="Lecture 4">
                    <a class="item_link" href="/media/t/1_abc123/678">Lecture 4</a>
                  </div>
                </li>
                """,
                request=request,
            )
        if request.method == "GET" and url == "https://kaf.example.edu/login":
            return httpx.Response(200, text="Please sign in", request=request)
        raise AssertionError(f"unexpected request: {request.method} {url}")

    real_client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), follow_redirects=True
    )
    monkeypatch.setattr(kaltura, "make_canvas_request", fake_canvas_request)
    monkeypatch.setattr(kaltura.httpx, "AsyncClient", lambda **_kwargs: real_client)

    if gallery_redirect in {"login", "wrong_gallery", "foreign_oidc", "foreign_launch"}:
        with pytest.raises(kaltura.KalturaIntegrationError):
            await kaltura.open_media_gallery(123, external_tool_id=45)
        return

    session = await kaltura.open_media_gallery(123, external_tool_id=45)
    try:
        assert session.gallery_id == "678"
        assert session.kaf_origin == "https://kaf.example.edu"
        entries, total = await session.list_entries()
        assert total == 1
        assert [entry.entry_id for entry in entries] == ["1_abc123"]
    finally:
        await session.close()
        assert real_client.is_closed


@pytest.mark.asyncio
async def test_caption_asset_list_and_large_segment_transcript():
    media_page = """
    <html><head><title>Lecture 4</title></head><body>
      <script id="playerScript">
        var config = {"provider": {
          "env": {"serviceUrl": "https:\\/\\/www.kaltura.com\\/api_v3"},
          "ks": "temporary-player-ks"
        }};
      </script>
      1_abc123
    </body></html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://kaf.example.edu/media/t/1_abc123/678":
            return httpx.Response(200, text=media_page, request=request)
        if (
            url
            == "https://www.kaltura.com/api_v3/service/caption_captionasset/action/list"
        ):
            form = request.content.decode()
            assert "temporary-player-ks" in form
            return httpx.Response(
                200,
                json={
                    "totalCount": 1,
                    "objects": [
                        {
                            "id": "1_caption1",
                            "entryId": "1_abc123",
                            "language": "English",
                            "languageCode": "en",
                            "label": "English (auto-generated)",
                            "isDefault": True,
                            "status": 2,
                            "accuracy": 96,
                            "fileExt": "srt",
                        }
                    ],
                    "objectType": "KalturaCaptionAssetListResponse",
                },
                request=request,
            )
        if "/serveWebVTT/captionAssetId/1_caption1/segmentDuration/10000/" in url:
            assert "temporary-player-ks" in url
            return httpx.Response(
                200,
                text="WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHello class.\n",
                request=request,
            )
        raise AssertionError(f"unexpected request: {request.method} {url}")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    session = kaltura.KalturaMediaGallerySession(
        client,
        course_id=123,
        external_tool_id=45,
        kaf_origin="https://kaf.example.edu",
        channel_url="https://kaf.example.edu/channel/123/678",
        channel_html="",
    )
    try:
        transcript = await session.get_transcript("1_abc123")
    finally:
        await session.close()

    assert transcript.caption.asset_id == "1_caption1"
    assert transcript.used_segment_fallback is False
    assert kaltura.vtt_to_text(transcript.vtt) == "Hello class."


@pytest.mark.asyncio
async def test_caption_api_exception_does_not_echo_player_ks():
    secret = "do-not-echo-this-player-ks"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "code": "INVALID_KS",
                "message": "Invalid KS",
                "args": [{"name": "ks", "value": secret}],
                "objectType": "KalturaAPIException",
            },
            request=request,
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    session = kaltura.KalturaMediaGallerySession(
        client,
        course_id=123,
        external_tool_id=45,
        kaf_origin="https://kaf.example.edu",
        channel_url="https://kaf.example.edu/channel/123/678",
        channel_html="",
    )
    try:
        with pytest.raises(kaltura.KalturaIntegrationError) as exc_info:
            await session._caption_assets(
                "1_abc123",
                ks=secret,
                service_url="https://www.kaltura.com/api_v3",
            )
    finally:
        await session.close()

    assert secret not in str(exc_info.value)
