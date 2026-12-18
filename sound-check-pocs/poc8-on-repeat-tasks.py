#!/usr/bin/env python3
"""Save or remove older On Repeat songs based on the top songs list."""

import calendar
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from spotify_web_api import SpotifyWebApi
from spotify_playlist_config import poc8_on_repeat_playlist_id

SCRIPT_DIR = Path(__file__).resolve().parent
PLAYLIST_ID = poc8_on_repeat_playlist_id
TOP_SONGS_FILE = SCRIPT_DIR / "personal_data" / "intersections" / "topSongs.txt"
OUTPUT_FILE = SCRIPT_DIR / "personal_data" / "onRepeatUpdates.txt"
SCOPE = (
    "playlist-read-private playlist-read-collaborative "
    "playlist-modify-public playlist-modify-private "
    "user-library-read user-library-modify"
)


def subtract_months(value, months):
    month_index = value.year * 12 + value.month - 1 - months
    year, month_index = divmod(month_index, 12)
    month = month_index + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def read_top_song_ids(file_path):
    top_song_ids = set()
    with file_path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            entry = line.strip()
            if not entry or entry.startswith("Generated on "):
                continue

            parts = entry.rsplit(" | ", 1)
            if len(parts) != 2 or not parts[1].strip():
                raise ValueError(
                    f"Malformed top song entry at {file_path}:{line_number}: {entry}"
                )
            top_song_ids.add(parts[1].strip())

    if not top_song_ids:
        raise ValueError(f"No track IDs found in {file_path}")
    return top_song_ids


def parse_added_at(value):
    if not isinstance(value, str) or not value:
        return None

    try:
        added_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None

    if added_at.tzinfo is None:
        added_at = added_at.replace(tzinfo=timezone.utc)
    return added_at.astimezone(timezone.utc)


def classify_playlist_items(items, top_song_ids, cutoff):
    classified = {
        "old_top_songs": [],
        "old_other_songs": [],
        "recent_top_songs": [],
        "recent_other_songs": [],
        "unclassified": [],
    }

    for position, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            classified["unclassified"].append({
                "position": position,
                "id": None,
                "name": "Unavailable playlist item",
                "artists": "Unknown",
                "album": "Unknown",
                "added_at": None,
            })
            continue

        track = item.get("track")
        if not isinstance(track, dict):
            classified["unclassified"].append({
                "position": position,
                "id": None,
                "name": "Unavailable or non-track playlist item",
                "artists": "Unknown",
                "album": "Unknown",
                "added_at": parse_added_at(item.get("added_at")),
            })
            continue

        song = {
            "position": position,
            "id": track.get("id"),
            "name": track.get("name") or "Unknown",
            "artists": ", ".join(
                artist.get("name", "Unknown")
                for artist in (track.get("artists") or [])
                if isinstance(artist, dict)
            ) or "Unknown",
            "album": (track.get("album") or {}).get("name", "Unknown"),
            "added_at": parse_added_at(item.get("added_at")),
        }

        if not isinstance(song["id"], str) or not song["id"] or song["added_at"] is None:
            classified["unclassified"].append(song)
            continue

        in_top_songs = song["id"] in top_song_ids
        if song["added_at"] <= cutoff:
            section = "old_top_songs" if in_top_songs else "old_other_songs"
        else:
            section = "recent_top_songs" if in_top_songs else "recent_other_songs"
        classified[section].append(song)

    classified["recent_other_songs"].sort(key=lambda song: song["added_at"])
    return classified


def format_song(song):
    added_at = song["added_at"]
    added_date = added_at.strftime("%Y-%m-%d") if added_at else "Unknown date"
    name = song["name"].replace("|", r"\|")
    artists = song["artists"].replace("|", r"\|")
    album = song["album"].replace("|", r"\|")
    track_id = song["id"] or "Unknown ID"
    line = (
        f"{added_date} | {name} | {artists} | {album} | "
        f"{track_id} | Playlist position: {song['position']}"
    )
    if song.get("action_status"):
        line += f" | Action: {song['action_status']}"
    return line


def write_section(file, title, songs):
    file.write(f"\n{title} ({len(songs)})\n")
    file.write("-" * len(title) + "\n")
    if not songs:
        file.write("None\n")
        return
    for song in songs:
        file.write(format_song(song) + "\n")


