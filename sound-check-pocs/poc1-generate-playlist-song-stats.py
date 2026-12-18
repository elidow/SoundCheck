# Eli Dow
# January 2026
# SoundCheck POC - Generate comprehensive playlist song statistics

import os
import time
from datetime import datetime, timezone
from dateutil.relativedelta import relativedelta
from dotenv import load_dotenv
from spotify_web_api import SpotifyWebApi

load_dotenv()
filePath = os.getenv("FILE_PATH")

# Class for Playlist Stats
class PlaylistStats:
    def __init__(self, title, playlist_id, tracks, outdated, recent, somewhat_recent):
        self.title = title
        self.playlist_id = playlist_id
        self.tracks = tracks
        self.outdated = outdated
        self.recent = recent
        self.somewhat_recent = somewhat_recent

# Calculate percentage of songs added in a date range
def calcPlaylistSongsAddedInRangePercentage(playlist, startDate, endDate):
    playlistSongs = playlist["tracks"]["items"]
    outdated = 0
    for i in range(len(playlistSongs)):
        dateAdded = playlistSongs[i]["added_at"]
        if startDate < dateAdded[:10] and dateAdded[:10] <= endDate:
            outdated += 1
    percentage = outdated / len(playlistSongs) if len(playlistSongs) > 0 else 0
    return percentage

