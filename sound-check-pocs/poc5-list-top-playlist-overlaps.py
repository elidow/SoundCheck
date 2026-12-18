# Eli Dow
# January 2026
# SoundCheck POC - List Critical and Regular Playlist Overlaps

import os
from collections import Counter, defaultdict
from itertools import combinations
from dotenv import load_dotenv
from datetime import datetime
from spotify_playlist_config import POC5_CRITICAL_NON_OVERLAP_GROUPS, POC5_PLAYLIST_IDS

load_dotenv()
filePath = os.getenv("FILE_PATH") or ""

input_file = os.path.join(filePath, 'playlist-songs/mostFrequentPlaylistSongs.txt')
basic_stats_file = os.path.join(filePath, 'playlist-songs/basicPlaylistStats.txt')
output_file = os.path.join(filePath, 'playlistOverlaps.txt')

def load_playlist_name_mappings(stats_file):
    name_to_id = {}
    id_to_name = {}
    in_playlist_section = False

    with open(stats_file, 'r') as fin:
        for line_number, line in enumerate(fin, start=1):
            entry = line.strip()
            if not in_playlist_section:
                if entry == "Playlists + IDs:":
                    in_playlist_section = True
                continue
            if not entry:
                break
            if " | " not in entry:
                raise ValueError(
                    f"Malformed playlist entry in {stats_file} at line {line_number}: {entry}"
                )

            name, playlist_id = entry.rsplit(" | ", 1)
            name = name.strip()
            playlist_id = playlist_id.strip()
            if not name or not playlist_id:
                raise ValueError(
                    f"Malformed playlist entry in {stats_file} at line {line_number}: {entry}"
                )
            if name in name_to_id and name_to_id[name] != playlist_id:
                raise ValueError(f"Playlist name {name!r} maps to multiple IDs in {stats_file}")
            if playlist_id in id_to_name and id_to_name[playlist_id] != name:
                raise ValueError(f"Playlist ID {playlist_id!r} maps to multiple names in {stats_file}")

            name_to_id[name] = playlist_id
            id_to_name[playlist_id] = name

    if not in_playlist_section or not name_to_id:
        raise ValueError(f"Missing or empty 'Playlists + IDs' section in {stats_file}")

    return name_to_id, id_to_name


def main():
    pair_counter = Counter()
    pair_songs = defaultdict(set)
    playlist_ids = set(POC5_PLAYLIST_IDS)
    critical_playlist_ids = {
        playlist_id
        for group in POC5_CRITICAL_NON_OVERLAP_GROUPS.values()
        for playlist_id in group
    }
    if not critical_playlist_ids <= playlist_ids:
        missing_ids = sorted(critical_playlist_ids - playlist_ids)
        raise ValueError(f"Critical group IDs missing from POC5_PLAYLIST_IDS: {', '.join(missing_ids)}")

    playlist_name_to_id, playlist_id_to_name = load_playlist_name_mappings(basic_stats_file)
    missing_ids = sorted(playlist_ids - set(playlist_id_to_name))
    if missing_ids:
        raise ValueError(
            f"POC5_PLAYLIST_IDS not found in the 'Playlists + IDs' section of "
            f"{basic_stats_file}: {', '.join(missing_ids)}"
        )
    with open(input_file, 'r') as fin:
        for line_number, line in enumerate(fin, start=1):
            line = line.strip()
            if not line:
                continue
            # Format: count: Song Name | Artist | Id | Playlists: playlist1, playlist2, ...
            parts = line.split(' | Playlists: ')
            if len(parts) != 2:
                continue
            playlists_str = parts[1]
            playlists = set()
            for playlist_name in playlists_str.split(','):
                playlist_name = playlist_name.strip()
                if not playlist_name:
                    continue
                if playlist_name not in playlist_name_to_id:
                    raise ValueError(
                        f"Playlist {playlist_name!r} on line {line_number} of {input_file} "
                        f"is missing from {basic_stats_file}"
                    )
                playlist_id = playlist_name_to_id[playlist_name]
                if playlist_id in playlist_ids:
                    playlists.add(playlist_id)
            # Extract the song name from the left side (after the leading count)
            left = parts[0]
            # left format: "count: Song Name | Artist | Id"
            song = left.split(': ', 1)[1].split(' | ')[0].strip() if ': ' in left else left.split(' | ')[0].strip()
            for pair in combinations(sorted(playlists), 2):
                pair_counter[pair] += 1
                pair_songs[pair].add(song)

    critical_pairs = {
        tuple(sorted(pair))
        for group in POC5_CRITICAL_NON_OVERLAP_GROUPS.values()
        for pair in combinations(group, 2)
    }
    critical_overlaps = [
        (pair, count)
        for pair, count in pair_counter.items()
        if pair in critical_pairs
    ]
    regular_overlaps = [
        (pair, count)
        for pair, count in pair_counter.items()
        if count >= 5 and pair not in critical_pairs
    ]
    critical_overlaps.sort(key=lambda item: (-item[1], item[0]))
    regular_overlaps.sort(key=lambda item: (-item[1], item[0]))
    total_overlaps = len(critical_overlaps) + len(regular_overlaps)
    playlist_appearances = Counter(
        playlist_id
        for overlaps in (critical_overlaps, regular_overlaps)
        for pair, _ in overlaps
        for playlist_id in pair
    )

    # Human-friendly generated date for output files
    current_date = datetime.now().strftime("%m/%d/%Y")

    with open(output_file, 'w') as fout:
        fout.write(f"Generated on {current_date}\n")
        fout.write(f"{len(critical_overlaps)} Critical Overlaps\n")
        fout.write(f"{len(regular_overlaps)} Regular Overlaps\n")
        fout.write(f"{total_overlaps} Total Overlaps\n\n")

        for title, overlaps in (
            ("Critical Overlaps", critical_overlaps),
            ("Regular Overlaps (5+ songs)", regular_overlaps),
        ):
            fout.write(f"{title}\n")
            for pair, count in overlaps:
                playlist1, playlist2 = (playlist_id_to_name[playlist_id] for playlist_id in pair)
                songs = sorted(pair_songs.get(pair, []))
                songs_str = ", ".join(songs)
                fout.write(f"{count}: {playlist1} + {playlist2}:\n  {songs_str}\n\n")

        fout.write("Playlist Appearances\n")
        for playlist_id, appearances in sorted(
            playlist_appearances.items(),
            key=lambda item: (-item[1], playlist_id_to_name[item[0]].casefold()),
        ):
            fout.write(f"{playlist_id_to_name[playlist_id]}: {appearances}\n")

    print(f"Critical overlaps: {len(critical_overlaps)}")
    print(f"Regular overlaps: {len(regular_overlaps)}")
    print(f"Total overlaps: {total_overlaps}")
    print(f"Wrote playlist overlaps to {output_file}")

if __name__ == "__main__":
    main()
