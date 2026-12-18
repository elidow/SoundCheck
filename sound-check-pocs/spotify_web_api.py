import os
import json
import requests
import urllib.parse
import base64
import hashlib
import secrets
import threading
import time
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from dotenv import load_dotenv

class SpotifyWebApi:
    def __init__(self, client_id=None, redirect_uri=None, scope=None, token_filepath=None):
        load_dotenv()
        self.client_id = client_id or os.getenv("CLIENT_ID")
        self.redirect_uri = redirect_uri or os.getenv("REDIRECT_URI")
        self.scope = scope
        self.access_token = None
        self.refresh_token = None
        # Set token filepath to script directory if not provided
        if token_filepath is None:
            script_dir = os.path.dirname(os.path.abspath(__file__))
            token_filepath = os.path.join(script_dir, ".spotify_tokens")
        self.token_filepath = token_filepath
        # Try to load stored tokens on initialization
        self.load_tokens()

    @staticmethod
    def generate_code_verifier():
        return base64.urlsafe_b64encode(secrets.token_bytes(64)).rstrip(b'=').decode('utf-8')

    @staticmethod
    def generate_code_challenge(verifier):
        sha256 = hashlib.sha256(verifier.encode('utf-8')).digest()
        return base64.urlsafe_b64encode(sha256).rstrip(b'=').decode('utf-8')

    def get_authorization_url(self, code_challenge):
        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "scope": self.scope,
            "code_challenge_method": "S256",
            "code_challenge": code_challenge
        }
        return "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode(params)

    def get_token_pkce(self, authorization_code, code_verifier):
        url = "https://accounts.spotify.com/api/token"
        data = {
            "client_id": self.client_id,
            "grant_type": "authorization_code",
            "code": authorization_code,
            "redirect_uri": self.redirect_uri,
            "code_verifier": code_verifier
        }
        token_response = requests.post(url, data=data)
        if token_response.status_code != 200:
            raise Exception(f"Failed to get access token: {token_response.status_code}, {token_response.text}")
        tokens = token_response.json()
        self.access_token = tokens["access_token"]
        self.refresh_token = tokens.get("refresh_token")
        # Save tokens to file for persistence
        self.save_tokens()
        return tokens

    def authorize_with_pkce(self, timeout_seconds=120):
        """Automatically handle PKCE OAuth flow with callback server.
        
        Opens the authorization URL in the browser and automatically captures
        the authorization code from the redirect. Requires redirect_uri to be
        http://127.0.0.1:3000/callback.html or similar localhost address.
        
        Args:
            timeout_seconds: Maximum time to wait for authorization (default 120s)
            
        Raises:
            Exception: If authorization fails or times out
        """
        captured_code = None
        captured_error = None
        
        class CallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                nonlocal captured_code, captured_error
                query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                captured_code = query.get('code', [None])[0]
                captured_error = query.get('error', [None])[0]
                
                # Send response to browser
                self.send_response(200)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                if captured_code:
                    self.wfile.write(b"<h1>Authorization successful!</h1><p>You can close this window and return to the terminal.</p>")
                else:
                    self.wfile.write(b"<h1>Authorization failed!</h1><p>Check the terminal for error details.</p>")
            
            def log_message(self, format, *args):
                pass  # Suppress server logs
        
        # Generate PKCE parameters
        code_verifier = self.generate_code_verifier()
        code_challenge = self.generate_code_challenge(code_verifier)
        authorization_url = self.get_authorization_url(code_challenge)
        
        # Parse redirect URI to get host and port
        parsed_uri = urllib.parse.urlparse(self.redirect_uri)
        host = parsed_uri.hostname or "127.0.0.1"
        port = parsed_uri.port or 3000
        
        # Start callback server
        print("Starting authorization server...")
        server = HTTPServer((host, port), CallbackHandler)
        server_thread = threading.Thread(target=server.serve_forever)
        server_thread.daemon = True
        server_thread.start()
        
        try:
            # Open authorization URL in browser
            print(f"Opening authorization URL in browser...")
            print(f"If browser doesn't open, visit: {authorization_url}")
            webbrowser.open(authorization_url)
            
            # Wait for callback with timeout
            start_time = time.time()
            while captured_code is None and captured_error is None:
                if time.time() - start_time > timeout_seconds:
                    raise Exception(f"Authorization timeout: no response within {timeout_seconds} seconds")
                time.sleep(0.1)
            
            # Check for errors
            if captured_error:
                raise Exception(f"Authorization denied: {captured_error}")
            
            if not captured_code:
                raise Exception("Failed to capture authorization code")
            
            print("Authorization successful! Exchanging code for tokens...")
            # Exchange code for tokens
            result = self.get_token_pkce(captured_code, code_verifier)
            return result
        
        finally:
            # Close the server (non-blocking)
            try:
                server.server_close()
            except Exception as e:
                pass  # Ignore errors during cleanup

    def save_tokens(self, filepath=None):
        """Save access and refresh tokens to a file for persistence."""
        if filepath is None:
            filepath = self.token_filepath
        try:
            with open(filepath, "w") as f:
                json.dump({
                    "access_token": self.access_token,
                    "refresh_token": self.refresh_token
                }, f)
        except Exception as e:
            print(f"Warning: Failed to save tokens to {filepath}: {e}")

    def load_tokens(self, filepath=None):
        """Load access and refresh tokens from a file if they exist."""
        if filepath is None:
            filepath = self.token_filepath
        try:
            if os.path.exists(filepath):
                with open(filepath, "r") as f:
                    tokens = json.load(f)
                    self.access_token = tokens.get("access_token")
                    self.refresh_token = tokens.get("refresh_token")
                    if self.access_token:
                        print(f"Loaded tokens from {filepath}")
                    return True
        except Exception as e:
            print(f"Warning: Failed to load tokens from {filepath}: {e}")
        return False

    def refresh_access_token(self):
        """Refresh the access token using the refresh token.
        
        Raises:
            Exception: If refresh token is not available or has expired.
        """
        if not self.refresh_token:
            raise Exception("No refresh token available. Must authenticate first.")
        
        url = "https://accounts.spotify.com/api/token"
        data = {
            "client_id": self.client_id,
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token
        }
        response = requests.post(url, data=data)
        
        if response.status_code == 400:
            error_data = response.json()
            if error_data.get("error") == "invalid_grant":
                # Token expired (6+ months old) - must reauthorize
                self.refresh_token = None
                self.access_token = None
                self.save_tokens()  # Clear saved tokens
                raise Exception("Refresh token expired (older than 6 months). Please reauthorize the app.")
        
        if response.status_code != 200:
            raise Exception(f"Failed to refresh token: {response.status_code}, {response.text}")
        
        tokens = response.json()
        self.access_token = tokens["access_token"]
        # Refresh tokens are only returned if they are being rotated
        if "refresh_token" in tokens:
            self.refresh_token = tokens["refresh_token"]
        # Save updated tokens
        self.save_tokens()
        return tokens

    def _handle_token_error(self, response):
        """Check if response indicates token has expired and handle accordingly.
        
        Returns:
            True if token was refreshed and can retry, False otherwise.
        """
        if response.status_code == 401:
            # Token might be expired, try to refresh
            try:
                self.refresh_access_token()
                return True
            except Exception as e:
                if "expired" in str(e).lower():
                    raise Exception(f"Session expired. Please run the script again to reauthorize.")
                raise
        return False

    def _get_headers(self):
        if not self.access_token:
            raise Exception("Access token not set. Authenticate first.")
        return {"Authorization": f"Bearer {self.access_token}"}

    def get_playlists(self):
        playlists = []
        url = "https://api.spotify.com/v1/me/playlists"
        params = {"limit": 50, "offset": 0}
        max_retries = 3

        while url:
            for attempt in range(max_retries):
                try:
                    response = requests.get(url, headers=self._get_headers(), params=params)
                except requests.RequestException as exc:
                    if attempt == max_retries - 1:
                        raise Exception(f"Failed to get playlists: {exc}") from exc
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code == 401:
                    self.refresh_access_token()
                    response = requests.get(url, headers=self._get_headers(), params=params)

                if response.status_code in {429, 500, 502, 503, 504} and attempt < max_retries - 1:
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code != 200:
                    raise Exception(f"Failed to get playlists: {response.status_code}, {response.text}")

                data = response.json()
                items = data['items']
                items = [pl for pl in items if pl['owner']['display_name'] == 'eliasjohnsondow' and pl['name'] != 'On Repeat 🎧']
                playlists.extend(items)
                url = data.get('next')
                break
            else:
                raise Exception("Failed to get playlists after retries")

        return playlists

    def get_playlist(self, playlist_id):
        url = f"https://api.spotify.com/v1/playlists/{playlist_id}"
        max_retries = 3

        for attempt in range(max_retries):
            try:
                response = requests.get(url, headers=self._get_headers())
            except requests.RequestException as exc:
                if attempt == max_retries - 1:
                    raise Exception(f"Failed to get playlist: {exc}") from exc
                time.sleep(1 * (attempt + 1))
                continue

            if response.status_code == 401:
                self.refresh_access_token()
                response = requests.get(url, headers=self._get_headers())

            if response.status_code in {429, 500, 502, 503, 504} and attempt < max_retries - 1:
                time.sleep(1 * (attempt + 1))
                continue

            if response.status_code != 200:
                raise Exception(f"Failed to get playlist: {response.status_code}, {response.text}")

            playlist_data = response.json()
            tracks = playlist_data["tracks"]
            all_items = tracks["items"][:]
            next_url = tracks.get("next")

            while next_url:
                for track_attempt in range(max_retries):
                    try:
                        track_response = requests.get(next_url, headers=self._get_headers())
                    except requests.RequestException as exc:
                        if track_attempt == max_retries - 1:
                            raise Exception(f"Failed to get playlist tracks: {exc}") from exc
                        time.sleep(1 * (track_attempt + 1))
                        continue

                    if track_response.status_code == 401:
                        self.refresh_access_token()
                        track_response = requests.get(next_url, headers=self._get_headers())

                    if track_response.status_code in {429, 500, 502, 503, 504} and track_attempt < max_retries - 1:
                        time.sleep(1 * (track_attempt + 1))
                        continue

                    if track_response.status_code != 200:
                        raise Exception(f"Failed to get playlist tracks: {track_response.status_code}, {track_response.text}")

                    track_data = track_response.json()
                    all_items.extend(track_data["items"])
                    next_url = track_data.get("next")
                    break
                else:
                    raise Exception("Failed to get playlist tracks after retries")

            playlist_data["tracks"]["items"] = all_items
            return playlist_data

        raise Exception("Failed to get playlist after retries")

    def remove_playlist_items(self, playlist_id, track_uris, snapshot_id):
        """Remove playlist tracks by URI, using the latest snapshot between batches.

        The access token must have the playlist-modify-private or
        playlist-modify-public scope, depending on the playlist.
        """
        if not isinstance(track_uris, (list, tuple)):
            raise TypeError("track_uris must be a list or tuple of Spotify URIs")
        if not track_uris:
            return snapshot_id
        if not snapshot_id:
            raise ValueError("A playlist snapshot_id is required to remove items")
        if any(not isinstance(uri, str) or not uri.strip() for uri in track_uris):
            raise ValueError("Every playlist item must have a non-empty Spotify URI")

        url = f"https://api.spotify.com/v1/playlists/{playlist_id}/items"
        headers = self._get_headers()
        current_snapshot_id = snapshot_id
        max_retries = 3

        for start in range(0, len(track_uris), 100):
            batch = track_uris[start:start + 100]
            payload = {
                "items": [{"uri": uri} for uri in batch],
                "snapshot_id": current_snapshot_id,
            }

            for attempt in range(max_retries):
                try:
                    response = requests.delete(url, headers=headers, json=payload)
                except requests.RequestException as exc:
                    if attempt == max_retries - 1:
                        raise Exception(f"Failed to remove playlist items: {exc}") from exc
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code == 401:
                    self.refresh_access_token()
                    headers = self._get_headers()
                    response = requests.delete(url, headers=headers, json=payload)

                if response.status_code in {429, 500, 502, 503, 504} and attempt < max_retries - 1:
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code != 200:
                    raise Exception(
                        f"Failed to remove playlist items: {response.status_code}, {response.text}"
                    )

                response_data = response.json()
                if not isinstance(response_data, dict):
                    raise Exception("Spotify returned an unexpected response when removing playlist items")
                current_snapshot_id = response_data.get("snapshot_id")
                if not current_snapshot_id:
                    raise Exception("Spotify response did not include a playlist snapshot_id")
                break
            else:
                raise Exception("Failed to remove playlist items after retries")

        return current_snapshot_id

    def get_saved_songs(self):
        saved_songs = []
        url = "https://api.spotify.com/v1/me/tracks"
        params = {"limit": 50, "offset": 0}
        max_retries = 3

        while url:
            last_error = None
            for attempt in range(max_retries):
                try:
                    response = requests.get(url, headers=self._get_headers(), params=params)
                except requests.RequestException as exc:
                    last_error = exc
                    if attempt == max_retries - 1:
                        raise Exception(f"Failed to get saved songs: {exc}") from exc
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code == 401:
                    # Try to refresh token and retry once
                    self.refresh_access_token()
                    response = requests.get(url, headers=self._get_headers(), params=params)

                if response.status_code in {429, 500, 502, 503, 504} and attempt < max_retries - 1:
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code != 200:
                    raise Exception(f"Failed to get saved songs: {response.status_code}, {response.text}")

                data = response.json()
                saved_songs.extend(data['items'])
                url = data.get('next')
                break
            else:
                if last_error is not None:
                    raise Exception(f"Failed to get saved songs after retries: {last_error}") from last_error
                raise Exception("Failed to get saved songs after retries")

        return saved_songs

    def get_top_songs(self, time_range="medium_term", offset=0, max_results=5000):
        """Get up to max_results top tracks, starting at the zero-based offset."""
        if not isinstance(offset, int) or offset < 0:
            raise ValueError("offset must be a non-negative integer")
        if not isinstance(max_results, int) or max_results < 0:
            raise ValueError("max_results must be a non-negative integer")

        top_songs = []
        url = "https://api.spotify.com/v1/me/top/tracks"
        params = {"time_range": time_range, "limit": 50, "offset": offset}
        max_retries = 3
        max_pages = (max_results + 49) // 50
        pages_fetched = 0

        while url and len(top_songs) < max_results and pages_fetched < max_pages:
            request_params = params if pages_fetched == 0 else None
            for attempt in range(max_retries):
                try:
                    response = requests.get(
                        url, headers=self._get_headers(), params=request_params
                    )
                except requests.RequestException as exc:
                    if attempt == max_retries - 1:
                        raise Exception(f"Failed to get top songs: {exc}") from exc
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code == 401:
                    # Try to refresh token and retry
                    self.refresh_access_token()
                    response = requests.get(
                        url, headers=self._get_headers(), params=request_params
                    )

                if response.status_code in {429, 500, 502, 503, 504} and attempt < max_retries - 1:
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code != 200:
                    raise Exception(f"Failed to get top songs: {response.status_code}, {response.text}")

                data = response.json()
                items = data.get("items")
                if not isinstance(items, list):
                    raise Exception("Unexpected response format when fetching top songs")
                if not items:
                    url = None
                    break

                remaining = max_results - len(top_songs)
                top_songs.extend(items[:remaining])
                url = data.get('next')
                pages_fetched += 1
                break
            else:
                raise Exception("Failed to get top songs after retries")

        return top_songs

    def get_albums(self, album_ids):
        """Retrieve one or more album objects by Spotify album IDs."""
        if not album_ids:
            return []
        albums = []
        max_retries = 3

        for i in range(0, len(album_ids), 20):
            batch = album_ids[i:i + 20]
            url = "https://api.spotify.com/v1/albums"
            params = {"ids": ",".join(batch)}

            for attempt in range(max_retries):
                try:
                    response = requests.get(url, headers=self._get_headers(), params=params)
                except requests.RequestException as exc:
                    if attempt == max_retries - 1:
                        raise Exception(f"Failed to get albums: {exc}") from exc
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code == 401:
                    self.refresh_access_token()
                    response = requests.get(url, headers=self._get_headers(), params=params)

                if response.status_code in {429, 500, 502, 503, 504} and attempt < max_retries - 1:
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code != 200:
                    raise Exception(f"Failed to get albums: {response.status_code}, {response.text}")

                data = response.json()
                albums.extend(data.get('albums', []))
                break
            else:
                raise Exception("Failed to get albums after retries")

        return albums

    def get_artists(self, artist_ids):
        """Retrieve one or more artist objects by Spotify artist IDs."""
        if not artist_ids:
            return []
        artists = []
        max_retries = 3

        for i in range(0, len(artist_ids), 50):
            batch = artist_ids[i:i + 50]
            url = "https://api.spotify.com/v1/artists"
            params = {"ids": ",".join(batch)}

            for attempt in range(max_retries):
                try:
                    response = requests.get(url, headers=self._get_headers(), params=params)
                except requests.RequestException as exc:
                    if attempt == max_retries - 1:
                        raise Exception(f"Failed to get artists: {exc}") from exc
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code == 401:
                    self.refresh_access_token()
                    response = requests.get(url, headers=self._get_headers(), params=params)

                if response.status_code in {429, 500, 502, 503, 504} and attempt < max_retries - 1:
                    time.sleep(1 * (attempt + 1))
                    continue

                if response.status_code != 200:
                    raise Exception(f"Failed to get artists: {response.status_code}, {response.text}")

                data = response.json()
                artists.extend(data.get('artists', []))
                break
            else:
                raise Exception("Failed to get artists after retries")

        return artists

    def save_songs(self, track_ids):
        """
        Save a list of songs to the user's library.
        
        Args:
            track_ids: List of Spotify track IDs to save
            
        Returns:
            Dictionary with 'saved' (list of saved track IDs), 'already_saved' (list of already-saved track IDs), and 'failed' (list of failed track IDs)
        """
        if not track_ids:
            return {"saved": [], "already_saved": [], "failed": []}
        
        save_url = "https://api.spotify.com/v1/me/tracks"
        check_url = "https://api.spotify.com/v1/me/tracks/contains"
        headers = self._get_headers()
        
        result = {"saved": [], "already_saved": [], "failed": []}
        
        # Process in batches of 50 (Spotify API limit)
        batch_size = 50
        for i in range(0, len(track_ids), batch_size):
            batch = track_ids[i:i+batch_size]
            
            try:
                # Check which songs are already saved
                print(f"Checking whether {len(batch)} songs are saved...")
                check_response = requests.get(check_url, headers=headers, params={"ids": ",".join(batch)})
                if check_response.status_code == 401:
                    # Try to refresh token and retry
                    self.refresh_access_token()
                    headers = self._get_headers()
                    check_response = requests.get(check_url, headers=headers, params={"ids": ",".join(batch)})
                if check_response.status_code != 200:
                    raise Exception(f"Failed to check saved songs: {check_response.status_code}, {check_response.text}")
                
                response_data = check_response.json()
                
                # The response can be either a list or a dict with 'contains' field
                if isinstance(response_data, dict) and "contains" in response_data:
                    already_saved_flags = response_data["contains"]
                elif isinstance(response_data, list):
                    already_saved_flags = response_data
                else:
                    raise Exception(f"Unexpected response format: {type(response_data)}")
                
                # Separate tracks that are already saved from those that aren't
                tracks_to_save = []
                for j, track_id in enumerate(batch):
                    if j < len(already_saved_flags) and already_saved_flags[j]:
                        result["already_saved"].append(track_id)
                    else:
                        tracks_to_save.append(track_id)
                
                # Save tracks that aren't already saved
                if tracks_to_save:
                    save_response = requests.put(
                        save_url,
                        headers=headers,
                        json={"ids": tracks_to_save}
                    )
                    if save_response.status_code == 401:
                        # Try to refresh token and retry
                        self.refresh_access_token()
                        headers = self._get_headers()
                        save_response = requests.put(
                            save_url,
                            headers=headers,
                            json={"ids": tracks_to_save}
                        )
                    if save_response.status_code == 200:
                        result["saved"].extend(tracks_to_save)
                        print(f"Successfully saved {len(tracks_to_save)} songs")
                    else:
                        result["failed"].extend(tracks_to_save)
                        print(f"Failed to save songs: {save_response.status_code}, {save_response.text}")
            except Exception as e:
                result["failed"].extend(batch)
                print(f"Error saving songs: {type(e).__name__}: {e}")
        
        return result

    def unsave_songs(self, track_ids):
        """
        Remove a list of songs from the user's library.
        
        Args:
            track_ids: List of Spotify track IDs to unsave
            
        Returns:
            Dictionary with 'unsaved' (list of unsaved track IDs), 'not_saved' (list of track IDs that weren't saved), and 'failed' (list of failed track IDs)
        """
        if not track_ids:
            return {"unsaved": [], "not_saved": [], "failed": []}
        
        unsave_url = "https://api.spotify.com/v1/me/tracks"
        check_url = "https://api.spotify.com/v1/me/tracks/contains"
        headers = self._get_headers()
        
        result = {"unsaved": [], "not_saved": [], "failed": []}
        
        # Process in batches of 50 (Spotify API limit)
        batch_size = 50
        for i in range(0, len(track_ids), batch_size):
            batch = track_ids[i:i+batch_size]
            
            try:
                # Check which songs are saved
                print(f"Checking whether {len(batch)} songs are saved...")
                check_response = requests.get(check_url, headers=headers, params={"ids": ",".join(batch)})
                if check_response.status_code == 401:
                    # Try to refresh token and retry
                    self.refresh_access_token()
                    headers = self._get_headers()
                    check_response = requests.get(check_url, headers=headers, params={"ids": ",".join(batch)})
                if check_response.status_code != 200:
                    raise Exception(f"Failed to check saved songs: {check_response.status_code}, {check_response.text}")
                
                response_data = check_response.json()
                
                # The response can be either a list or a dict with 'contains' field
                if isinstance(response_data, dict) and "contains" in response_data:
                    saved_flags = response_data["contains"]
                elif isinstance(response_data, list):
                    saved_flags = response_data
                else:
                    raise Exception(f"Unexpected response format: {type(response_data)}")
                
                # Separate tracks that are saved from those that aren't
                tracks_to_unsave = []
                for j, track_id in enumerate(batch):
                    if j < len(saved_flags) and saved_flags[j]:
                        tracks_to_unsave.append(track_id)
                    else:
                        result["not_saved"].append(track_id)
                # Unsave tracks that are saved
                if tracks_to_unsave:
                    unsave_response = requests.delete(
                        unsave_url,
                        headers=headers,
                        json={"ids": tracks_to_unsave}
                    )
                    if unsave_response.status_code == 401:
                        # Try to refresh token and retry
                        self.refresh_access_token()
                        headers = self._get_headers()
                        unsave_response = requests.delete(
                            unsave_url,
                            headers=headers,
                            json={"ids": tracks_to_unsave}
                        )
                    if unsave_response.status_code == 200:
                        result["unsaved"].extend(tracks_to_unsave)
                        print(f"Successfully unsaved {len(tracks_to_unsave)} songs")
                    else:
                        result["failed"].extend(tracks_to_unsave)
                        print(f"Failed to unsave songs: {unsave_response.status_code}, {unsave_response.text}")
            except Exception as e:
                result["failed"].extend(batch)
                print(f"Error unsaving songs: {type(e).__name__}: {e}")
        
        return result