def main():
    start_time = time.time()
    
    # Initialize Spotify API
    scope = "playlist-read-private playlist-read-collaborative"
    api = SpotifyWebApi(scope=scope)
    api.authorize_with_pkce()

    # Fetch playlists
    print("Fetching playlists...")
    playlists = api.get_playlists()
    print(f"Found {len(playlists)} playlists.")
    
    playlistStats = []
    
    # Date calculations
    today = datetime.now()
    sixMonthsAgo = today - relativedelta(months=6)
    twoYearsAgo = today - relativedelta(years=2)
    todayFormatted = today.strftime("%Y-%m-%d")
    sixMonthsAgoFormatted = sixMonthsAgo.strftime("%Y-%m-%d")
    twoYearsAgoFormatted = twoYearsAgo.strftime("%Y-%m-%d")
    # Human-friendly generated date for output files
    current_date = today.strftime("%m/%d/%Y")

    # Data structures for frequency analysis
    song_freq = {}
    artist_freq = {}
    album_freq = {}
    playlist_songs_by_age = []
    playlist_songs_by_popularity = {}

    # Calculate stats for each playlist based on songs
    print("Processing playlists...")
    for playlist in playlists:
        title = playlist['name']
        tracks = playlist['tracks']['total']
        print(f"Processing: {title}, Tracks: {tracks}")
        playlist_id = playlist["id"]

        # Fetch full playlist data
        playlist_data = api.get_playlist(playlist_id)

        # Calculate percentages for basic stats
        outdatedPercentage = (round(calcPlaylistSongsAddedInRangePercentage(playlist_data, "2000-01-01", twoYearsAgoFormatted), 4)) * 100
        recentPercentage = (round(calcPlaylistSongsAddedInRangePercentage(playlist_data, sixMonthsAgoFormatted, todayFormatted), 4)) * 100
        somewhatRecentPercentage = (round(calcPlaylistSongsAddedInRangePercentage(playlist_data, twoYearsAgoFormatted, sixMonthsAgoFormatted), 4)) * 100
        playlistStats.append(PlaylistStats(title, playlist_id, tracks, outdatedPercentage, recentPercentage, somewhatRecentPercentage))

        # Process songs for frequency analysis
        for item in playlist_data["tracks"]["items"]:
            track = item.get("track")
            if not track:
                continue
            
            song_id = track.get("id", "")
            song_name = track.get("name", "Unknown")
            artists = track.get("artists", [])
            artist_name = artists[0].get("name", "Unknown") if artists else "Unknown"
            added_at = item.get("added_at")
            if not isinstance(added_at, str):
                added_at = ""

            try:
                added_timestamp = datetime.fromisoformat(added_at.replace("Z", "+00:00"))
                added_date = added_timestamp.date()
                if added_timestamp.tzinfo is None:
                    added_timestamp = added_timestamp.replace(tzinfo=timezone.utc)
                added_timestamp = added_timestamp.astimezone(timezone.utc)
            except ValueError:
                added_timestamp = None
                added_date = None

            playlist_songs_by_age.append({
                "id": song_id,
                "name": song_name,
                "artist": artist_name,
                "playlist": title,
                "added_at": added_at,
                "added_timestamp": added_timestamp,
                "added_date": added_date,
            })

            # Song frequency
            if not song_id:
                continue

            if song_id in playlist_songs_by_popularity:
                playlist_songs_by_popularity[song_id]["playlists"].add(title)
            else:
                playlist_songs_by_popularity[song_id] = {
                    "id": song_id,
                    "name": song_name,
                    "artist": artist_name,
                    "popularity": track.get("popularity", 0),
                    "playlists": {title},
                }

            artist_id = artists[0].get("id", "Unknown") if artists else "Unknown"
            album_name = track["album"]["name"] if track.get("album") else "Unknown"
            album_id = track["album"]["id"] if track.get("album") else "Unknown"
            
            if song_id in song_freq:
                song_freq[song_id]["count"] += 1
                song_freq[song_id]["playlists"].add(title)
            else:
                song_freq[song_id] = {
                    "count": 1,
                    "name": song_name,
                    "artist": artist_name,
                    "id": song_id,
                    "playlists": set([title])
                }
            
            # Artist frequency (by artist ID)
            artist_key = (artist_id, artist_name)
            if artist_key in artist_freq:
                artist_freq[artist_key]["count"] += 1
                if title not in artist_freq[artist_key]["playlists"]:
                    artist_freq[artist_key]["playlists"][title] = 0
                artist_freq[artist_key]["playlists"][title] += 1
            else:
                artist_freq[artist_key] = {
                    "count": 1,
                    "id": artist_id,
                    "name": artist_name,
                    "playlists": {title: 1}
                }
            
            # Album frequency (by album ID)
            album_key = (album_id, album_name)
            if album_key in album_freq:
                album_freq[album_key]["count"] += 1
                if title not in album_freq[album_key]["playlists"]:
                    album_freq[album_key]["playlists"][title] = 0
                album_freq[album_key]["playlists"][title] += 1
            else:
                album_freq[album_key] = {
                    "count": 1,
                    "id": album_id,
                    "name": album_name,
                    "artist": artist_name,
                    "playlists": {title: 1}
                }

    # Write playlist songs ordered by date added
    print("Writing playlist songs ordered by age...")
    playlist_songs_by_age.sort(key=lambda song: (
        song["added_timestamp"] is None,
        song["added_timestamp"] or datetime.max.replace(tzinfo=timezone.utc),
    ))
    year_counts = {}
    dated_song_count = 0
    for song in playlist_songs_by_age:
        if song["added_date"] is None:
            continue
        year = song["added_date"].year
        year_counts[year] = year_counts.get(year, 0) + 1
        dated_song_count += 1

    with open(filePath + 'playlist-songs/playlistSongsOrderedByAge.txt', 'w') as file:
        file.write(f"Generated on {current_date}\n")
        for year in sorted(year_counts):
            percentage = year_counts[year] / dated_song_count * 100
            percentage_text = f"{percentage:.2f}".rstrip("0").rstrip(".")
            file.write(f"{year}: {percentage_text}%\n")

        file.write("\nPlaylist songs ordered by date added (oldest to newest):\n")
        file.write("Added At | Song Name | Artist | Playlist | Song ID\n")
        for song in playlist_songs_by_age:
            song_name = song["name"].replace("|", "\\|")
            artist_name = song["artist"].replace("|", "\\|")
            playlist_name = song["playlist"].replace("|", "\\|")
            file.write(
                f"{song['added_at'][:10] or 'Unknown'} | {song_name} | {artist_name} | {playlist_name} | {song['id']}\n"
            )

    # Write unique playlist songs ordered by popularity
    print("Writing playlist songs ordered by popularity...")
    songs_by_popularity = sorted(
        playlist_songs_by_popularity.values(),
        key=lambda song: (-song["popularity"], song["name"]),
    )
    popularity_band_counts = {band: 0 for band in range(90, -1, -10)}
    for song in songs_by_popularity:
        popularity = song["popularity"]
        band = 90 if popularity >= 90 else (popularity // 10) * 10
        popularity_band_counts[band] += 1

    with open(filePath + 'playlist-songs/playlistSongsOrderedByPopularity.txt', 'w') as file:
        file.write(f"Generated on {current_date}\n")
        for band, count in popularity_band_counts.items():
            percentage = count / len(songs_by_popularity) * 100 if songs_by_popularity else 0
            percentage_text = f"{percentage:.2f}".rstrip("0").rstrip(".")
            band_label = "90s+" if band == 90 else f"{band}s"
            file.write(f"{band_label}: {percentage_text}%\n")

        file.write("\nPlaylist songs ordered by popularity (highest to lowest):\n")
        file.write("Popularity | Song Name | Artist | Playlists | Song ID\n")
        for song in songs_by_popularity:
            playlists_str = ", ".join(sorted(song["playlists"])).replace("|", "\\|")
            song_name = song["name"].replace("|", "\\|")
            artist_name = song["artist"].replace("|", "\\|")
            file.write(
                f"{song['popularity']} | {song_name} | {artist_name} | {playlists_str} | {song['id']}\n"
            )

    # Write basic playlist stats
    print("Writing basic playlist stats...")
    sortedByTracks = sorted(playlistStats, key=lambda playlist: playlist.tracks, reverse=True)
    sortedByOutdated = sorted(playlistStats, key=lambda playlist: playlist.outdated, reverse=True)
    sortedByRecent = sorted(playlistStats, key=lambda playlist: playlist.recent, reverse=True)
    sortedBySomewhatRecent = sorted(playlistStats, key=lambda playlist: playlist.somewhat_recent, reverse=True)

    with open(filePath + 'playlist-songs/basicPlaylistStats.txt', 'w') as file:
        file.write(f"Generated on {current_date}\n")
        file.write("Data:\n")
        file.write("Playlists + IDs:\n")
        for playlist in playlistStats:
            file.write(f"{playlist.title} | {playlist.playlist_id}\n")

        file.write("\nPlaylists Ordered by # of Tracks:\n")
        for playlist in sortedByTracks:
            file.write(f"{playlist.title}: {playlist.tracks}\n")
        
        file.write("\nPlaylists Ordered by Percentage of >2 Years old:\n")
        for playlist in sortedByOutdated:
            file.write(f"{playlist.title}: {playlist.outdated:.3f}%\n")
        
        file.write("\nPlaylists Ordered by Percentage of <6 months old:\n")
        for playlist in sortedByRecent:
            file.write(f"{playlist.title}: {playlist.recent:.3f}%\n")
        
        file.write("\nPlaylists Ordered by Percentage of In Between:\n")
        for playlist in sortedBySomewhatRecent:
            file.write(f"{playlist.title}: {playlist.somewhat_recent:.3f}%\n")

    # Write most frequent songs
    print("Writing most frequent songs...")
    song_freq_list = list(song_freq.values())
    song_freq_list.sort(key=lambda x: (-x["count"], x["name"]))

    with open(filePath + 'playlist-songs/mostFrequentPlaylistSongs.txt', 'w') as file:
        file.write(f"Generated on {current_date}\n")
        for entry in song_freq_list:
            playlists_str = ", ".join(sorted(entry["playlists"]))
            file.write(f"{entry['count']}: {entry['name']} | {entry['artist']} | {entry['id']} | Playlists: {playlists_str}\n")

    # Write most frequent artists
    print("Writing most frequent artists...")
    artist_freq_list = list(artist_freq.values())
    artist_freq_list.sort(key=lambda x: (-x["count"], x["name"]))

    with open(filePath + 'playlist-songs/mostFrequentPlaylistSongArtists.txt', 'w') as file:
        file.write(f"Generated on {current_date}\n")
        for entry in artist_freq_list:
            playlists_str = ", ".join([f"{name} ({count})" for name, count in sorted(entry["playlists"].items(), key=lambda x: -x[1])])
            file.write(f"{entry['count']}: {entry['name']} | {entry['id']} | Playlists: {playlists_str}\n")

    # Write most frequent albums
    print("Writing most frequent albums...")
    album_freq_list = list(album_freq.values())
    album_freq_list.sort(key=lambda x: (-x["count"], x["name"]))

    with open(filePath + 'playlist-songs/mostFrequentPlaylistSongAlbums.txt', 'w') as file:
        file.write(f"Generated on {current_date}\n")
        for entry in album_freq_list:
            playlists_str = ", ".join([f"{name} ({count})" for name, count in sorted(entry["playlists"].items(), key=lambda x: -x[1])])
            file.write(f"{entry['count']}: {entry['name']} | {entry['artist']} | {entry['id']} | Playlists: {playlists_str}\n")

    end_time = time.time()
    total_time = end_time - start_time
    print(f"\nComplete!")
    print(f"Wrote {len(playlist_songs_by_age)} total songs to playlistSongsOrderedByAge.txt")
    print(f"Wrote {len(songs_by_popularity)} unique songs to playlistSongsOrderedByPopularity.txt")
    print(f"Wrote {len(song_freq_list)} unique songs to mostFrequentPlaylistSongs.txt")
    print(f"Wrote {len(artist_freq_list)} unique artists to mostFrequentPlaylistSongArtists.txt")
    print(f"Wrote {len(album_freq_list)} unique albums to mostFrequentPlaylistSongAlbums.txt")
    print(f"Total time: {total_time:.2f} seconds")

if __name__ == "__main__":
    main()