def apply_spotify_changes(api, playlist_id, playlist, classified):
    songs_to_save = classified["old_top_songs"]
    track_ids_to_save = list(dict.fromkeys(song["id"] for song in songs_to_save))
    save_result = (
        api.save_songs(track_ids_to_save)
        if track_ids_to_save
        else {"saved": [], "already_saved": [], "failed": []}
    )

    songs_to_unsave = classified["old_other_songs"]
    track_ids_to_unsave = list(dict.fromkeys(song["id"] for song in songs_to_unsave))
    unsave_result = (
        api.unsave_songs(track_ids_to_unsave)
        if track_ids_to_unsave
        else {"unsaved": [], "not_saved": [], "failed": []}
    )

    save_status_by_id = {}
    for track_id in save_result["saved"]:
        save_status_by_id[track_id] = "Saved to library"
    for track_id in save_result["already_saved"]:
        save_status_by_id[track_id] = "Already in library"
    for track_id in save_result["failed"]:
        save_status_by_id[track_id] = "Save failed"

    successfully_saved_ids = set(save_result["saved"]) | set(save_result["already_saved"])
    unsave_status_by_id = {}
    for track_id in unsave_result["unsaved"]:
        unsave_status_by_id[track_id] = "Removed from library"
    for track_id in unsave_result["not_saved"]:
        unsave_status_by_id[track_id] = "Already unsaved"
    for track_id in unsave_result["failed"]:
        unsave_status_by_id[track_id] = "Unsave failed"

    successfully_unsaved_ids = set(unsave_result["unsaved"]) | set(unsave_result["not_saved"])
    songs_ready_to_remove = [
        song for song in songs_to_save if song["id"] in successfully_saved_ids
    ] + [
        song for song in songs_to_unsave if song["id"] in successfully_unsaved_ids
    ]
    songs_to_remove = songs_ready_to_remove
    songs_to_remove.sort(key=lambda song: song["position"])

    for song in songs_to_save:
        song["action_status"] = save_status_by_id.get(song["id"], "No save result returned")
    for song in songs_to_unsave:
        song["action_status"] = unsave_status_by_id.get(
            song["id"], "No unsave result; left in On Repeat"
        )

    removal_error = None
    if songs_to_remove:
        track_uris = [f"spotify:track:{song['id']}" for song in songs_to_remove]
        try:
            api.remove_playlist_items(
                playlist_id,
                track_uris,
                playlist.get("snapshot_id"),
            )
        except Exception as error:
            removal_error = f"{type(error).__name__}: {error}"
            for song in songs_to_remove:
                song["action_status"] = (
                    f"{song['action_status']}; removal failed, check playlist state"
                )
        else:
            for song in songs_to_remove:
                song["action_status"] = f"{song['action_status']}; removed from On Repeat"

    return save_result, unsave_result, removal_error


def generate_report(classified, cutoff, generated_at, save_result, unsave_result, removal_error):
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        file.write(f"Generated on {generated_at.astimezone().strftime('%m/%d/%Y')}\n")
        file.write(f"Cutoff (UTC): {cutoff.strftime('%Y-%m-%d %H:%M')}\n")
        file.write(
            f"Library saves: {len(save_result['saved'])} saved, "
            f"{len(save_result['already_saved'])} already saved, "
            f"{len(save_result['failed'])} failed.\n"
        )
        file.write(
            f"Library unsaves: {len(unsave_result['unsaved'])} unsaved, "
            f"{len(unsave_result['not_saved'])} already unsaved, "
            f"{len(unsave_result['failed'])} failed.\n"
        )
        if removal_error:
            file.write(f"Playlist removal error: {removal_error}\n")
            file.write("If multiple removal batches were sent, some may have succeeded.\n")

        write_section(
            file,
            "On or before cutoff - save, then remove from On Repeat (in top songs)",
            classified["old_top_songs"],
        )
        write_section(
            file,
            "On or before cutoff - unsave, then remove from On Repeat (not in top songs)",
            classified["old_other_songs"],
        )
        write_section(
            file,
            "After cutoff - in top songs (On Repeat order)",
            classified["recent_top_songs"],
        )
        write_section(
            file,
            "After cutoff - not in top songs (oldest to youngest)",
            classified["recent_other_songs"],
        )
        write_section(
            file,
            "Could not classify (missing track ID or added date)",
            classified["unclassified"],
        )

    print(f"Wrote On Repeat update results to {OUTPUT_FILE}")


def main():
    if PLAYLIST_ID == "YOUR_ON_REPEAT_PLAYLIST_ID":
        raise ValueError("Set PLAYLIST_ID to your On Repeat playlist ID before running.")

    load_dotenv()
    top_song_ids = read_top_song_ids(TOP_SONGS_FILE)
    api = SpotifyWebApi(scope=SCOPE)
    api.authorize_with_pkce()

    playlist = api.get_playlist(PLAYLIST_ID)
    items = playlist.get("tracks", {}).get("items", [])
    print(f"Fetched {len(items)} items from {playlist.get('name', 'On Repeat')}.")

    generated_at = datetime.now(timezone.utc)
    cutoff = subtract_months(generated_at, 2)
    classified = classify_playlist_items(items, top_song_ids, cutoff)
    save_result, unsave_result, removal_error = apply_spotify_changes(
        api, PLAYLIST_ID, playlist, classified
    )
    generate_report(
        classified, cutoff, generated_at, save_result, unsave_result, removal_error
    )

    failures = []
    if save_result["failed"]:
        failures.append(f"Failed to save {len(save_result['failed'])} songs")
    if unsave_result["failed"]:
        failures.append(f"Failed to unsave {len(unsave_result['failed'])} songs")
    if removal_error:
        failures.append(f"Failed to remove songs from On Repeat: {removal_error}")
    if failures:
        raise RuntimeError("; ".join(failures))

    print("Spotify updates completed.")


if __name__ == "__main__":
    main()
