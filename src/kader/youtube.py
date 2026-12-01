"""Thin YouTube Data API v3 client with retries and quota tracking.

Only official endpoints are used. search.list is used for channel
discovery only (it has its own small daily allowance).
"""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Iterator

import requests

API = "https://www.googleapis.com/youtube/v3/"
COST = {"channels": 1, "playlistItems": 1, "videos": 1,
        "commentThreads": 1, "search": 100}

log = logging.getLogger("kader.youtube")


class QuotaExceeded(RuntimeError):
    pass


def load_api_key(root: Path) -> str:
    """Read YOUTUBE_API_KEY from the environment or from <root>/.env."""
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    env_file = root / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("YOUTUBE_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        raise SystemExit("YOUTUBE_API_KEY is missing. Copy .env.example to .env and paste your key.")
    return key


class YouTubeClient:
    def __init__(self, api_key: str, max_retries: int = 4):
        self.key = api_key
        self.max_retries = max_retries
        self.session = requests.Session()
        self.units_used = 0

    # ---- low level ---------------------------------------------------------
    def get(self, endpoint: str, **params) -> dict:
        params = {k: v for k, v in params.items() if v is not None}
        params["key"] = self.key
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.get(API + endpoint, params=params, timeout=30)
            except requests.RequestException as exc:
                log.warning("%s network error (%s), attempt %d", endpoint, exc, attempt)
                time.sleep(2 * attempt)
                continue
            self.units_used += COST.get(endpoint, 1)
            if resp.status_code == 200:
                return resp.json()
            reason = _reason(resp)
            if reason in ("quotaExceeded", "dailyLimitExceeded"):
                raise QuotaExceeded(f"{endpoint}: {reason}")
            if resp.status_code in (403, 404) and reason in (
                    "commentsDisabled", "forbidden", "videoNotFound",
                    "channelNotFound", "playlistNotFound"):
                return {"items": [], "_error": reason}
            if resp.status_code >= 500 or reason in ("rateLimitExceeded", "backendError"):
                log.warning("%s %s %s, retry %d", endpoint, resp.status_code, reason, attempt)
                time.sleep(2 * attempt)
                continue
            raise RuntimeError(f"{endpoint} failed: {resp.status_code} {reason} {resp.text[:300]}")
        raise RuntimeError(f"{endpoint} failed after {self.max_retries} attempts")

    # ---- channels ----------------------------------------------------------
    def channels(self, ids: list[str]) -> list[dict]:
        out: list[dict] = []
        for i in range(0, len(ids), 50):
            batch = ids[i:i + 50]
            data = self.get("channels", part="snippet,statistics,contentDetails,brandingSettings",
                            id=",".join(batch), maxResults=50)
            out.extend(data.get("items", []))
        return out

    def channel_id_for_handle(self, handle: str) -> str | None:
        handle = handle if handle.startswith("@") else "@" + handle
        data = self.get("channels", part="id", forHandle=handle)
        items = data.get("items", [])
        return items[0]["id"] if items else None

    def search_channels(self, query: str, max_results: int = 50) -> list[str]:
        data = self.get("search", part="snippet", q=query, type="channel",
                        relevanceLanguage="ar", maxResults=max_results)
        return [it["snippet"]["channelId"] for it in data.get("items", [])]

    # ---- uploads -----------------------------------------------------------
    def recent_uploads(self, uploads_playlist: str, n: int = 3) -> list[tuple[str, str]]:
        """(published date, title) of the latest n uploads, newest first. Costs 1 unit."""
        data = self.get("playlistItems", part="contentDetails,snippet",
                        playlistId=uploads_playlist, maxResults=n)
        return [((it["contentDetails"].get("videoPublishedAt") or "")[:10], it["snippet"].get("title", ""))
                for it in data.get("items", [])]

    def uploads_since(self, uploads_playlist: str, since_iso: str,
                      max_pages: int = 60) -> Iterator[dict]:
        """Yield playlist items newest first until a full page is older than since_iso."""
        token = None
        for _ in range(max_pages):
            data = self.get("playlistItems", part="contentDetails,snippet",
                            playlistId=uploads_playlist, maxResults=50, pageToken=token)
            items = data.get("items", [])
            older = 0
            for it in items:
                published = it["contentDetails"].get("videoPublishedAt") or ""
                if published and published < since_iso:
                    older += 1
                    continue
                yield it
            token = data.get("nextPageToken")
            if not token or (items and older == len(items)):
                return

    # ---- videos ------------------------------------------------------------
    def videos(self, ids: list[str]) -> list[dict]:
        out: list[dict] = []
        for i in range(0, len(ids), 50):
            data = self.get("videos", part="snippet,contentDetails,statistics,liveStreamingDetails",
                            id=",".join(ids[i:i + 50]), maxResults=50)
            out.extend(data.get("items", []))
        return out

    # ---- comments ----------------------------------------------------------
    def comments(self, video_id: str, order: str, limit: int) -> tuple[list[dict], str | None]:
        data = self.get("commentThreads", part="snippet", videoId=video_id, order=order,
                        maxResults=min(100, limit), textFormat="plainText")
        return data.get("items", [])[:limit], data.get("_error")


def _reason(resp: requests.Response) -> str:
    try:
        errors = resp.json()["error"].get("errors", [])
        return errors[0].get("reason", "") if errors else resp.json()["error"].get("status", "")
    except Exception:
        return ""
