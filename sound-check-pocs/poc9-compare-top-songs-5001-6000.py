#!/usr/bin/env python3
"""Compare saved songs absent from the first 5,000 top tracks with ranks 5,001-6,000."""

from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from spotify_web_api import SpotifyWebApi

SCRIPT_DIR = Path(__file__).resolve().parent
INPUT_FILE = (
    SCRIPT_DIR
    / "personal_data"
    / "intersections"
    / "savedSongsNotInTopSongs.txt"
)
OUTPUT_FILE = (
    SCRIPT_DIR
    / "personal_data"
    / "intersections"
    / "topSongs5001To6000Comparison.txt"
)
TOP_SONGS_FILE = (
    SCRIPT_DIR
    / "personal_data"
    / "intersections"
    / "topSongs5001To6000.txt"
)
TOP_SONGS_OFFSET = 5000
TOP_SONGS_COUNT = 1000
SCOPE = "user-top-read"


def read_saved_songs_not_in_top_songs(file_path):
    songs = []
    with file_path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            entry = line.strip()
            if not entry or entry.startswith("Generated on "):
                continue

            parts = [part.strip() for part in entry.rsplit(" | ", 3)]
            if len(parts) != 4 or not parts[3]:
                raise ValueError(
                    f"Malformed song entry at {file_path}:{line_number}: {entry}"
                )
            songs.append({
                "name": parts[0],
                "artist": parts[1],
                "album": parts[2],
                "id": parts[3],
            })

    if not songs:
        raise ValueError(f"No song entries found in {file_path}")
    return songs


def compare_songs(reference_songs, top_songs):
    reference_songs_by_id = {song["id"]: song for song in reference_songs}
    appearing = []
    seen_ids = set()
    for track in top_songs:
        track_id = track.get("id") if isinstance(track, dict) else None
        if track_id in reference_songs_by_id and track_id not in seen_ids:
            appearing.append(reference_songs_by_id[track_id])
            seen_ids.add(track_id)

    not_appearing = [song for song in reference_songs if song["id"] not in seen_ids]
    return appearing, not_appearing


def write_section(file, title, songs):
    file.write(f"\n{title} ({len(songs)})\n")
    file.write("-" * len(title) + "\n")
    if not songs:
        file.write("None\n")
        return
    for song in songs:
        fields = [song["name"], song["artist"], song["album"], song["id"]]
        file.write(" | ".join(fields) + "\n")


def write_top_songs(file_path, top_songs):
    with file_path.open("w", encoding="utf-8") as file:
        file.write(f"Generated on {datetime.now().strftime('%m/%d/%Y')}\n")
        for track in top_songs:
            if not isinstance(track, dict) or not track.get("id"):
                raise ValueError("A top-track response is missing its Spotify ID")
            artists = track.get("artists") or []
            artist = artists[0].get("name", "Unknown") if artists else "Unknown"
            album = track.get("album") or {}
            file.write(
                f"{track.get('name', 'Unknown')} | {artist} | "
                f"{album.get('name', 'Unknown')} | {track['id']}\n"
            )


def main():
    load_dotenv()
    reference_songs = read_saved_songs_not_in_top_songs(INPUT_FILE)

    api = SpotifyWebApi(scope=SCOPE)
    api.authorize_with_pkce()
    top_songs = api.get_top_songs(
        time_range="long_term",
        offset=TOP_SONGS_OFFSET,
        max_results=TOP_SONGS_COUNT,
    )
    appearing, not_appearing = compare_songs(reference_songs, top_songs)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    write_top_songs(TOP_SONGS_FILE, top_songs)
    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        file.write(f"Generated on {datetime.now().strftime('%m/%d/%Y')}\n")
        file.write(
            f"Fetched {len(top_songs)} long-term top tracks starting at rank "
            f"{TOP_SONGS_OFFSET + 1}; requested {TOP_SONGS_COUNT}.\n"
        )
        file.write(
            "Songs below retain their order from savedSongsNotInTopSongs.txt.\n"
        )
        write_section(
            file,
            "Found in long-term top tracks ranked 5001-6000",
            appearing,
        )
        write_section(
            file,
            "Not found in long-term top tracks ranked 5001-6000",
            not_appearing,
        )

    print(f"Wrote {len(top_songs)} ranked tracks to {TOP_SONGS_FILE}")
    print(f"Wrote comparison to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
